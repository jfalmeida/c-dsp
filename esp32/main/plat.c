/* What core.h asks of the machine, on the ESP32: memory without power, cryptography, new versions, the button, and the start */
#include "core.h"
#include "device.h"
#include "driver/gpio.h"
#include "esp_app_desc.h"
#include "esp_app_format.h"
#include "esp_crt_bundle.h"
#include "esp_log.h"
#include "esp_ota_ops.h"
#include "esp_pthread.h"
#include "esp_random.h"
#include "esp_system.h"
#include "esp_task_wdt.h"
#include "esp_timer.h"
#include "esp_tls.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "mbedtls/pkcs5.h"
#include "mbedtls/sha1.h"
#include "nvs.h"
#include "nvs_flash.h"
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdarg.h>
#include <string.h>
#include <unistd.h>

#define BUTTON GPIO_NUM_0  /* BOOT, on the board */
#define HOLD 10000         /* ms it has to be held to forget the network and the password */
#define PROVE 60000        /* ms on the network until a new version is taken as good */
#define GIVE_UP 300000     /* ms without it until the version before comes back */

static nvs_handle_t kv;
static volatile int64_t restart;

int64_t p_ms(void) { return esp_timer_get_time() / 1000; }
void p_random(void *b, int n) { esp_fill_random(b, n); }
void p_log(const char *f, ...) {
    char s[160];
    va_list v;
    va_start(v, f);
    vsnprintf(s, sizeof s, f, v);
    va_end(v);
    ESP_LOGI("dsp", "%s", s);
}
void p_alive(void) {
    static __thread bool in;
    if (!in) in = esp_task_wdt_add(NULL) == ESP_OK;
    if (in) esp_task_wdt_reset();
}
int p_get(const char *k, void *b, int max) {
    size_t n = max;
    return nvs_get_blob(kv, k, b, &n) == ESP_OK ? (int)n : -1;
}
bool p_put(const char *k, const void *b, int n) {
    esp_err_t e = n ? nvs_set_blob(kv, k, b, n) : nvs_erase_key(kv, k);
    if (!n && e == ESP_ERR_NVS_NOT_FOUND) return true;
    return e == ESP_OK && nvs_commit(kv) == ESP_OK;
}
void p_sha1(const void *b, int n, u8 *o) { mbedtls_sha1(b, n, o); }
void p_derive(const char *pw, const char *salt, u8 *o) {
    mbedtls_pkcs5_pbkdf2_hmac_ext(MBEDTLS_MD_SHA256, (const u8 *)pw, strlen(pw), (const u8 *)salt, strlen(salt), 50000, 32, o);
}

struct Tls { esp_tls_t *t; int fd; };
Tls *p_tls_open(const char *host, int port, bool tls) {
    esp_tls_cfg_t c = {.crt_bundle_attach = esp_crt_bundle_attach, .timeout_ms = 10000, .is_plain_tcp = !tls};
    Tls *t = wifi_linked() ? calloc(1, sizeof *t) : NULL;
    if (!t) return NULL;
    t->t = esp_tls_init();
    if (!t->t || esp_tls_conn_new_sync(host, strlen(host), port, &c, t->t) != 1 || esp_tls_get_conn_sockfd(t->t, &t->fd) != ESP_OK) { p_tls_close(t); return NULL; }
    fcntl(t->fd, F_SETFL, fcntl(t->fd, F_GETFL, 0) | O_NONBLOCK);
    return t;
}
int p_tls_read(Tls *t, void *b, int n) {
    int k = esp_tls_conn_read(t->t, b, n);
    return k > 0 ? k : k == ESP_TLS_ERR_SSL_WANT_READ || k == ESP_TLS_ERR_SSL_WANT_WRITE || (k < 0 && errno == EAGAIN && k == -1) ? 0 : -1;
}
bool p_tls_write(Tls *t, const void *b, int n) {
    int64_t end = p_ms() + 5000;
    for (const u8 *d = b; n;) {
        int k = esp_tls_conn_write(t->t, d, n);
        if (k > 0) { d += k, n -= k; continue; }
        if (k != ESP_TLS_ERR_SSL_WANT_WRITE && k != ESP_TLS_ERR_SSL_WANT_READ) return false;
        if (p_ms() > end) return false;
        vTaskDelay(1);
    }
    return true;
}
int p_tls_fd(Tls *t) { return t->fd; }
void p_tls_close(Tls *t) { if (t->t) esp_tls_conn_destroy(t->t); free(t); }

