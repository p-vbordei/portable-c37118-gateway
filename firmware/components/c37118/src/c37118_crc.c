#include "c37118_crc.h"

#include "c37118_bytes.h"

uint16_t c37118_crc_ccitt(const uint8_t *data, size_t len)
{
    uint16_t crc = 0xFFFF;
    for (size_t i = 0; i < len; i++) {
        crc ^= (uint16_t)data[i] << 8;
        for (int bit = 0; bit < 8; bit++) {
            if (crc & 0x8000) {
                crc = (uint16_t)((crc << 1) ^ 0x1021);
            } else {
                crc = (uint16_t)(crc << 1);
            }
        }
    }
    return crc;
}

bool c37118_verify_crc(const uint8_t *frame, size_t len)
{
    if (len < 4) {
        return false;
    }
    uint16_t expected = c37118_rd_u16(frame + len - 2);
    return c37118_crc_ccitt(frame, len - 2) == expected;
}
