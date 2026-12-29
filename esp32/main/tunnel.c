/* The way out to the server on the internet (server/worker.js). It goes out and stays there, so there is no port to open. The server is told a key
   made from the password, never the password. The same as the class Tunnel of dsp_lab.py */
#include "core.h"
#include "cJSON.h"
#include <ctype.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/select.h>
#include <unistd.h>

#define PAGES 8
#define OUT_MAX 200000

static struct { bool on; char host[100], key[65], next[65], oldhost[100], oldkey[65]; } S; /* next: a key the server does not have yet. old: while moving */
static pthread_mutex_t mu = PTHREAD_MUTEX_INITIALIZER;
static const char *state = "off";
static volatile int turn; /* grows when the settings change: the link starts again */
static bool polite;
static struct { int id; Page *p; } P[PAGES];
static u8 *out;
static int on_, omax;
static bool full, linked;
static char *todo;        /* settings from Setup, waiting: making a key takes a while, and not in the thread of the DSP */

void tun_status(char *o, int max, const char *err) {
    char dev[300];
    int n = 0;
    p_device(dev, sizeof dev);
    pthread_mutex_lock(&mu);
    for (int i = 0; i < PAGES; i++) n += P[i].p != NULL;
    snprintf(o, max, "\xfb{\"on\": %s, \"host\": \"%s\", \"set\": %s, \"st\": \"%s\", \"n\": %d%s%s%s%s%s}", S.on ? "true" : "false", S.host, S.key[0] || S.next[0] ? "true" : "false", state, n,
             *dev ? ", " : "", dev, err ? ", \"err\": \"" : "", err ? err : "", err ? "\"" : "");
    pthread_mutex_unlock(&mu);
}
static void tell(const char *st, const char *err) {
    char s[900];
    if (st) state = st;
    tun_status(s, sizeof s, err);
    net_all(s);
}
static void save(void) { p_put("tun", &S, sizeof S); }

static void ws(int op, const void *d, int n, int page) { /* page < 0: text or control, without the number of a page */
    int all = n + (page < 0 ? 0 : 2), h = all < 126 ? 6 : 8;
    pthread_mutex_lock(&mu);
    if (linked && !full) {
        if (on_ + h + all > omax) {
            int m = on_ + h + all + 1024;
            u8 *x = m > OUT_MAX ? NULL : realloc(out, m);
            if (x) out = x, omax = m; else full = true;
        }
        if (!full) {
            u8 *o = out + on_, *k = o + h - 4;
            o[0] = 128 | op, o[1] = 128 | (all < 126 ? all : 126);
            if (all >= 126) o[2] = all >> 8, o[3] = all;
            p_random(k, 4);
            u8 *b = o + h;
            if (page >= 0) *b++ = page >> 8, *b++ = page;
            memcpy(b, d, n);
            for (int i = 0; i < all; i++) o[h + i] ^= k[i & 3];
            on_ += h + all;
        }
    }
    pthread_mutex_unlock(&mu);
}
void tun_send(int id, const u8 *d, int n) { ws(2, d, n, id); }

static void hexkey(const char *pw, const char *host, char *o) {
    char salt[120];
    u8 k[32];
    snprintf(salt, sizeof salt, "c-dsp %s", host);
    p_derive(pw, salt, k);
    for (int i = 0; i < 32; i++) sprintf(o + 2 * i, "%02x", k[i]);
}
static bool good_host(const char *s) {
    int n = strlen(s), dots = 0;
    if (!n || n > 98) return false;
    if (!strncmp(s, "localhost", 9) && (!s[9] || s[9] == ':')) return true;
    const char *c = strchr(s, ':');
    int k = c ? c - s : n;
    for (int i = 0; i < k; i++) {
        if (!isalnum((unsigned char)s[i]) && s[i] != '.' && s[i] != '-') return false;
        dots += s[i] == '.' && i && i < k - 1;
    }
    if (c) for (c++; *c; c++) if (!isdigit((unsigned char)*c)) return false;
    return dots;
}
static void clean_host(const char *u, char *o) {
    const char *s = strstr(u, "://");
    s = s ? s + 3 : u;
    int k = strcspn(s, "/?#");
    for (int i = 0; i < k; i++) if (s[i] == '@') { s += i + 1, k -= i + 1; break; }
    if (k > 99) k = 99;
    for (int i = 0; i < k; i++) o[i] = tolower((unsigned char)s[i]);
    o[k] = 0;
}
static void trim(const char *s, char *o, int max) {
    while (isspace((unsigned char)*s)) s++;
    int n = strlen(s);
    while (n && isspace((unsigned char)s[n - 1])) n--;
    snprintf(o, max, "%.*s", n, s);
}
static bool knows(const char *pw) {
    char t[330], k[65];
    trim(pw, t, sizeof t);
    if (!*t) return false;
    hexkey(t, S.host, k);
    return !strcmp(k, S.key) || !strcmp(k, S.next);
}
/* {"on","url","pw","old"}. Returns what is wrong, or NULL. asked: it comes from a page, so another address or password needs the one in use (old),
   once the server has taken it. Before that it may be a mistake nobody remembers. Forgotten: the button of the board */
