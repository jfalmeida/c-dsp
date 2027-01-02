/* Pages, the copies of the presets, what is still to be saved, the volume. See core.h */
#include "core.h"
#include "cJSON.h"
#include <math.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

/* The clock of the waits. The ESP-IDF only has the real one for them, and that one goes on after a restart by itself, when the other starts from zero:
   mixed, no wait would wait, and the watchdog would restart the device for ever */
#ifdef ESP_PLATFORM
#define WAIT_CLOCK CLOCK_REALTIME
#else
#define WAIT_CLOCK CLOCK_MONOTONIC
#endif

#define NW 1976
#define VALUES (7 + 4 * NW)
#define IDLE 10000   /* ms without pages until the USB is let go */
#define SETTLE 20    /* ms muted after the last filter: the 640 values of the FIR are 13.3 ms of sound */
#define RING 200     /* ms muted after the last biquad: what the old ones left is then 56 dB or more below the music [calculated, 12 invented cars, car-tune experiments/xtc_switch.py] */
#define MOST 64      /* messages of one page waiting. The app never has more than a few */

typedef struct Msg { struct Msg *next; int n; u8 d[]; } Msg;
struct Page {
    Page *next;
    bool online, ready, there, gone, told;
    int id;
    Msg *in, *last;
    int count;
    int sec, pos;    /* where it is in the copy of the preset it is reading. sec 0: not reading */
    bool shaky;      /* a write of it did not get there, and it has not read the preset again: it can make no output play */
};
typedef struct { Page *who; u8 f[64]; } Pend;
typedef struct { Pend *v; int n, max; } List;
typedef struct { bool ok; u8 stamp[4]; uint32_t at[3]; int n2; u8 b1[VALUES], b2[3000]; } Copy;
typedef struct { u8 *b; int n, max; } Buf;

static pthread_mutex_t mu = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t cv;
static Page *pages;          /* the list and the queues, under mu. All the rest belongs to the hub thread */
static bool open_, late, doubt; /* late: an answer may still come. doubt: a change may not be playing */
static int preset = -1;
static int64_t retry, bye;
static bool looked;                        /* the log already says that the DSP is not there */
static List unsaved, undo;
static Copy *copies[4];
static bool kept[4];         /* there is a good copy without power too */
static char notes[16][8];    /* the kinds, and what they say */
static Msg *note[16];
static int target = -1, last_v;
static int64_t step;
static int64_t keep;         /* when the notes that changed are to be kept */
static uint16_t changed;
static volatile bool stop, stopped;
static int dm;               /* Dirac mode, as the pages know it: raw_state() */
static int64_t want;         /* a page asked for it: it starts when what was asked before is done, or at this time */
static bool noise;           /* the test signal of Dirac may have been left playing */
enum { ASK = -1, NONE, OFF, ON }; /* crosstalk cancelling of the preset in use: not looked at yet, none, and which of its two sets the DSP has */
static int xtc = ASK;
static int64_t xtc_at;       /* when to look */
static u8 *pair;             /* the two sets of the preset in use, if xtc > NONE */
static int pair_n;
static int64_t rang;         /* when the last biquad of Dirac was written */
static int64_t hush;         /* muted for a change, by nobody else: when to give the sound back, if it still is. 0: no */
static bool shut;            /* the crossed channels do not play, because Dirac is off. Only in what plays */

static u8 *seal(u8 *f) {
    u8 s = 0;
    for (int i = 0; i < f[0]; i++) s += f[i];
    f[f[0]] = s;
    return f;
}
#define F(...) seal((u8[64]){__VA_ARGS__})
static bool reads(int c) { return c == 5 || c == 8 || c == 0x14 || c == 0x31 || c == 0x37 || c == 0x38 || c == 0x39 || c == 0x3D; }

/* The next good frame of a message: [size][command][data][sum]. Zeros between frames are padding, and what makes no sense is skipped */
static const u8 *frame(const u8 *d, int n, int *i) {
    while (*i < n) {
        int k = d[*i];
        if (!k) { ++*i; continue; }
        if (*i + k + 1 > n) return NULL;
        if (k >= 2 && k < 64) {
            u8 s = 0;
            for (int j = 0; j < k; j++) s += d[*i + j];
            if (s == d[*i + k]) { const u8 *f = d + *i; *i += k + 1; return f; }
        }
        ++*i;
    }
    return NULL;
}
/* Only what the app uses gets to the DSP. 04 writes to any register, so only to the ones the app has */
static bool allowed(const u8 *f) {
    int c = f[1], min = 3;
    switch (c) {
    case 0x05: case 0x14: case 0x04: case 0x19: min = 5; break;
    case 0x08: case 0x38: min = 4; break;
    case 0x3D: min = 6; break;
    case 0x13: min = 9; break;
    case 0x30: min = 27; break;
    case 0x31: case 0x39: case 0x17: case 0x25: case 0x34: case 0x35: case 0x3F: case 0x42: break;
    default: return false;
    }
    if (f[0] < min) return false;
    if (c != 4) return true;
    if (f[2] != 0xFF) return false;
    switch (f[3]) {
    case 0xE7: case 0x80: case 0x86: return f[0] == 6;
    case 0xC8: case 0xCC: case 0xD0: case 0xD4: return f[0] == 8;
    }
    return false;
}
static bool bound(const u8 *f) { return f[1] == 0x13 || f[1] == 0x30 || f[1] == 0x19 || (f[1] == 4 && f[3] >= 0xC8 && f[3] <= 0xD7); }
/* A write that makes an output play. It goes after the ones with its filters, and never when one of those did not get there */
static bool opens(const u8 *f) {
    int a = f[3] << 8 | f[4];
    return f[1] == 0x13 && f[0] == 9 && a >= 712 && a < 1960 && !((a - 712) % 104) && f[5] == 2 && !f[6] && !f[7] && !f[8];
}
static bool to_flash(const u8 *f) { return ((f[1] == 0x13 || f[1] == 0x30) && !(f[2] & 0x20)) || f[1] == 0x19; }

static void add(Buf *b, const void *d, int n) {
    if (b->n + n > b->max) {
        int m = (b->n + n) * 2 + 64;
        u8 *x = realloc(b->b, m);
        if (!x) return;
        b->b = x, b->max = m;
    }
    memcpy(b->b + b->n, d, n);
    b->n += n;
}

/* ---- to the pages */
static void say(Page *p, const u8 *d, int n) {
    pthread_mutex_lock(&mu);
    if (!p->gone) (p->online ? tun_send : net_send)(p->id, d, n);
    pthread_mutex_unlock(&mu);
}
static void tell(const Page *but, const u8 *d, int n) { /* every page that is following */
    for (Page *p = pages; p; p = p->next) if (p->ready && p != but) say(p, d, n);
}
static void copy_to(const Page *but, const Buf *b) { /* what was written, with FE in front, so that the others follow without reading again */
    if (!b->n) return;
    for (int i = 0; i < b->n;) {
        int j = i;
        while (j < b->n && j - i < 2000) j += b->b[j] + 1;
        u8 *x = malloc(j - i + 1);
        if (!x) return;
        *x = 0xFE;
        memcpy(x + 1, b->b + i, j - i);
        tell(but, x, j - i + 1);
        free(x);
        i = j;
    }
}
static void there(Page *p, bool on) {
    static const char *const D[] = {"", "start", "on", "end"};
    char s[80];
    int n = snprintf(s, sizeof s, "\xfb{\"dsp\": %s, \"ro\": false, \"dirac\": \"%s\"}", on ? "true" : "false", D[dm]);
    say(p, (u8 *)s, n);
    p->told = true;
}

