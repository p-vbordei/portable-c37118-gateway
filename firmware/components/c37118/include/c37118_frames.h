/* Fixed-capacity, allocation-free frame structs -- C port of c37118/frames.py.
 *
 * Microcontrollers avoid the heap, so everything is statically sized. The
 * limits below are generous for a portable concentrator; raise them if you
 * concentrate very large streams. */
#ifndef C37118_FRAMES_H
#define C37118_FRAMES_H

#include <stdbool.h>
#include <stdint.h>

#define C37118_MAX_PMUS 8
#define C37118_MAX_PHASORS 24
#define C37118_NAME_LEN 16

typedef struct {
    double magnitude;
    double angle_rad;
    double real;
    double imag;
} c37118_phasor_t;

typedef struct {
    char station[C37118_NAME_LEN + 1];
    uint16_t idcode;
    bool fmt_freq_float;
    bool fmt_analog_float;
    bool fmt_phasor_float;
    bool fmt_phasor_polar;
    uint16_t phnmr;
    uint16_t annmr;
    uint16_t dgnmr;
    char phasor_names[C37118_MAX_PHASORS][C37118_NAME_LEN + 1];
    uint32_t phunits[C37118_MAX_PHASORS];
    bool phasor_is_current[C37118_MAX_PHASORS];
    uint16_t fnom_hz; /* 50 or 60 */
    uint16_t cfgcnt;
} c37118_pmu_config_t;

typedef struct {
    uint16_t idcode;
    uint32_t soc;
    uint32_t fracsec_raw;
    uint32_t time_base;
    int16_t data_rate;
    uint16_t num_pmu;
    c37118_pmu_config_t pmus[C37118_MAX_PMUS];
} c37118_config_t;

typedef struct {
    uint16_t stat;
    uint16_t num_phasors;
    c37118_phasor_t phasors[C37118_MAX_PHASORS];
    double freq_hz;
    double rocof;
    bool data_valid;
    bool in_sync;
} c37118_pmu_data_t;

typedef struct {
    uint16_t idcode;
    uint32_t soc;
    uint32_t fracsec_raw;
    uint16_t num_pmu;
    c37118_pmu_data_t pmus[C37118_MAX_PMUS];
} c37118_data_t;

#endif /* C37118_FRAMES_H */
