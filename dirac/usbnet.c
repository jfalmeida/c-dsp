/* Stands in for the USB port of one program. Loaded into the official minidsp_dirac (DYLD_INSERT_LIBRARIES), it answers the ten IOKit functions
   that program uses to reach a USB HID device: there is one device, a C-DSP 8x12 DL, and its 64-byte reports go over TCP to whoever has the real
   one (usbhost on this Mac, or the ESP32). Nothing is looked at or changed on the way. The rest of the program is not touched.
   USBNET=address[:port], 127.0.0.1:5334 if not set. USBNET_LOG=file writes the command and size of each report, never what is in it. */
#include <CoreFoundation/CoreFoundation.h>
#include <IOKit/hid/IOHIDLib.h>
#include <errno.h>
#include <netdb.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <pthread.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>

#define SIZE 64
#define NOT_THERE ((IOReturn)0xe00002c0)   /* kIOReturnNoDevice */
#define NOT_HERE ((IOReturn)0xe00002c7)    /* kIOReturnUnsupported */

typedef struct Rep { struct Rep *next; uint8_t d[SIZE]; } Rep;

static pthread_mutex_t mu = PTHREAD_MUTEX_INITIALIZER, out = PTHREAD_MUTEX_INITIALIZER;
static CFMutableDataRef dev;               /* any CF object will do: the program only keeps it, retains it and hands it back */
static int sock = -1, opened, gone;
static Rep *head, *tail;
static CFRunLoopSourceRef src;
static CFRunLoopRef loop;
static uint8_t *buf;
static CFIndex bufn;
static IOHIDReportCallback on_report;
static void *on_report_ctx;
static IOHIDCallback on_removal;
static void *on_removal_ctx;
static FILE *lg;

static void say(const char *dir, const uint8_t *d) {
    if (!lg) return;
    struct timeval t;
    gettimeofday(&t, NULL);
    fprintf(lg, "%ld.%03d %s command %02X, %d bytes\n", (long)t.tv_sec, (int)(t.tv_usec / 1000), dir, d[1], d[0]);
    fflush(lg);
}
static int all(int s, void *p, size_t n, int send_) {
    for (char *c = p; n;) {
        ssize_t k = send_ ? send(s, c, n, 0) : recv(s, c, n, 0);
        if (k < 0 && errno == EINTR) continue;
        if (k <= 0) return -1;
        c += k;
        n -= (size_t)k;
    }
    return 0;
}
static void wake(void) {                   /* with mu taken */
    if (src && loop) {
        CFRunLoopSourceSignal(src);
        CFRunLoopWakeUp(loop);
    }
}
/* Runs in the thread where the program waits for the USB */
static void deliver(void *info) {
    (void)info;
    for (;;) {
        pthread_mutex_lock(&mu);
        Rep *r = head;
        if (r && !(head = r->next)) tail = NULL;
        IOHIDReportCallback f = on_report;
        void *c = on_report_ctx;
        uint8_t *b = buf;
        CFIndex n = bufn < SIZE ? bufn : SIZE;
        IOHIDCallback g = NULL;
        void *gc = on_removal_ctx;
        if (!r && gone && on_removal) { g = on_removal; on_removal = NULL; }
        pthread_mutex_unlock(&mu);
        if (!r) {
            if (g) g(gc, 0, (void *)dev);
            return;
        }
        if (f && b) {
            memcpy(b, r->d, (size_t)n);
            f(c, 0, (void *)dev, kIOHIDReportTypeInput, 0, b, n);
        }
        free(r);
    }
}
static void *listen_(void *p) {
    int s = (int)(intptr_t)p;
    Rep *r;
    while ((r = calloc(1, sizeof *r)) && !all(s, r->d, SIZE, 0)) {
        say("<-", r->d);
        pthread_mutex_lock(&mu);
        if (!opened) free(r);              /* the program is not reading: old news later would be taken for an answer */
        else {
            if (tail) tail->next = r; else head = r;
            tail = r;
            wake();
        }
        pthread_mutex_unlock(&mu);
    }
    free(r);
    fprintf(stderr, "usbnet: the link to the DSP closed\n");
    pthread_mutex_lock(&mu);
    if (sock == s) sock = -1;
    gone = 1;
    wake();
    pthread_mutex_unlock(&mu);
    close(s);
    return NULL;
}
static int link_up(void) {                 /* with mu taken */
    if (sock >= 0) return 0;
    char host[128], *port = "5334", line[100];
    const char *e = getenv("USBNET");
    snprintf(host, sizeof host, "%s", e && *e ? e : "127.0.0.1");
    char *c = strrchr(host, ':');
    if (c) { *c = 0; port = c + 1; }
    struct addrinfo h = {.ai_family = AF_INET, .ai_socktype = SOCK_STREAM}, *a = NULL;
    if (getaddrinfo(host, port, &h, &a) || !a) { fprintf(stderr, "usbnet: no such address: %s\n", host); return -1; }
    int s = socket(AF_INET, SOCK_STREAM, 0), one = 1;
    struct timeval t = {8, 0}, never = {0, 0};
    setsockopt(s, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);
    setsockopt(s, SOL_SOCKET, SO_KEEPALIVE, &one, sizeof one);
    setsockopt(s, SOL_SOCKET, SO_SNDTIMEO, &t, sizeof t);
    setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, &t, sizeof t);
    int bad = connect(s, a->ai_addr, a->ai_addrlen);
    freeaddrinfo(a);
    size_t n = 0;
    if (!bad) bad = all(s, "CDSP-USB 1\n", 11, 1);
    while (!bad && n < sizeof line - 1 && !(bad = all(s, line + n, 1, 0)) && line[n] != '\n') n++;
    line[n] = 0;
    if (bad || strcmp(line, "OK")) {
        fprintf(stderr, "usbnet: %s:%s %s\n", host, port, bad ? "does not answer" : line);
        close(s);
        return -1;
    }
    setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, &never, sizeof never);
    signal(SIGPIPE, SIG_IGN);
    fprintf(stderr, "usbnet: connected to the DSP through %s:%s\n", host, port);
    sock = s;
    gone = 0;
    pthread_t th;
    if (pthread_create(&th, NULL, listen_, (void *)(intptr_t)s)) return -1;
    pthread_detach(th);
    return 0;
}