extern const char page_start[] asm("_binary_index_html_gz_start"), page_end[] asm("_binary_index_html_gz_end");
const char *p_page(int *n, bool *gz) { *n = page_end - page_start, *gz = true; return page_start; }
const char *p_why(void) {
    switch (esp_reset_reason()) {
    case ESP_RST_POWERON: return "power";
    case ESP_RST_SW: return "restarted by itself";
    case ESP_RST_PANIC: return "a fault in the firmware";
    case ESP_RST_INT_WDT: case ESP_RST_TASK_WDT: case ESP_RST_WDT: return "it was stuck";
    case ESP_RST_BROWNOUT: return "the voltage dropped";
    default: return "another reason";
    }
}

/* ---- new versions. The one before stays in the flash, and comes back if the new one does not get to the network */
static esp_ota_handle_t ota;
static const esp_partition_t *part;
const char *p_update(const void *b, int n, bool first) { /* NULL: it goes on */
    if (first) {
        if (ota) esp_ota_abort(ota);
        ota = 0;
        part = esp_ota_get_next_update_partition(NULL);
        if (*(const u8 *)b != ESP_IMAGE_HEADER_MAGIC || !part) return "This is not a firmware file for this device.";
        esp_err_t e = esp_ota_begin(part, OTA_WITH_SEQUENTIAL_WRITES, &ota);
        if (e != ESP_OK) ota = 0;
        if (e == ESP_ERR_OTA_ROLLBACK_INVALID_STATE) return "The version that came in just now is still being checked. Try again in a minute.";
    }
    if (ota && esp_ota_write(ota, b, n) == ESP_OK) return NULL;
    if (ota) esp_ota_abort(ota);
    ota = 0;
    return "It could not be written. Nothing was changed.";
}
const char *p_update_end(void) {
    esp_app_desc_t d;
    esp_ota_handle_t h = ota;
    ota = 0;
    if (!h || esp_ota_end(h) != ESP_OK) return "The file is damaged. Nothing was changed.";
    if (esp_ota_get_partition_description(part, &d) != ESP_OK || strcmp(d.project_name, esp_app_get_description()->project_name)) return "This is the firmware of something else. Nothing was changed.";
    if (esp_ota_set_boot_partition(part) != ESP_OK) return "It could not be started. Nothing was changed.";
    device_restart();
    return NULL;
}
void device_restart(void) { restart = p_ms() + 1500; }

static void care(void) { /* the button, the restart, a version that has to prove itself */
    esp_ota_img_states_t st;
    bool trial = esp_ota_get_state_partition(esp_ota_get_running_partition(), &st) == ESP_OK && st == ESP_OTA_IMG_PENDING_VERIFY;
    int64_t down = 0, good = 0, second = 0;
    bool free = false; /* the button was seen free: one that is stuck, or still held after the restart, forgets nothing */
    for (;;) {
        vTaskDelay(pdMS_TO_TICKS(100));
        int64_t now = p_ms();
        if (gpio_get_level(BUTTON)) down = 0, free = true;
        else if (!free) ;
        else if (!down) down = now;
        else if (now - down > HOLD) {
            wifi_forget();
            p_put("tun", NULL, 0);
            hub_stop();
            esp_restart();
        }
        if (now >= second) second = now + 1000, wifi_watch();
        if (trial) {
            if (!wifi_linked() && !net_setup) good = 0; else if (!good) good = now;
            if (good && now - good > PROVE) trial = false, esp_ota_mark_app_valid_cancel_rollback(), notice("this version stays");
            else if (!good && now > GIVE_UP) { hub_stop(); esp_ota_mark_app_invalid_rollback_and_reboot(); }
        }
        if (restart && now >= restart) { hub_stop(); esp_restart(); }
    }
}
void app_main(void) {
    esp_err_t e = nvs_flash_init();
    if (e == ESP_ERR_NVS_NO_FREE_PAGES || e == ESP_ERR_NVS_NEW_VERSION_FOUND) { nvs_flash_erase(); e = nvs_flash_init(); }
    ESP_ERROR_CHECK(e);
    ESP_ERROR_CHECK(nvs_open("dsp", NVS_READWRITE, &kv));
    gpio_config(&(gpio_config_t){.pin_bit_mask = 1ULL << BUTTON, .mode = GPIO_MODE_INPUT, .pull_up_en = GPIO_PULLUP_ENABLE});
    esp_pthread_cfg_t c = esp_pthread_get_default_config();
    c.stack_size = 12288;
    c.prio = 6;
    esp_pthread_set_cfg(&c);
    trace_start();
    wifi_start();
    if (!net_setup) { hub_start(); esp_pthread_set_cfg(&c); tun_start(); }
    esp_pthread_set_cfg(&c);
    net_start(80);
    care();
}
