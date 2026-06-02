/* Frame decoder + command builder -- C port of c37118/decoder.py.
 *
 * All functions are bounds-checked against the supplied length and return a
 * negative value on malformed input rather than reading past the buffer. */
#ifndef C37118_DECODER_H
#define C37118_DECODER_H

#include <stddef.h>
#include <stdint.h>

#include "c37118_frames.h"

#define C37118_OK 0
#define C37118_ERR_TRUNCATED (-1)
#define C37118_ERR_TOO_MANY (-2)
#define C37118_ERR_TYPE (-3)

/* Frame-type field from a complete frame's SYNC word. */
uint8_t c37118_frame_type(const uint8_t *frame);

/* Sub-second fraction (0..1) and full timestamp from a header. */
double c37118_fracsec_seconds(uint32_t fracsec_raw, uint32_t time_base);
double c37118_frame_timestamp(uint32_t soc, uint32_t fracsec_raw, uint32_t time_base);

/* Decode a CFG-2 frame. Returns C37118_OK or a negative error code. */
int c37118_decode_config2(const uint8_t *frame, size_t len, c37118_config_t *out);

/* Decode a DATA frame using a previously decoded configuration. */
int c37118_decode_data(const uint8_t *frame, size_t len,
                       const c37118_config_t *cfg, c37118_data_t *out);

/* Build a COMMAND frame into `buf`. Returns the byte length, or 0 if `cap`
 * is too small. */
size_t c37118_build_command(uint8_t *buf, size_t cap, uint16_t idcode, uint16_t command);

#endif /* C37118_DECODER_H */
