"""Gateway entry point: PMU client + WebSocket publisher in one async process.

Data plane only -- it does NOT serve the HTML page (that is the separate web
service). A browser loads the page from the web service, then opens a WebSocket
straight here to receive the live decoded stream.

    [PMU] ──C37.118──▶ GatewayClient ──decoded──▶ Broadcaster ──JSON/WS──▶ [browser(s)]

Run it standalone:  python -m gateway.server
"""

from __future__ import annotations

import argparse
import asyncio
import json

from c37118.frames import ConfigFrame, DataFrame
from c37118.measurements import config_to_dict, data_to_dict
from . import ws
from .client import GatewayClient

# Per-client outbound queue depth. Synchrophasor data is real-time: if a browser
# falls behind, we drop frames rather than buffer unboundedly -- the next frame
# is always more current than the one we'd have queued.
_QUEUE_DEPTH = 8


class Broadcaster:
    """Fan decoded measurements out to every connected browser."""

    def __init__(self) -> None:
        self._clients: set[asyncio.Queue[str]] = set()
        self._last_config_json: str | None = None

    # -- called by the GatewayClient ---------------------------------------
    async def on_config(self, cfg: ConfigFrame) -> None:
        self._last_config_json = json.dumps(config_to_dict(cfg))
        self._publish(self._last_config_json)

    async def on_data(self, cfg: ConfigFrame, frame: DataFrame) -> None:
        self._publish(json.dumps(data_to_dict(cfg, frame)))

    def _publish(self, message: str) -> None:
        for queue in self._clients:
            try:
                queue.put_nowait(message)
            except asyncio.QueueFull:
                pass  # slow browser -- skip this frame for it

    # -- WebSocket connection handler --------------------------------------
    async def handle_ws(self, reader: asyncio.StreamReader,
                        writer: asyncio.StreamWriter) -> None:
        if not await ws.handshake(reader, writer):
            writer.close()
            return

        peer = writer.get_extra_info("peername")
        print(f"[gateway] browser connected: {peer}")
        queue: asyncio.Queue[str] = asyncio.Queue(maxsize=_QUEUE_DEPTH)
        self._clients.add(queue)
        client_reader = asyncio.create_task(ws.drain_client(reader, writer))
        try:
            # Bring a newly connected browser up to speed with the schema.
            if self._last_config_json is not None:
                writer.write(ws.encode_text_frame(self._last_config_json))
                await writer.drain()

            while not client_reader.done():
                try:
                    message = await asyncio.wait_for(queue.get(), timeout=1.0)
                except asyncio.TimeoutError:
                    continue  # periodic check that the browser is still there
                writer.write(ws.encode_text_frame(message))
                await writer.drain()
        except (ConnectionResetError, BrokenPipeError, asyncio.IncompleteReadError):
            pass
        finally:
            self._clients.discard(queue)
            client_reader.cancel()
            writer.close()
            print(f"[gateway] browser disconnected: {peer}")


async def _run(args: argparse.Namespace) -> None:
    broadcaster = Broadcaster()
    client = GatewayClient(
        host=args.pmu_host,
        port=args.pmu_port,
        pmu_idcode=args.idcode,
        on_config=broadcaster.on_config,
        on_data=broadcaster.on_data,
    )
    ws_server = await asyncio.start_server(
        broadcaster.handle_ws, args.ws_host, args.ws_port)
    addrs = ", ".join(str(s.getsockname()) for s in ws_server.sockets)
    print(f"[gateway] WebSocket publisher listening on {addrs}")

    async with ws_server:
        await asyncio.gather(client.run(), ws_server.serve_forever())


def main() -> None:
    parser = argparse.ArgumentParser(description="C37.118 gateway / PDC")
    parser.add_argument("--pmu-host", default="127.0.0.1")
    parser.add_argument("--pmu-port", type=int, default=9009)
    parser.add_argument("--ws-host", default="0.0.0.0")
    parser.add_argument("--ws-port", type=int, default=8765)
    parser.add_argument("--idcode", type=int, default=7734,
                        help="IDCODE of the target PMU (for command frames)")
    args = parser.parse_args()
    try:
        asyncio.run(_run(args))
    except KeyboardInterrupt:
        print("\n[gateway] stopped")


if __name__ == "__main__":
    main()
