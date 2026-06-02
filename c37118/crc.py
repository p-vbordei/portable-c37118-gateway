"""CRC-CCITT (the XMODEM variant) used by IEEE C37.118.2 for the CHK field.

Parameters: polynomial 0x1021, initial value 0xFFFF, no input/output reflection,
no final XOR. The checksum covers every byte of the frame *except* the trailing
two CHK bytes themselves.

This is the same algorithm the ESP32 firmware will run on every received frame,
so it is kept tiny and allocation-free.
"""

import struct


def crc_ccitt(data: bytes) -> int:
    """Return the 16-bit CRC-CCITT of ``data``."""
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = (crc << 1) ^ 0x1021
            else:
                crc = crc << 1
            crc &= 0xFFFF
    return crc


def append_crc(frame_without_crc: bytes) -> bytes:
    """Append the big-endian CRC to a frame that does not yet carry one."""
    return frame_without_crc + struct.pack(">H", crc_ccitt(frame_without_crc))


def verify_crc(frame: bytes) -> bool:
    """Check the trailing CHK field of a complete frame."""
    if len(frame) < 4:
        return False
    expected = struct.unpack(">H", frame[-2:])[0]
    return crc_ccitt(frame[:-2]) == expected
