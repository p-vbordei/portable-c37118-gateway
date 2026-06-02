/* Stream framer -- C port of c37118/framing.py.
 *
 * Feed it whatever the TCP socket hands you; pop complete frames out. Uses a
 * single fixed buffer (no malloc). Re-synchronises on the 0xAA SYNC marker if
 * the byte stream ever slips out of alignment. */
#ifndef C37118_FRAMING_H
#define C37118_FRAMING_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define C37118_FRAME_BUFSZ 2048

typedef struct {
    uint8_t buf[C37118_FRAME_BUFSZ];
    size_t len;
} c37118_framer_t;

void c37118_framer_reset(c37118_framer_t *fr);

/* Append received bytes. Returns false (and drops the data) on overflow, which
 * only happens if a frame larger than the buffer is claimed -- a sign of a bad
 * stream rather than normal operation. */
bool c37118_framer_feed(c37118_framer_t *fr, const uint8_t *data, size_t len);

/* Copy the next complete frame into `out` and return its length, or 0 if no
 * whole frame is buffered yet. */
size_t c37118_framer_pop(c37118_framer_t *fr, uint8_t *out, size_t out_cap);

#endif /* C37118_FRAMING_H */
