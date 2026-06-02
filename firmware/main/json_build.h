/* Serialize decoded frames into the browser JSON contract (mirror of the
 * Python measurements.py). The output schema is identical, so the same
 * webapp/index.html renders data from this firmware or from the Python gateway. */
#ifndef JSON_BUILD_H
#define JSON_BUILD_H

#include <stddef.h>

#include "c37118_frames.h"

/* Write a "config" message. Returns bytes written (excluding NUL), 0 on error. */
size_t json_build_config(char *buf, size_t cap, const c37118_config_t *cfg);

/* Write a "data" message. Returns bytes written (excluding NUL), 0 on error. */
size_t json_build_data(char *buf, size_t cap,
                       const c37118_config_t *cfg, const c37118_data_t *data);

#endif /* JSON_BUILD_H */