/* ---- one question at a time to the DSP. The answer without the sum: its size, or -1 */
static void lost(void);
static bool answers(const u8 *f, const u8 *x, int n) {
    int c = f[1];
    if (reads(c)) {
        if (n == 1) return x[0] == 0xFF;
        if (x[1] != c) return false;
        if ((c == 5 || c == 0x14 || c == 0x38) && (x[2] != f[2] || x[3] != f[3])) return false;
        return c != 0x3D || !memcmp(x + 2, f + 2, 3);
    }
    return n == 1 || (n == 2 && x[0] == 2);
}
static int size(const u8 *x) { return x[0] < 2 || x[0] == 255 ? 1 : x[0] == 4 && x[1] == 0x39 ? 10 : x[0] < 64 ? x[0] : 64; } /* 39 says 4 and has 10 */
static int send_(const u8 *f, u8 *rep, int limit) {
    u8 r[64] = {0};
    memcpy(r, f, f[0] + 1);
    if (!open_) return -1;
    if (!p_usb_put(r)) { lost(); return -1; }
    for (int64_t end = p_ms() + limit;;) {
        int left = (int)(end - p_ms()), g = left > 0 ? p_usb_get(r, left) : 0;
        if (g < 0) { lost(); return -1; }
        if (!g) return -1;
        int n = size(r);
        if (answers(f, r, n)) { memcpy(rep, r, n); return n; }
        trace('<', NULL, r, n);
        if (!late) tell(NULL, r, n); /* the DSP also speaks without being asked: the knob, the remote */
    }
}
static int ask(const u8 *f, u8 *rep) {
    if (late) { /* the last one was not answered in time. A question that only has one answer clears what may still come before it */
        if (send_(F(5, 5, 0xFF, 0xA1, 1), rep, 500) < 0) return -1;
        late = false;
    }
    int n = send_(f, rep, f[1] == 0x25 ? 3000 : f[1] == 0x3F ? 1500 : reads(f[1]) ? 500 : 1000);
    late = n < 0 && open_;
    trace('>', f, rep, n);
    return n;
}

/* Command 25 with 2 at the end loads the preset, and answers FF if it could not. Once more then, and if not, nobody knows what plays */
static int change(const u8 *f, u8 *rep) {
    int n = ask(f, rep);
    if (n == 1 && rep[0] == 0xFF) n = ask(f, rep);
    return n == 1 && rep[0] == 0xFF ? -1 : n;
}
/* Is what plays the preset the DSP says it is on? Another program may have changed only the number. The delays and polarities of the outputs tell,
   because nothing here changes them only to listen. If it is not, load the preset. No answer: nothing to go by */
static void true_preset(void) {
    u8 a[64], b[64];
    if (ask(F(5, 5, 0xFF, 0xD8, 1), a) < 5) return;
    int p = a[4] & 3;
    if (ask(F(4, 0x38, 0, 0), a) < 7) return;
    uint32_t at = a[4] << 16 | a[5] << 8 | a[6];
    for (int o = 0; o < 12; o++) {
        int w = 712 + 104 * o + 9;
        uint32_t k = at + 4 * w;
        if (ask(F(5, 0x14, w >> 8, w, 5), a) < 24 || ask(F(6, 0x3D, k >> 16, k >> 8, k, 20), b) < 25) return;
        if (!memcmp(a + 4, b + 5, 4) && !memcmp(a + 20, b + 21, 4)) continue;
        bool good = change(F(4, 0x25, p, 2), a) > 0;
        bad("it was playing another preset than %d: %s", p + 1, good ? "loaded" : "it could not be loaded");
        return;
    }
}

/* ---- copies of the presets. A copy only counts while its stamp is the one in the DSP. Kept without power: the blob "c<preset>", and beside it "s<preset>"
   with the same stamp, which goes away before anything is saved in that preset */
static void key(char *k, char c, int p) { k[0] = c, k[1] = '0' + p, k[2] = 0; }
static void drop(int p) {
    char k[3];
    if (copies[p]) copies[p]->ok = false;
    key(k, 's', p);
    if (kept[p]) p_put(k, NULL, 0), kept[p] = false;
}
static void drop_all(void) { for (int p = 0; p < 4; p++) drop(p); }
static void soil(void) {
    char k[3];
    for (int p = 0; p < 4; p++) if (kept[p] && (preset < 0 || preset == p)) { key(k, 's', p); p_put(k, NULL, 0); kept[p] = false; }
}
static void store(int p) {
    char k[3];
    Copy *c = copies[p];
    if (!c || !c->ok || !memcmp(c->stamp, "\0\0\0", 4) || !memcmp(c->stamp, "\xff\xff\xff\xff", 4)) return;
    key(k, 'c', p);
    if (!p_put(k, c, sizeof *c)) return;
    key(k, 's', p);
    kept[p] = p_put(k, c->stamp, 4);
}
static void recall(void) {
    char k[3];
    for (int p = 0; p < 4; p++) {
        u8 s[4];
        key(k, 's', p);
        if (p_get(k, s, 4) != 4) continue;
        kept[p] = true;
        Copy *c = copies[p] = calloc(1, sizeof *c);
        key(k, 'c', p);
        if (c && (p_get(k, c, sizeof *c) != sizeof *c || memcmp(c->stamp, s, 4) || c->n2 < 3 || c->n2 > 3000)) c->ok = false;
    }
}
/* The preset in use and its stamp */
static bool which(int *p, u8 *stamp) {
    u8 a[64], b[64];
    if (ask(F(5, 5, 0xFF, 0xD8, 1), a) < 5 || ask(F(5, 5, 0xFF, 0xC8, 16), b) < 20) return false;
    *p = a[4] & 3;
    memcpy(stamp, b + 4 + 4 * *p, 4);
    return true;
}
/* Reads the preset in use into its copy */
static bool load(int p, const u8 *stamp) {
    Copy *c = copies[p];
    if (!c && !(c = copies[p] = malloc(sizeof *c))) return false;
    c->ok = false;
    for (int sec = 1; sec < 3; sec++) {
        int n = 0, need = sec == 1 ? VALUES : 3;
        u8 *b = sec == 1 ? c->b1 : c->b2, r[64];
        while (n < need) {
            int k = need - n;
            if (k > 58 || (sec == 2 && !n)) k = 58;
            int g = ask(F(4, 8, sec | (n ? 128 : 0), k), r);
            if (g < 6 || g > 63 || n + g - 5 > (sec == 1 ? VALUES : 3000)) return false;
            uint32_t a = r[2] << 16 | r[3] << 8 | r[4];
            if (!n) c->at[sec] = a;
            if (a != c->at[sec] + n) return false;
            memcpy(b + n, r + 5, g - 5);
            n += g - 5;
            if (sec == 2 && n >= 3) {
                need = b[1] << 8 | b[2];
                if (b[0] != 5 || need < 3 || need > 3000) return false;
            }
        }
        if (sec == 2) c->n2 = need;
    }
    int q;
    u8 s[4];
    if (!which(&q, s) || q != p || memcmp(s, stamp, 4)) return false; /* the knob changed it meanwhile */
    memcpy(c->stamp, stamp, 4);
    c->ok = true;
    store(p);
    return true;
}
/* The answer to an 08, from the copy. -1: it has to come from the DSP */
static int reading(const u8 *f, Page *p, u8 *rep) {
    int sec = f[2] & 127;
    if (sec != 1 && sec != 2) return -1;
    if (f[2] == 1) {
        p->sec = 0;
        for (int t = 0; t < 3 && !p->sec; t++) {
            int q;
            u8 s[4];
            if (!which(&q, s)) return -1;
            if ((copies[q] && copies[q]->ok && !memcmp(copies[q]->stamp, s, 4)) || load(q, s)) p->sec = 1, p->pos = 0, preset = q;
        }
    }
    if (!p->sec || preset < 0 || !copies[preset] || !copies[preset]->ok) return -1;
    if (!(f[2] & 128) || sec != p->sec) p->sec = sec, p->pos = 0;
    Copy *c = copies[preset];
    int n = (sec == 1 ? VALUES : c->n2) - p->pos, most = f[3] < 58 ? f[3] : 58;
    if (n > most) n = most;
    if (n < 1) return -1;
    uint32_t a = c->at[sec] + p->pos;
    rep[0] = n + 5, rep[1] = 8, rep[2] = a >> 16, rep[3] = a >> 8, rep[4] = a;
    memcpy(rep + 5, (sec == 1 ? c->b1 : c->b2) + p->pos, n);
    p->pos += n;
    return n + 5;
}

