/* The local network: the app, the WebSocket of each page, the choice of the network and new versions of the firmware. One thread and select() */
#include "core.h"
#include "cJSON.h"
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/select.h>
#include <sys/socket.h>
#include <unistd.h>

#define CONNS 10
#define HEAD 2500
#define OUT_MAX 200000 /* a page that does not take what it is sent is let go */

typedef struct {
    int fd, id;
    enum { FREE, HTTP, UPDATE, WS } st;
    Page *page;
    u8 *in, *out;
    int n, max, on, omax, left; /* in: got, room. out: waiting, room. left: what is still to come of an update */
    const char *body;           /* sent after out: the app, straight from the flash */
    char *mine;                 /* the same, to be freed at the end */
    int bn;
    bool end, first, shut;      /* close when all is sent. shut: done, waiting for the other side */
    int64_t seen, ping;
} Conn;

bool net_setup;
static Conn C[CONNS];
static pthread_mutex_t mu = PTHREAD_MUTEX_INITIALIZER; /* out, st and id of the connections */
static int wake_, self, ids, srv;

static void wake(void) {
    struct sockaddr_in a;
    socklen_t l = sizeof a;
    if (!getsockname(wake_, (struct sockaddr *)&a, &l)) sendto(self, "", 1, MSG_DONTWAIT, (struct sockaddr *)&a, l);
}
static void put(Conn *c, const void *d, int n) {
    if (c->on + n > c->omax) {
        int m = c->on + n + 1024;
        u8 *x = m > OUT_MAX ? NULL : realloc(c->out, m);
        if (!x) { c->end = true; c->on = c->bn = 0; return; }
        c->out = x, c->omax = m;
    }
    memcpy(c->out + c->on, d, n);
    c->on += n;
}
static void ws(Conn *c, int op, const void *d, int n) {
    u8 h[4] = {128 | op, n < 126 ? n : 126, n >> 8, n};
    if (c->end) return;
    put(c, h, n < 126 ? 2 : 4);
    put(c, d, n);
}
void net_send(int id, const u8 *d, int n) {
    pthread_mutex_lock(&mu);
    for (int i = 0; i < CONNS; i++) if (C[i].st == WS && C[i].id == id) ws(&C[i], 2, d, n);
    pthread_mutex_unlock(&mu);
    wake();
}
void net_all(const char *s) {
    pthread_mutex_lock(&mu);
    for (int i = 0; i < CONNS; i++) if (C[i].st == WS) ws(&C[i], 2, s, strlen(s));
    pthread_mutex_unlock(&mu);
    wake();
}
static void drop(Conn *c) {
    Page *p = c->page;
    pthread_mutex_lock(&mu);
    int fd = c->fd;
    free(c->in);
    free(c->out);
    free(c->mine);
    memset(c, 0, sizeof *c);
    pthread_mutex_unlock(&mu);
    close(fd);
    if (p) hub_gone(p);
}
static void answer(Conn *c, const char *st, const char *type, const char *more, const char *body, int n) {
    char h[400];
    int k = snprintf(h, sizeof h, "HTTP/1.1 %s\r\nContent-Type: %s\r\nContent-Length: %d\r\nCache-Control: no-store\r\n%sConnection: close\r\n\r\n", st, type, n, more);
    pthread_mutex_lock(&mu);
    put(c, h, k);
    if (n > 2000) c->body = body, c->bn = n; else put(c, body, n);
    c->end = true;
    pthread_mutex_unlock(&mu);
}
static void text(Conn *c, const char *st, const char *s) { answer(c, st, "text/plain; charset=utf-8", "", s, strlen(s)); }

