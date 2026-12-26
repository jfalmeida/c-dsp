/* Dirac mode: the DSP, whole, for the official Dirac programs on a computer (dirac/usbnet.c is at the other end). TCP port 5334, open only while the
   mode is on, for one computer. The 64-byte reports go both ways as they are. The one thing refused is what could leave the DSP without a program.
   hub.c does not touch the USB from raw_start() until raw_state() is 0 again */
#include "core.h"
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <pthread.h>
#include <stdio.h>
#include <string.h>
#include <sys/select.h>
#include <sys/socket.h>
#include <unistd.h>

#define SETTLE 1500    /* ms without a write until an export is taken as finished */
#define COME 300000    /* how long it waits for the computer */
#define BACK 10000     /* and for one that left: Wi-Fi drops */

int raw_port = 5334;
static volatile int state;
static volatile bool asked, live, unplugged;
static int64_t wrote;
static int c = -1;
static char code[8], why[80];

static bool wrote_now(void) { return wrote && p_ms() - wrote < SETTLE; }
static void ends(const char *k, const char *w) { snprintf(code, sizeof code, "%s", k); snprintf(why, sizeof why, "%s", w); }
static bool reads(int x) { return x == 0x05 || x == 0x14 || x == 0x26 || x == 0x31 || x == 0x38 || x == 0x3D || x == 0x40 || x == 0x44 || x == 0x46; }
static bool all(int s, const void *p, int n) {
    for (const u8 *d = p; n;) {
        int k = send(s, d, n, MSG_NOSIGNAL);
        if (k <= 0) return false;
        d += k, n -= k;
    }
    return true;
}
static bool ready(int a, int b, int ms, fd_set *f) {
    struct timeval t = {ms / 1000, ms % 1000 * 1000};
    FD_ZERO(f);
    FD_SET(a, f);
    if (b >= 0) FD_SET(b, f);
    if (select((a > b ? a : b) + 1, f, NULL, NULL, &t) > 0) return true;
    FD_ZERO(f);
    return false;
}
static void *from_dsp(void *x) {
    u8 r[64];
    while (live) {
        int g = p_usb_get(r, 50);
        if (g < 0) { unplugged = true; break; }
        if (g && !all(c, r, 64)) { shutdown(c, SHUT_RDWR); break; }
    }
    return x;
}
static void options(int s) {
    struct timeval in = {3, 0}, out = {5, 0};
    int one = 1, idle = 5, every = 3, times = 3; /* a computer that went to sleep or out of reach says nothing */
    setsockopt(s, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);
    setsockopt(s, SOL_SOCKET, SO_KEEPALIVE, &one, sizeof one);
    setsockopt(s, IPPROTO_TCP, TCP_KEEPIDLE, &idle, sizeof idle);
    setsockopt(s, IPPROTO_TCP, TCP_KEEPINTVL, &every, sizeof every);
    setsockopt(s, IPPROTO_TCP, TCP_KEEPCNT, &times, sizeof times);
    setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, &in, sizeof in);
    setsockopt(s, SOL_SOCKET, SO_SNDTIMEO, &out, sizeof out);
}
/* One computer, until it leaves. False: it was not one, or there was no DSP for it */
static bool session(int srv) {
    u8 r[64];
    char h[12] = {0};
    pthread_t t;
    fd_set f;
    int n = 0;
    options(c);
    while (n < 11) {
        int k = recv(c, h + n, 11 - n, 0);
        if (k <= 0) return false;
        n += k;
    }
    if (strcmp(h, "CDSP-USB 1\n")) return false;
    if (!p_usb_open()) {
        static const char no[] = "NO there is no C-DSP 8x12 DL on the USB\n";
        all(c, no, sizeof no - 1);
        return false;
    }
    code[0] = 0, wrote = 0, unplugged = false, live = true;
    if (!all(c, "OK\n", 3) || pthread_create(&t, NULL, from_dsp, NULL)) { p_usb_close(); return false; }
    state = 2;
    for (n = 0; !unplugged;) {
        if (asked && !wrote_now()) break;
        if (!ready(c, srv, 100, &f)) continue;
        if (FD_ISSET(srv, &f)) {
            static const char no[] = "NO another computer has the DSP\n";
            int o = accept(srv, NULL, NULL);
            if (o >= 0) { options(o); all(o, no, sizeof no - 1); close(o); }
        }
        if (!FD_ISSET(c, &f)) continue;
        int k = recv(c, r + n, 64 - n, 0);
        if (k <= 0) break;
        if ((n += k) < 64) continue;
        n = 0;
        if (r[1] == 0x11 || r[1] == 0x24) {
            bad("Dirac mode: command %02X refused", r[1]);
            ends("over", "the computer asked for something that could damage the DSP");
            break;
        }
        if (!reads(r[1])) wrote = p_ms();
        if (!p_usb_put(r)) unplugged = true;
    }
    if (unplugged) { bad("Dirac mode: the DSP went away"); ends("over", "the DSP went away. Check the last filter"); }
    else if (!code[0] && wrote_now()) ends("cut", "");
    live = false;
    shutdown(c, SHUT_RDWR);
    pthread_join(t, NULL);
    p_usb_close();
    return true;
}
static void *run(void *x) {
    struct sockaddr_in a = {.sin_family = AF_INET, .sin_port = htons(raw_port), .sin_addr.s_addr = htonl(INADDR_ANY)};
    int one = 1, s = socket(AF_INET, SOCK_STREAM, 0);
    bool came = false;
    fd_set f;
    setsockopt(s, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one);
    if (s < 0 || bind(s, (void *)&a, sizeof a) || listen(s, 1)) ends("fail", "The port of Dirac mode could not be opened.");
    else for (int64_t end = p_ms() + COME; !asked && !(came && code[0] == 'o');) {
        if (p_ms() > end) { if (!came) ends("fail", "No computer connected in five minutes."); break; }
        if (!ready(s, -1, 200, &f) || (c = accept(s, NULL, NULL)) < 0) continue;
        if (session(s)) came = true, end = p_ms() + BACK;
        close(c);
        c = -1;
    }
    if (s >= 0) close(s);
    state = 0;
    return x;
}
void raw_start(void) {
    pthread_t t;
    code[0] = 0, asked = false, state = 1;
    if (pthread_create(&t, NULL, run, NULL)) { ends("fail", "There is no memory for it."); state = 0; }
    else pthread_detach(t);
}
void raw_stop(void) { asked = true; }
int raw_state(void) { int s = state; return s && asked ? 3 : s; }
const char *raw_said(const char **w) { *w = why; return code; }
