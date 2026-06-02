"""Parse IEEE C37.118.2 wire bytes into frame dataclasses.

This module is the heart of the gateway and the piece destined for the ESP32.
It contains no I/O: you hand it a complete frame (bytes) and, for data frames,
the previously decoded configuration, and it gives you typed values back.

The config-before-data dependency is explicit in the signatures: you simply
cannot call :func:`decode_data` without a :class:`ConfigFrame`, because the
config is what tells you how many phasors there are and how each is encoded.
"""

from __future__ import annotations

import math
import struct

from . import constants
from .frames import ConfigFrame, DataFrame, PMUConfig, PMUData, Phasor


class DecodeError(ValueError):
    """Raised when bytes do not form a valid frame of the expected type."""


# --------------------------------------------------------------------------
# Header helpers
# --------------------------------------------------------------------------
def _read_header(frame: bytes) -> tuple[int, int, int]:
    """Return (idcode, soc, fracsec_raw) from the common header."""
    if len(frame) < 14:
        raise DecodeError("frame too short for a header")
    idcode, soc, fracsec = struct.unpack(">HII", frame[4:14])
    return idcode, soc, fracsec


def fracsec_seconds(fracsec_raw: int, time_base: int) -> float:
    """Convert a raw FRACSEC word into a fraction of a second (0.0 .. 1.0)."""
    return (fracsec_raw & constants.FRACSEC_MASK) / time_base


def frame_timestamp(soc: int, fracsec_raw: int, time_base: int) -> float:
    """Full UNIX timestamp with sub-second precision."""
    return soc + fracsec_seconds(fracsec_raw, time_base)


# --------------------------------------------------------------------------
# Command frame
# --------------------------------------------------------------------------
def decode_command(frame: bytes) -> tuple[int, int]:
    """Return (idcode, command_code) from a COMMAND frame."""
    idcode, _soc, _frac = _read_header(frame)
    command = struct.unpack(">H", frame[14:16])[0]
    return idcode, command


# --------------------------------------------------------------------------
# Configuration frame (CFG-1 and CFG-2 share this layout)
# --------------------------------------------------------------------------
def _decode_pmu_config(frame: bytes, offset: int) -> tuple[PMUConfig, int]:
    station = frame[offset:offset + 16].decode("ascii", "replace").strip()
    offset += 16
    idcode = struct.unpack(">H", frame[offset:offset + 2])[0]
    offset += 2
    fmt = struct.unpack(">H", frame[offset:offset + 2])[0]
    offset += 2
    phnmr, annmr, dgnmr = struct.unpack(">HHH", frame[offset:offset + 6])
    offset += 6

    total_names = phnmr + annmr + 16 * dgnmr
    names: list[str] = []
    for _ in range(total_names):
        names.append(frame[offset:offset + 16].decode("ascii", "replace").strip())
        offset += 16
    phasor_names = names[:phnmr]
    analog_names = names[phnmr:phnmr + annmr]
    digital_names = names[phnmr + annmr:]

    def read_units(count: int) -> list[int]:
        nonlocal offset
        units = list(struct.unpack(">" + "I" * count, frame[offset:offset + 4 * count]))
        offset += 4 * count
        return units

    phunits = read_units(phnmr)
    anunits = read_units(annmr)
    digunits = read_units(dgnmr)

    fnom_word = struct.unpack(">H", frame[offset:offset + 2])[0]
    offset += 2
    cfgcnt = struct.unpack(">H", frame[offset:offset + 2])[0]
    offset += 2

    pmu = PMUConfig(
        station=station,
        idcode=idcode,
        fmt_freq_float=bool(fmt & constants.FORMAT_FREQ_FLOAT),
        fmt_analog_float=bool(fmt & constants.FORMAT_ANALOG_FLOAT),
        fmt_phasor_float=bool(fmt & constants.FORMAT_PHASOR_FLOAT),
        fmt_phasor_polar=bool(fmt & constants.FORMAT_PHASOR_POLAR),
        phasor_names=phasor_names,
        analog_names=analog_names,
        digital_names=digital_names,
        phunits=phunits,
        anunits=anunits,
        digunits=digunits,
        fnom_hz=50 if (fnom_word & constants.FNOM_50HZ) else 60,
        cfgcnt=cfgcnt,
    )
    return pmu, offset


