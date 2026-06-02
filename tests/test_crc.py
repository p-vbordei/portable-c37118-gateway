"""CRC-CCITT correctness, anchored to a published test vector."""

import unittest

from c37118.crc import crc_ccitt, append_crc, verify_crc


class CrcTests(unittest.TestCase):
    def test_known_vector(self):
        # The canonical CRC-CCITT (XMODEM) check value for the ASCII string
        # "123456789" is 0x29B1. If this passes, the polynomial, seed and bit
        # order all match what C37.118 expects.
        self.assertEqual(crc_ccitt(b"123456789"), 0x29B1)

    def test_empty(self):
        self.assertEqual(crc_ccitt(b""), 0xFFFF)

    def test_append_and_verify_roundtrip(self):
        framed = append_crc(b"\xaa\x32\x00\x06\x00\x07")
        self.assertTrue(verify_crc(framed))

    def test_corruption_is_detected(self):
        framed = bytearray(append_crc(b"hello world"))
        framed[0] ^= 0xFF  # flip a bit in the payload
        self.assertFalse(verify_crc(bytes(framed)))


if __name__ == "__main__":
    unittest.main()
