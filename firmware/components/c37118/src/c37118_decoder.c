#include "c37118_decoder.h"

#include <math.h>
#include <string.h>

#include "c37118_bytes.h"
#include "c37118_constants.h"
#include "c37118_crc.h"

uint8_t c37118_frame_type(const uint8_t *frame)
{
    return c37118_frame_type_from_sync(frame[1]);
}

double c37118_fracsec_seconds(uint32_t fracsec_raw, uint32_t time_base)
{
    return (double)(fracsec_raw & C37118_FRACSEC_MASK) / (double)time_base;
}

double c37118_frame_timestamp(uint32_t soc, uint32_t fracsec_raw, uint32_t time_base)
{
    return (double)soc + c37118_fracsec_seconds(fracsec_raw, time_base);
}

/* Trim trailing spaces from a 16-char fixed field copied into a 17-byte buf. */
static void trim_field(char *s)
{
    for (int k = 15; k >= 0 && s[k] == ' '; k--) {
        s[k] = '\0';
    }
}

#define NEED(n) do { if (off + (size_t)(n) > len) return C37118_ERR_TRUNCATED; } while (0)

int c37118_decode_config2(const uint8_t *f, size_t len, c37118_config_t *out)
{
    size_t off = 0;
    NEED(14);
    out->idcode = c37118_rd_u16(f + 4);
    out->soc = c37118_rd_u32(f + 6);
    out->fracsec_raw = c37118_rd_u32(f + 10);
    off = 14;

    NEED(6);
    out->time_base = c37118_rd_u32(f + off) & C37118_TIME_BASE_MASK;
    off += 4;
    out->num_pmu = c37118_rd_u16(f + off);
    off += 2;
    if (out->num_pmu > C37118_MAX_PMUS) {
        return C37118_ERR_TOO_MANY;
    }

    for (uint16_t pi = 0; pi < out->num_pmu; pi++) {
        c37118_pmu_config_t *p = &out->pmus[pi];

        NEED(16);
        memcpy(p->station, f + off, 16);
        p->station[16] = '\0';
        trim_field(p->station);
        off += 16;

        NEED(10);
        p->idcode = c37118_rd_u16(f + off); off += 2;
        uint16_t fmt = c37118_rd_u16(f + off); off += 2;
        p->fmt_freq_float = (fmt & C37118_FMT_FREQ_FLOAT) != 0;
        p->fmt_analog_float = (fmt & C37118_FMT_ANALOG_FLOAT) != 0;
        p->fmt_phasor_float = (fmt & C37118_FMT_PHASOR_FLOAT) != 0;
        p->fmt_phasor_polar = (fmt & C37118_FMT_PHASOR_POLAR) != 0;
        p->phnmr = c37118_rd_u16(f + off); off += 2;
        p->annmr = c37118_rd_u16(f + off); off += 2;
        p->dgnmr = c37118_rd_u16(f + off); off += 2;
        if (p->phnmr > C37118_MAX_PHASORS) {
            return C37118_ERR_TOO_MANY;
        }

        uint32_t total_names = (uint32_t)p->phnmr + p->annmr + 16u * p->dgnmr;
        for (uint32_t n = 0; n < total_names; n++) {
            NEED(16);
            if (n < p->phnmr) {
                memcpy(p->phasor_names[n], f + off, 16);
                p->phasor_names[n][16] = '\0';
                trim_field(p->phasor_names[n]);
            }
            off += 16;
        }

        for (uint16_t n = 0; n < p->phnmr; n++) {
            NEED(4);
            p->phunits[n] = c37118_rd_u32(f + off);
            p->phasor_is_current[n] =
                ((p->phunits[n] >> 24) & 0xFF) == C37118_PHUNIT_CURRENT_FLAG;
            off += 4;
        }
        NEED(4u * p->annmr); off += 4u * p->annmr; /* analog units: skipped */
        NEED(4u * p->dgnmr); off += 4u * p->dgnmr; /* digital units: skipped */

        NEED(4);
        uint16_t fnom = c37118_rd_u16(f + off); off += 2;
        p->fnom_hz = (fnom & C37118_FNOM_50HZ) ? 50 : 60;
        p->cfgcnt = c37118_rd_u16(f + off); off += 2;
    }

    NEED(2);
    out->data_rate = c37118_rd_i16(f + off);
    return C37118_OK;
}

