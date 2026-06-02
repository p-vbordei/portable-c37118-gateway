#include "web_server.h"

#include <string.h>

#include "esp_http_server.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"

#include "json_build.h"

static const char *TAG = "web_server";

/* webapp/index.html is embedded into flash at build time (see CMakeLists.txt),
 * so the firmware serves the exact same UI as the desktop web service. */
extern const uint8_t index_html_start[] asm("_binary_index_html_start");
extern const uint8_t index_html_end[] asm("_binary_index_html_end");

#define MAX_WS_CLIENTS 4
#define JSON_BUF_SZ 4096

static httpd_handle_t s_server = NULL;
static int s_clients[MAX_WS_CLIENTS];
static SemaphoreHandle_t s_lock;
static char s_json[JSON_BUF_SZ];
static char s_last_config[JSON_BUF_SZ];
static size_t s_last_config_len = 0;

static void clients_add(int fd)
{
    for (int i = 0; i < MAX_WS_CLIENTS; i++) {
        if (s_clients[i] == fd) return;
    }
    for (int i = 0; i < MAX_WS_CLIENTS; i++) {
        if (s_clients[i] < 0) { s_clients[i] = fd; return; }
    }
}

static void send_text_to(int fd, const char *payload, size_t len)
{
    httpd_ws_frame_t pkt = {
        .type = HTTPD_WS_TYPE_TEXT,
        .payload = (uint8_t *)payload,
        .len = len,
    };
    if (httpd_ws_send_frame_async(s_server, fd, &pkt) != ESP_OK) {
        for (int i = 0; i < MAX_WS_CLIENTS; i++) {
            if (s_clients[i] == fd) s_clients[i] = -1; /* drop dead client */
        }
    }
}

/* GET / -> the single-page UI */
static esp_err_t root_get(httpd_req_t *req)
{
    httpd_resp_set_type(req, "text/html");
    return httpd_resp_send(req, (const char *)index_html_start,
                           index_html_end - index_html_start);
}

/* GET /ws -> WebSocket upgrade + registration */
static esp_err_t ws_get(httpd_req_t *req)
{
    if (req->method == HTTP_GET) {
        /* Opening handshake completed by the framework; register the client. */
        int fd = httpd_req_to_sockfd(req);
        xSemaphoreTake(s_lock, portMAX_DELAY);
        clients_add(fd);
        if (s_last_config_len) {
            send_text_to(fd, s_last_config, s_last_config_len);
        }
        xSemaphoreGive(s_lock);
        ESP_LOGI(TAG, "browser connected (fd=%d)", fd);
        return ESP_OK;
    }
    /* We only push; inbound frames are read and ignored. */
    httpd_ws_frame_t pkt = { .type = HTTPD_WS_TYPE_TEXT };
    return httpd_ws_recv_frame(req, &pkt, 0);
}

static void broadcast(const char *payload, size_t len)
{
    xSemaphoreTake(s_lock, portMAX_DELAY);
    for (int i = 0; i < MAX_WS_CLIENTS; i++) {
        if (s_clients[i] >= 0) {
            send_text_to(s_clients[i], payload, len);
        }
    }
    xSemaphoreGive(s_lock);
}

void web_server_publish_config(const c37118_config_t *cfg)
{
    xSemaphoreTake(s_lock, portMAX_DELAY);
    s_last_config_len = json_build_config(s_last_config, sizeof s_last_config, cfg);
    size_t len = s_last_config_len;
    if (len) {
        for (int i = 0; i < MAX_WS_CLIENTS; i++) {
            if (s_clients[i] >= 0) send_text_to(s_clients[i], s_last_config, len);
        }
    }
    xSemaphoreGive(s_lock);
}

void web_server_publish_data(const c37118_config_t *cfg, const c37118_data_t *data)
{
    size_t len = json_build_data(s_json, sizeof s_json, cfg, data);
    if (len) {
        broadcast(s_json, len);
    }
}

esp_err_t web_server_start(void)
{
    for (int i = 0; i < MAX_WS_CLIENTS; i++) s_clients[i] = -1;
    s_lock = xSemaphoreCreateMutex();

    httpd_config_t config = HTTPD_DEFAULT_CONFIG();
    config.max_open_sockets = MAX_WS_CLIENTS + 2;
    if (httpd_start(&s_server, &config) != ESP_OK) {
        return ESP_FAIL;
    }

    httpd_uri_t root = { .uri = "/", .method = HTTP_GET, .handler = root_get };
    httpd_uri_t ws = {
        .uri = "/ws", .method = HTTP_GET, .handler = ws_get,
        .is_websocket = true,
    };
    httpd_register_uri_handler(s_server, &root);
    httpd_register_uri_handler(s_server, &ws);
    ESP_LOGI(TAG, "HTTP + WebSocket server started");
    return ESP_OK;
}
