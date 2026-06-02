#include "json_build.h"

#include <math.h>
#include <stdio.h>
#include <time.h>

#include "c37118_decoder.h"

/* Cursor-style append that never writes past `cap`. */
#define APPEND(...) do { \
    int _n = snprintf(buf + used, used < cap ? cap - used : 0, __VA_ARGS__); \
    if (_n < 0) return 0; \
    used += (size_t)_n; \
} while (0)

size_t json_build_config(char *buf, size_t cap, const c37118_config_t *cfg)
{
    size_t used = 0;
    double reporting_hz = cfg->data_rate > 0 ? (double)cfg->data_rate
                        : cfg->data_rate < 0 ? 1.0 / (double)(-cfg->data_rate) : 0.0;
    APPEND("{\"type\":\"config\",\"time_base\":%u,\"data_rate\":%d,\"reporting_hz\":%.3f,\"pmus\":[",
           cfg->time_base, cfg->data_rate, reporting_hz);
    for (uint16_t i = 0; i < cfg->num_pmu; i++) {
        const c37118_pmu_config_t *p = &cfg->pmus[i];
        APPEND("%s{\"name\":\"%s\",\"idcode\":%u,\"fnom\":%u,\"phasors\":[",
               i ? "," : "", p->station, p->idcode, p->fnom_hz);
        for (uint16_t k = 0; k < p->phnmr; k++) {
            APPEND("%s{\"name\":\"%s\",\"type\":\"%s\"}",
                   k ? "," : "", p->phasor_names[k],
                   p->phasor_is_current[k] ? "I" : "V");
        }
        APPEND("]}");
    }
    APPEND("]}");
    return used < cap ? used : 0;
}

size_t json_build_data(char *buf, size_t cap,
                       const c37118_config_t *cfg, const c37118_data_t *data)
{
    size_t used = 0;
    double frac = c37118_fracsec_seconds(data->fracsec_raw, cfg->time_base);
    double t = (double)data->soc + frac;

    /* ISO-8601 UTC with microseconds, matching the Python contract. */
    time_t secs = (time_t)data->soc;
    struct tm tmv;
    gmtime_r(&secs, &tmv);
    char iso[40];
    int micros = (int)(frac * 1e6 + 0.5);
    snprintf(iso, sizeof iso, "%04d-%02d-%02dT%02d:%02d:%02d.%06d+00:00",
             tmv.tm_year + 1900, tmv.tm_mon + 1, tmv.tm_mday,
             tmv.tm_hour, tmv.tm_min, tmv.tm_sec, micros);

    APPEND("{\"type\":\"data\",\"t\":%.6f,\"t_iso\":\"%s\",\"soc\":%u,\"frac\":%.6f,\"pmus\":[",
           t, iso, data->soc, frac);
    for (uint16_t i = 0; i < data->num_pmu; i++) {
        const c37118_pmu_config_t *pc = &cfg->pmus[i];
        const c37118_pmu_data_t *pd = &data->pmus[i];
        APPEND("%s{\"name\":\"%s\",\"idcode\":%u,\"freq_hz\":%.4f,\"rocof\":%.4f,"
               "\"online\":%s,\"sync\":%s,\"phasors\":[",
               i ? "," : "", pc->station, pc->idcode, pd->freq_hz, pd->rocof,
               pd->data_valid ? "true" : "false", pd->in_sync ? "true" : "false");
        for (uint16_t k = 0; k < pd->num_phasors; k++) {
            double deg = pd->phasors[k].angle_rad * 180.0 / M_PI;
            APPEND("%s{\"name\":\"%s\",\"type\":\"%s\",\"mag\":%.3f,\"angle_deg\":%.3f}",
                   k ? "," : "", pc->phasor_names[k],
                   pc->phasor_is_current[k] ? "I" : "V",
                   pd->phasors[k].magnitude, deg);
        }
        APPEND("]}");
    }
    APPEND("]}");
    return used < cap ? used : 0;
}
