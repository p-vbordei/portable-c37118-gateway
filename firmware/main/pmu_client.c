#include "pmu_client.h"

#include <string.h>

#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "lwip/netdb.h"
#include "lwip/sockets.h"
#include "esp_log.h"

#include "c37118_constants.h"
#include "c37118_crc.h"
#include "c37118_decoder.h"
#include "c37118_framing.h"

static const char *TAG = "pmu_client";

#define RX_CHUNK 1024
#define RECONNECT_DELAY_MS 2000

static int send_command(int sock, uint16_t idcode, uint16_t command)
{
    uint8_t frame[18];
    size_t n = c37118_build_command(frame, sizeof frame, idcode, command);
    return send(sock, frame, n, 0) == (int)n ? 0 : -1;
}

static int connect_to_pmu(const pmu_client_cfg_t *cfg)
{
    char port_str[8];
    snprintf(port_str, sizeof port_str, "%u", cfg->port);
    struct addrinfo hints = { .ai_family = AF_INET, .ai_socktype = SOCK_STREAM };
    struct addrinfo *res = NULL;
    if (getaddrinfo(cfg->host, port_str, &hints, &res) != 0 || res == NULL) {
        ESP_LOGW(TAG, "DNS lookup failed for %s", cfg->host);
        return -1;
    }
    int sock = socket(res->ai_family, res->ai_socktype, res->ai_protocol);
    if (sock < 0) {
        freeaddrinfo(res);
        return -1;
    }
    if (connect(sock, res->ai_addr, res->ai_addrlen) != 0) {
        ESP_LOGW(TAG, "connect to %s:%u failed", cfg->host, cfg->port);
        close(sock);
        freeaddrinfo(res);
        return -1;
    }
    freeaddrinfo(res);
    return sock;
}

/* One connected session: handshake, then parse the stream until it drops. */
static void run_session(int sock, const pmu_client_cfg_t *cfg,
                        c37118_framer_t *framer, c37118_config_t *cfg_out)
{
    bool have_config = false;
    c37118_framer_reset(framer);

    if (send_command(sock, cfg->idcode, C37118_CMD_SEND_CFG2) != 0) {
        return;
    }
    ESP_LOGI(TAG, "requested CFG-2");

    uint8_t rx[RX_CHUNK];
    uint8_t frame[C37118_FRAME_BUFSZ];
    for (;;) {
        int n = recv(sock, rx, sizeof rx, 0);
        if (n <= 0) {
            return; /* closed or error -> caller reconnects */
        }
        if (!c37118_framer_feed(framer, rx, (size_t)n)) {
            c37118_framer_reset(framer); /* overflow -> resync */
            continue;
        }
        size_t flen;
        while ((flen = c37118_framer_pop(framer, frame, sizeof frame)) > 0) {
            if (!c37118_verify_crc(frame, flen)) {
                continue;
            }
            uint8_t type = c37118_frame_type(frame);
            if (type == C37118_FRAME_CFG2 || type == C37118_FRAME_CFG1) {
                if (c37118_decode_config2(frame, flen, cfg_out) == C37118_OK) {
                    have_config = true;
                    if (cfg->on_config) cfg->on_config(cfg_out);
                    send_command(sock, cfg->idcode, C37118_CMD_DATA_ON);
                    ESP_LOGI(TAG, "got CFG-2 (%u PMU); sent DATA ON", cfg_out->num_pmu);
                }
            } else if (type == C37118_FRAME_DATA && have_config) {
                c37118_data_t data;
                if (c37118_decode_data(frame, flen, cfg_out, &data) == C37118_OK) {
                    if (cfg->on_data) cfg->on_data(cfg_out, &data);
                }
            }
        }
    }
}

void pmu_client_task(void *arg)
{
    const pmu_client_cfg_t *cfg = (const pmu_client_cfg_t *)arg;
    static c37118_framer_t framer;   /* static: keep these big buffers off the task stack */
    static c37118_config_t config;

    for (;;) {
        int sock = connect_to_pmu(cfg);
        if (sock >= 0) {
            ESP_LOGI(TAG, "connected to PMU %s:%u", cfg->host, cfg->port);
            run_session(sock, cfg, &framer, &config);
            close(sock);
            ESP_LOGI(TAG, "PMU link closed; reconnecting");
        }
        vTaskDelay(pdMS_TO_TICKS(RECONNECT_DELAY_MS));
    }
}
