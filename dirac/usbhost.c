/* The other end of usbnet, on a Mac with the DSP on its USB port: takes one client on 127.0.0.1:5334 and passes 64-byte reports both ways, whole.
   The ESP32 will do the same over Wi-Fi. The USB is opened when the client arrives and closed when it leaves. */
#include <CoreFoundation/CoreFoundation.h>
#include <IOKit/hid/IOHIDManager.h>
#include <arpa/inet.h>
#include <errno.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <pthread.h>
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>

static int c = -1;
static IOHIDDeviceRef dev;
static CFRunLoopRef loop;
static volatile int over;                  /* said before the loop runs, a stop would be lost */

static void stop(void) {
    over = 1;
    CFRunLoopStop(loop);
}
/* Whoever started this may die without a word. The DSP must not stay taken */
static void *orphan(void *x) {
    pid_t p = getppid();
    while (getppid() == p) sleep(1);
    _exit(0);
    return x;
}
static int all(void *p, size_t n, int out) {
    for (char *x = p; n;) {
        ssize_t k = out ? send(c, x, n, 0) : recv(c, x, n, 0);
        if (k < 0 && errno == EINTR) continue;
        if (k <= 0) return -1;
        x += k, n -= (size_t)k;
    }
    return 0;
}
static void came(void *x, IOReturn r, void *s, IOHIDReportType t, uint32_t id, uint8_t *p, CFIndex n) {
    (void)x, (void)r, (void)s, (void)t, (void)id;
    uint8_t d[64] = {0};
    memcpy(d, p, (size_t)(n < 64 ? n : 64));
    if (all(d, 64, 1)) stop();
}
static void left(void *x, IOReturn r, void *s) {
    (void)x, (void)r, (void)s;
    printf("usbhost: the DSP was unplugged\n");
    stop();
}
static void *from_net(void *x) {
    uint8_t d[64];
    while (!all(d, 64, 0)) {
        if (d[1] == 0x11 || d[1] == 0x24) { printf("usbhost: command %02X refused, it could damage the DSP\n", d[1]); break; } /* the same in esp32/main/raw.c */
        IOReturn r = IOHIDDeviceSetReport(dev, kIOHIDReportTypeOutput, 0, d, 64);
        if (r) { printf("usbhost: the DSP did not take a report (%08x)\n", r); break; }
    }
    stop();
    return x;
}
static const char *serve(void) {
    static uint8_t in[64];
    IOHIDManagerRef m = IOHIDManagerCreate(NULL, 0);
    int v = 0x2752, p = 0x0047;
    CFMutableDictionaryRef want = CFDictionaryCreateMutable(NULL, 0, &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
    CFNumberRef nv = CFNumberCreate(NULL, kCFNumberIntType, &v), np = CFNumberCreate(NULL, kCFNumberIntType, &p);
    CFDictionarySetValue(want, CFSTR(kIOHIDVendorIDKey), nv);
    CFDictionarySetValue(want, CFSTR(kIOHIDProductIDKey), np);
    IOHIDManagerSetDeviceMatching(m, want);
    CFSetRef set = IOHIDManagerCopyDevices(m);
    const char *bad = NULL;
    if (!set || CFSetGetCount(set) < 1) bad = "NO there is no C-DSP 8x12 DL on the USB\n";
    else {
        const void *all_[16];
        if (CFSetGetCount(set) > 16) bad = "NO too many devices\n";
        else {
            CFSetGetValues(set, all_);
            dev = (IOHIDDeviceRef)all_[0];
            IOReturn r = IOHIDDeviceOpen(dev, kIOHIDOptionsTypeSeizeDevice);
            if (r) { printf("usbhost: could not open the DSP (%08x)\n", r); bad = "NO another program has the DSP: close the plugin\n"; }
        }
    }
    if (!bad) {
        loop = CFRunLoopGetCurrent();
        over = 0;
        IOHIDDeviceRegisterInputReportCallback(dev, in, 64, came, NULL);
        IOHIDDeviceRegisterRemovalCallback(dev, left, NULL);
        IOHIDDeviceScheduleWithRunLoop(dev, loop, kCFRunLoopDefaultMode);
        pthread_t t;
        all("OK\n", 3, 1);
        printf("usbhost: in use\n");
        pthread_create(&t, NULL, from_net, NULL);
        while (!over) CFRunLoopRunInMode(kCFRunLoopDefaultMode, 0.5, false);
        shutdown(c, SHUT_RDWR);
        pthread_join(t, NULL);
        IOHIDDeviceUnscheduleFromRunLoop(dev, loop, kCFRunLoopDefaultMode);
        IOHIDDeviceClose(dev, 0);
        printf("usbhost: free\n");
    }
    if (set) CFRelease(set);
    CFRelease(want), CFRelease(nv), CFRelease(np), CFRelease(m);
    return bad;
}
int main(void) {
    int s = socket(AF_INET, SOCK_STREAM, 0), one = 1;
    struct sockaddr_in a = {.sin_family = AF_INET, .sin_port = htons(5334), .sin_addr.s_addr = htonl(INADDR_LOOPBACK)};
    signal(SIGPIPE, SIG_IGN);
    setvbuf(stdout, NULL, _IOLBF, 0);
    setsockopt(s, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one);
    if (bind(s, (void *)&a, sizeof a) || listen(s, 1)) { perror("usbhost: port 5334"); return 1; }
    pthread_t o;
    pthread_create(&o, NULL, orphan, NULL);
    printf("usbhost: waiting on 127.0.0.1:5334\n");
    while ((c = accept(s, NULL, NULL)) >= 0) {
        char h[12] = {0};
        setsockopt(c, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);
        if (!all(h, 11, 0) && !strcmp(h, "CDSP-USB 1\n")) {
            const char *bad = serve();
            if (bad) { printf("usbhost: %s", bad + 3); all((void *)bad, strlen(bad), 1); }
        }
        close(c);
    }
    return 0;
}
