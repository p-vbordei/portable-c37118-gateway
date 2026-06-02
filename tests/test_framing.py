"""FrameReader must reassemble frames from an arbitrarily chopped byte stream."""

import unittest

from c37118 import constants, encoder
from c37118.framing import FrameReader, frame_type_of
from simulator.grid_model import GridModel, build_demo_config


class FramingTests(unittest.TestCase):
    def setUp(self):
        self.cfg = build_demo_config()
        self.config_bytes = encoder.encode_config2(self.cfg)
        model = GridModel(self.cfg)
        self.data_bytes = encoder.encode_data(self.cfg, model.advance(0.02))

    def test_splits_back_to_back_frames(self):
        reader = FrameReader()
        reader.feed(self.config_bytes + self.data_bytes + self.data_bytes)
        frames = list(reader.frames())
        self.assertEqual(len(frames), 3)
        self.assertEqual(frame_type_of(frames[0]), constants.FRAME_TYPE_CFG2)
        self.assertEqual(frame_type_of(frames[1]), constants.FRAME_TYPE_DATA)

    def test_reassembles_byte_by_byte(self):
        # The pathological case: TCP hands us one byte at a time.
        reader = FrameReader()
        produced = []
        for byte in self.config_bytes + self.data_bytes:
            reader.feed(bytes([byte]))
            produced.extend(reader.frames())
        self.assertEqual(len(produced), 2)

    def test_resynchronises_after_garbage(self):
        reader = FrameReader()
        reader.feed(b"\x00\x01\x02" + self.data_bytes)  # leading junk
        frames = list(reader.frames())
        self.assertEqual(len(frames), 1)
        self.assertEqual(frame_type_of(frames[0]), constants.FRAME_TYPE_DATA)


if __name__ == "__main__":
    unittest.main()