static int decode_phasor(const uint8_t *f, size_t len, size_t *poff,
                         const c37118_pmu_config_t *p, uint16_t idx,
                         c37118_phasor_t *out)
{
    size_t off = *poff;
    double mag, ang, re, im;

    if (p->fmt_phasor_float) {
        if (off + 8 > len) return C37118_ERR_TRUNCATED;
        double a = c37118_rd_f32(f + off);
        double b = c37118_rd_f32(f + off + 4);
        off += 8;
        if (p->fmt_phasor_polar) {
            mag = a; ang = b; re = mag * cos(ang); im = mag * sin(ang);
        } else {
            re = a; im = b; mag = hypot(re, im); ang = atan2(im, re);
        }
    } else {
        uint32_t scale = p->phunits[idx] & C37118_TIME_BASE_MASK;
        if (off + 4 > len) return C37118_ERR_TRUNCATED;
        if (p->fmt_phasor_polar) {
            uint16_t raw_mag = c37118_rd_u16(f + off);
            int16_t raw_ang = c37118_rd_i16(f + off + 2);
            mag = (double)raw_mag * (double)scale * 1e-5;
            ang = (double)raw_ang * 1e-4;
            re = mag * cos(ang); im = mag * sin(ang);
        } else {
            int16_t raw_re = c37118_rd_i16(f + off);
            int16_t raw_im = c37118_rd_i16(f + off + 2);
            re = (double)raw_re * (double)scale * 1e-5;
            im = (double)raw_im * (double)scale * 1e-5;
            mag = hypot(re, im); ang = atan2(im, re);
        }
        off += 4;
    }

    out->magnitude = mag; out->angle_rad = ang; out->real = re; out->imag = im;
    *poff = off;
    return C37118_OK;
}

static int decode_freq(const uint8_t *f, size_t len, size_t *poff,
                       const c37118_pmu_config_t *p, double *out)
{
    size_t off = *poff;
    if (p->fmt_freq_float) {
        if (off + 4 > len) return C37118_ERR_TRUNCATED;
        *out = c37118_rd_f32(f + off); off += 4;
    } else {
        if (off + 2 > len) return C37118_ERR_TRUNCATED;
        *out = (double)p->fnom_hz + c37118_rd_i16(f + off) / 1000.0; off += 2;
    }
    *poff = off;
    return C37118_OK;
}

static int decode_rocof(const uint8_t *f, size_t len, size_t *poff,
                        const c37118_pmu_config_t *p, double *out)
{
    size_t off = *poff;
    if (p->fmt_freq_float) {
        if (off + 4 > len) return C37118_ERR_TRUNCATED;
        *out = c37118_rd_f32(f + off); off += 4;
    } else {
        if (off + 2 > len) return C37118_ERR_TRUNCATED;
        *out = c37118_rd_i16(f + off) / 100.0; off += 2;
    }
    *poff = off;
    return C37118_OK;
}

int c37118_decode_data(const uint8_t *f, size_t len,
                       const c37118_config_t *cfg, c37118_data_t *out)
{
    if (14 > len) return C37118_ERR_TRUNCATED;
    out->idcode = c37118_rd_u16(f + 4);
    out->soc = c37118_rd_u32(f + 6);
    out->fracsec_raw = c37118_rd_u32(f + 10);
    out->num_pmu = cfg->num_pmu;
    if (cfg->num_pmu > C37118_MAX_PMUS) return C37118_ERR_TOO_MANY;

    size_t off = 14;
    for (uint16_t pi = 0; pi < cfg->num_pmu; pi++) {
        const c37118_pmu_config_t *pc = &cfg->pmus[pi];
        c37118_pmu_data_t *pd = &out->pmus[pi];

        if (off + 2 > len) return C37118_ERR_TRUNCATED;
        pd->stat = c37118_rd_u16(f + off); off += 2;
        pd->data_valid =
            ((pd->stat >> C37118_STAT_DATA_ERROR_SHIFT) & C37118_STAT_DATA_ERROR_MASK) == 0;
        pd->in_sync = ((pd->stat >> C37118_STAT_SYNC_LOST_BIT) & 1) == 0;

        pd->num_phasors = pc->phnmr;
        for (uint16_t k = 0; k < pc->phnmr; k++) {
            int r = decode_phasor(f, len, &off, pc, k, &pd->phasors[k]);
            if (r != C37118_OK) return r;
        }
        if (decode_freq(f, len, &off, pc, &pd->freq_hz) != C37118_OK) return C37118_ERR_TRUNCATED;
        if (decode_rocof(f, len, &off, pc, &pd->rocof) != C37118_OK) return C37118_ERR_TRUNCATED;

        size_t analog_size = pc->fmt_analog_float ? 4 : 2;
        if (off + analog_size * pc->annmr > len) return C37118_ERR_TRUNCATED;
        off += analog_size * pc->annmr;             /* analogs: skipped */
        if (off + 2u * pc->dgnmr > len) return C37118_ERR_TRUNCATED;
        off += 2u * pc->dgnmr;                       /* digitals: skipped */
    }
    return C37118_OK;
}

size_t c37118_build_command(uint8_t *buf, size_t cap, uint16_t idcode, uint16_t command)
{
    const size_t framesize = 18; /* sync2 + size2 + id2 + soc4 + frac4 + cmd2 + crc2 */
    if (cap < framesize) return 0;
    buf[0] = C37118_SYNC_BYTE;
    buf[1] = c37118_sync_second_byte(C37118_FRAME_CMD, C37118_VERSION_2011);
    c37118_wr_u16(buf + 2, (uint16_t)framesize);
    c37118_wr_u16(buf + 4, idcode);
    c37118_wr_u32(buf + 6, 0);   /* SOC -- a real device stamps wall-clock time */
    c37118_wr_u32(buf + 10, 0);  /* FRACSEC */
    c37118_wr_u16(buf + 14, command);
    c37118_wr_u16(buf + 16, c37118_crc_ccitt(buf, framesize - 2));
    return framesize;
}
