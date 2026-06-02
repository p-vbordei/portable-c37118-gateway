"""End-to-end through the WebSocket layer: simulator -> gateway -> browser.

A minimal raw WebSocket client stands in for the browser. This covers the
hand-rolled ``gateway.ws`` handshake and frame encoding, which the binary tests
never touch, and proves the JSON actually reaches a socket on the far side.
"""

import asyncio
import base64
import json
import struct
import unittest

from gateway.client import GatewayClient
from gateway.server import Broadcaster
from simulator.pmu_sim import PMUServer


async def _ws_open(host, port):
    reader, writer = await asyncio.open_connection(host, port)
    key = base64.b64encode(b"0123456789abcdef").decode()
    request = (
        f"GET / HTTP/1.1\r\nHost: {host}:{port}\r\n"
        "Upgrade: websocket\r\nConnection: Upgrade\r\n"
        f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n"
    )
    writer.write(request.encode())
    await writer.drain()
    headers = b""
    while b"\r\n\r\n" not in headers:
        chunk = await reader.read(256)
        if not chunk:
            raise ConnectionError("server closed during handshake")
        headers += chunk
    assert b" 101 " in headers, headers
    return reader, writer


async def _ws_read_text(reader):
    head = await reader.readexactly(2)
    length = head[1] & 0x7F  # server frames are never masked
    if length == 126:
        length = struct.unpack(">H", await reader.readexactly(2))[0]
    elif length == 127:
        length = struct.unpack(">Q", await reader.readexactly(8))[0]
    payload = await reader.readexactly(length)
    return payload.decode("utf-8")


async def _ws_close(writer):
    writer.write(bytes([0x88, 0x80, 0, 0, 0, 0]))  # masked, empty close frame
    try:
        await writer.drain()
    except (ConnectionResetError, BrokenPipeError):
        pass
    writer.close()


async def _scenario(timeout=6.0):
    # PMU simulator on an ephemeral port.
    pmu = PMUServer(host="127.0.0.1", port=0, data_rate=100,
                    phasor_float=True, phasor_polar=True)
    pmu_server = await asyncio.start_server(pmu._handle_client, "127.0.0.1", 0)
    pmu_port = pmu_server.sockets[0].getsockname()[1]

    # Gateway: WebSocket publisher + the client that pulls from the simulator.
    broadcaster = Broadcaster()
    ws_server = await asyncio.start_server(broadcaster.handle_ws, "127.0.0.1", 0)
    ws_port = ws_server.sockets[0].getsockname()[1]
    client = GatewayClient("127.0.0.1", pmu_port, pmu_idcode=7734,
                           on_config=broadcaster.on_config,
                           on_data=broadcaster.on_data)
    client_task = asyncio.create_task(client.run())

    reader, writer = await _ws_open("127.0.0.1", ws_port)
    config_msg = None
    data_msgs = []

    async def pump():
        nonlocal config_msg
        while len(data_msgs) < 3 or config_msg is None:
            msg = json.loads(await _ws_read_text(reader))
            if msg["type"] == "config":
                config_msg = msg
            elif msg["type"] == "data":
                data_msgs.append(msg)

    try:
        await asyncio.wait_for(pump(), timeout=timeout)
    finally:
        await _ws_close(writer)
        client_task.cancel()
        try:
            await client_task
        except asyncio.CancelledError:
            pass
        for srv in (pmu_server, ws_server):
            srv.close()
            await srv.wait_closed()
    return config_msg, data_msgs


class WebSocketTests(unittest.TestCase):
    def test_stream_reaches_browser(self):
        config_msg, data_msgs = asyncio.run(_scenario())

        self.assertIsNotNone(config_msg)
        self.assertEqual(config_msg["pmus"][0]["name"], "STATION_A")
        self.assertGreaterEqual(len(data_msgs), 3)

        sample = data_msgs[-1]
        self.assertEqual(sample["type"], "data")
        self.assertEqual(len(sample["pmus"][0]["phasors"]), 6)
        self.assertAlmostEqual(sample["pmus"][0]["freq_hz"], 50.0, delta=0.2)
        self.assertIn("t_iso", sample)


if __name__ == "__main__":
    unittest.main()
