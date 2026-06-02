"""End-to-end: the real gateway client against the real simulator over TCP.

This exercises the full path the bytes take in production -- command handshake,
framing across the socket, CRC checks, config-then-data decoding -- without the
browser. It is the strongest single test in the suite: if the simulator's
encoder and the gateway's decoder disagree about even one byte offset, the
phasor magnitudes or the handshake will be wrong here.
"""

import asyncio
import unittest

from c37118.measurements import config_to_dict, data_to_dict
from gateway.client import GatewayClient
from simulator.pmu_sim import PMUServer


async def _run_session(timeout=5.0):
    pmu = PMUServer(host="127.0.0.1", port=0, data_rate=100,
                    phasor_float=True, phasor_polar=True)
    server = await asyncio.start_server(pmu._handle_client, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]

    configs, datas = [], []
    done = asyncio.Event()

    async def on_config(cfg):
        configs.append(cfg)

    async def on_data(cfg, frame):
        datas.append((cfg, frame))
        if len(datas) >= 5:
            done.set()

    client = GatewayClient("127.0.0.1", port, pmu_idcode=7734,
                           on_config=on_config, on_data=on_data)
    task = asyncio.create_task(client.run())
    try:
        await asyncio.wait_for(done.wait(), timeout=timeout)
    finally:
        # Cancel the client first so its socket closes; only then close the
        # server, otherwise Server.wait_closed() would block on the still-open
        # connection while the client waits to be cancelled (a deadlock).
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        server.close()
        await server.wait_closed()
    return configs, datas


class IntegrationTests(unittest.TestCase):
    def test_handshake_and_stream(self):
        configs, datas = asyncio.run(_run_session())

        # The handshake produced exactly one config, then data started flowing.
        self.assertGreaterEqual(len(configs), 1)
        self.assertGreaterEqual(len(datas), 5)

        cfg = configs[0]
        self.assertEqual(cfg.pmus[0].station, "STATION_A")
        self.assertEqual(cfg.pmus[0].phasor_names, ["VA", "VB", "VC", "IA", "IB", "IC"])

        # Decoded values are physically sane: ~50 Hz, voltages ~132 kV, 6 phasors.
        _cfg, frame = datas[-1]
        pmu = frame.pmus[0]
        self.assertEqual(len(pmu.phasors), 6)
        self.assertAlmostEqual(pmu.freq_hz, 50.0, delta=0.1)
        self.assertGreater(pmu.phasors[0].magnitude, 100_000)
        self.assertTrue(pmu.data_valid)
        self.assertTrue(pmu.in_sync)

    def test_json_contract_shape(self):
        configs, datas = asyncio.run(_run_session())
        cfg, frame = datas[-1]

        cfg_json = config_to_dict(configs[0])
        self.assertEqual(cfg_json["type"], "config")
        self.assertEqual(cfg_json["pmus"][0]["phasors"][0], {"name": "VA", "type": "V"})

        data_json = data_to_dict(cfg, frame)
        self.assertEqual(data_json["type"], "data")
        self.assertIn("t_iso", data_json)
        self.assertEqual(len(data_json["pmus"][0]["phasors"]), 6)
        first = data_json["pmus"][0]["phasors"][0]
        self.assertEqual(set(first), {"name", "type", "mag", "angle_deg"})


if __name__ == "__main__":
    unittest.main()
