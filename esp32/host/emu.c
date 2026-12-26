/* Instead of usb.c and wifi.c, for the emulator (QEMU has no USB and no Wi-Fi): a wired network, and the DSP behind it, at 10.0.2.2 port 5334, as in
   host.c. All the rest is the real firmware. idf.py -B build-emu -D DSP_EMU=1 -D SDKCONFIG=build-emu/sdkconfig -D SDKCONFIG_DEFAULTS="sdkconfig.defaults;host/sdkconfig.emu" build */
#include "core.h"
#include "device.h"
#include "esp_eth.h"
#include "esp_event.h"
#include "esp_heap_caps.h"
#include "esp_netif.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "lwip/sockets.h"
#include <string.h>

static int usb = -1;
static volatile bool linked;
static int all(u8 *b, int n) { int k = 0; while (k < n) { int g = recv(usb, b + k, n - k, 0); if (g <= 0) return -1; k += g; } return n; }
bool p_usb_open(void) {
    struct sockaddr_in a = {.sin_family = AF_INET, .sin_port = htons(5334), .sin_addr.s_addr = inet_addr("10.0.2.2")};
    struct timeval t = {2, 0};
    u8 s[4] = {0};
    int one = 1;
    usb = socket(AF_INET, SOCK_STREAM, 0);
    setsockopt(usb, SOL_SOCKET, SO_RCVTIMEO, &t, sizeof t);
    setsockopt(usb, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);
    if (connect(usb, (struct sockaddr *)&a, sizeof a) || send(usb, "CDSP-USB 1\n", 11, 0) != 11 || all(s, 3) < 0 || strcmp((char *)s, "OK\n")) { p_usb_close(); return false; }
    return true;
}
void p_usb_close(void) { if (usb >= 0) close(usb); usb = -1; }
bool p_usb_put(const u8 *r) { return send(usb, r, 64, 0) == 64; }
int p_usb_get(u8 *r, int ms) {
    fd_set f;
    struct timeval t = {ms / 1000, ms % 1000 * 1000};
    FD_ZERO(&f);
    FD_SET(usb, &f);
    return select(usb + 1, &f, NULL, NULL, &t) < 1 ? 0 : all(r, 64) < 0 ? -1 : 1;
}
static void got(void *x, esp_event_base_t b, int32_t id, void *d) { linked = true; p_log("on the network"); }
static void memory(void *x) {
    for (;; vTaskDelay(pdMS_TO_TICKS(5000))) {
        p_log("free: inside %d (least %d), PSRAM %d", (int)heap_caps_get_free_size(MALLOC_CAP_INTERNAL), (int)heap_caps_get_minimum_free_size(MALLOC_CAP_INTERNAL), (int)heap_caps_get_free_size(MALLOC_CAP_SPIRAM));
        static char t[1600];
        vTaskList(t);
        for (char *l = strtok(t, "\r\n"); l; l = strtok(NULL, "\r\n")) p_log("%s", l);
    }
}
void wifi_start(void) {
    char c;
    net_setup = p_get("setup", &c, 1) == 1;
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    esp_netif_config_t n = ESP_NETIF_DEFAULT_ETH();
    esp_netif_t *e = esp_netif_new(&n);
    eth_mac_config_t m = ETH_MAC_DEFAULT_CONFIG();
    eth_phy_config_t p = ETH_PHY_DEFAULT_CONFIG();
    p.autonego_timeout_ms = 100;
    esp_eth_config_t k = ETH_DEFAULT_CONFIG(esp_eth_mac_new_openeth(&m), esp_eth_phy_new_dp83848(&p));
    esp_eth_handle_t h;
    ESP_ERROR_CHECK(esp_eth_driver_install(&k, &h));
    ESP_ERROR_CHECK(esp_netif_attach(e, esp_eth_new_netif_glue(h)));
    esp_event_handler_register(IP_EVENT, IP_EVENT_ETH_GOT_IP, got, NULL);
    ESP_ERROR_CHECK(esp_eth_start(h));
    xTaskCreate(memory, "memory", 4096, NULL, 1, NULL);
}
void wifi_watch(void) {}
void wifi_forget(void) {}
bool wifi_linked(void) { return linked; }
const char *p_wifi(const char *s, const char *p) { p_log("network %s, %d letters", s, (int)strlen(p)); return NULL; }
int p_scan(char *j, int max) { return snprintf(j, max, "[\"Phone\", \"Home\"]"); }
void p_device(char *j, int max) { snprintf(j, max, "\"fw\": \"%s\", \"ssid\": \"Emulator\", \"ip\": \"10.0.2.15\", \"rssi\": 0", VERSION); }
