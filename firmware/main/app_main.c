/* ESP32-S3 C37.118 gateway -- application entry point.
 *
 * Brings up the network, starts the embedded web/WebSocket server, and launches
 * the PMU client task. The client's decoded frames are pushed straight to
 * connected browsers as JSON, so the device is a self-contained PDC + dashboard.
 */
#include "esp_event.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "nvs_flash.h"
#include "protocol_examples_common.h"  /* example_connect(): Ethernet or Wi-Fi */

#include "pmu_client.h"
#include "web_server.h"

static const char *TAG = "app";

/* Static so it outlives app_main and is safe to share with the client task. */
static pmu_client_cfg_t s_pmu = {
    .host = CONFIG_C37118_PMU_HOST,
    .port = CONFIG_C37118_PMU_PORT,
    .idcode = CONFIG_C37118_PMU_IDCODE,
    .on_config = web_server_publish_config,
    .on_data = web_server_publish_data,
};

void app_main(void)
{
    ESP_ERROR_CHECK(nvs_flash_init());
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());

    /* example_connect() uses the link selected in `idf.py menuconfig`
     * (Ethernet for the RS485/Ethernet adapter, or Wi-Fi for bench testing). */
    ESP_ERROR_CHECK(example_connect());

    ESP_ERROR_CHECK(web_server_start());

    xTaskCreate(pmu_client_task, "pmu_client", 6144, &s_pmu, 5, NULL);
    ESP_LOGI(TAG, "C37.118 gateway running -- browse to the device's IP address");
}
