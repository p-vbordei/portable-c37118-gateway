"""Serialize frame dataclasses into IEEE C37.118.2 wire bytes.

Used by the simulator (to emit CFG-2 and DATA frames) and by the gateway (to
emit COMMAND frames). The decoder is the exact inverse of everything here, which
is what makes the round-trip property test meaningful.

Frequency / ROCOF scaling convention (documented so it is unambiguous):
  * integer FREQ  = deviation from nominal, in mHz        (int16)
  * float   FREQ  = actual frequency, in Hz               (float32)
  * integer DFREQ = rate of change of frequency * 100     (int16, i.e. Hz/s/100)
  * float   DFREQ = rate of change of frequency, in Hz/s  (float32)
This matches the most common field convention; the decoder reverses it exactly.
"""

from __future__ import annotations

import struct

from . import constants
from .crc import append_crc
from .frames import ConfigFrame, DataFrame, PMUConfig, PMUData, Phasor


def _finalize(frame_type: int, idcode: int, soc: int, fracsec_raw: int,
              payload: bytes) -> bytes:
    """Wrap a payload in the common header + framesize + CRC."""
    sync = bytes([constants.SYNC_BYTE, constants.sync_second_byte(frame_type)])
    # IDCODE (H), SOC (I), FRACSEC (I) -- the part of the header after framesize.
    body = struct.pack(">HII", idcode, soc & 0xFFFFFFFF, fracsec_raw & 0xFFFFFFFF) + payload
    framesize = 2 + 2 + len(body) + 2  # sync + framesize field + body + CRC
    frame_without_crc = sync + struct.pack(">H", framesize) + body
    return append_crc(frame_without_crc)


def _fixed_str(text: str, width: int) -> bytes:
    """ASCII, space-padded (or truncated) to a fixed width -- the CHNAM/STN rule."""
    raw = text.encode("ascii", "replace")[:width]
    return raw + b" " * (width - len(raw))


# --------------------------------------------------------------------------
# Command frame
# --------------------------------------------------------------------------
def encode_command(idcode: int, command: int, soc: int = 0, fracsec_raw: int = 0) -> bytes:
    """Build a COMMAND frame (CMD is a single 16-bit code)."""
    return _finalize(constants.FRAME_TYPE_CMD, idcode, soc, fracsec_raw,
                     struct.pack(">H", command))


# --------------------------------------------------------------------------
# Configuration frame (CFG-2)
# --------------------------------------------------------------------------
def _format_word(pmu: PMUConfig) -> int:
    word = 0
    if pmu.fmt_freq_float:
        word |= constants.FORMAT_FREQ_FLOAT
    if pmu.fmt_analog_float:
        word |= constants.FORMAT_ANALOG_FLOAT
    if pmu.fmt_phasor_float:
        word |= constants.FORMAT_PHASOR_FLOAT
    if pmu.fmt_phasor_polar:
        word |= constants.FORMAT_PHASOR_POLAR
    return word


def _encode_pmu_config(pmu: PMUConfig) -> bytes:
    out = bytearray()
    out += _fixed_str(pmu.station, 16)
    out += struct.pack(">H", pmu.idcode)
    out += struct.pack(">H", _format_word(pmu))
    out += struct.pack(">HHH", pmu.phnmr, pmu.annmr, pmu.dgnmr)
    for name in pmu.phasor_names:
        out += _fixed_str(name, 16)
    for name in pmu.analog_names:
        out += _fixed_str(name, 16)
    for name in pmu.digital_names:
        out += _fixed_str(name, 16)
    for unit in pmu.phunits:
        out += struct.pack(">I", unit & 0xFFFFFFFF)
    for unit in pmu.anunits:
        out += struct.pack(">I", unit & 0xFFFFFFFF)
    for unit in pmu.digunits:
        out += struct.pack(">I", unit & 0xFFFFFFFF)
    fnom_word = constants.FNOM_50HZ if pmu.fnom_hz == 50 else 0
    out += struct.pack(">H", fnom_word)
    out += struct.pack(">H", pmu.cfgcnt)
    return bytes(out)


def encode_config2(cfg: ConfigFrame) -> bytes:
    """Build a CFG-2 frame from a :class:`ConfigFrame`."""
    payload = bytearray()
    payload += struct.pack(">I", cfg.time_base & 0xFFFFFFFF)
    payload += struct.pack(">H", len(cfg.pmus))
    for pmu in cfg.pmus:
        payload += _encode_pmu_config(pmu)
    payload += struct.pack(">h", cfg.data_rate)  # signed
    return _finalize(constants.FRAME_TYPE_CFG2, cfg.idcode, cfg.soc,
                     cfg.fracsec_raw, bytes(payload))


# --------------------------------------------------------------------------
# Data frame
# --------------------------------------------------------------------------
def _encode_phasor(phasor: Phasor, pmu: PMUConfig, phunit: int) -> bytes:
    if pmu.fmt_phasor_polar:
        first, second = phasor.magnitude, phasor.angle_rad
    else:
        first, second = phasor.real, phasor.imag

    if pmu.fmt_phasor_float:
        return struct.pack(">ff", first, second)

    # Integer format: apply the PHUNIT scale (1e-5 units/count) to magnitudes
    # and real/imag; encode the polar angle as radians * 1e4.
    scale = phunit & constants.TIME_BASE_MASK  # lower 24 bits
    if pmu.fmt_phasor_polar:
        raw_mag = int(round(first * 1e5 / scale)) if scale else 0
        raw_ang = int(round(second * 1e4))
        return struct.pack(">Hh", raw_mag & 0xFFFF, raw_ang)
    raw_re = int(round(first * 1e5 / scale)) if scale else 0
    raw_im = int(round(second * 1e5 / scale)) if scale else 0
    return struct.pack(">hh", raw_re, raw_im)


def _encode_freq(freq_hz: float, pmu: PMUConfig) -> bytes:
    if pmu.fmt_freq_float:
        return struct.pack(">f", freq_hz)
    deviation_mhz = int(round((freq_hz - pmu.fnom_hz) * 1000.0))
    return struct.pack(">h", deviation_mhz)


def _encode_rocof(rocof: float, pmu: PMUConfig) -> bytes:
    if pmu.fmt_freq_float:
        return struct.pack(">f", rocof)
    return struct.pack(">h", int(round(rocof * 100.0)))


def encode_data(cfg: ConfigFrame, frame: DataFrame) -> bytes:
    """Build a DATA frame, using ``cfg`` to know each PMU's wire format."""
    payload = bytearray()
    for pmu_cfg, pmu_data in zip(cfg.pmus, frame.pmus):
        payload += struct.pack(">H", pmu_data.stat & 0xFFFF)
        for index, phasor in enumerate(pmu_data.phasors):
            payload += _encode_phasor(phasor, pmu_cfg, pmu_cfg.phunits[index])
        payload += _encode_freq(pmu_data.freq_hz, pmu_cfg)
        payload += _encode_rocof(pmu_data.rocof, pmu_cfg)
        for index, value in enumerate(pmu_data.analogs):
            if pmu_cfg.fmt_analog_float:
                payload += struct.pack(">f", value)
            else:
                payload += struct.pack(">h", int(round(value)))
        for value in pmu_data.digitals:
            payload += struct.pack(">H", value & 0xFFFF)
    return _finalize(constants.FRAME_TYPE_DATA, frame.idcode, frame.soc,
                     frame.fracsec_raw, bytes(payload))
