#include "c37118_framing.h"

#include <string.h>

#include "c37118_constants.h"

void c37118_framer_reset(c37118_framer_t *fr)
{
    fr->len = 0;
}

bool c37118_framer_feed(c37118_framer_t *fr, const uint8_t *data, size_t len)
{
    if (fr->len + len > C37118_FRAME_BUFSZ) {
        return false; /* would overflow -- caller should reset/resync */
    }
    memcpy(fr->buf + fr->len, data, len);
    fr->len += len;
    return true;
}

static void drop_front(c37118_framer_t *fr, size_t n)
{
    memmove(fr->buf, fr->buf + n, fr->len - n);
    fr->len -= n;
}

size_t c37118_framer_pop(c37118_framer_t *fr, uint8_t *out, size_t out_cap)
{
    for (;;) {
        if (fr->len < 4) {
            return 0; /* need SYNC + FRAMESIZE before we know the length */
        }
        if (fr->buf[0] != C37118_SYNC_BYTE) {
            drop_front(fr, 1); /* lost alignment -- hunt for the next 0xAA */
            continue;
        }
        size_t framesize = ((size_t)fr->buf[2] << 8) | fr->buf[3];
        if (framesize < 4 || framesize > C37118_FRAME_BUFSZ) {
            drop_front(fr, 1);
            continue;
        }
        if (fr->len < framesize) {
            return 0; /* frame not fully arrived yet */
        }
        if (framesize > out_cap) {
            /* Caller's buffer is too small; skip this frame to stay live. */
            drop_front(fr, framesize);
            continue;
        }
        memcpy(out, fr->buf, framesize);
        drop_front(fr, framesize);
        return framesize;
    }
}