/* ---- what is still to be saved: by address, which writes would save it and which would take out a solo or "no EQ". Told by the pages (note "sav") */
static void forget(List *l, const u8 *a) {
    for (int i = 0; i < l->n; i++) if (!memcmp(l->v[i].f + 3, a, 2)) { l->v[i] = l->v[--l->n]; return; }
}
static void remember(List *l, Page *who, const u8 *f) {
    forget(l, f + 3);
    if (l->n == l->max) {
        Pend *v = realloc(l->v, (l->max * 2 + 32) * sizeof *v);
        if (!v) return;
        l->v = v, l->max = l->max * 2 + 32;
    }
    l->v[l->n].who = who;
    memcpy(l->v[l->n++].f, f, f[0] + 1);
}
static int hex(const char *s, u8 *out, int max) {
    int n = 0;
    for (unsigned x; n < max && s[0] && s[1]; s += 2) {
        if (sscanf(s, "%2x", &x) != 1) return -1;
        out[n++] = x;
    }
    return *s ? -1 : n;
}
static void pending(const cJSON *v, Page *who) {
    const cJSON *p = cJSON_GetObjectItem(v, "p"), *e;
    for (int k = 0; k < 2; k++) {
        List *l = k ? &undo : &unsaved;
        for (int i = 0; i < l->n;) if (l->v[i].who == who) l->v[i] = l->v[--l->n]; else i++;
        if (!cJSON_IsNumber(p) || p->valueint != preset) continue;
        int most = 2000;
        cJSON_ArrayForEach(e, cJSON_GetObjectItem(v, k ? "u" : "f")) {
            u8 f[64];
            int i = 0, n = cJSON_IsString(e) ? hex(e->valuestring, f, 64) : -1;
            if (most-- > 0 && n > 9 && frame(f, n, &i) == f && i == n && (f[1] == 0x13 || f[1] == 0x30) && f[2] == (k ? 0xA0 : 0xC0) && allowed(f)) remember(l, who, f);
        }
    }
}
static void again(int ms) { xtc = ASK, xtc_at = p_ms() + ms, shut = false; }
/* A write got to the DSP: the copy of that preset takes it too, if it goes to the flash */
static void wrote(const u8 *f) {
    int c = f[1], a = f[3] << 8 | f[4], p = f[1] == 4 && f[2] == 0xFF && f[3] >= 0xC8 && f[3] <= 0xD7 ? (f[3] - 0xC8) / 4 : -1;
    Copy *x = p >= 0 ? copies[p] : preset >= 0 ? copies[preset] : NULL;
    if (p >= 0) {
        if (x && x->ok) { memcpy(x->stamp, f + 4, 4); store(p); }
    } else if (c == 0x19 || ((c == 0x13 || c == 0x30) && !(f[2] & 0x20))) {
        bool fits = false;
        if (preset < 0) drop_all();
        else if (x && x->ok && c == 0x19) {
            for (int i = 3; i + 2 < x->n2 && !fits; i += 3) if ((x->b2[i + 1] << 8 | x->b2[i + 2]) == a) x->b2[i] = (x->b2[i] & 127) | (f[2] & 128), fits = true;
            if (!fits) x->ok = false;
        } else if (x && x->ok) {
            const u8 *v = f + (c == 0x30 ? 7 : 5);
            int n = f[0] - (c == 0x30 ? 7 : 5);
            if (a >= NW) {} /* a filter of Dirac: not in the copy */
            else if (n % 4 || a + n / 4 > NW) x->ok = false;
            else memcpy(x->b1 + 7 + 4 * a, v, n);
        }
    } else if (c == 0x3F && f[0] != 3) drop_all();
    if (c == 0x13 || c == 0x30) {
        for (int k = 0; k < (c == 0x13 ? (f[0] - 5) / 4 : 1); k++) {
            u8 b[2] = {(a + k) >> 8, a + k};
            if (!(f[2] & 0x20)) forget(&unsaved, b);
            if (!(f[2] & 0x40)) for (int i = 0; i < undo.n; i++) if (!memcmp(undo.v[i].f + 3, b, 2) && undo.v[i].f[0] == f[0] && !memcmp(undo.v[i].f + 5, f + 5, f[0] - 5)) { undo.v[i] = undo.v[--undo.n]; break; }
        }
    } else if (c == 0x25) {
        unsaved.n = undo.n = 0;
        doubt = false;
        preset = f[2] & 3;
        again(0);
    }
}
/* Did the DSP take this write? 01 is yes. 00 and FF are answers too, but the flash is as it was */
static bool saved(const u8 *f, const u8 *rep, int n) { return bound(f) ? n == 1 && rep[0] == 1 : n >= 0; }
/* One of our own frames. Three tries */
static int sure(const u8 *f, u8 *rep) {
    int n = -1;
    if (to_flash(f)) soil();
    for (int t = 0; t < 3 && n < 0 && open_; t++) if (!saved(f, rep, n = ask(f, rep))) n = -1;
    return n;
}
/* The power of the car can go at any moment, also half way through saving. So the list of what is about to be written to the flash of the DSP is kept
   here first ("j<preset>": the stamp the preset has, and the writes), and what was left undone is done when that preset is in use again. A write
   leaves the list as soon as it gets there, or when a newer one to the same place does. With another stamp in the DSP, somebody else changed the
   preset meanwhile (the official plugin, the computer): the list is old, and is thrown away */