static const char *settings(const char *json, bool asked) {
    cJSON *j = cJSON_Parse(json), *on = cJSON_GetObjectItem(j, "on");
    const char *u = cJSON_GetStringValue(cJSON_GetObjectItem(j, "url")), *w = cJSON_GetStringValue(cJSON_GetObjectItem(j, "pw")),
               *old = cJSON_GetStringValue(cJSON_GetObjectItem(j, "old")), *err = NULL;
    char t[160], host[100], pw[330], k[65];
    if (!on) { cJSON_Delete(j); return ""; }
    if (cJSON_IsTrue(on)) {
        trim(u ? u : S.host, t, sizeof t);
        clean_host(t, host);
        trim(w ? w : "", pw, sizeof pw);
        int letters = 0;
        for (char *c = pw; *c; c++) letters += (*c & 0xC0) != 0x80;
        if (!good_host(host)) err = "url";
        else if (letters && letters < 10) err = "short";
        else if (!letters && (strcmp(host, S.host) || !(S.key[0] || S.next[0]))) err = "pw";
        else if (asked && S.key[0] && (letters || strcmp(host, S.host)) && !knows(old ? old : "")) err = "old";
        else {
            if (letters) hexkey(pw, host, k);
            pthread_mutex_lock(&mu);
            if (strcmp(host, S.host)) {
                if (S.key[0]) strcpy(S.oldhost, S.host), strcpy(S.oldkey, S.key);
                strcpy(S.host, host);
                S.key[0] = S.next[0] = 0; /* a key only works with the address it was made for */
            }
            if (letters) { if (strcmp(k, S.key)) strcpy(S.next, k); else S.next[0] = 0; }
            pthread_mutex_unlock(&mu);
        }
    }
    if (!err) {
        S.on = cJSON_IsTrue(on);
        save();
        polite = false;
        turn++;
    }
    memset(pw, 0, sizeof pw);
    cJSON_Delete(j);
    return err;
}
void tun_set(const char *json, int from) {
    pthread_mutex_lock(&mu);
    free(todo);
    todo = strdup(json);
    pthread_mutex_unlock(&mu);
}
bool tun_pass(const char *pw) {
    static char k[65]; /* the last one asked, in memory only: the same password is asked twice for an update, and each time takes seconds */
    static u8 of[20];
    char t[330], x[450];
    u8 h[20];
    if (!S.key[0] && !S.next[0]) return true;
    trim(pw, t, sizeof t);
    if (!*t) return false;
    p_sha1(x, snprintf(x, sizeof x, "%s\n%s", S.host, t), h);
    if (!k[0] || memcmp(h, of, 20)) {
        int64_t at = p_ms();
        hexkey(t, S.host, k);
        memcpy(of, h, 20);
        p_log("a password took %d ms", (int)(p_ms() - at));
    }
    return !strcmp(k, S.next[0] ? S.next : S.key);
}
bool tun_first(const char *host, const char *pw) {
    cJSON *j = cJSON_CreateObject();
    cJSON_AddTrueToObject(j, "on");
    cJSON_AddStringToObject(j, "url", host);
    cJSON_AddStringToObject(j, "pw", pw);
    char *s = cJSON_PrintUnformatted(j);
    const char *e = s ? settings(s, false) : "";
    cJSON_free(s);
    cJSON_Delete(j);
    return !e;
}

