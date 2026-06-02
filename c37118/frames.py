"""Typed, in-memory representations of the C37.118 frames we handle.

These dataclasses are the boundary between "bytes on the wire" and "values a
program can reason about". The codec (encoder/decoder) is the only code allowed
to know byte offsets; everything else -- simulator, gateway, tests -- works with
these objects.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import constants


@dataclass
class PMUConfig:
    """Per-PMU section of a configuration frame.

    The ``fmt_*`` flags come from the FORMAT word and govern how this PMU's data
    is encoded in every subsequent data frame.
    """

    station: str
    idcode: int
    fmt_freq_float: bool
    fmt_analog_float: bool
    fmt_phasor_float: bool
    fmt_phasor_polar: bool
    phasor_names: list[str]
    analog_names: list[str]
    digital_names: list[str]  # 16 names per digital status word
    phunits: list[int]        # raw PHUNIT words (kind + scale)
    anunits: list[int]
    digunits: list[int]
    fnom_hz: int              # 50 or 60
    cfgcnt: int

    @property
    def phnmr(self) -> int:
        return len(self.phasor_names)

    @property
    def annmr(self) -> int:
        return len(self.analog_names)

    @property
    def dgnmr(self) -> int:
        return len(self.digital_names) // 16

    def phasor_is_current(self, index: int) -> bool:
        """True if the phasor at ``index`` is a current (PHUNIT MSB set)."""
        return ((self.phunits[index] >> 24) & 0xFF) == constants.PHUNIT_CURRENT_FLAG


@dataclass
class ConfigFrame:
    """A CFG-2 configuration frame: the schema for the data stream."""

    idcode: int
    soc: int
    fracsec_raw: int
    time_base: int
    pmus: list[PMUConfig]
    data_rate: int  # >0 => frames per second, <0 => seconds per frame

    @property
    def reporting_hz(self) -> float:
        """Reporting rate as a positive frequency in Hz."""
        if self.data_rate > 0:
            return float(self.data_rate)
        if self.data_rate < 0:
            return 1.0 / float(-self.data_rate)
        return 0.0


@dataclass
class Phasor:
    """A single decoded phasor, available in both polar and rectangular form.

    Whatever representation arrived on the wire, the decoder fills in all four
    numbers so consumers never have to branch on the wire format again.
    """

    magnitude: float
    angle_rad: float
    real: float
    imag: float


@dataclass
class PMUData:
    """Per-PMU section of a data frame."""

    stat: int
    phasors: list[Phasor]
    freq_hz: float
    rocof: float                       # rate of change of frequency, Hz/s
    analogs: list[float] = field(default_factory=list)
    digitals: list[int] = field(default_factory=list)

    @property
    def data_valid(self) -> bool:
        bits = (self.stat >> constants.STAT_DATA_ERROR_SHIFT) & constants.STAT_DATA_ERROR_MASK
        return bits == 0

    @property
    def in_sync(self) -> bool:
        return ((self.stat >> constants.STAT_SYNC_LOST_BIT) & 0x1) == 0


@dataclass
class DataFrame:
    """A data frame: one synchronized measurement set across all PMUs."""

    idcode: int
    soc: int
    fracsec_raw: int
    pmus: list[PMUData]
