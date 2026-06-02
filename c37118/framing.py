"""Turn a TCP byte stream into discrete C37.118 frames.

TCP is a stream, not a sequence of messages: one ``recv`` may return half a
frame, or three-and-a-bit frames. The FRAMESIZE field (bytes 2-3 of every
frame) tells us exactly how long the current frame is, so we buffer until we
have that many bytes, emit one frame, and repeat.

The ESP32 firmware will need this exact same loop, so it is kept small and
free of surprises. It also re-synchronises: if the buffer ever starts on a byte
that is not the 0xAA SYNC marker, it drops one byte and tries again.
"""

from __future__ import annotations

from collections.abc import Iterator

from . import constants


def frame_type_of(frame: bytes) -> int:
    """Frame-type field from a complete frame's SYNC word."""
    return constants.frame_type_from_sync(frame[1])


class FrameReader:
    """Incremental framer: ``feed`` bytes, iterate complete frames out."""

    MAX_FRAMESIZE = 65535

    def __init__(self) -> None:
        self._buffer = bytearray()

    def feed(self, data: bytes) -> None:
        self._buffer += data

    def frames(self) -> Iterator[bytes]:
        """Yield every complete frame currently buffered."""
        while True:
            if len(self._buffer) < 4:
                return  # need at least SYNC + FRAMESIZE to know the length

            if self._buffer[0] != constants.SYNC_BYTE:
                # Lost alignment -- discard one byte and look for the next 0xAA.
                del self._buffer[0]
                continue

            framesize = (self._buffer[2] << 8) | self._buffer[3]
            if framesize < 4 or framesize > self.MAX_FRAMESIZE:
                del self._buffer[0]
                continue

            if len(self._buffer) < framesize:
                return  # frame not fully arrived yet

            frame = bytes(self._buffer[:framesize])
            del self._buffer[:framesize]
            yield frame
