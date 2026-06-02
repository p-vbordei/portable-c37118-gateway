"""Portable IEEE C37.118.2-2011 synchrophasor codec.

This package is the *portable core* of the gateway: pure functions that turn
raw protocol bytes into Python dataclasses and back, with **zero I/O and zero
third-party dependencies**. That constraint is deliberate -- the decoder here is
written so it can later be transliterated almost line-for-line into C for the
ESP32-S3 firmware, without dragging any networking or async machinery along.

Both ends of the system import from here:
  * the simulator uses the ``encoder`` to *produce* valid frames,
  * the gateway uses the ``decoder`` to *consume* them.

Because they share one definition of the wire format, ``decode(encode(x)) == x``
becomes a powerful round-trip test that validates both sides at once.
"""

from . import constants
from .crc import crc_ccitt, verify_crc
from .frames import (
    ConfigFrame,
    DataFrame,
    PMUConfig,
    PMUData,
    Phasor,
)
from . import encoder
from . import decoder
from .measurements import config_to_dict, data_to_dict
from .framing import FrameReader, frame_type_of

__all__ = [
    "constants",
    "crc_ccitt",
    "verify_crc",
    "ConfigFrame",
    "DataFrame",
    "PMUConfig",
    "PMUData",
    "Phasor",
    "encoder",
    "decoder",
    "config_to_dict",
    "data_to_dict",
    "FrameReader",
    "frame_type_of",
]
