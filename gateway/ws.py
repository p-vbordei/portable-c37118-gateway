"""A minimal RFC 6455 WebSocket *server*, just enough to push text frames.

We deliberately avoid the third-party ``websockets`` package: the whole project
stays pure-stdlib (so it runs with nothing but Python 3), and writing the
handshake + framing by hand mirrors what the ESP32 firmware must do anyway.

Scope: server-to-client text push only. We perform the opening handshake,
encode outbound text frames, and read inbound frames just enough to answer pings
and notice a close. We never need to send large or fragmented messages.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import struct

# Magic GUID from RFC 6455, concatenated with the client key to form the accept.
_WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


def _accept_key(client_key: str) -> str:
    digest = hashlib.sha1((client_key + _WS_GUID).encode("ascii")).digest()
    return base64.b64encode(digest).decode("ascii")


async def handshake(reader: asyncio.StreamReader,
                    writer: asyncio.StreamWriter) -> bool:
    """Complete the opening HTTP Upgrade handshake. Returns True on success."""
    request = b""
    while b"\r\n\r\n" not in request:
        chunk = await reader.read(1024)
        if not chunk:
            return False
        request += chunk
        if len(request) > 65536:  # guard against junk
            return False

    key = None
    for line in request.split(b"\r\n"):
        if line.lower().startswith(b"sec-websocket-key:"):
            key = line.split(b":", 1)[1].strip().decode("ascii")
            break
    if key is None:
        return False

    response = (
        "HTTP/1.1 101 Switching Protocols\r\n"
        "Upgrade: websocket\r\n"
        "Connection: Upgrade\r\n"
        f"Sec-WebSocket-Accept: {_accept_key(key)}\r\n"
        "\r\n"
    )
    writer.write(response.encode("ascii"))
    await writer.drain()
    return True


def encode_text_frame(payload: str) -> bytes:
    """Wrap a string in an unmasked server text frame (opcode 0x1, FIN set)."""
    data = payload.encode("utf-8")
    header = bytearray([0x81])  # FIN + text opcode
    length = len(data)
    if length < 126:
        header.append(length)
    elif length < 65536:
        header.append(126)
        header += struct.pack(">H", length)
    else:
        header.append(127)
        header += struct.pack(">Q", length)
    return bytes(header) + data


async def drain_client(reader: asyncio.StreamReader,
                       writer: asyncio.StreamWriter) -> None:
    """Read inbound frames until the client closes.

    The browser rarely sends us anything, but we must still answer pings and
    react to a close frame so the connection shuts down cleanly. Runs as a
    background task alongside the push loop.
    """
    while True:
        header = await reader.readexactly(2)
        opcode = header[0] & 0x0F
        masked = header[1] & 0x80
        length = header[1] & 0x7F
        if length == 126:
            length = struct.unpack(">H", await reader.readexactly(2))[0]
        elif length == 127:
            length = struct.unpack(">Q", await reader.readexactly(8))[0]
        mask = await reader.readexactly(4) if masked else b""
        payload = await reader.readexactly(length) if length else b""

        if opcode == 0x8:  # close
            return
        if opcode == 0x9:  # ping -> pong (opcode 0xA), echo unmasked payload
            unmasked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
            writer.write(bytes([0x8A, len(unmasked)]) + unmasked)
            await writer.drain()
        # text/binary/pong from the client are ignored.
