/* Embedded HTTP + WebSocket server. Serves the (flash-embedded) phasor UI and
 * pushes decoded measurements to browsers as JSON. On the desktop these were
 * two separate services; on the ESP32 they merge into this one module. */
#ifndef WEB_SERVER_H
#define WEB_SERVER_H

#include "esp_err.h"

#include "c37118_frames.h"

esp_err_t web_server_start(void);

/* Push callbacks -- wire these to the PMU client's on_config / on_data. */
void web_server_publish_config(const c37118_config_t *cfg);
void web_server_publish_data(const c37118_config_t *cfg, const c37118_data_t *data);

#endif /* WEB_SERVER_H */