static void gone(int i) {
    Page *p = P[i].p;
    pthread_mutex_lock(&mu);
    P[i].p = NULL;
    pthread_mutex_unlock(&mu);
    if (p) hub_gone(p);
}
static void empty(void) { for (int i = 0; i < PAGES; i++) gone(i); }
static void told(cJSON *m) {
    const cJSON *a = cJSON_GetObjectItem(m, "pages"), *e;
    const char *k = cJSON_GetStringValue(cJSON_GetObjectItem(m, "key"));
    if (k && !strcmp(k, "ok") && S.next[0]) { strcpy(S.key, S.next); S.next[0] = 0; save(); }
    if (!cJSON_IsArray(a)) return;
    for (int i = 0; i < PAGES; i++) if (P[i].p) {
        bool in = false;
        cJSON_ArrayForEach(e, a) in |= e->valueint == P[i].id;
        if (!in) gone(i);
    }
    cJSON_ArrayForEach(e, a) {
        int i = 0, f = -1;
        for (; i < PAGES; i++) { if (P[i].p && P[i].id == e->valueint) break; if (!P[i].p) f = i; }
        if (i < PAGES || f < 0) continue;
        P[f].id = e->valueint;
        P[f].p = hub_come(true, e->valueint);
        char d[300], t[310];
        p_device(d, sizeof d);
        if (*d) ws(2, t, snprintf(t, sizeof t, "\xfb{%s}", d), e->valueint); /* also there, so the local address can be found */
    }
    tell(NULL, NULL);
}
static void changes(void) {
    pthread_mutex_lock(&mu);
    char *s = todo;
    todo = NULL;
    pthread_mutex_unlock(&mu);
    if (!s) return;
    const char *e = settings(s, true);
    if (e && *e) tell(NULL, e);
    else if (!e && !S.on) tell("off", NULL);
    memset(s, 0, strlen(s));
    free(s);
}
/* One visit to the server. old: only to leave the new key at the old address */
static const char *visit(const char *key, bool old) {
    char host[100], name[100], h[600], nonce[25];
    int mine = turn, port = 443, code = 0, n = 0, kind = 0, mn = 0;
    u8 r[16], *in = NULL, *msg = NULL;
    int max = 0;
    const char *st = "lost";
    strcpy(host, old ? S.oldhost : S.host);
    strcpy(name, host);
    char *c = strchr(name, ':');
    if (c) *c = 0;
    bool here = !strcmp(name, "localhost");
    if (c) port = atoi(c + 1); else if (here) port = 80;
    Tls *t = p_tls_open(name, port, !here);
    if (!t) return "none";
    p_random(r, 16);
    static const char T[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    for (int i = 0; i < 22; i++) nonce[i] = T[r[i % 16] >> 2];
    strcpy(nonce + 21, "A==");
    int k = snprintf(h, sizeof h, "GET /car HTTP/1.1\r\nHost: %s\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Key: %s\r\nUser-Agent: c-dsp\r\nAuthorization: Bearer %s\r\n%s\r\n",
                     host, nonce, key, polite ? "X-Polite: 1\r\n" : "");
    if (!p_tls_write(t, h, k) || !(in = malloc(max = 4096))) { p_tls_close(t); free(in); return "none"; }
    int64_t seen = p_ms(), ping = 0;
    while (turn == mine) {
        fd_set f;
        struct timeval tv = {0, 20000};
        FD_ZERO(&f);
        FD_SET(p_tls_fd(t), &f);
        /* what is to be sent goes out at least every 20 ms. A wait that also woke for that would save little: the way to the server takes longer */
        int g = p_tls_read(t, in + n, max - n);
        if (g < 0) break;
        if (!g) {
            select(p_tls_fd(t) + 1, &f, NULL, NULL, &tv);
            changes();
        }
        n += g;
        if (g) seen = p_ms();
        if (!code) {
            char *e = n > 4 ? memmem(in, n, "\r\n\r\n", 4) : NULL;
            if (!e) { if (n == max || p_ms() - seen > 10000) { st = "none"; break; } continue; }
            in[12] = 0;
            code = atoi((char *)in + 9);
            if (code != 101) { st = code == 403 ? "key" : code == 409 ? "other" : code == 429 ? "many" : "none"; break; }
            int u = e + 4 - (char *)in;
            memmove(in, in + u, n -= u);
            pthread_mutex_lock(&mu);
            on_ = 0, full = false, linked = true;
            pthread_mutex_unlock(&mu);
            char j[90];
            snprintf(j, sizeof j, "{\"key\": \"%s\"}", S.next);
            if (old || (S.next[0] && !strcmp(key, S.key))) ws(1, j, strlen(j), -1);
            else if (!strcmp(key, S.next)) strcpy(S.key, S.next), S.next[0] = 0, save();
            if (!old) {
                if (S.oldhost[0]) S.oldhost[0] = S.oldkey[0] = 0, save();
                tell("on", NULL);
            }
        }
        bool end = false;
        while (n >= 2 && !end) {
            int q = in[1] & 127, a = 2;
            if (q == 126) { if (n < 4) break; q = in[2] << 8 | in[3], a = 4; }
            else if (q == 127) {
                if (n < 10) break;
                for (int i = 2; i < 7; i++) end |= in[i];
                q = in[7] << 16 | in[8] << 8 | in[9], a = 10;
            }
            if (end || q > 70000) { end = true; break; }
            if (n < a + q) {
                if (max < a + q) { u8 *x = realloc(in, a + q); if (!x) { end = true; break; } in = x, max = a + q; }
                break;
            }
            int op = in[0] & 15;
            u8 *d = in + a;
            if (op == 8) { if (q > 1 && d[0] == 0x0F && d[1] == 0xA0) st = "other"; end = true; break; } /* 4000 */
            if (op == 9) ws(10, d, q, -1);
            if (op < 3) {
                if (op) kind = op, mn = 0;
                u8 *x = mn + q > 70000 ? NULL : realloc(msg, mn + q + 1);
                if (!x) { end = true; break; }
                msg = x;
                memcpy(msg + mn, d, q);
                msg[mn += q] = 0;
                if (in[0] & 128) {
                    if (kind == 1 && strcmp((char *)msg, "pong")) {
                        cJSON *m = cJSON_Parse((char *)msg);
                        const char *y = cJSON_GetStringValue(cJSON_GetObjectItem(m, "key"));
                        if (!old) told(m);
                        else if (y && !strcmp(y, "ok")) { strcpy(S.key, S.next); S.next[0] = 0; st = "moved"; end = true; }
                        cJSON_Delete(m);
                    } else if (kind == 2 && mn > 2) {
                        for (int i = 0; i < PAGES; i++) if (P[i].p && P[i].id == (msg[0] << 8 | msg[1])) hub_msg(P[i].p, msg + 2, mn - 2);
                    }
                    mn = 0;
                }
            }
            memmove(in, in + a + q, n -= a + q);
        }
        if (end) break;
        int64_t now = p_ms();
        if (now - seen > 20000) { bad("the server stopped answering"); break; }
        if (now >= ping) ws(1, "ping", 4, -1), ping = now + 8000;
        pthread_mutex_lock(&mu);
        u8 *o = out;
        int m = on_;
        bool f2 = full;
        out = NULL, on_ = omax = 0;
        pthread_mutex_unlock(&mu);
        bool ok = !m || p_tls_write(t, o, m);
        free(o);
        if (!ok || f2) break;
    }
    pthread_mutex_lock(&mu);
    linked = false, on_ = 0;
    pthread_mutex_unlock(&mu);
    p_tls_close(t);
    free(in);
    free(msg);
    return st;
}
static void *run(void *x) {
    int wait = 1, mine = turn;
    for (;;) {
        if (turn != mine) mine = turn, wait = 1;
        if (!S.on || !S.host[0]) { changes(); usleep(100000); continue; }
        if (strcmp(state, "on") && strcmp(state, "wait") && strcmp(state, "none")) tell("wait", NULL);
        int64_t t = p_ms();
        const char *st = "key";
        if (S.key[0]) { char k[65]; strcpy(k, S.key); st = visit(k, false); }
        if (!strcmp(st, "key") && S.next[0] && turn == mine) { char k[65]; strcpy(k, S.next); st = visit(k, false); }
        if (!strcmp(st, "key") && S.oldhost[0] && S.next[0] && turn == mine) {
            /* another address of the same server, which still has the key made for the old one. Tell it the new key there, and come back */
            st = visit(S.oldkey, true);
            if (!strcmp(st, "moved")) { S.oldhost[0] = S.oldkey[0] = 0; save(); continue; }
            st = "key";
        }
        empty();
        if (turn != mine) { tell(S.on ? "wait" : "off", NULL); continue; }
        wait = p_ms() - t > 30000 ? 1 : wait * 2 > 30 ? 30 : wait * 2;
        bool known = !strcmp(st, "key") || !strcmp(st, "many") || !strcmp(st, "none") || !strcmp(st, "other");
        tell(known ? st : "wait", NULL);
        polite = !strcmp(st, "other"); /* the newest bridge keeps the place. This one only comes back when there is none */
        int64_t until = p_ms() + 1000 * (!strcmp(st, "key") || !strcmp(st, "many") ? 300 : polite ? 30 : wait);
        while (p_ms() < until && turn == mine) { changes(); usleep(100000); }
    }
    return x;
}
void tun_start(void) {
    pthread_t t;
    if (p_get("tun", &S, sizeof S) != sizeof S) memset(&S, 0, sizeof S);
    if (S.on) state = "wait";
    pthread_create(&t, NULL, run, NULL);
}
