"""Encoder/decoder round-trip tests across every wire format.

Strategy: the encoder and decoder are inverses, so ``decode(encode(x)) == x``
(within integer quantisation) validates both at once. We cover float and
integer phasors, polar and rectangular layouts, and float/integer frequency.
"""

import math
import struct
import unittest

from c37118 import constants, decoder, encoder
from c37118.crc import verify_crc
from c37118.frames import ConfigFrame, DataFrame, PMUConfig, PMUData, Phasor
from simulator.grid_model import GridModel, build_demo_config


def _single_phasor_config(*, phasor_float, phasor_polar, freq_float) -> ConfigFrame:
    """A minimal 1-voltage + 1-current PMU config with test-safe scales.

    Scale 1000 means value = raw * 0.01, i.e. 10 mV / 10 mA per integer count --
    fine enough that integer-format quantisation stays well below the tolerances
    asserted below, while raw counts still fit their 16-bit fields.
    """
    voltage_unit = (0 << 24) | 1_000
    current_unit = (constants.PHUNIT_CURRENT_FLAG << 24) | 1_000
    pmu = PMUConfig(
        station="TESTPMU",
        idcode=1,
        fmt_freq_float=freq_float,
        fmt_analog_float=True,
        fmt_phasor_float=phasor_float,
        fmt_phasor_polar=phasor_polar,
        phasor_names=["V1", "I1"],
        analog_names=[],
        digital_names=[],
        phunits=[voltage_unit, current_unit],
        anunits=[],
        digunits=[],
        fnom_hz=50,
        cfgcnt=1,
    )
    return ConfigFrame(idcode=1, soc=1_700_000_000, fracsec_raw=500_000,
                       time_base=constants.DEFAULT_TIME_BASE, pmus=[pmu], data_rate=50)


class ConfigRoundTrip(unittest.TestCase):
    def test_demo_config_roundtrips(self):
        cfg = build_demo_config()
        raw = encoder.encode_config2(cfg)

        self.assertTrue(verify_crc(raw))
        self.assertEqual(decoder.frame_timestamp(0, 0, cfg.time_base), 0)
        # FRAMESIZE field must equal the actual byte length.
        self.assertEqual(struct.unpack(">H", raw[2:4])[0], len(raw))

        decoded = decoder.decode_config2(raw)
        self.assertEqual(decoded.idcode, cfg.idcode)
        self.assertEqual(decoded.data_rate, cfg.data_rate)
        self.assertEqual(len(decoded.pmus), 1)
        pmu = decoded.pmus[0]
        self.assertEqual(pmu.station, "STATION_A")
        self.assertEqual(pmu.phasor_names, ["VA", "VB", "VC", "IA", "IB", "IC"])
        self.assertEqual(pmu.fnom_hz, 50)
        self.assertTrue(pmu.fmt_phasor_float)
        self.assertTrue(pmu.fmt_phasor_polar)
        self.assertFalse(pmu.phasor_is_current(0))  # VA is a voltage
        self.assertTrue(pmu.phasor_is_current(3))   # IA is a current


class DataRoundTrip(unittest.TestCase):
    def _check(self, *, phasor_float, phasor_polar, freq_float, mag_tol, ang_tol):
        cfg = _single_phasor_config(phasor_float=phasor_float,
                                    phasor_polar=phasor_polar,
                                    freq_float=freq_float)
        original = DataFrame(
            idcode=1, soc=1_700_000_000, fracsec_raw=250_000,
            pmus=[PMUData(
                stat=0,
                phasors=[
                    Phasor(230.0, math.radians(15.0), 0, 0),
                    Phasor(12.5, math.radians(-95.0), 0, 0),
                ],
                freq_hz=49.987,
                rocof=-0.21,
            )],
        )
        # Fill in the rect/polar twin the encoder will read for this layout.
        for ph in original.pmus[0].phasors:
            ph.real = ph.magnitude * math.cos(ph.angle_rad)
            ph.imag = ph.magnitude * math.sin(ph.angle_rad)

        raw = encoder.encode_data(cfg, original)
        self.assertTrue(verify_crc(raw))
        self.assertEqual(constants.frame_type_from_sync(raw[1]), constants.FRAME_TYPE_DATA)

        decoded = decoder.decode_data(raw, cfg)
        got = decoded.pmus[0]
        self.assertAlmostEqual(got.freq_hz, 49.987, delta=0.001)
        self.assertAlmostEqual(got.rocof, -0.21, delta=0.01)
        for src, dst in zip(original.pmus[0].phasors, got.phasors):
            self.assertAlmostEqual(src.magnitude, dst.magnitude, delta=mag_tol)
            self.assertAlmostEqual(src.angle_rad, dst.angle_rad, delta=ang_tol)

    def test_float_polar(self):
        self._check(phasor_float=True, phasor_polar=True, freq_float=True,
                    mag_tol=1e-3, ang_tol=1e-6)

    def test_float_rectangular(self):
        self._check(phasor_float=True, phasor_polar=False, freq_float=True,
                    mag_tol=1e-3, ang_tol=1e-6)

    def test_integer_polar(self):
        # 16-bit angle is radians*1e4 => ~1e-4 rad resolution; magnitude is *1.0.
        self._check(phasor_float=False, phasor_polar=True, freq_float=False,
                    mag_tol=1.0, ang_tol=2e-4)

    def test_integer_rectangular(self):
        self._check(phasor_float=False, phasor_polar=False, freq_float=False,
                    mag_tol=1.5, ang_tol=2e-3)


class MultiPmuRoundTrip(unittest.TestCase):
    def test_three_pmus_roundtrip(self):
        cfg = build_demo_config(num_pmus=3)
        self.assertEqual([p.station for p in cfg.pmus],
                         ["STATION_A", "STATION_B", "STATION_C"])

        decoded_cfg = decoder.decode_config2(encoder.encode_config2(cfg))
        self.assertEqual(len(decoded_cfg.pmus), 3)

        model = GridModel(cfg)
        raw = encoder.encode_data(cfg, model.advance(0.02))
        self.assertTrue(verify_crc(raw))
        df = decoder.decode_data(raw, decoded_cfg)
        self.assertEqual(len(df.pmus), 3)
        # Each PMU carries its own 6 phasors; stations have distinct bus angles.
        for pmu in df.pmus:
            self.assertEqual(len(pmu.phasors), 6)
        a_angle = df.pmus[0].phasors[0].angle_rad
        b_angle = df.pmus[1].phasors[0].angle_rad
        self.assertNotAlmostEqual(a_angle, b_angle, places=3)


class CommandRoundTrip(unittest.TestCase):
    def test_command(self):
        raw = encoder.encode_command(7734, constants.CMD_SEND_CFG2)
        self.assertTrue(verify_crc(raw))
        idcode, command = decoder.decode_command(raw)
        self.assertEqual(idcode, 7734)
        self.assertEqual(command, constants.CMD_SEND_CFG2)


class LiveModelRoundTrip(unittest.TestCase):
    def test_simulated_frames_decode_cleanly(self):
        cfg = build_demo_config()
        model = GridModel(cfg)
        for _ in range(10):
            frame = model.advance(0.02)
            raw = encoder.encode_data(cfg, frame)
            self.assertTrue(verify_crc(raw))
            decoded = decoder.decode_data(raw, cfg)
            self.assertEqual(len(decoded.pmus[0].phasors), 6)
            self.assertAlmostEqual(decoded.pmus[0].freq_hz, 50.0, delta=0.1)


if __name__ == "__main__":
    unittest.main()
