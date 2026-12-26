/* The bridge of the ESP32 on a computer, to test it: the same hub.c, net.c and tunnel.c. The DSP is behind dirac/usbhost, or behind the stand-in of the
   tests, on port 5334. ./bridge PORT FOLDER PAGE */
#include "../main/core.h"
#include <fcntl.h>
#include <netdb.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <openssl/evp.h>
#include <openssl/sha.h>
#include <openssl/ssl.h>
#include <poll.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/random.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

static const char *dir, *page;
static int usb = -1;

int64_t p_ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000LL + t.tv_nsec / 1000000; }
void p_random(void *b, int n) { if (getrandom(b, n, 0) != n) abort(); }
void p_log(const char *f, ...) { va_list v; va_start(v, f); vprintf(f, v); va_end(v); putchar('\n'); fflush(stdout); }
void p_alive(void) {}
static void path(char *o, const char *k) { snprintf(o, 300, "%s/%s", dir, k); }
int p_get(const char *k, void *b, int max) {
    char p[300];
    path(p, k);
    FILE *f = fopen(p, "rb");
    if (!f) return -1;
    int n = fread(b, 1, max, f);
    fclose(f);
    return n;
}
bool p_put(const char *k, const void *b, int n) {
    char p[300];
    path(p, k);
    if (strlen(k) > 15) abort();
    printf("put %s %d\n", k, n);
    if (!n) return !unlink(p);
    FILE *f = fopen(p, "wb");
    if (!f) return false;
    bool ok = fwrite(b, 1, n, f) == (size_t)n;
    return !fclose(f) && ok;
}
static int dial(const char *host, int port) {
    char s[8];
    struct addrinfo h = {.ai_socktype = SOCK_STREAM}, *a, *i;
    int fd = -1, one = 1;
    snprintf(s, sizeof s, "%d", port);
    if (getaddrinfo(host, s, &h, &a)) return -1;
    for (i = a; i; i = i->ai_next) {
        fd = socket(i->ai_family, SOCK_STREAM, 0);
        if (!connect(fd, i->ai_addr, i->ai_addrlen)) break;
        close(fd);
        fd = -1;
    }
    freeaddrinfo(a);
    if (fd >= 0) setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);
    return fd;
}
bool p_usb_open(void) {
    char s[4] = "";
    if ((usb = dial("127.0.0.1", 5334)) < 0) return false;
    struct timeval t = {2, 0};
    setsockopt(usb, SOL_SOCKET, SO_RCVTIMEO, &t, sizeof t);
    if (send(usb, "CDSP-USB 1\n", 11, MSG_NOSIGNAL) != 11 || recv(usb, s, 3, MSG_WAITALL) != 3 || strcmp(s, "OK\n")) { p_usb_close(); return false; }
    return true;
}
void p_usb_close(void) { if (usb >= 0) close(usb); usb = -1; }
bool p_usb_put(const u8 *r) { return send(usb, r, 64, MSG_NOSIGNAL) == 64; }
int p_usb_get(u8 *r, int ms) {
    struct pollfd p = {usb, POLLIN, 0};
    if (poll(&p, 1, ms) < 1) return 0;
    return recv(usb, r, 64, MSG_WAITALL) == 64 ? 1 : -1;
}
void p_sha1(const void *b, int n, u8 *o) { SHA1(b, n, o); }
void p_derive(const char *pw, const char *salt, u8 *o) { PKCS5_PBKDF2_HMAC(pw, strlen(pw), (const u8 *)salt, strlen(salt), 50000, EVP_sha256(), 32, o); }

struct Tls { int fd; SSL *s; };
Tls *p_tls_open(const char *host, int port, bool tls) {
    static SSL_CTX *c;
    int fd = dial(host, port);
    if (fd < 0) return NULL;
    Tls *t = calloc(1, sizeof *t);
    t->fd = fd;
    if (tls) {
        if (!c) { c = SSL_CTX_new(TLS_client_method()); SSL_CTX_set_default_verify_paths(c); SSL_CTX_set_verify(c, SSL_VERIFY_PEER, NULL); }
        t->s = SSL_new(c);
        SSL_set_fd(t->s, fd);
        SSL_set_tlsext_host_name(t->s, host);
        SSL_set1_host(t->s, host);
        if (SSL_connect(t->s) != 1) { p_tls_close(t); return NULL; }
    }
    fcntl(fd, F_SETFL, O_NONBLOCK);
    return t;
}
int p_tls_read(Tls *t, void *b, int n) {
    if (!t->s) { int k = recv(t->fd, b, n, MSG_DONTWAIT); return k > 0 ? k : k < 0 ? 0 : -1; }
    int k = SSL_read(t->s, b, n);
    if (k > 0) return k;
    return SSL_get_error(t->s, k) == SSL_ERROR_WANT_READ ? 0 : -1;
}
bool p_tls_write(Tls *t, const void *b, int n) {
    for (const u8 *d = b; n;) {
        int k = t->s ? SSL_write(t->s, d, n) : send(t->fd, d, n, MSG_NOSIGNAL);
        if (k > 0) { d += k, n -= k; continue; }
        struct pollfd p = {t->fd, POLLOUT, 0};
        if (poll(&p, 1, 5000) < 1) return false;
    }
    return true;
}
int p_tls_fd(Tls *t) { return t->fd; }
void p_tls_close(Tls *t) { if (t->s) SSL_free(t->s); close(t->fd); free(t); }
const char *p_page(int *n, bool *gz) {
    static char *b;
    FILE *f = fopen(page, "rb");
    if (!b) b = malloc(2000000);
    *n = fread(b, 1, 2000000, f);
    fclose(f);
    *gz = false;
    return b;
}
const char *p_why(void) { return "test"; }
void p_device(char *j, int max) { snprintf(j, max, "\"fw\": \"%s\", \"ssid\": \"Test\", \"ip\": \"127.0.0.1\"", VERSION); }
const char *p_wifi(const char *s, const char *p) { p_log("network %s, %d letters", s, (int)strlen(p)); return NULL; }
int p_scan(char *j, int max) { return snprintf(j, max, "[\"Phone\", \"Home\"]"); }
static int got;
static bool wrong;
const char *p_update(const void *b, int n, bool first) { if (first) got = 0, wrong = *(u8 *)b != 0xE9; got += n; return wrong ? "This is not a firmware file for this device." : NULL; }
const char *p_update_end(void) { p_log("update of %d bytes", got); return NULL; }

int main(int n, char **a) {
    dir = a[2], page = a[3];
    net_setup = n > 4;
    raw_port = 5335; /* 5334 is the DSP */
    trace_start();
    hub_start();
    if (!net_setup) tun_start();
    net_start(atoi(a[1]));
    p_log("ready");
    pause();
}