/* ---- what the program calls instead of IOKit */
static CFSetRef n_CopyDevices(IOHIDManagerRef m) {
    (void)m;
    pthread_mutex_lock(&mu);
    if (!lg && getenv("USBNET_LOG")) lg = fopen(getenv("USBNET_LOG"), "a");
    if (!dev) dev = CFDataCreateMutable(NULL, 8);
    int bad = link_up();
    pthread_mutex_unlock(&mu);
    const void *v[1] = {dev};
    return CFSetCreate(NULL, v, bad ? 0 : 1, &kCFTypeSetCallBacks);
}
static CFTypeRef n_GetProperty(IOHIDDeviceRef d, CFStringRef k) {
    (void)d;
    static const struct { const char *k, *s; int v; } P[] = {
        {"VendorID", 0, 0x2752}, {"ProductID", 0, 0x0047}, {"MaxInputReportSize", 0, SIZE}, {"MaxOutputReportSize", 0, SIZE},
        {"VersionNumber", 0, 0x100}, {"PrimaryUsagePage", 0, 0xff00}, {"PrimaryUsage", 0, 1}, {"LocationID", 0, 0x5334},
        {"Transport", "USB", 0}, {"Manufacturer", "miniDSP", 0}, {"Product", "C-DSP 8x12 DL", 0}};
    enum { N = sizeof P / sizeof *P };
    static CFTypeRef kept[N];
    CFTypeRef r = NULL;
    pthread_mutex_lock(&mu);
    for (int i = 0; i < N && !r; i++) {
        CFStringRef x = CFStringCreateWithCString(NULL, P[i].k, kCFStringEncodingUTF8);
        if (CFEqual(k, x)) {
            if (!kept[i]) kept[i] = P[i].s ? (CFTypeRef)CFStringCreateWithCString(NULL, P[i].s, kCFStringEncodingUTF8) : (CFTypeRef)CFNumberCreate(NULL, kCFNumberSInt32Type, &P[i].v);
            r = kept[i];
        }
        CFRelease(x);
    }
    pthread_mutex_unlock(&mu);
    return r;
}
static void empty(void) {
    while (head) { Rep *r = head; head = r->next; free(r); }
    tail = NULL;
}
static IOReturn n_Open(IOHIDDeviceRef d, IOOptionBits o) {
    (void)d, (void)o;
    pthread_mutex_lock(&mu);
    int bad = link_up();
    if (!bad) { empty(); opened = 1; }
    pthread_mutex_unlock(&mu);
    return bad ? NOT_THERE : 0;
}
static IOReturn n_Close(IOHIDDeviceRef d, IOOptionBits o) {
    (void)d, (void)o;
    pthread_mutex_lock(&mu);
    opened = 0;
    empty();
    pthread_mutex_unlock(&mu);
    return 0;
}
static void n_OnReport(IOHIDDeviceRef d, uint8_t *b, CFIndex n, IOHIDReportCallback f, void *c) {
    (void)d;
    pthread_mutex_lock(&mu);
    buf = b, bufn = n, on_report = f, on_report_ctx = c;
    pthread_mutex_unlock(&mu);
}
static void n_OnRemoval(IOHIDDeviceRef d, IOHIDCallback f, void *c) {
    (void)d;
    pthread_mutex_lock(&mu);
    on_removal = f, on_removal_ctx = c;
    pthread_mutex_unlock(&mu);
}
static void n_Schedule(IOHIDDeviceRef d, CFRunLoopRef l, CFStringRef mode) {
    (void)d;
    pthread_mutex_lock(&mu);
    if (!src) {
        CFRunLoopSourceContext x = {.perform = deliver};
        src = CFRunLoopSourceCreate(NULL, 0, &x);
    }
    CFRunLoopAddSource(l, src, mode);
    loop = l;
    if (head || gone) wake();
    pthread_mutex_unlock(&mu);
}
static void n_Unschedule(IOHIDDeviceRef d, CFRunLoopRef l, CFStringRef mode) {
    (void)d;
    pthread_mutex_lock(&mu);
    if (src) CFRunLoopRemoveSource(l, src, mode);
    if (loop == l) loop = NULL;
    pthread_mutex_unlock(&mu);
}
static IOReturn n_SetReport(IOHIDDeviceRef d, IOHIDReportType t, CFIndex id, const uint8_t *p, CFIndex n) {
    (void)d, (void)id;
    if (t != kIOHIDReportTypeOutput || n > SIZE || n < 1) return NOT_HERE;
    uint8_t x[SIZE] = {0};
    memcpy(x, p, (size_t)n);
    pthread_mutex_lock(&mu);
    int s = sock;
    pthread_mutex_unlock(&mu);
    if (s < 0) return NOT_THERE;
    pthread_mutex_lock(&out);
    say("->", x);
    int bad = all(s, x, SIZE, 1);
    pthread_mutex_unlock(&out);
    if (bad) shutdown(s, SHUT_RDWR);       /* half a report may have gone: what follows would make no sense */
    return bad ? NOT_THERE : 0;
}
static IOReturn n_GetReport(IOHIDDeviceRef d, IOHIDReportType t, CFIndex id, uint8_t *p, CFIndex *n) {
    (void)d, (void)t, (void)id, (void)p, (void)n;
    return NOT_HERE;
}

#ifdef __APPLE__
#define INSTEAD(ours, theirs) \
    __attribute__((used)) static const struct { const void *a, *b; } x_##ours __attribute__((section("__DATA,__interpose"))) = {(const void *)ours, (const void *)theirs}
INSTEAD(n_CopyDevices, IOHIDManagerCopyDevices);
INSTEAD(n_GetProperty, IOHIDDeviceGetProperty);
INSTEAD(n_Open, IOHIDDeviceOpen);
INSTEAD(n_Close, IOHIDDeviceClose);
INSTEAD(n_OnReport, IOHIDDeviceRegisterInputReportCallback);
INSTEAD(n_OnRemoval, IOHIDDeviceRegisterRemovalCallback);
INSTEAD(n_Schedule, IOHIDDeviceScheduleWithRunLoop);
INSTEAD(n_Unschedule, IOHIDDeviceUnscheduleFromRunLoop);
INSTEAD(n_SetReport, IOHIDDeviceSetReport);
INSTEAD(n_GetReport, IOHIDDeviceGetReport);
#endif