static u8 owe[24004];
static bool owed[4] = {true, true, true, true}; /* there may be a list */
static int words(const u8 *f) { return f[1] == 0x19 ? 1 : f[1] == 0x30 ? (f[0] - 7) / 4 : (f[0] - 5) / 4; }
static bool clash(const u8 *f, const u8 *g) {
    int a = f[3] << 8 | f[4], b = g[3] << 8 | g[4];
    return (f[1] == 0x19) == (g[1] == 0x19) && a < b + words(g) && b < a + words(f);
}
static int owe_get(int p) {
    char k[3];
    int n = 0;
    key(k, 'j', p);
    if (owed[p] && (n = p_get(k, owe, sizeof owe)) < 5) owed[p] = false, n = 0;
    return n;
}
static void owe_put(int p, int n) {
    char k[3];
    key(k, 'j', p);
    owed[p] = n > 4;
    p_put(k, n > 4 ? owe : NULL, n > 4 ? n : 0);
}
static int without(int n, const u8 *f) {
    for (int i = 4; i < n;) {
        int k = owe[i] + 1;
        if (i + k > n) return i;
        if (clash(owe + i, f)) memmove(owe + i, owe + i + k, n - i - k), n -= k; else i += k;
    }
    return n;
}
static bool stamp_of(int p, u8 *o) {
    u8 r[64];
    if (ask(F(5, 5, 0xFF, 0xC8 + 4 * p, 4), r) < 8) return false;
    memcpy(o, r + 4, 4);
    return true;
}
/* about to be written */
static void journal(const Buf *b) {
    u8 st[4];
    if (preset < 0 || !stamp_of(preset, st)) return;
    int n = owe_get(preset);
    if (!n || memcmp(owe, st, 4)) n = 4;
    memcpy(owe, st, 4);
    for (int i = 0; i < b->n; i += b->b[i] + 1) {
        const u8 *f = b->b + i;
        n = without(n, f);
        if (n + f[0] + 1 > (int)sizeof owe) continue;
        memcpy(owe + n, f, f[0] + 1);
        n += f[0] + 1;
    }
    owe_put(preset, n);
}
/* what got to the flash of preset p, in the order it did, its stamp too */
static void paid(int p, const Buf *b) {
    if (p < 0 || !b->n) return;
    int n = owe_get(p);
    if (!n) return;
    for (int i = 0; i < b->n; i += b->b[i] + 1) {
        const u8 *f = b->b + i;
        if (to_flash(f)) n = without(n, f);
        else if (f[1] == 4 && f[3] == 0xC8 + 4 * p) memcpy(owe, f + 4, 4);
    }
    owe_put(p, n);
}
static bool stamp(Buf *done) {
    u8 r[4], x[64];
    p_random(r, 4);
    const u8 *f = F(8, 4, 0xFF, 0xC8 + 4 * preset, r[0], r[1], r[2], r[3]);
    if (sure(f, x) < 0) return false;
    wrote(f);
    if (done) add(done, f, f[0] + 1);
    return true;
}
static void finish(void) { /* the preset in use is known */
    static u8 b[sizeof owe];
    int n, all = 0, good = 0;
    u8 x[64], g[64], st[4];
    if (preset < 0 || !(n = owe_get(preset)) || !stamp_of(preset, st)) return;
    if (memcmp(owe, st, 4)) {
        bad("a save cut by the power was not finished: preset %d was changed by something else", preset + 1);
        return owe_put(preset, 0);
    }
    memcpy(b, owe, n);
    for (int k = 0; k < 2; k++) for (int i = 4; i < n && i + b[i] < n; i += b[i] + 1) { /* what makes an output play goes last */
        const u8 *f = b + i;
        if (opens(f) != k) continue;
        all++;
        if (!allowed(f) || !to_flash(f)) { good++; continue; }
        if (k && good < all - 1) break;
        memcpy(g, f, f[0] + 1);
        if (g[1] != 0x19) g[2] = 0x80; /* to what plays too: the DSP loaded the flash as it was */
        if (sure(seal(g), x) >= 0) good++;
        if (!open_) return;
    }
    bad("a save cut by the power was finished: %d of %d", good, all);
    if (good < all) return; /* tried again the next time */
    drop(preset);
    if (stamp(NULL)) owe_put(preset, 0);
}
/* end: nobody is left, so also take out a solo or a "no EQ", not to leave the car with one speaker playing */
static void save_pending(bool end) {
    u8 r[64];
    if (!unsaved.n && !(end && undo.n)) return;
    if (sure(F(5, 5, 0xFF, 0xD8, 1), r) < 5 || (r[4] & 3) != preset) {
        bad("%d changes lost: the preset is another one, or the DSP does not answer", unsaved.n);
        unsaved.n = undo.n = 0;
        return;
    }
    Buf all = {0}, done = {0};
    int nu = 0, nf = 0;
    if (end) for (int i = 0; i < undo.n; i++) add(&all, undo.v[i].f, undo.v[i].f[0] + 1), nu++;
    int from = all.n;
    for (int i = 0; i < unsaved.n; i++) if (doubt) unsaved.v[i].f[2] = 0x80, seal(unsaved.v[i].f); /* not only saved: it may have never got to what plays */
    doubt = false;
    for (int i = 0; i < unsaved.n; i++) add(&all, unsaved.v[i].f, unsaved.v[i].f[0] + 1), nf++;
    if (nf) journal(&(Buf){all.b + from, all.n - from, 0});
    int miss = 0;
    for (int k = 0; k < 2; k++) for (int i = 0; i < all.n; i += all.b[i] + 1) {
        const u8 *f = all.b + i;
        if (opens(f) != k || (k && miss)) continue;
        if (sure(f, r) < 0) { miss++; continue; }
        wrote(f);
        add(&done, f, f[0] + 1);
    }
    if (nf) stamp(&done), paid(preset, &done);
    copy_to(NULL, &done);
    free(all.b);
    free(done.b);
}

/* ---- the volume */
static int volume(void) {
    u8 r[64];
    return ask(F(5, 5, 0xFF, 0xDA, 1), r) < 5 ? -1 : r[4];
}
static double cap = -10; /* the loudest volume let through: the one set in the app, or -10 dB while nobody said */
static int cap_v(void) { return (int)ceil(-2 * cap); } /* a limit between two steps is the lower one */

/* ---- crosstalk cancelling (docs/usb-protocol.md). A preset can have two sets of filters, with it and without it. The DSP has one of them, in the flash and
   playing; here are both ("x<preset>"), and changing is writing the other. Two Dirac channels, one for each side, change their filters; two more carry each
   side to the speakers of the other, with filters that never change, and only open or close.
   A pair: 1, the two channels of the sides, the two crossed ones, 4 bytes that tell it from others, and then runs of values: address (2 bytes), how many
   (2 bytes), the values without it and the values with it. They are written in that order: the biquads first, and what they leave ringing ends while the
   FIR is written. The runs of the crossed channels come last: they open when the filters are there */
#define PAIR_MAX 20000
#define FIRST 9
#define BIQ 683      /* in the 833 values of a Dirac channel: 30 biquads from here on, and the 640 of the FIR before */
static uint32_t word(const u8 *b) { return b[0] | b[1] << 8 | b[2] << 16 | (uint32_t)b[3] << 24; }
static bool gate(int a) { return a < NW; }
/* Only the filters of the two sides and the inputs of the crossed ones, with values that make sense */
static bool fits(const u8 *b, int n) {
    if (n < FIRST || n > PAIR_MAX || b[0] != 1) return false;
    for (int i = 1; i < 5; i++) { if (b[i] > 7) return false; for (int j = 1; j < i; j++) if (b[i] == b[j]) return false; }
    bool gates = false, filters = false;
    int i = FIRST;
    while (i < n) {
        if (i + 4 > n) return false;
        int a = b[i] << 8 | b[i + 1], k = b[i + 2] << 8 | b[i + 3];
        i += 4;
        if (!k || i + 8 * k > n || (gates && !gate(a))) return false;
        int first = (a - NW) % 833;
        if (!gate(a) && first + k > BIQ && (first < BIQ || (first - BIQ) % 5 || k % 5)) return false; /* whole biquads, apart from the rest */
        for (int j = 0; j < 2 * k; j++) {
            int at = a + j % k, c = (at - NW) / 833, o = (at - NW) % 833, kind;
            uint32_t v = word(b + i + 4 * j);
            if (gate(at)) {
                if (at < 16 || at >= 16 + 3 * 72 || ((at - 16) % 8 != b[3] && (at - 16) % 8 != b[4])) return false;
                kind = (at - 16) / 72, gates = true;
                if ((kind == 0 && v != 1 && v != 2) || (kind == 2 && v > 1)) return false;
                if (kind != 1) continue;
            } else {
                if ((c != b[1] && c != b[2]) || (o != 3 && o != 6 && o < 43)) return false;
                filters = true;
                if (o == 6) { if (v > 960) return false; continue; }
            }
            float x;
            memcpy(&x, &v, 4);
            if (!(fabsf(x) < 100)) return false;
        }
        i += 8 * k;
    }
    return gates && filters;
}
static int reg(int a) { u8 r[64]; return ask(F(5, 5, a >> 8, a, 1), r) < 5 ? -1 : r[4]; }
static bool still(void) { int p = reg(0xFFD8); return p >= 0 && (p & 3) == preset; } /* the knob or the remote may have changed it */
/* The preset changed while the flash was being written, and the last write may have gone to the new one. What plays was loaded before that, so it has the
   values that were there: if only the flash has ours, put those back */
