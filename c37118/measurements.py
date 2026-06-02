"""Project decoded frames into the JSON shape the browser visualization wants.

This is the gateway's "transform into a viewable format" step. It is the single
place that defines the WebSocket message contract, so the front-end and the
back-end agree on exactly one schema.

Two message types are produced:
  * ``config`` -- sent once when the stream is (re)configured: names, units,
    nominal frequency, reporting rate. Lets the UI build its legend.
  * ``data``   -- one per measurement frame: timestamped phasor values.
"""

from __future__ import annotations

from datetime import datetime, timezone
import math

from .decoder import frame_timestamp, fracsec_seconds
from .frames import ConfigFrame, DataFrame


def _iso_utc(timestamp: float) -> str:
    """UNIX seconds -> ISO-8601 string in UTC with microsecond precision."""
    return datetime.fromtimestamp(timestamp, tz=timezone.utc).isoformat()


def config_to_dict(cfg: ConfigFrame) -> dict:
    """Serialize a configuration frame into the ``config`` message."""
    pmus = []
    for pmu in cfg.pmus:
        phasors = [
            {"name": name, "type": "I" if pmu.phasor_is_current(i) else "V"}
            for i, name in enumerate(pmu.phasor_names)
        ]
        pmus.append({
            "name": pmu.station,
            "idcode": pmu.idcode,
            "fnom": pmu.fnom_hz,
            "phasors": phasors,
            "analogs": pmu.analog_names,
        })
    return {
        "type": "config",
        "time_base": cfg.time_base,
        "data_rate": cfg.data_rate,
        "reporting_hz": cfg.reporting_hz,
        "pmus": pmus,
    }


def data_to_dict(cfg: ConfigFrame, frame: DataFrame) -> dict:
    """Serialize a data frame (interpreted via ``cfg``) into the ``data`` message."""
    timestamp = frame_timestamp(frame.soc, frame.fracsec_raw, cfg.time_base)
    pmus = []
    for pmu_cfg, pmu_data in zip(cfg.pmus, frame.pmus):
        phasors = []
        for i, phasor in enumerate(pmu_data.phasors):
            phasors.append({
                "name": pmu_cfg.phasor_names[i],
                "type": "I" if pmu_cfg.phasor_is_current(i) else "V",
                "mag": phasor.magnitude,
                "angle_deg": math.degrees(phasor.angle_rad),
            })
        pmus.append({
            "name": pmu_cfg.station,
            "idcode": pmu_cfg.idcode,
            "freq_hz": pmu_data.freq_hz,
            "rocof": pmu_data.rocof,
            "online": pmu_data.data_valid,
            "sync": pmu_data.in_sync,
            "phasors": phasors,
        })
    return {
        "type": "data",
        "t": timestamp,
        "t_iso": _iso_utc(timestamp),
        "soc": frame.soc,
        "frac": fracsec_seconds(frame.fracsec_raw, cfg.time_base),
        "pmus": pmus,
    }