def decode_config2(frame: bytes) -> ConfigFrame:
    """Parse a CFG-2 frame into a :class:`ConfigFrame`."""
    idcode, soc, fracsec = _read_header(frame)
    offset = 14
    time_base = struct.unpack(">I", frame[offset:offset + 4])[0] & constants.TIME_BASE_MASK
    offset += 4
    num_pmu = struct.unpack(">H", frame[offset:offset + 2])[0]
    offset += 2

    pmus: list[PMUConfig] = []
    for _ in range(num_pmu):
        pmu, offset = _decode_pmu_config(frame, offset)
        pmus.append(pmu)

    data_rate = struct.unpack(">h", frame[offset:offset + 2])[0]
    return ConfigFrame(idcode, soc, fracsec, time_base, pmus, data_rate)


# --------------------------------------------------------------------------
# Data frame
# --------------------------------------------------------------------------
def _decode_phasor(frame: bytes, offset: int, pmu: PMUConfig, index: int) -> tuple[Phasor, int]:
    if pmu.fmt_phasor_float:
        first, second = struct.unpack(">ff", frame[offset:offset + 8])
        offset += 8
        if pmu.fmt_phasor_polar:
            magnitude, angle = first, second
            real, imag = magnitude * math.cos(angle), magnitude * math.sin(angle)
        else:
            real, imag = first, second
            magnitude, angle = math.hypot(real, imag), math.atan2(imag, real)
        return Phasor(magnitude, angle, real, imag), offset

    # Integer format -- reverse the PHUNIT scaling done by the encoder.
    scale = pmu.phunits[index] & constants.TIME_BASE_MASK
    if pmu.fmt_phasor_polar:
        raw_mag, raw_ang = struct.unpack(">Hh", frame[offset:offset + 4])
        offset += 4
        magnitude = raw_mag * scale * 1e-5
        angle = raw_ang * 1e-4
        real, imag = magnitude * math.cos(angle), magnitude * math.sin(angle)
    else:
        raw_re, raw_im = struct.unpack(">hh", frame[offset:offset + 4])
        offset += 4
        real = raw_re * scale * 1e-5
        imag = raw_im * scale * 1e-5
        magnitude, angle = math.hypot(real, imag), math.atan2(imag, real)
    return Phasor(magnitude, angle, real, imag), offset


def _decode_freq(frame: bytes, offset: int, pmu: PMUConfig) -> tuple[float, int]:
    if pmu.fmt_freq_float:
        value = struct.unpack(">f", frame[offset:offset + 4])[0]
        return value, offset + 4
    raw = struct.unpack(">h", frame[offset:offset + 2])[0]
    return pmu.fnom_hz + raw / 1000.0, offset + 2


def _decode_rocof(frame: bytes, offset: int, pmu: PMUConfig) -> tuple[float, int]:
    if pmu.fmt_freq_float:
        value = struct.unpack(">f", frame[offset:offset + 4])[0]
        return value, offset + 4
    raw = struct.unpack(">h", frame[offset:offset + 2])[0]
    return raw / 100.0, offset + 2


def _decode_pmu_data(frame: bytes, offset: int, pmu: PMUConfig) -> tuple[PMUData, int]:
    stat = struct.unpack(">H", frame[offset:offset + 2])[0]
    offset += 2

    phasors: list[Phasor] = []
    for index in range(pmu.phnmr):
        phasor, offset = _decode_phasor(frame, offset, pmu, index)
        phasors.append(phasor)

    freq, offset = _decode_freq(frame, offset, pmu)
    rocof, offset = _decode_rocof(frame, offset, pmu)

    analogs: list[float] = []
    for _ in range(pmu.annmr):
        if pmu.fmt_analog_float:
            value = struct.unpack(">f", frame[offset:offset + 4])[0]
            offset += 4
        else:
            value = struct.unpack(">h", frame[offset:offset + 2])[0]
            offset += 2
        analogs.append(value)

    digitals: list[int] = []
    for _ in range(pmu.dgnmr):
        digitals.append(struct.unpack(">H", frame[offset:offset + 2])[0])
        offset += 2

    return PMUData(stat, phasors, freq, rocof, analogs, digitals), offset


def decode_data(frame: bytes, cfg: ConfigFrame) -> DataFrame:
    """Parse a DATA frame. ``cfg`` supplies the layout for every PMU."""
    idcode, soc, fracsec = _read_header(frame)
    offset = 14
    pmus: list[PMUData] = []
    for pmu_cfg in cfg.pmus:
        pmu_data, offset = _decode_pmu_data(frame, offset, pmu_cfg)
        pmus.append(pmu_data)
    return DataFrame(idcode, soc, fracsec, pmus)