static void astray(const u8 *f) {
    int q = -1, a = f[3] << 8 | f[4], m = words(f);
    u8 r[64], x[64], p[64];
    for (int t = 0; t < 3 && q < 0 && open_; t++) q = reg(0xFFD8);
    if (q < 0 || (q & 3) == preset) return;
    for (int t = 0; t < 10 && open_; t++, usleep(200000)) { /* it may still be loading */
        p_alive();
        if (ask(F(4, 0x38, a >> 8, a), r) < 7) continue;
        if (ask(F(6, 0x3D, r[4], r[5], r[6], 4 * m), x) < 5 + 4 * m) continue;
        if (memcmp(x + 5, f + 5, 4 * m)) return; /* it did not get there */
        if (a < 88) break; /* open or closed: the DSP reads these back as 1, whatever they are [seen on the real one] */
        if (ask(F(5, 0x14, a >> 8, a, m), p) < 4 + 4 * m || !memcmp(p + 4, f + 5, 4 * m)) continue;
        memcpy(x, f, 5);
        memcpy(x + 5, p + 4, 4 * m);
        int z = reg(0xFFD8);
        bool good = z == q && sure(seal(x), r) >= 0;
        bad("a write of crosstalk cancelling went to preset %d, changed meanwhile: %s", (q & 3) + 1, good ? "put back" : "not put back");
        return;
    }
    bad("a write of crosstalk cancelling may be in preset %d, changed meanwhile, at %d", (q & 3) + 1, a);
}
/* One write of put_set. A write to the flash goes to the preset in use, whichever it is: so that is asked before each one. It takes longer, but the sound is back
   by then. What plays is only asked about every 12 writes, some 40 ms: nobody turns the knob to another preset and back in less */
typedef struct { int flag, count; u8 last[64]; } Put;
static bool put_one(Put *p, int a, const u8 *v, int m) {
    u8 f[64], r[64];
    bool flash = p->flag & 0x40, good = false;
    f[0] = 5 + 4 * m, f[1] = 0x13, f[2] = p->flag, f[3] = a >> 8, f[4] = a;
    if (v) memcpy(f + 5, v, 4 * m); else memset(f + 5, 0, 4 * m);
    p_alive();
    seal(f);
    if (flash) soil();
    for (int z = 0; z < 3 && !good && open_; z++) {
        if ((flash || !(p->count++ % 12)) && !still()) break;
        if (flash) memcpy(p->last, f, 64);
        good = saved(f, r, ask(f, r));
    }
    if (!good && *p->last) astray(p->last);
    if (good && a >= NW && (a - NW) % 833 >= BIQ) rang = p_ms();
    return good;
}
/* One of the sets, to the flash (40) or to what plays (A0). gates: only the inputs of the crossed ones. Closing goes first, opening goes last.
   The biquads go whole, two in a write: one that is half old and half new for 3 ms can be unstable, and the music in it grows a thousand times. And what plays
   gets zeros in all of them first, which empties them: with what the old ones had inside, the new ones can ring louder than the music for half a second
   [calculated, car-tune experiments/xtc_switch.py]. So A0 is for when it is muted */
static bool put_set(bool on, int flag, bool gates) {
    Put p = {.flag = flag};
    for (int t = flag == 0xA0 && !gates ? 0 : 1; t < 3; t++) for (int i = FIRST; i < pair_n;) { /* 0: the zeros */
        int a = pair[i] << 8 | pair[i + 1], k = pair[i + 2] << 8 | pair[i + 3], most = a >= NW && (a - NW) % 833 >= BIQ ? 10 : 14;
        const u8 *v = pair + i + 4 + (on ? 4 * k : 0);
        i += 4 + 8 * k;
        if (t ? gate(a) == (on == (t == 1)) || (gates && !gate(a)) : most != 10) continue;
        for (int j = 0; j < k; j += most) if (!put_one(&p, a + j, t ? v + 4 * j : NULL, k - j < most ? k - j : most)) return false;
    }
    if (*p.last && !still()) { astray(p.last); return false; }
    return true;
}
static void tell_xtc(Page *to, const char *why) {
    char s[200];
    int n = snprintf(s, sizeof s, "\xfa{\"p\": %d", preset);
    if (xtc > NONE) n += snprintf(s + n, sizeof s - n, ", \"on\": %s, \"t\": %lu, \"d\": [%d, %d, %d, %d]", xtc == ON ? "true" : "false", (unsigned long)word(pair + 5), pair[1], pair[2], pair[3], pair[4]);
    if (why) n += snprintf(s + n, sizeof s - n, ", \"why\": \"%s\"", why);
    n += snprintf(s + n, sizeof s - n, "}");
    if (to) say(to, (u8 *)s, n); else tell(NULL, (u8 *)s, n);
}
/* With Dirac off its channels let everything through, and the crossed ones would play each side in the speakers of the other. So they close */
static void dirac_is(bool on) {
    if (xtc != ON || shut == !on) return;
    if (put_set(on, 0xA0, true)) shut = !on;
}
/* What was being done ("y<preset>": the stamp and which set), in case the power goes half way */
static void plan(const u8 *stamp, bool on) {
    char k[3];
    key(k, 'y', preset);
    p_put(k, stamp ? (u8[]){stamp[0], stamp[1], stamp[2], stamp[3], on} : NULL, stamp ? 5 : 0);
}
/* What plays has it already: now the flash, the stamp, and the other pages */
static bool settle(bool on) {
    Buf done = {0};
    bool good = put_set(on, 0x40, false);
    for (int i = FIRST; good && i < pair_n;) {
        int a = pair[i] << 8 | pair[i + 1], k = pair[i + 2] << 8 | pair[i + 3];
        for (int j = 0; gate(a) && j < k; j++) {
            const u8 *v = pair + i + 4 + 4 * (j + (on ? k : 0)), *f = F(9, 0x13, 0x80, (a + j) >> 8, a + j, v[0], v[1], v[2], v[3]);
            wrote(f);
            add(&done, f, f[0] + 1);
        }
        i += 4 + 8 * k;
    }
    good = good && stamp(&done);
    copy_to(NULL, &done);
    free(done.b);
    return good;
}
static bool crossed(int a, int n) {
    for (; n--; a++) if (a >= 16 && a < 232 && ((a - 16) % 8 == pair[3] || (a - 16) % 8 == pair[4])) return true;
    return false;
}
/* Which set does the flash have? 0: neither, -1: no answer */
static int compare(void) {
    bool is[2] = {true, true};
    u8 r[64];
    for (int i = FIRST; i < pair_n && (is[0] || is[1]);) {
        int a = pair[i] << 8 | pair[i + 1], k = pair[i + 2] << 8 | pair[i + 3];
        if (ask(F(4, 0x38, a >> 8, a), r) < 7) return -1;
        uint32_t at = r[4] << 16 | r[5] << 8 | r[6];
        for (int j = 0; j < k && (is[0] || is[1]); j += 14) {
            int m = k - j < 14 ? k - j : 14;
            uint32_t x = at + 4 * j;
            p_alive();
            if (ask(F(6, 0x3D, x >> 16, x >> 8, x, 4 * m), r) < 5 + 4 * m) return -1;
            for (int s = 0; s < 2; s++) is[s] = is[s] && !memcmp(r + 5, pair + i + 4 + 4 * (s * k + j), 4 * m);
        }
        i += 4 + 8 * k;
    }
    return is[1] ? ON : is[0] ? OFF : NONE;
}
static void hushed(int64_t at) { /* kept too, in case the power goes before the sound is back. Whichever preset is in use then */
    if (!at != !hush) p_put("hush", at ? "1" : NULL, at ? 1 : 0);
    hush = at;
}
static void loud(void) { /* the sound back. Until the DSP says yes: nobody else knows why it is muted */
    u8 r[64];
    hushed(sure(F(3, 0x17, 0), r) >= 0 ? 0 : p_ms() + 1000);
}
static void look(void) {
    char k[3];
    u8 st[4], y[5];
    if (!still()) return again(500);
    free(pair);
    pair = malloc(PAIR_MAX);
    xtc = NONE, shut = false;
    key(k, 'x', preset);
    pair_n = pair ? p_get(k, pair, PAIR_MAX) : -1;
    if (pair_n < 1 || !fits(pair, pair_n)) { free(pair); pair = NULL; return tell_xtc(NULL, NULL); }
    int was = compare();
    if (was == NONE && !still()) return again(500);
    if (was == NONE) was = compare(); /* the knob may have gone to another preset and back, and part of it was read there */
    key(k, 'y', preset);
    if (open_ && was >= 0 && p_get(k, y, 5) == 5) {
        if (!stamp_of(preset, st)) return again(1000);
        if (!memcmp(st, y, 4)) { /* it was cut half way: all of it again */
            u8 r[64];
            int m = reg(0xFFDB);
            if (!m) hushed(1), sure(F(3, 0x17, 1), r); /* given back after this, by run */
            bool good = m >= 0 && put_set(y[4], 0xA0, false) && settle(y[4]); /* the flash takes longer than RING */
            bad("a change of crosstalk cancelling cut half way: %s", good ? "finished" : "not finished yet");
            was = good ? y[4] ? ON : OFF : -1;
        }
        if (was >= 0) plan(NULL, false);
    }
    if (!open_) return;
    if (was < 0) return again(5000);
    xtc = was;
    int d = reg(0xFFE0);
    if (d >= 0) shut = !d, dirac_is(!d); /* written anyway: nobody knows how the crossed ones were left */
    tell_xtc(NULL, NULL);
}
/* A page pressed the key: FA 01 preset on. Muted while the filters change: with sound they click. What plays changes first and the flash after, with the sound back */
static void switch_xtc(Page *p, int to, bool on) {
    u8 st[4], r[64];
    if (to != preset || xtc < OFF) return tell_xtc(p, "This preset has no crosstalk cancelling ready.");
    if (on == (xtc == ON)) return tell_xtc(p, NULL);
    int d = reg(0xFFE0), m = reg(0xFFDB);
    if (d < 0 || m < 0) return tell_xtc(p, "The DSP did not answer.");
    if (d) return tell_xtc(p, "Dirac is off.");
    save_pending(false);
    if (!open_ || !still() || !stamp_of(preset, st)) return tell_xtc(p, "The DSP did not answer.");
    plan(st, on);
    if (!m) hushed(1);
    bool good = (m || sure(F(3, 0x17, 1), r) >= 0) && put_set(on, 0xA0, false);
    int q = open_ ? reg(0xFFD8) : -1;
    if (!open_) return;
    if (!good || q < 0 || (q & 3) != preset) { /* back to what the flash has, of the preset it is on now */
        bad("crosstalk cancelling did not change: %s", good ? "the preset was changed meanwhile" : "the DSP did not take a filter");
        good = change(F(4, 0x25, q < 0 ? preset : q & 3, 2), r) > 0;
        if (!good) return again(5000);
        plan(NULL, false);
        if (!m) loud();
        return tell_xtc(NULL, "The DSP did not take the filters. It plays what it had.");
    }
    usleep(SETTLE * 1000);
    while (p_ms() < rang + RING) p_alive(), usleep(5000);
    if (!m) loud();
    if (!open_) return;
    xtc = on ? ON : OFF, shut = false;
    tell_xtc(NULL, NULL);
    if (settle(on)) return plan(NULL, false);
    bad("crosstalk cancelling plays, but is not all saved yet");
    if (open_) again(5000);
}
/* FA 02 preset, and a pair, from a program on the local network. Without the pair: forget it. Kept only if it makes sense, and looked at right after */
static void keep_pair(Page *p, int to, const u8 *b, int n) {
    char k[3], s[60];
    bool good = to < 4 && (!n || fits(b, n));
    if (good) {
        key(k, 'y', to);
        p_put(k, NULL, 0);
        key(k, 'x', to);
        good = p_put(k, n ? b : NULL, n);
        if (to == preset) again(0);
    }
    n = snprintf(s, sizeof s, "\xfa{\"kept\": %s, \"p\": %d}", good ? "true" : "false", to);
    say(p, (u8 *)s, n);
}

