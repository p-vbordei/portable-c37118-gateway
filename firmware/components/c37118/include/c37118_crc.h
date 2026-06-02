/* CRC-CCITT (XMODEM) -- C port of c37118/crc.py. */
#ifndef C37118_CRC_H
#define C37118_CRC_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

uint16_t c37118_crc_ccitt(const uint8_t *data, size_t len);

/* Validate the trailing 2-byte CHK field of a complete frame. */
bool c37118_verify_crc(const uint8_t *frame, size_t len);

#endif /* C37118_CRC_H */
