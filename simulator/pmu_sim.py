"""A fake PMU: a TCP *server* that speaks IEEE C37.118.2.

Role reversal worth remembering: in this protocol the PMU is the server and the
PDC/gateway is the client that connects in and drives the exchange. This program
therefore listens, and for each connected gateway it:

  1. waits for command frames,
  2. answers "send CFG-2" by transmitting the configuration,
  3. answers "turn on data" by streaming data frames at the reporting rate,
  4. answers "turn off data" by pausing the stream.

Run it standalone:  python -m simulator.pmu_sim --port 9000
"""

from __future__ import annotations

import argparse
import asyncio
import time

from c37118 import constants, encoder
from c37118.crc import verify_crc
from c37118.decoder import decode_command
from c37118.framing import FrameReader, frame_type_of
from .grid_model import GridModel, build_demo_config


def _now_soc_frac(time_base: int) -> tuple[int, int]:
    """Stamp the current wall-clock time as (SOC seconds, FRACSEC raw count)."""
    now = time.time()
    soc = int(now)
    frac = int(round((now - soc) * time_base)) & constants.FRACSEC_MASK
    return soc, frac


class PMUServer:
    def __init__(self, host: str, port: int, data_rate: int,
                 phasor_float: bool, phasor_polar: bool, num_pmus: int = 1) -> None:
        self.host = host
        self.port = port
        self._data_rate = data_rate
        self._phasor_float = phasor_float
        self._phasor_polar = phasor_polar
        self._num_pmus = num_pmus

    def _build_config(self):
        return build_demo_config(
            data_rate=self._data_rate,
            phasor_float=self._phasor_float,
            phasor_polar=self._phasor_polar,
            freq_float=self._phasor_float,
            num_pmus=self._num_pmus,
        )

    async def serve(self) -> None:
        server = await asyncio.start_server(self._handle_client, self.host, self.port)
        addrs = ", ".join(str(s.getsockname()) for s in server.sockets)
        fmt = "float" if self._phasor_float else "int16"
        layout = "polar" if self._phasor_polar else "rectangular"
        print(f"[simulator] fake PMU listening on {addrs} "
              f"({self._num_pmus} PMU(s), {self._data_rate} fps, {fmt}/{layout})")
        async with server:
            await server.serve_forever()

    async def _handle_client(self, reader: asyncio.StreamReader,
                             writer: asyncio.StreamWriter) -> None:
        peer = writer.get_extra_info("peername")
        print(f"[simulator] gateway connected: {peer}")
        cfg = self._build_config()
        model = GridModel(cfg)
        state = {"streaming": False}
        period = 1.0 / cfg.reporting_hz if cfg.reporting_hz else 0.02

        streamer = asyncio.create_task(
            self._stream_loop(writer, cfg, model, state, period))
        try:
            await self._command_loop(reader, writer, cfg, state)
        except (ConnectionResetError, BrokenPipeError):
            pass
        finally:
            streamer.cancel()
            try:
                await streamer
            except asyncio.CancelledError:
                pass
            writer.close()
            print(f"[simulator] gateway disconnected: {peer}")

    async def _command_loop(self, reader, writer, cfg, state) -> None:
        framer = FrameReader()
        while True:
            data = await reader.read(4096)
            if not data:
                return  # client closed
            framer.feed(data)
            for frame in framer.frames():
                if frame_type_of(frame) != constants.FRAME_TYPE_CMD:
                    continue
                if not verify_crc(frame):
                    continue
                _idcode, command = decode_command(frame)
                await self._apply_command(command, writer, cfg, state)

    async def _apply_command(self, command, writer, cfg, state) -> None:
        if command in (constants.CMD_SEND_CFG1, constants.CMD_SEND_CFG2,
                       constants.CMD_SEND_CFG3):
            cfg.soc, cfg.fracsec_raw = _now_soc_frac(cfg.time_base)
            writer.write(encoder.encode_config2(cfg))
            await writer.drain()
            print("[simulator] sent CFG-2")
        elif command == constants.CMD_DATA_ON:
            state["streaming"] = True
            print("[simulator] data ON")
        elif command == constants.CMD_DATA_OFF:
            state["streaming"] = False
            print("[simulator] data OFF")

    async def _stream_loop(self, writer, cfg, model, state, period) -> None:
        last = time.perf_counter()
        while True:
            await asyncio.sleep(period)
            now = time.perf_counter()
            dt = now - last
            last = now
            if not state["streaming"]:
                continue
            frame = model.advance(dt)
            frame.soc, frame.fracsec_raw = _now_soc_frac(cfg.time_base)
            writer.write(encoder.encode_data(cfg, frame))
            await writer.drain()


def main() -> None:
    parser = argparse.ArgumentParser(description="IEEE C37.118.2 PMU simulator")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=9009)
    parser.add_argument("--rate", type=int, default=50, help="frames per second")
    parser.add_argument("--pmus", type=int, default=2, help="number of PMUs to emit")
    parser.add_argument("--int", dest="integer", action="store_true",
                        help="use 16-bit integer phasors instead of float")
    parser.add_argument("--rect", dest="rectangular", action="store_true",
                        help="use rectangular phasors instead of polar")
    args = parser.parse_args()

    server = PMUServer(
        host=args.host,
        port=args.port,
        data_rate=args.rate,
        phasor_float=not args.integer,
        phasor_polar=not args.rectangular,
        num_pmus=args.pmus,
    )
    try:
        asyncio.run(server.serve())
    except KeyboardInterrupt:
        print("\n[simulator] stopped")


if __name__ == "__main__":
    main()
