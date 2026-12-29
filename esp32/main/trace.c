/* See core.h */
#include "core.h"
#include <pthread.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define RING 65536
#define ERRS 20
#define PER_HOUR 10

typedef struct { uint32_t boot, at, times; char s[84]; } Err; /* at: seconds since that start */
static struct { uint32_t boots; Err e[ERRS]; } keep;
static u8 *ring;
static uint32_t head, tail;                /* they only grow: the place is the rest by RING */
static pthread_mutex_t mu = PTHREAD_MUTEX_INITIALIZER;
static int written;
static int64_t hour;
static u8 seen[256], seen_n[2];            /* the last answer to the two periodic questions */

static void put(const void *d, int n) { for (int i = 0; i < n; i++) ring[head++ % RING] = ((const u8 *)d)[i]; }
/* ms (4), who, size of the question, size of the answer (255: none), question, answer */
void trace(char who, const u8 *f, const u8 *rep, int n) {
    if (!ring || (f && f[1] == 0x14)) return;
    if (f && f[1] == 5 && f[2] == 0xFF && (f[3] == 0xD8 || f[3] == 0xDA) && n > 0) { /* asked all the time: only what changed */
        int k = f[3] == 0xDA;
        if (seen_n[k] == n && !memcmp(seen + 128 * k, rep, n)) return;
        memcpy(seen + 128 * k, rep, seen_n[k] = n);
    }
    uint32_t t = p_ms();
    u8 a = f ? f[0] : 0, b = n < 0 ? 255 : n;
    int all = 7 + a + (n > 0 ? n : 0);
    pthread_mutex_lock(&mu);
    while (head + all - tail > RING) {
        u8 x = ring[(tail + 5) % RING], y = ring[(tail + 6) % RING];
        tail += 7 + x + (y == 255 ? 0 : y);
    }
    put(&t, 4), put(&who, 1), put(&a, 1), put(&b, 1);
    if (f) put(f, a);
    if (n > 0) put(rep, n);
    pthread_mutex_unlock(&mu);
}
/* in the ring as a record with who = '-' and the words as the question */
static void words(const char *s) {
    uint32_t t = p_ms();
    u8 a = strlen(s), b = 0, who = '-';
    if (!ring) return;
    while (head + 7 + a - tail > RING) {
        u8 x = ring[(tail + 5) % RING], y = ring[(tail + 6) % RING];
        tail += 7 + x + (y == 255 ? 0 : y);
    }
    put(&t, 4), put(&who, 1), put(&a, 1), put(&b, 1), put(s, a);
}
void notice(const char *f, ...) {
    char s[120];
    va_list v;
    va_start(v, f);
    vsnprintf(s, sizeof s, f, v);
    va_end(v);
    p_log("%s", s);
    pthread_mutex_lock(&mu);
    words(s);
    pthread_mutex_unlock(&mu);
}
void bad(const char *f, ...) {
    char s[84];
    va_list v;
    va_start(v, f);
    vsnprintf(s, sizeof s, f, v);
    va_end(v);
    p_log("%s", s);
    int64_t now = p_ms();
    pthread_mutex_lock(&mu);
    Err *e = NULL;
    for (int i = 0; i < ERRS; i++) if (keep.e[i].boot == keep.boots && !strcmp(keep.e[i].s, s)) e = &keep.e[i];
    if (e) e->times++; /* counted in memory only */
    else {
        memmove(keep.e + 1, keep.e, sizeof *keep.e * (ERRS - 1));
        keep.e[0] = (Err){keep.boots, now / 1000, 1, ""};
        strcpy(keep.e[0].s, s);
        words(s);
        if (now - hour > 3600000) hour = now, written = 0;
        if (written++ < PER_HOUR) p_put("err", &keep, sizeof keep);
    }
    pthread_mutex_unlock(&mu);
}
/* One record as a line, and the place of the next one. 0: it does not fit */
static int line(uint32_t *at, char *o, int room) {
    uint32_t p = *at, t;
    u8 h[7];
    for (int i = 0; i < 7; i++) h[i] = ring[p++ % RING];
    memcpy(&t, h, 4);
    int a = h[5], b = h[6] == 255 ? 0 : h[6], k;
    if (3 * (a + b) + 60 > room) return 0;
    k = sprintf(o, "%9.3f %c ", t / 1000.0, h[4]);
    if (h[4] == '-') while (a--) o[k++] = ring[p++ % RING];
    else {
        while (a--) k += sprintf(o + k, "%02x", ring[p++ % RING]);
        k += sprintf(o + k, h[6] == 255 ? "  no answer" : "  ");
        while (b--) k += sprintf(o + k, "%02x", ring[p++ % RING]);
    }
    o[k++] = '\n';
    *at = p;
    return k;
}
/* Only what came after a place, a little at a time: asked every second, it costs almost nothing. First line: start number, next place */
char *trace_new(uint32_t boot, uint32_t after, int *n) {
    int max = 12000, k = 32, w;
    char *o = malloc(max), first[33];
    if (!o) return NULL;
    pthread_mutex_lock(&mu);
    uint32_t p = tail;
    if (boot == keep.boots && after <= head) while (ring && p != head && p < after) { /* record by record: a wrong place cannot be read */
        u8 x = ring[(p + 5) % RING], y = ring[(p + 6) % RING];
        p += 7 + x + (y == 255 ? 0 : y);
    }
    while (ring && p != head && (w = line(&p, o + k, max - k))) k += w;
    snprintf(first, sizeof first, "%10u %20u\n", (unsigned)keep.boots, (unsigned)p);
    pthread_mutex_unlock(&mu);
    memcpy(o, first, 32);
    *n = k;
    return o;
}
char *trace_text(int *n) {
    int max = 4000 + RING * 4;
    char *o = malloc(max);
    if (!o) return NULL;
    int k = snprintf(o, max, "DSP control %s, start number %u (%s), %u s ago\n\nLast errors\n", VERSION, (unsigned)keep.boots, p_why(), (unsigned)(p_ms() / 1000));
    pthread_mutex_lock(&mu);
    for (int i = 0; i < ERRS && keep.e[i].times; i++)
        k += snprintf(o + k, max - k, "start %u, %6u s, %u x  %s\n", (unsigned)keep.e[i].boot, (unsigned)keep.e[i].at, (unsigned)keep.e[i].times, keep.e[i].s);
    k += snprintf(o + k, max - k, "\nSince this start, the last ones. Not kept without power\n");
    int w;
    for (uint32_t p = tail; ring && p != head && (w = line(&p, o + k, max - k));) k += w;
    pthread_mutex_unlock(&mu);
    *n = k;
    return o;
}
void trace_start(void) {
    ring = malloc(RING);
    if (p_get("err", &keep, sizeof keep) != sizeof keep) memset(&keep, 0, sizeof keep);
    keep.boots++;
    p_put("err", &keep, sizeof keep); /* one write for each start */
}
