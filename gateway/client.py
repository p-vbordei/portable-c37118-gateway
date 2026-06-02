"""The C37.118 client half of the gateway: connect, handshake, parse, repeat.

The handshake is a tiny state machine:

    connect ─▶ send "SEND CFG-2" ─▶ receive CFG-2 ─▶ send "DATA ON" ─▶ stream
                                         │                               │
                                         └────────── parse data frames ◀─┘

Decoded frames are handed to async callbacks (supplied by the server) rather
than printed or broadcast here -- this module stays purely about the protocol,
which keeps it close to what the firmware will contain. On any connection error
it waits and reconnects, because field links drop.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable

from c37118 import constants, encoder
from c37118.crc import verify_crc
from c37118.decoder import decode_config2, decode_data
from c37118.framing import FrameReader, frame_type_of
from c37118.frames import ConfigFrame, DataFrame

ConfigCallback = Callable[[ConfigFrame], Awaitable[None]]
DataCallback = Callable[[ConfigFrame, DataFrame], Awaitable[None]]


class GatewayClient:
    def __init__(self, host: str, port: int, pmu_idcode: int,
                 on_config: ConfigCallback, on_data: DataCallback,
                 reconnect_delay: float = 2.0) -> None:
        self.host = host
        self.port = port
        self.pmu_idcode = pmu_idcode
        self._on_config = on_config
        self._on_data = on_data
        self._reconnect_delay = reconnect_delay

    async def run(self) -> None:
        """Run forever, reconnecting after any failure."""
        while True:
            try:
                await self._session()
            except (OSError, asyncio.IncompleteReadError) as exc:
                print(f"[gateway] PMU link error ({exc}); retrying in "
                      f"{self._reconnect_delay:.0f}s")
            else:
                print("[gateway] PMU closed the connection; reconnecting")
            await asyncio.sleep(self._reconnect_delay)

    async def _session(self) -> None:
        print(f"[gateway] connecting to PMU at {self.host}:{self.port}")
        reader, writer = await asyncio.open_connection(self.host, self.port)
        print("[gateway] connected; requesting CFG-2")
        await self._send(writer, constants.CMD_SEND_CFG2)

        framer = FrameReader()
        cfg: ConfigFrame | None = None
        try:
            while True:
                chunk = await reader.read(4096)
                if not chunk:
                    return  # PMU closed
                framer.feed(chunk)
                for frame in framer.frames():
                    cfg = await self._dispatch(frame, cfg, writer)
        finally:
            writer.close()

    async def _dispatch(self, frame: bytes, cfg: ConfigFrame | None,
                        writer: asyncio.StreamWriter) -> ConfigFrame | None:
        if not verify_crc(frame):
            print("[gateway] dropped frame with bad CRC")
            return cfg

        ftype = frame_type_of(frame)
        if ftype in (constants.FRAME_TYPE_CFG2, constants.FRAME_TYPE_CFG1):
            cfg = decode_config2(frame)
            names = cfg.pmus[0].phasor_names if cfg.pmus else []
            print(f"[gateway] got CFG-2: {len(cfg.pmus)} PMU(s), phasors={names}")
            await self._on_config(cfg)
            await self._send(writer, constants.CMD_DATA_ON)
            print("[gateway] sent DATA ON")
        elif ftype == constants.FRAME_TYPE_DATA and cfg is not None:
            await self._on_data(cfg, decode_data(frame, cfg))
        return cfg

    async def _send(self, writer: asyncio.StreamWriter, command: int) -> None:
        writer.write(encoder.encode_command(self.pmu_idcode, command))
        await writer.drain()