/* ---- one frame of a page. The size of the answer or -1, and in w what the others have to know (w[0] = 0: nothing) */
static int one(const u8 *in, Page *p, u8 *rep, u8 *w) {
    u8 f[64];
    memcpy(f, in, in[0] + 1);
    w[0] = 0;
    if (!allowed(f)) return -1;
    if (f[1] == 0x42 && f[2] < cap_v()) { f[2] = cap_v(); seal(f); }
    if (f[1] == 0x42 && f[2] == 0xFF && f[0] > 3) { /* only the subwoofer: the volume stays what it is now */
        int v = volume();
        if (v < 0) return -1;
        f[2] = v;
        seal(f);
    }
    if (f[1] == 0x25 && f[0] == 4 && !f[3]) { f[3] = 2; seal(f); } /* a page from before 29 December 2026: it changed the number and not the sound */
    if ((f[1] == 8 && f[2] == 1) || f[1] == 0x25) save_pending(false); /* before anyone reads the flash, or the DSP does */
    if (f[1] == 8) {
        int n = reading(f, p, rep);
        if (n > 0) { if (f[2] == 1) p->shaky = false; return n; }
    }
    if (p && f[1] == 8 && f[2] == 1) p->shaky = false; /* it reads the preset again: from here on it knows what is there */
    if (p && p->shaky && opens(f)) return -1;
    if (f[1] == 0x3F && f[2] > 1) { /* the other way */
        int d = reg(0xFFE0);
        if (d < 0) return -1;
        f[2] = !d;
        seal(f);
    }
    if (f[1] == 0x3F && f[2]) dirac_is(false);
    if (f[1] == 0x17) hushed(0); /* somebody decided */
    if (to_flash(f)) soil();
    int n = f[1] == 0x25 ? change(f, rep) : ask(f, rep);
    if (f[1] == 5 && f[2] == 0xFF && f[3] == 0xD8 && n > 4 && (rep[4] & 3) != preset) {
        if (preset >= 0) unsaved.n = undo.n = 0; /* changed at the knob or the remote: the DSP has loaded the flash of the new one */
        preset = rep[4] & 3;
        again(0);
        finish();
    }
    if (f[1] == 5 && f[2] == 0xFF && f[3] == 0xE0 && n > 4) dirac_is(!rep[4]); /* the remote can change it too */
    if (reads(f[1])) return n;
    if (n < 0) doubt = true;
    if (n < 0 || (bound(f) && !(n == 1 && rep[0] == 1))) {
        if (p && bound(f)) p->shaky = true;
        drop_all();
    } /* not known what the flash holds now */
    if (n < 0) { /* nobody knows if it got there: everyone reads the preset again */
        memcpy(w, F(3, 7, 2), 4);
        return -1;
    }
    if (!saved(f, rep, n)) { doubt = true; return n; } /* nothing was written, nor plays: what was waiting to be saved goes on waiting */
    wrote(f);
    if (f[1] == 0x25) finish();
    if (f[1] == 0x3F && !f[2]) dirac_is(true);
    if (f[1] == 0x13 && !(f[2] & 0x20)) { /* other filters, or other inputs for the crossed channels: is it still one of the two sets? */
        int a = f[3] << 8 | f[4];
        if (a + words(f) > NW || (xtc > NONE && a < 232 && a + words(f) > 16 && crossed(a, words(f)))) again(1500);
    }
    memcpy(w, f, f[0] + 1);
    return n;
}
/* FC, 2 bytes with a number, the preset its writes are for (FF: any), frames. Answered once, always */
static void parcel(Page *p, const u8 *d, int n) {
    Buf out = {0}, done = {0}, list = {0}, got = {0};
    u8 rep[64], w[64];
    int i = 4, miss = 0, saves = 0;
    bool any = false, other = false, silent = false, here = true;
    const u8 *f;
    add(&out, d, 3);
    while ((f = frame(d, n, &i))) {
        any |= bound(f);
        here &= f[1] != 0x25; /* what comes after a change of preset is not for this one */
        if (here && allowed(f) && to_flash(f)) add(&list, f, f[0] + 1), saves++;
    }
    if (d[3] < 4 && any) {
        silent = one(F(5, 5, 0xFF, 0xD8, 1), p, rep, w) < 5; /* nobody knows which preset it is on, and then nothing is written */
        other = !silent && preset != d[3];
    }
    if (saves > 1 && !other && !silent) journal(&list);
    for (i = 4; (f = frame(d, n, &i));) {
        if (silent && bound(f)) { add(&out, "\0", 1); doubt = p->shaky = true; continue; } /* as a write with no answer: a save has to make it play too */
        if (other && bound(f)) { add(&out, "\1\xfe", 2); continue; }
        if (f[1] == 0x25) paid(preset, &got), got.n = 0;
        int k = miss > 2 ? -1 : one(f, p, rep, w);
        miss = k < 0 ? miss + 1 : 0;
        u8 z = k < 0 ? 0 : k;
        add(&out, &z, 1);
        if (k > 0) add(&out, rep, k);
        if (w[0]) add(&done, w, w[0] + 1);
        if (w[0] && bound(w) && z == 1 && rep[0] == 1) add(&got, w, w[0] + 1);
    }
    paid(preset, &got);
    say(p, out.b, out.n);
    copy_to(p, &done);
    free(out.b), free(done.b), free(list.b), free(got.b);
}
/* F8, from, to. Down goes at once; up goes in steps, here and not in the page, so that a slow or lost link cannot make a jump */
static void set_volume(Page *p, int a, int b) {
    u8 rep[64], w[64];
    int v = volume(), t = target < 0 ? v : target;
    if (v < 0 || a < (v < t ? v : t) - 2 || a > (v > t ? v : t) + 2) return say(p, (u8[]){0xF8, 0, v < 0 ? 255 : v}, 3);
    if (b < cap_v()) b = cap_v();
    target = -1;
    last_v = v;
    if (b >= v) one(F(3, 0x42, b), p, rep, w), last_v = b;
    else target = b, step = p_ms();
    say(p, (u8[]){0xF8, 1, b}, 3);
}
/* The next step up, in half dB: 6 dB below -40 dB, 3 dB below -25 dB, 1.5 dB where it is loud. From -60 to -10 dB in about a second. The same in dsp_lab.py and link.js */
static int up_by(int v) { return v > 80 ? 12 : v > 50 ? 6 : 3; }
static void ramp(void) {
    u8 rep[64], w[64];
    int v = volume();
    if (v < 0 || v != last_v) { /* the knob was touched on the way */
        target = -1;
        if (v >= 0) tell(NULL, (u8[]){0xF8, 0, v}, 3);
        return;
    }
    if (target < cap_v()) target = cap_v();
    last_v = v - up_by(v) > target ? v - up_by(v) : target;
    if (last_v < v) one(F(3, 0x42, last_v), NULL, rep, w);
    if (last_v == target || last_v >= v) target = -1;
    step = p_ms() + 50;
}

