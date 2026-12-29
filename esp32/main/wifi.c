/* The network: the one chosen, such as the hotspot of the phone, or one of its own while none was chosen. The ESP32-S3 only has 2.4 GHz */
#include "core.h"
#include "cJSON.h"
#include "device.h"
#include "esp_event.h"
#include "esp_netif.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "lwip/sockets.h"
#include <string.h>

#define FIRST 60000 /* ms a network chosen just now has to answer */

static char ssid[33], pass[65], ip[16];
static bool known;           /* it worked at least once: from then on keep trying, the phone may just not be there */
static volatile bool linked;
static esp_netif_t *sta;

bool wifi_linked(void) { return linked; }
static void event(void *x, esp_event_base_t b, int32_t id, void *d) {
    if (b == WIFI_EVENT && id == WIFI_EVENT_STA_START && !net_setup) esp_wifi_connect();
    if (b == WIFI_EVENT && id == WIFI_EVENT_STA_DISCONNECTED && !net_setup) {
        if (linked) notice("the network is gone");
        linked = false, ip[0] = 0;
        vTaskDelay(pdMS_TO_TICKS(1000));
        esp_wifi_connect();
    }
    if (b == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        snprintf(ip, sizeof ip, IPSTR, IP2STR(&((ip_event_got_ip_t *)d)->ip_info.ip));
        notice("on the network, http://%s", ip);
        if (!known) known = p_put("wok", "1", 1);
        linked = true;
    }
}
/* Every name is this device: the phone then opens the page by itself */
static void dns(void *x) {
    int s = socket(AF_INET, SOCK_DGRAM, 0);
    struct sockaddr_in a = {.sin_family = AF_INET, .sin_port = htons(53), .sin_addr.s_addr = htonl(INADDR_ANY)}, f;
    u8 b[300];
    bind(s, (struct sockaddr *)&a, sizeof a);
    for (;;) {
        socklen_t l = sizeof f;
        int n = recvfrom(s, b, 256, 0, (struct sockaddr *)&f, &l), i = 12;
        if (n < 17 || b[2] & 0x80 || b[5] != 1) continue;
        while (i < n && b[i]) i += b[i] + 1;
        if (i + 5 > n) continue;
        bool v4 = b[i + 2] == 1;
        n = i + 5;
        b[2] = 0x84, b[3] = 0, b[7] = v4, b[6] = b[8] = b[9] = b[10] = b[11] = 0;
        if (v4) { memcpy(b + n, "\xc0\x0c\0\1\0\1\0\0\0\x1e\0\4\xc0\xa8\4\1", 16); n += 16; }
        sendto(s, b, n, 0, (struct sockaddr *)&f, l);
    }
}
void wifi_start(void) {
    wifi_init_config_t c = WIFI_INIT_CONFIG_DEFAULT();
    int n = p_get("ssid", ssid, 32), m = p_get("pass", pass, 64);
    char one;
    ssid[n < 0 ? 0 : n] = pass[m < 0 ? 0 : m] = 0;
    known = p_get("wok", &one, 1) == 1;
    net_setup = !ssid[0];
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    sta = esp_netif_create_default_wifi_sta();
    esp_netif_set_hostname(sta, "dsp-control");
    ESP_ERROR_CHECK(esp_wifi_init(&c));
    ESP_ERROR_CHECK(esp_wifi_set_storage(WIFI_STORAGE_RAM));
    esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, event, NULL);
    esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, event, NULL);
    if (net_setup) {
        esp_netif_create_default_wifi_ap();
        wifi_config_t a = {.ap = {.ssid = "DSP control", .channel = 1, .authmode = WIFI_AUTH_OPEN, .max_connection = 3}};
        ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_APSTA));
        ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_AP, &a));
        ESP_ERROR_CHECK(esp_wifi_start());
        xTaskCreate(dns, "dns", 3072, NULL, 3, NULL);
        return;
    }
    wifi_config_t s = {.sta = {.threshold.authmode = pass[0] ? WIFI_AUTH_WPA_PSK : WIFI_AUTH_OPEN, .pmf_cfg.capable = true, .scan_method = WIFI_ALL_CHANNEL_SCAN, .sort_method = WIFI_CONNECT_AP_BY_SIGNAL, .sae_pwe_h2e = WPA3_SAE_PWE_BOTH}};
    memcpy(s.sta.ssid, ssid, strlen(ssid));
    memcpy(s.sta.password, pass, strlen(pass));
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &s));
    ESP_ERROR_CHECK(esp_wifi_start());
    esp_wifi_set_ps(WIFI_PS_NONE); /* sleeping between messages would make each of them wait */
}
void wifi_watch(void) { /* once a second */
    if (net_setup || known || linked || p_ms() < FIRST) return;
    bad("the network chosen did not answer. Choose it again");
    wifi_forget();
    device_restart();
}
void wifi_forget(void) {
    p_put("ssid", NULL, 0);
    p_put("pass", NULL, 0);
    p_put("wok", NULL, 0);
}
const char *p_wifi(const char *s, const char *p) {
    p_put("wok", NULL, 0);
    p_put("pass", p, strlen(p));
    if (!p_put("ssid", s, strlen(s))) return "It could not be kept.";
    device_restart();
    return NULL;
}
int p_scan(char *j, int max) {
    static char last[1900] = "[]";
    static int64_t when = -20000;
    if (p_ms() - when > 8000 && esp_wifi_scan_start(NULL, true) == ESP_OK) {
        uint16_t n = 20;
        wifi_ap_record_t *r = calloc(n, sizeof *r);
        cJSON *a = cJSON_CreateArray(), *e;
        if (r && a && esp_wifi_scan_get_ap_records(&n, r) == ESP_OK) for (int i = 0; i < n; i++) {
            bool had = !r[i].ssid[0];
            cJSON_ArrayForEach(e, a) had |= !strcmp(e->valuestring, (char *)r[i].ssid);
            if (!had) cJSON_AddItemToArray(a, cJSON_CreateString((char *)r[i].ssid));
        }
        char *t = cJSON_PrintUnformatted(a);
        if (t && strlen(t) < sizeof last) strcpy(last, t);
        cJSON_free(t);
        cJSON_Delete(a);
        free(r);
        when = p_ms();
    }
    return snprintf(j, max, "%s", last);
}
void p_device(char *j, int max) {
    wifi_ap_record_t a;
    cJSON *s = cJSON_CreateString(ssid);
    char *t = cJSON_PrintUnformatted(s);
    snprintf(j, max, "\"fw\": \"%s\", \"ssid\": %s, \"ip\": \"%s\", \"rssi\": %d", VERSION, t ? t : "\"\"", ip, linked && esp_wifi_sta_get_ap_info(&a) == ESP_OK ? a.rssi : 0);
    cJSON_free(t);
    cJSON_Delete(s);
}
