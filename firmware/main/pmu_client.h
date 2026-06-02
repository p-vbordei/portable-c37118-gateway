/* On-device C37.118 client: connect to a PMU over TCP, run the handshake, and
 * hand decoded frames to callbacks. The firmware twin of gateway/client.py. */
#ifndef PMU_CLIENT_H
#define PMU_CLIENT_H

#include <stdint.h>

#include "c37118_frames.h"

typedef void (*pmu_on_config_fn)(const c37118_config_t *cfg);
typedef void (*pmu_on_data_fn)(const c37118_config_t *cfg, const c37118_data_t *data);

typedef struct {
    const char *host;
    uint16_t port;
    uint16_t idcode;          /* IDCODE used to address command frames */
    pmu_on_config_fn on_config;
    pmu_on_data_fn on_data;
} pmu_client_cfg_t;

/* FreeRTOS task entry. `arg` must point to a pmu_client_cfg_t that outlives the
 * task. Loops forever, reconnecting after any link error. */
void pmu_client_task(void *arg);

#endif /* PMU_CLIENT_H */