/* ---- notes from one page to the others: the last of each kind is kept. "lis" (who is on solo) is only true while the DSP is there */
static void set_note(const char *k, const u8 *d, int n) {
    int i = 0, e = -1;
    while (i < 16 && strcmp(notes[i], k)) { if (!notes[i][0] && e < 0) e = i; i++; }
    if (i == 16 && (i = e) < 0) return;
    Msg *m = malloc(sizeof *m + n + 1);
    if (!m) return;
    m->n = n;
    memcpy(m->d, d, n);
    m->d[n] = 0;
    free(note[i]);
    note[i] = m;
    strcpy(notes[i], k);
    if (!strcmp(k, "set")) {
        cJSON *j = cJSON_ParseWithLength((char *)d + 1, n - 1), *c = cJSON_GetObjectItem(cJSON_GetObjectItem(j, "v"), "cap");
        cap = cJSON_IsNumber(c) && c->valuedouble >= -40 && c->valuedouble <= 0 ? c->valuedouble : -10;
        cJSON_Delete(j);
    }
}
static void note_in(Page *p, const u8 *d, int n) {
    cJSON *j = cJSON_ParseWithLength((char *)d + 1, n - 1), *k = cJSON_GetObjectItem(j, "k"), *v = cJSON_GetObjectItem(j, "v");
    if (cJSON_IsString(k) && v) {
        if (!strcmp(k->valuestring, "sav")) pending(v, p);
        else if (k->valuestring[0] && strlen(k->valuestring) < 8) {
            int i = 0;
            while (i < 16 && strcmp(notes[i], k->valuestring)) i++;
            bool same = i < 16 && note[i] && note[i]->n == n && !memcmp(note[i]->d, d, n);
            set_note(k->valuestring, d, n);
            for (i = 0; i < 16 && !same; i++) if (!strcmp(notes[i], k->valuestring) && strcmp(notes[i], "lis")) changed |= 1 << i, keep = p_ms() + 5000; /* once nobody has touched them for a while */
            tell(NULL, d, n); /* the sender too: every page then sees the notes in the same order */
        }
    }
    cJSON_Delete(j);
}
static void keep_notes(void) {
    char k[12];
    for (int i = 0; i < 16; i++) if (changed & 1 << i) {
        snprintf(k, sizeof k, "n.%.7s", notes[i]);
        p_put(k, note[i]->d, note[i]->n);
    }
    changed = 0, keep = 0;
}
static void recall_notes(void) {
    static const char *const K[] = {"set", "m0", "m1", "m2", "m3", "d0", "d1", "d2", "d3"};
    u8 *b = malloc(WS_MAX);
    char k[12];
    for (int i = 0; b && i < 9; i++) {
        snprintf(k, sizeof k, "n.%s", K[i]);
        int n = p_get(k, b, WS_MAX);
        if (n > 1) set_note(K[i], b, n);
    }
    free(b);
}