/* The value of a header, or "" */
static void header(const char *h, const char *name, char *out, int max) {
    int k = strlen(name);
    *out = 0;
    for (const char *l = strstr(h, "\r\n"); l; l = strstr(l, "\r\n")) {
        l += 2;
        if (strncasecmp(l, name, k) || l[k] != ':') continue;
        l += k + 1;
        while (*l == ' ') l++;
        int n = strcspn(l, "\r\n");
        while (n && l[n - 1] == ' ') n--;
        snprintf(out, max, "%.*s", n, l);
        return;
    }
}
static void b64(const u8 *d, int n, char *o) {
    static const char T[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    for (int i = 0; i < n; i += 3) {
        unsigned x = d[i] << 16 | (i + 1 < n ? d[i + 1] << 8 : 0) | (i + 2 < n ? d[i + 2] : 0);
        *o++ = T[x >> 18], *o++ = T[x >> 12 & 63], *o++ = i + 1 < n ? T[x >> 6 & 63] : '=', *o++ = i + 2 < n ? T[x & 63] : '=';
    }
    *o = 0;
}
extern const char setup_html[];
/* The first network, chosen on the page of the ESP32's own network: {"ssid","pass","host","pw"} */
static void choose(Conn *c, const char *body, int n, bool ask) {
    cJSON *j = cJSON_ParseWithLength(body, n);
    const char *s = cJSON_GetStringValue(cJSON_GetObjectItem(j, "ssid")), *p = cJSON_GetStringValue(cJSON_GetObjectItem(j, "pass")),
               *h = cJSON_GetStringValue(cJSON_GetObjectItem(j, "host")), *w = cJSON_GetStringValue(cJSON_GetObjectItem(j, "pw")), *bad = NULL;
    if (!s || !*s || strlen(s) > 32) bad = "Choose a network.";
    else if (p && *p && (strlen(p) < 8 || strlen(p) > 63)) bad = "The password of a network has 8 to 63 characters.";
    else if (raw_state()) bad = "Dirac Live is using the DSP. Stop it first.";
    else if (ask && !tun_pass(w ? w : "")) bad = "That is not the password of the online access.";
    else if (!ask && h && *h && !tun_first(h, w ? w : "")) bad = "The online access needs the address of the server and a password of at least 10 characters.";
    else bad = p_wifi(s, p ? p : "");
    cJSON_Delete(j);
    text(c, bad ? "400 Bad Request" : "200 OK", bad ? bad : "ok");
}
static void update_done(Conn *c) {
    const char *bad = p_update_end();
    text(c, bad ? "400 Bad Request" : "200 OK", bad ? bad : "ok");
}
/* A site can give its own name to the address of this device, and then a browser takes the two for the same. So only what no site can be:
   an address, a name without dots, or one of the local network */
static bool our_name(const char *host) {
    static const char *const END[] = {".local", ".lan", ".home", ".home.arpa", ".internal"};
    char s[200];
    snprintf(s, sizeof s, "%s", host);
    if (*s == '[') return true;
    s[strcspn(s, ":")] = 0;
    int n = strlen(s);
    if (strspn(s, "0123456789.") == (size_t)n || !strchr(s, '.')) return true;
    for (int i = 0; i < 5; i++) { int k = strlen(END[i]); if (n > k && !strcasecmp(s + n - k, END[i])) return true; }
    return false;
}
static void request(Conn *c, char *h, int hn) { /* h ends in 0; what came after it starts at hn */
    char method[8] = "", path[200] = "", a[200], b[200], v[200];
    sscanf(h, "%7s %199s", method, path);
    header(h, "Origin", a, sizeof a);
    header(h, "Host", b, sizeof b);
    char *o = strstr(a, "//");
    bool same = o && !strcmp(o + 2, b), post = !strcmp(method, "POST");
    header(h, "Content-Length", v, sizeof v);
    int len = atoi(v);
    if (!net_setup && !our_name(b)) return text(c, "403 Forbidden", "Open the app at its address on the local network.");
    if (post && !same) return text(c, "403 Forbidden", "No.");
    if (net_setup && !post && strcmp(path, "/") && strcmp(path, "/scan")) /* phones ask for some address to see if there is internet: this opens the page */
        return answer(c, "302 Found", "text/plain", "Location: http://192.168.4.1/\r\n", "", 0);
    if (!strcmp(path, "/scan") && !post) {
        char *j = malloc(3000);
        if (!j) return text(c, "500 Error", "No memory.");
        p_scan(j, 3000);
        answer(c, "200 OK", "application/json", "", j, strlen(j) < 2000 ? strlen(j) : 0);
        free(j);
        return;
    }
    if (post && !strcmp(path, "/wifi")) {
        if (len < 2 || len > 1500) return text(c, "400 Bad Request", "Too long.");
        if (c->n - hn < len) { c->left = len; return; }
        return choose(c, h + hn, len, !net_setup);
    }
    if (post && !strcmp(path, "/update") && !net_setup) {
        char e[1000], u[340]; /* 80 letters, each up to 4 bytes, each byte as %xx */
        int k = 0;
        header(h, "X-Pass", e, sizeof e); /* %-encoded: a header only takes plain letters */
        for (char *s = e; *s && k < (int)sizeof u - 1; s++) {
            unsigned x;
            if (*s == '%' && s[1] && s[2] && sscanf(s + 1, "%2x", &x) == 1) u[k++] = x, s += 2; else u[k++] = *s;
        }
        u[k] = 0;
        if (!tun_pass(u)) return text(c, "403 Forbidden", "That is not the password of the online access.");
        if (raw_state()) return text(c, "409 Conflict", "Dirac Live is using the DSP. Stop it first.");
        if (len < 1000) return text(c, "400 Bad Request", "This is not a firmware file.");
        c->st = UPDATE, c->left = len, c->first = true;
        return;
    }
    if (!strcmp(path, "/ws") && !net_setup) {
        u8 d[20];
        char k[260];
        header(h, "Sec-WebSocket-Key", v, sizeof v);
        if (!*v || !same) return text(c, "403 Forbidden", "No.");
        snprintf(k, sizeof k, "%s258EAFA5-E914-47DA-95CA-C5AB0DC85B11", v);
        p_sha1(k, strlen(k), d);
        b64(d, 20, v);
        int n = snprintf(k, sizeof k, "HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: %s\r\n\r\n", v);
        char s[900];
        tun_status(s, sizeof s, NULL);
        pthread_mutex_lock(&mu);
        put(c, k, n);
        c->id = ++ids;
        c->st = WS;
        ws(c, 2, s, strlen(s));
        pthread_mutex_unlock(&mu);
        c->ping = p_ms() + 5000;
        c->page = hub_come(false, c->id);
        if (!c->page) c->end = true;
        return;
    }
    unsigned boot, after;
    if (sscanf(path, "/log?after=%u.%u", &boot, &after) == 2 && !post && !net_setup) {
        int k = 0;
        c->mine = trace_new(boot, after, &k);
        return answer(c, "200 OK", "text/plain; charset=utf-8", "", c->mine ? c->mine : "", k);
    }
    if (!strcmp(path, "/log") && !post && !net_setup) {
        int k = 0;
        c->mine = trace_text(&k);
        return answer(c, "200 OK", "text/plain; charset=utf-8", "", c->mine ? c->mine : "", k);
    }
    path[strcspn(path, "?")] = 0;
    if (strcmp(path, "/") || post) return text(c, "404 Not Found", "Nothing here.");
    if (net_setup) return answer(c, "200 OK", "text/html; charset=utf-8", "", setup_html, strlen(setup_html));
    int n;
    bool gz;
    const char *d = p_page(&n, &gz);
    answer(c, "200 OK", "text/html; charset=utf-8", gz ? "Content-Encoding: gzip\r\n" : "", d, n);
}
/* Frames of a page. false: it is over */
static bool frames(Conn *c) {
    int i = 0;
    while (c->n - i >= 6) {
        u8 *d = c->in + i;
        int n = d[1] & 127, h = 2;
        if (n == 127 || !(d[1] & 128)) return false;
        if (n == 126) { n = d[2] << 8 | d[3]; h = 4; }
        if (n > WS_MAX) return false;
        if (c->n - i < h + 4 + n) {
            if (c->max < h + 4 + n) {
                u8 *x = realloc(c->in, h + 4 + n + 2000);
                if (!x) return false;
                c->in = x, c->max = h + 4 + n + 2000;
            }
            break;
        }
        u8 *k = d + h, *b = k + 4;
        for (int j = 0; j < n; j++) b[j] ^= k[j & 3];
        int op = d[0] & 15;
        if (op == 8 || !(d[0] & 128)) return false; /* the app never sends a message in pieces */
        if (op == 9) { pthread_mutex_lock(&mu); ws(c, 10, b, n); pthread_mutex_unlock(&mu); }
        if (op == 2 && n) hub_msg(c->page, b, n);
        i += h + 4 + n;
    }
    memmove(c->in, c->in + i, c->n - i);
    c->n -= i;
    return true;
}
static bool take(Conn *c) { /* something came. false: let it go */
    if (!c->in && !(c->in = malloc(c->max = 4096))) return false;
    if (c->end) c->n = 0; /* not read any more, only taken */
    int n = c->max - 1 - c->n > 0 ? recv(c->fd, c->in + c->n, c->max - 1 - c->n, 0) : 0;
    if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR)) return true;
    if (n <= 0) return false;
    c->n += n;
    c->seen = p_ms(); /* also after a refusal: a browser reads the answer only when all its file is sent */
    if (c->end) { c->n = 0; return true; }
    if (c->st == HTTP) {
        c->in[c->n] = 0;
        char *e = strstr((char *)c->in, "\r\n\r\n");
        if (!e) return c->n < HEAD;
        int hn = e + 4 - (char *)c->in;
        e[2] = 0;
        request(c, (char *)c->in, hn);
        e[2] = '\r';
        if (c->st == HTTP) return true;
        c->n -= hn;
        memmove(c->in, c->in + hn, c->n);
    }
    if (c->st == UPDATE) {
        int k = c->n < c->left ? c->n : c->left;
        const char *bad = k ? p_update(c->in, k, c->first) : NULL;
        if (bad) { c->left = 0; text(c, "400 Bad Request", bad); return true; }
        if (k) c->first = false;
        c->n = 0;
        if (!(c->left -= k)) update_done(c);
        return true;
    }
    return c->st != WS || frames(c);
}
static bool give(Conn *c) { /* false: it is over */
    pthread_mutex_lock(&mu);
    bool ok = true;
    if (c->on) {
        int n = send(c->fd, c->out, c->on, MSG_DONTWAIT);
        if (n > 0) memmove(c->out, c->out + n, c->on -= n);
        else ok = errno == EAGAIN || errno == EWOULDBLOCK || errno == ENOMEM;
    } else if (c->bn) {
        int n = send(c->fd, c->body, c->bn < 5000 ? c->bn : 5000, MSG_DONTWAIT);
        if (n > 0) c->body += n, c->bn -= n, c->seen = p_ms();
        else ok = errno == EAGAIN || errno == EWOULDBLOCK || errno == ENOMEM;
    }
    if (c->end && !c->on && !c->bn && !c->shut) c->shut = true, c->seen = p_ms(), shutdown(c->fd, SHUT_WR); /* closing with something unread would throw the answer away */
    pthread_mutex_unlock(&mu);
    return ok;
}
static void *run(void *x) {
    for (;;) {
        p_alive();
        fd_set r, w;
        int top = srv > wake_ ? srv : wake_;
        FD_ZERO(&r);
        FD_ZERO(&w);
        FD_SET(srv, &r);
        FD_SET(wake_, &r);
        pthread_mutex_lock(&mu);
        for (int i = 0; i < CONNS; i++) if (C[i].st) {
            FD_SET(C[i].fd, &r);
            if (C[i].on || C[i].bn || (C[i].end && !C[i].shut)) FD_SET(C[i].fd, &w);
            if (C[i].fd > top) top = C[i].fd;
        }
        pthread_mutex_unlock(&mu);
        struct timeval t = {1, 0};
        if (select(top + 1, &r, &w, NULL, &t) < 0) { usleep(20000); continue; }
        char z[64];
        if (FD_ISSET(wake_, &r)) while (recv(wake_, z, sizeof z, MSG_DONTWAIT) > 0) {}
        int64_t now = p_ms();
        for (int i = 0; i < CONNS; i++) {
            Conn *c = &C[i];
            if (!c->st) continue;
            if (FD_ISSET(c->fd, &r) && !take(c)) { drop(c); continue; }
            if (FD_ISSET(c->fd, &w) && !give(c)) { drop(c); continue; }
            /* A phone that walks away never says goodbye: ask every 5 seconds, and drop who does not answer for 15 */
            if (now - c->seen > (c->shut ? 10000 : c->st == UPDATE ? 30000 : 15000)) { drop(c); continue; }
            if (c->st == WS && now > c->ping) {
                pthread_mutex_lock(&mu);
                ws(c, 9, "", 0);
                pthread_mutex_unlock(&mu);
                c->ping = now + 5000;
            }
        }
        if (p_ms() - now > 3000) for (int i = 0; i < CONNS; i++) if (C[i].st) C[i].seen = p_ms(); /* checking a password takes long: nobody else was silent, it was this */
        if (FD_ISSET(srv, &r)) {
            int fd = accept(srv, NULL, NULL), one = 1, i = 0;
            if (fd < 0) continue;
            while (i < CONNS && C[i].st) i++;
            if (i == CONNS) { close(fd); continue; }
            fcntl(fd, F_SETFL, fcntl(fd, F_GETFL, 0) | O_NONBLOCK);
            setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);
            pthread_mutex_lock(&mu);
            C[i].fd = fd, C[i].seen = p_ms(), C[i].st = HTTP;
            pthread_mutex_unlock(&mu);
        }
    }
    return x;
}
void net_start(int port) {
    struct sockaddr_in a = {.sin_family = AF_INET, .sin_port = htons(port), .sin_addr.s_addr = htonl(INADDR_ANY)}, b = {.sin_family = AF_INET, .sin_addr.s_addr = htonl(INADDR_LOOPBACK)};
    int one = 1;
    pthread_t t;
    srv = socket(AF_INET, SOCK_STREAM, 0);
    setsockopt(srv, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one);
    wake_ = socket(AF_INET, SOCK_DGRAM, 0);
    self = socket(AF_INET, SOCK_DGRAM, 0);
    if (bind(srv, (struct sockaddr *)&a, sizeof a) || listen(srv, 4) || bind(wake_, (struct sockaddr *)&b, sizeof b)) { p_log("port %d is in use", port); abort(); }
    fcntl(srv, F_SETFL, fcntl(srv, F_GETFL, 0) | O_NONBLOCK);
    pthread_create(&t, NULL, run, NULL);
}
