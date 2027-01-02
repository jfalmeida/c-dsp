/* The bridge between the pages and the DSP, in C. hub.c, net.c and tunnel.c do what dsp_lab.py does, with the same messages (docs/online-access.md,
   docs/usb-protocol.md), and know nothing about the ESP32: what they need from the machine is at the end of this file. There are two of those: the
   ESP32 (usb.c, wifi.c, plat.c) and any computer (../host), where the same code is tested with the real app. */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define VERSION "0.4.0"
#define WS_MAX 60000 /* the longest message of a page */

typedef uint8_t u8;

/* ---- hub.c: the pages and the DSP. One thread does everything that touches the DSP, so nothing gets mixed */
typedef struct Page Page;
void hub_start(void);
Page *hub_come(bool online, int id);               /* a page opened: id says which one to net.c or tunnel.c */
void hub_msg(Page *p, const u8 *d, int n);         /* it said something */
void hub_stop(void);                               /* before starting again: saves what is waiting and lets go of the DSP */
void hub_gone(Page *p);                            /* it closed. What it had asked is done first. p is not to be used any more */

/* ---- raw.c: Dirac mode. While raw_state() is not 0, the USB is of raw.c */
extern int raw_port;
void raw_start(void);
void raw_stop(void);                               /* waits for the end of an export */
int raw_state(void);                               /* 0: off, 1: waiting for the computer, 2: it has the DSP, 3: ending */
const char *raw_said(const char **why);            /* how it ended: "" if well */

/* ---- trace.c: what happened, to find faults. The frames only go to a ring in memory, lost with the power: writing them would wear out the flash.
   In the flash there are only the last errors, each new one written once and few in an hour. Never a password or a key */
void trace_start(void);
void trace(char who, const u8 *f, const u8 *rep, int n); /* a question and its answer. n < 0: none */
void bad(const char *f, ...) __attribute__((format(printf, 1, 2)));
void notice(const char *f, ...) __attribute__((format(printf, 1, 2))); /* something to know that is not a fault: memory only */
char *trace_new(uint32_t boot, uint32_t after, int *n); /* only what came after. Free it after */
char *trace_text(int *n);                          /* all of it, to read. Free it after */

/* ---- net.c: the local network */
void net_start(int port);
void net_send(int id, const u8 *d, int n);         /* one binary message to a page */
void net_all(const char *text);                    /* FB + JSON to every local page */
extern bool net_setup;                             /* no network chosen yet: every address shows the page that asks for one */

/* ---- tunnel.c: the server on the internet */
void tun_start(void);
void tun_send(int id, const u8 *d, int n);
void tun_set(const char *json, int from);          /* Setup, Online access, from the local page with that id */
void tun_status(char *out, int max, const char *err);
bool tun_pass(const char *pw);                     /* is this the password of the online access? Yes too if none was chosen */
bool tun_first(const char *host, const char *pw);  /* chosen together with the network */

/* ---- what the machine gives */
int64_t p_ms(void);
void p_random(void *b, int n);
void p_log(const char *f, ...) __attribute__((format(printf, 1, 2))); /* to the serial port, only in a test version */
void p_alive(void);                                /* the hub is not stuck */
int p_get(const char *key, void *b, int max);      /* kept without power: the size, or -1. Keys of up to 15 letters */
bool p_put(const char *key, const void *b, int n); /* n = 0 deletes it */
bool p_usb_open(void);                             /* gives power to the port and takes the DSP, if it is there */
void p_usb_close(void);                            /* cuts the port: the DSP has to see it dead */
bool p_usb_put(const u8 *r);                       /* a report of 64 bytes */
int p_usb_get(u8 *r, int ms);                      /* 1: a report, 0: nothing in that time, -1: the DSP went away */
void p_sha1(const void *b, int n, u8 *out);
void p_derive(const char *pw, const char *salt, u8 *out); /* PBKDF2-SHA256, 50000 rounds, 32 bytes */
typedef struct Tls Tls;
Tls *p_tls_open(const char *host, int port, bool tls);
int p_tls_read(Tls *t, void *b, int n);            /* 0: nothing now, -1: it ended */
bool p_tls_write(Tls *t, const void *b, int n);
int p_tls_fd(Tls *t);
void p_tls_close(Tls *t);
const char *p_page(int *n, bool *gz);              /* the app */
const char *p_why(void);                           /* why it started: power, a fault... */
void p_device(char *json, int max);                /* what Setup shows about the device, as members of an object, or "" */
const char *p_wifi(const char *ssid, const char *pass); /* chooses the network: NULL, or why not. It restarts a moment later */
int p_scan(char *json, int max);                   /* the networks around, as a list */
const char *p_update(const void *b, int n, bool first);   /* one more piece of a new firmware */
const char *p_update_end(void);                    /* NULL and it restarts, or what is wrong with it */
