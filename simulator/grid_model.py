"""A tiny synthetic power system that produces believable phasor values.

The point is not electrical fidelity but *liveliness*: a three-phase set of
voltages and currents whose angles drift when the (gently oscillating) system
frequency departs from nominal, so the phasor diagram visibly rotates. This is
physically motivated -- a phasor is defined relative to a reference rotating at
the nominal frequency, so any frequency error makes the whole star precess.

The model can describe several PMUs at once (a real PDC concentrates many). All
PMUs share the system frequency but are given distinct bus angles, load angles,
and voltage levels so each station's diagram looks different.
"""

from __future__ import annotations

import math
import random

from c37118.constants import DEFAULT_TIME_BASE, PHUNIT_CURRENT_FLAG
from c37118.frames import ConfigFrame, DataFrame, PMUConfig, PMUData, Phasor

# Nameplate values for the simulated station.
NOMINAL_HZ = 50
V_PHASE_NOMINAL = 230_000.0 / math.sqrt(3.0)  # line-to-neutral volts (~132.8 kV)
I_NOMINAL = 500.0                              # amps
POWER_FACTOR_ANGLE_DEG = 25.0                  # currents lag voltages

# Frequency wander: a slow ±50 mHz sinusoid so the display is never static.
FREQ_SWING_HZ = 0.05
FREQ_PERIOD_S = 20.0

# Base angles of the three phases (degrees), 120° apart.
_PHASE_ANGLES_DEG = [0.0, -120.0, 120.0]


def build_demo_config(
    idcode: int = 7734,
    data_rate: int = 50,
    phasor_float: bool = True,
    phasor_polar: bool = True,
    freq_float: bool = True,
    num_pmus: int = 1,
) -> ConfigFrame:
    """Construct the CFG-2 frame describing ``num_pmus`` six-phasor stations.

    The format flags are parameters so the same model can drive both the live
    (float/polar) demo and the integer-format paths exercised by the tests.
    """
    voltage_unit = (0 << 24) | 100_000      # kind=voltage, scale 1.0 V/count
    current_unit = (PHUNIT_CURRENT_FLAG << 24) | 1_000  # kind=current, 0.01 A/count

    pmus = []
    for i in range(num_pmus):
        pmus.append(PMUConfig(
            station=f"STATION_{chr(ord('A') + i)}",
            idcode=idcode + i,
            fmt_freq_float=freq_float,
            fmt_analog_float=True,
            fmt_phasor_float=phasor_float,
            fmt_phasor_polar=phasor_polar,
            phasor_names=["VA", "VB", "VC", "IA", "IB", "IC"],
            analog_names=[],
            digital_names=[],
            phunits=[voltage_unit, voltage_unit, voltage_unit,
                     current_unit, current_unit, current_unit],
            anunits=[],
            digunits=[],
            fnom_hz=NOMINAL_HZ,
            cfgcnt=1,
        ))
    return ConfigFrame(
        idcode=idcode,
        soc=0,
        fracsec_raw=0,
        time_base=DEFAULT_TIME_BASE,
        pmus=pmus,
        data_rate=data_rate,
    )


class GridModel:
    """Stateful generator of data frames for a configuration.

    Call :meth:`advance` once per reporting interval; it integrates the phase
    reference so off-nominal frequency makes the phasors rotate over time.
    """

    def __init__(self, cfg: ConfigFrame) -> None:
        self.cfg = cfg
        self._elapsed = 0.0
        self._ref_angle = 0.0  # radians, accumulated phase drift

    def _frequency(self) -> tuple[float, float]:
        omega = 2.0 * math.pi / FREQ_PERIOD_S
        deviation = FREQ_SWING_HZ * math.sin(omega * self._elapsed)
        freq = NOMINAL_HZ + deviation
        rocof = FREQ_SWING_HZ * omega * math.cos(omega * self._elapsed)
        return freq, rocof

    def advance(self, dt: float) -> DataFrame:
        """Advance the model by ``dt`` seconds and return the next data frame."""
        self._elapsed += dt
        freq, rocof = self._frequency()
        # Phase reference precesses at the frequency deviation from nominal.
        self._ref_angle += 2.0 * math.pi * (freq - NOMINAL_HZ) * dt

        pmus: list[PMUData] = []
        for i, _pmu_cfg in enumerate(self.cfg.pmus):
            pmus.append(self._pmu_data(i, freq, rocof))

        return DataFrame(idcode=self.cfg.idcode, soc=0, fracsec_raw=0, pmus=pmus)

    def _pmu_data(self, index: int, freq: float, rocof: float) -> PMUData:
        # Per-station character: a fixed bus-angle offset, a deeper load angle,
        # and a slightly lower voltage as you move down the list. Frequency is a
        # system-wide quantity, so every PMU reports the same value.
        bus_offset_deg = index * 9.0
        load_angle_deg = POWER_FACTOR_ANGLE_DEG + index * 18.0
        v_level = V_PHASE_NOMINAL * (1.0 - 0.015 * index)
        i_level = I_NOMINAL * (1.0 + 0.10 * index)

        phasors: list[Phasor] = []
        for base_deg in _PHASE_ANGLES_DEG:  # voltages
            phasors.append(self._make_phasor(v_level, base_deg + bus_offset_deg, 0.0))
        for base_deg in _PHASE_ANGLES_DEG:  # currents, lagging by the load angle
            phasors.append(self._make_phasor(i_level, base_deg + bus_offset_deg, -load_angle_deg))

        return PMUData(
            stat=0,  # all flags good: valid data, time in sync
            phasors=phasors,
            freq_hz=freq,
            rocof=rocof,
            analogs=[],
            digitals=[],
        )

    def _make_phasor(self, base_mag: float, base_deg: float, extra_deg: float) -> Phasor:
        magnitude = base_mag * (1.0 + random.uniform(-0.004, 0.004))  # ±0.4% jitter
        angle = math.radians(base_deg + extra_deg) + self._ref_angle
        # Normalise to (-pi, pi] so the wire-encoded angle stays in range.
        angle = (angle + math.pi) % (2.0 * math.pi) - math.pi
        return Phasor(
            magnitude=magnitude,
            angle_rad=angle,
            real=magnitude * math.cos(angle),
            imag=magnitude * math.sin(angle),
        )
