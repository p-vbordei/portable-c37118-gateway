/* Big-endian readers. The ESP32 is little-endian, so we never cast a pointer
 * to a multi-byte type -- we assemble each value byte by byte, exactly as the
 * Python struct.unpack(">...") calls do. */
#ifndef C37118_BYTES_H
#define C37118_BYTES_H

#include <stdint.h>
#include <string.h>

static inline uint16_t c37118_rd_u16(const uint8_t *p)
{
    return (uint16_t)(((uint16_t)p[0] << 8) | p[1]);
}

static inline uint32_t c37118_rd_u32(const uint8_t *p)
{
    return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) |
           ((uint32_t)p[2] << 8) | (uint32_t)p[3];
}

static inline int16_t c37118_rd_i16(const uint8_t *p)
{
    return (int16_t)c37118_rd_u16(p);
}

static inline float c37118_rd_f32(const uint8_t *p)
{
    uint32_t bits = c37118_rd_u32(p);
    float value;
    memcpy(&value, &bits, sizeof(value));
    return value;
}

static inline void c37118_wr_u16(uint8_t *p, uint16_t v)
{
    p[0] = (uint8_t)(v >> 8);
    p[1] = (uint8_t)(v & 0xFF);
}

static inline void c37118_wr_u32(uint8_t *p, uint32_t v)
{
    p[0] = (uint8_t)(v >> 24);
    p[1] = (uint8_t)(v >> 16);
    p[2] = (uint8_t)(v >> 8);
    p[3] = (uint8_t)(v & 0xFF);
}

#endif /* C37118_BYTES_H */
