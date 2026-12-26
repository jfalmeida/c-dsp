/* The DSP on the USB port of the ESP32. The port only has power while there are pages (hub.c), and while it has there is always a reading waiting: the
   firmware of the DSP stops, without a time limit, if it has something to say and nobody reads it (docs/firmware-notes.md) */
#include "core.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include "usb/usb_host.h"
#include <string.h>

#define VID 0x2752
#define PID 0x0047
#define MS(x) pdMS_TO_TICKS(x)

static usb_host_client_handle_t client;
static usb_device_handle_t dev;
static usb_transfer_t *in, *out;
static QueueHandle_t reports;
static SemaphoreHandle_t came, sent, over;
static volatile uint8_t addr;
static volatile bool gone, reading, writing;

static void lib(void *x) {
    for (;;) {
        uint32_t f;
        usb_host_lib_handle_events(portMAX_DELAY, &f);
        if (f & USB_HOST_LIB_EVENT_FLAGS_NO_CLIENTS) usb_host_device_free_all();
    }
}
static void pump(void *x) { for (;;) usb_host_client_handle_events(client, portMAX_DELAY); }
static void event(const usb_host_client_event_msg_t *m, void *x) {
    if (m->event == USB_HOST_CLIENT_EVENT_NEW_DEV) { addr = m->new_dev.address; xSemaphoreGive(came); }
    else if (m->event == USB_HOST_CLIENT_EVENT_DEV_GONE) gone = true;
}
static void read_done(usb_transfer_t *t) {
    if (t->status == USB_TRANSFER_STATUS_COMPLETED) {
        u8 r[64] = {0}, z[64];
        memcpy(r, t->data_buffer, t->actual_num_bytes < 64 ? t->actual_num_bytes : 64);
        if (t->actual_num_bytes > 0 && xQueueSend(reports, r, 0) != pdTRUE) { xQueueReceive(reports, z, 0); xQueueSend(reports, r, 0); } /* the oldest goes: never stop reading */
        if (!gone && usb_host_transfer_submit(t) == ESP_OK) return;
    }
    gone = true;
    reading = false;
    xSemaphoreGive(over);
}
static void write_done(usb_transfer_t *t) {
    if (t->status != USB_TRANSFER_STATUS_COMPLETED) gone = true;
    writing = false;
    xSemaphoreGive(sent);
}
static bool start(void) {
    const usb_host_config_t c = {.root_port_unpowered = true, .intr_flags = ESP_INTR_FLAG_LEVEL1};
    const usb_host_client_config_t k = {.max_num_event_msg = 5, .async = {.client_event_callback = event}};
    came = xSemaphoreCreateBinary(), sent = xSemaphoreCreateBinary(), over = xSemaphoreCreateBinary();
    reports = xQueueCreate(64, 64);
    if (!came || !sent || !over || !reports || usb_host_install(&c) != ESP_OK) return false;
    xTaskCreatePinnedToCore(lib, "usb", 4096, NULL, 15, NULL, 1);
    if (usb_host_client_register(&k, &client) != ESP_OK || usb_host_transfer_alloc(64, 0, &in) != ESP_OK || usb_host_transfer_alloc(64, 0, &out) != ESP_OK) return false;
    xTaskCreatePinnedToCore(pump, "usb dsp", 4096, NULL, 14, NULL, 1);
    return true;
}
void p_usb_close(void) {
    if (dev) {
        gone = true;
        for (int i = 0; i < 2; i++) {
            int e = i ? 0x01 : 0x81;
            if (i ? writing : reading) usb_host_endpoint_halt(dev, e), usb_host_endpoint_flush(dev, e);
        }
        for (int i = 0; i < 50 && (reading || writing); i++) vTaskDelay(MS(10));
        usb_host_interface_release(client, dev, 0);
        usb_host_device_close(client, dev);
        dev = NULL;
    }
    usb_host_lib_set_root_port_power(false);
    vTaskDelay(MS(100));
}
bool p_usb_open(void) {
    static bool ready;
    const usb_device_desc_t *d;
    if (!ready && !(ready = start())) { bad("the USB of the ESP32 did not start"); return false; }
    xSemaphoreTake(came, 0);
    xQueueReset(reports);
    gone = reading = writing = false;
    if (usb_host_lib_set_root_port_power(true) != ESP_OK) return false;
    if (xSemaphoreTake(came, MS(2500)) != pdTRUE) { p_usb_close(); return false; }
    if (usb_host_device_open(client, addr, &dev) != ESP_OK) { dev = NULL; p_usb_close(); return false; }
    if (usb_host_get_device_descriptor(dev, &d) != ESP_OK || d->idVendor != VID || d->idProduct != PID) {
        bad("what is on the USB is not the DSP: %04x %04x", d->idVendor, d->idProduct);
        usb_host_device_close(client, dev);
        dev = NULL;
        p_usb_close();
        return false;
    }
    if (usb_host_interface_claim(client, dev, 0, 0) != ESP_OK) { p_usb_close(); return false; }
    in->device_handle = out->device_handle = dev;
    in->bEndpointAddress = 0x81, out->bEndpointAddress = 0x01;
    in->callback = read_done, out->callback = write_done;
    in->num_bytes = out->num_bytes = 64;
    reading = true;
    if (usb_host_transfer_submit(in) != ESP_OK) { reading = false; p_usb_close(); return false; }
    return true;
}
bool p_usb_put(const u8 *r) {
    if (gone || !dev) return false;
    memcpy(out->data_buffer, r, 64);
    xSemaphoreTake(sent, 0);
    writing = true;
    if (usb_host_transfer_submit(out) != ESP_OK) { writing = false; return false; }
    return xSemaphoreTake(sent, MS(1000)) == pdTRUE && !gone;
}
int p_usb_get(u8 *r, int ms) {
    for (int64_t end = p_ms() + ms;;) {
        int64_t left = end - p_ms();
        if (xQueueReceive(reports, r, left > 0 ? MS(left > 50 ? 50 : left) : 0) == pdTRUE) return 1;
        if (gone) return -1;
        if (left <= 0) return 0;
    }
}
