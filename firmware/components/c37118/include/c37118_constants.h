/* IEEE C37.118.2-2011 wire constants -- C port of c37118/constants.py.
 *
 * Pure C99, no platform dependencies, so it compiles identically on the host
 * (for tests) and on the ESP32-S3. */
#ifndef C37118_CONSTANTS_H
#define C37118_CONSTANTS_H

#include <stdint.h>

#define C37118_SYNC_BYTE 0xAA

/* Frame types (bits 6-4 of the second SYNC byte) */
#define C37118_FRAME_DATA 0x0
#define C37118_FRAME_HEADER 0x1
#define C37118_FRAME_CFG1 0x2
#define C37118_FRAME_CFG2 0x3
#define C37118_FRAME_CMD 0x4
#define C37118_FRAME_CFG3 0x5

#define C37118_VERSION_2011 2

/* Command codes (CMD field of a command frame) */
#define C37118_CMD_DATA_OFF 0x0001
#define C37118_CMD_DATA_ON 0x0002
#define C37118_CMD_SEND_HDR 0x0003
#define C37118_CMD_SEND_CFG1 0x0004
#define C37118_CMD_SEND_CFG2 0x0005
#define C37118_CMD_SEND_CFG3 0x0006

/* FORMAT word bitmasks (per-PMU, in CFG frames) */
#define C37118_FMT_FREQ_FLOAT 0x0001   /* bit 0 */
#define C37118_FMT_ANALOG_FLOAT 0x0002 /* bit 1 */
#define C37118_FMT_PHASOR_FLOAT 0x0004 /* bit 2 */
#define C37118_FMT_PHASOR_POLAR 0x0008 /* bit 3 */

#define C37118_FNOM_50HZ 0x0001        /* FNOM bit 0: 1 => 50 Hz */
#define C37118_PHUNIT_CURRENT_FLAG 0x01 /* PHUNIT MSB == current */

#define C37118_FRACSEC_MASK 0x00FFFFFFu
#define C37118_TIME_BASE_MASK 0x00FFFFFFu
#define C37118_DEFAULT_TIME_BASE 1000000u

/* STAT word flags (per-PMU, in DATA frames) */
#define C37118_STAT_DATA_ERROR_SHIFT 14
#define C37118_STAT_DATA_ERROR_MASK 0x3
#define C37118_STAT_SYNC_LOST_BIT 13

static inline uint8_t c37118_sync_second_byte(uint8_t frame_type, uint8_t version)
{
    return (uint8_t)(((frame_type & 0x07) << 4) | (version & 0x0F));
}

static inline uint8_t c37118_frame_type_from_sync(uint8_t second_byte)
{
    return (uint8_t)((second_byte >> 4) & 0x07);
}

#endif /* C37118_CONSTANTS_H */