/* ---- the USB exists only while there are pages */
static void ended(void) { /* what was only playing may be gone when it is back, a solo too */
    open_ = late = doubt = false;
    unsaved.n = undo.n = 0;
    preset = target = -1;
    again(0);
    for (int i = 0; i < 16; i++) if (!strcmp(notes[i], "lis")) { free(note[i]); note[i] = NULL; notes[i][0] = 0; }
}
static void lost(void) {
    if (!open_) return;
    bad("the DSP went away");
    p_usb_close();
    ended();
    retry = p_ms() + 1000;
    for (Page *p = pages; p; p = p->next) p->ready = false, p->sec = 0, there(p, false);
}
/* Dirac mode: something to tell the user, to one page or to all */
static void said(Page *to, const char *code, const char *why) {
    char s[160];
    int n = snprintf(s, sizeof s, "\xfb{\"said\": \"%s\", \"why\": \"%s\"}", code, why);
    for (Page *p = pages; p; p = p->next) if (!to || p == to) say(p, (u8 *)s, n);
}
static void leave(void) { for (Page *p = pages; p; p = p->next) p->ready = false, p->sec = 0, there(p, false); }
static void give(void) { /* the DSP goes to the computer. Dirac writes in the presets without changing their stamps: no copy is good after it */
    want = 0;
    if (!open_) return said(NULL, "fail", "The DSP is not connected.");
    save_pending(true);
    if (!open_) return;
    p_usb_close();
    ended();
    drop_all();
    noise = true;
    dm = 1;
    leave();
    raw_start();
}
static void follow(void) {
    int s = raw_state();
    if (s == dm) return;
    dm = s;
    if (dm) return leave();
    const char *why, *code = raw_said(&why);
    leave();
    if (*code) said(NULL, code, why);
    retry = 0;
}
static void welcome(Page *p) {
    u8 r[64], w[64];
    p->sec = 0;
    there(p, true);
    pthread_mutex_lock(&mu);
    p->ready = true; /* from here on its messages are taken */
    pthread_mutex_unlock(&mu);
    if (preset < 0) one(F(5, 5, 0xFF, 0xD8, 1), p, r, w);
    save_pending(false);
    for (int i = 0; i < 16 && open_; i++) if (note[i]) say(p, note[i]->d, note[i]->n);
    if (open_ && xtc > NONE) tell_xtc(p, NULL);
}
static void work(Page *p, Msg *m) {
    u8 rep[64], w[64];
    const u8 *d = m->d, *f;
    if (d[0] == 0xFB) { /* the same with the DSP away */
        char *s = strndup((char *)d + 1, m->n - 1);
        cJSON *j = s ? cJSON_Parse(s) : NULL, *k = cJSON_GetObjectItem(j, "dirac");
        if (k) { /* from any page: the ones on the internet had to know the password */
            if (!cJSON_IsTrue(k)) { want = 0; if (dm) raw_stop(); }
            else if (!dm && !want) want = p_ms() + 3000;
        } else if (s && !p->online) tun_set(s, p->id);
        cJSON_Delete(j);
        free(s);
    } else if (!open_ || !p->ready) return; /* asked before the DSP was there: too old to be of use */
    else if (d[0] == 0xFC) { if (m->n > 3) parcel(p, d, m->n); }
    else if (d[0] == 0xF8) { if (m->n == 3) set_volume(p, d[1], d[2]); }
    else if (d[0] == 0xFD) note_in(p, d, m->n);
    else if (d[0] == 0xFA) {
        if (m->n == 4 && d[1] == 1) switch_xtc(p, d[2], d[3]);
        else if (m->n > 2 && d[1] == 2 && !p->online) keep_pair(p, d[2], d + 3, m->n - 3);
    }
    else if (d[0] < 0xF0) for (int i = 0; (f = frame(d, m->n, &i));) {
        int n = one(f, p, rep, w);
        if (n > 0) say(p, rep, n);
        if (w[0] && bound(w) && n == 1 && rep[0] == 1) paid(preset, &(Buf){w, w[0] + 1, 0});
        if (w[0]) copy_to(p, &(Buf){w, w[0] + 1, 0});
    }
}
static void *run(void *x) {
    Page *turn = NULL; /* one message of each page at a time */
    recall();
    recall_notes();
    u8 was;
    if (p_get("hush", &was, 1) == 1) hush = 1;
    for (;;) {
        p_alive();
        if (stop) {
            if (open_) save_pending(true);
            if (open_) p_usb_close();
            if (dm) raw_stop();
            while (raw_state()) { p_alive(); usleep(50000); }
            keep_notes();
            stopped = true;
            return x;
        }
        int64_t now = p_ms(), at = now + (open_ ? 40 : 1000);
        Page *p, *q;
        Msg *m = NULL;
        pthread_mutex_lock(&mu);
        for (p = pages; p && p != turn; p = p->next) {}
        q = p ? p->next : pages;
        for (int k = 0; k < 2 && !m; k++) for (Page *e = k ? pages : q; e; e = e->next) if (e->in) {
            m = e->in;
            if (!(e->in = m->next)) e->last = NULL;
            e->count--;
            turn = p = e;
            break;
        }
        if (!m) { /* the pages that closed and have nothing left to do */
            for (Page **e = &pages; *e;) if ((*e)->gone && !(*e)->in) {
                q = *e;
                *e = q->next;
                if (turn == q) turn = NULL;
                for (int k = 0; k < 2; k++) { List *l = k ? &undo : &unsaved; for (int i = 0; i < l->n; i++) if (l->v[i].who == q) l->v[i].who = NULL; }
                free(q);
            } else e = &(*e)->next;
            if (target >= 0 && step < at) at = step;
            if (dm || want) at = now + (dm ? 200 : 0);
            else if ((pages || hush) && !open_ && retry < at) at = retry;
            bool fresh = false;
            for (p = pages; p; p = p->next) fresh |= (open_ && !p->ready) || !p->told;
            if (!fresh && at > now) {
                struct timespec t;
                clock_gettime(WAIT_CLOCK, &t);
                int64_t ns = t.tv_nsec + (at - now) * 1000000;
                t.tv_sec += ns / 1000000000, t.tv_nsec = ns % 1000000000;
                pthread_cond_timedwait(&cv, &mu, &t);
            }
        }
        bool some = pages != NULL;
        pthread_mutex_unlock(&mu);
        if (m) { work(p, m); free(m); }
        now = p_ms();
        if (want && (!m || now >= want)) give();
        if (dm) follow();
        if (some) bye = 0;
        else if (open_ && !bye) bye = now + IDLE;
        if ((some || hush) && !open_ && !dm && now >= retry) {
            open_ = p_usb_open();
            if (open_) notice("the DSP is there"), looked = false;
            else if (!looked) looked = true, notice("looking for the DSP: not on the USB port yet");
            if (open_ && noise) { u8 r[64]; if (sure(F(3, 0x45, 0x1C), r) >= 0) noise = false; }
            if (open_) true_preset();
            retry = p_ms() + 1000;
        }
        for (p = pages; p; p = p->next) if (!p->gone) {
            if (open_ && !p->ready) welcome(p);
            else if (!open_ && !p->told) there(p, false);
        }
        if (open_ && target >= 0 && now >= step) ramp();
        if (open_ && !m && hush && preset < 0) { u8 r[64], w[64]; one(F(5, 5, 0xFF, 0xD8, 1), NULL, r, w); } /* no page to ask it */
        if (open_ && !m && hush && now >= hush && xtc != ASK) loud(); /* what plays was looked at, and is whole */
        if (open_ && !m && (some || hush) && preset >= 0 && xtc == ASK && now >= xtc_at) look();
        for (u8 r[64]; open_ && !m;) { /* nobody asked, but the DSP may have something to say */
            int g = p_usb_get(r, 0);
            if (g < 0) lost();
            if (g < 1) break;
            trace('<', NULL, r, size(r));
            tell(NULL, r, size(r));
        }
        if (open_ && bye && now >= bye) {
            save_pending(true);
            notice("no page open: the DSP is let go");
            if (open_) p_usb_close();
            ended();
            bye = 0;
        }
        if (keep && now >= keep) keep_notes();
    }
    return x;
}

/* ---- called by net.c and tunnel.c, with their own locks taken or not: nothing here waits for them */
void hub_start(void) {
    pthread_t t;
#ifdef ESP_PLATFORM
    pthread_cond_init(&cv, NULL);
#else
    pthread_condattr_t a;
    pthread_condattr_init(&a);
    pthread_condattr_setclock(&a, WAIT_CLOCK);
    pthread_cond_init(&cv, &a);
#endif
    pthread_create(&t, NULL, run, NULL);
}
void hub_stop(void) {
    stop = true;
    for (int i = 0; i < 80 && !stopped; i++) usleep(100000);
}
Page *hub_come(bool online, int id) {
    Page *p = calloc(1, sizeof *p);
    if (!p) return NULL;
    p->online = online, p->id = id;
    pthread_mutex_lock(&mu);
    Page **e = &pages;
    while (*e) e = &(*e)->next;
    *e = p;
    pthread_cond_signal(&cv);
    pthread_mutex_unlock(&mu);
    return p;
}
void hub_msg(Page *p, const u8 *d, int n) {
    if (n < 1) return;
    pthread_mutex_lock(&mu);
    Msg *m = (p->ready || d[0] == 0xFB) && p->count < MOST ? malloc(sizeof *m + n) : NULL;
    if (m) {
        m->next = NULL, m->n = n;
        memcpy(m->d, d, n);
        if (p->last) p->last->next = m; else p->in = m;
        p->last = m;
        p->count++;
        pthread_cond_signal(&cv);
    }
    pthread_mutex_unlock(&mu);
}
void hub_gone(Page *p) {
    pthread_mutex_lock(&mu);
    p->gone = true;
    pthread_cond_signal(&cv);
    pthread_mutex_unlock(&mu);
}
