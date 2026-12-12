"""Length-prefixed pickle frames (SPEC §6.4). The only module that imports pickle.

Lockstep unpickles only data its own processes produced, over private pipes.
"""

from __future__ import annotations

import pickle
import struct
from collections.abc import Iterator
from typing import IO, Any

MAX_FRAME = 64 * 1024 * 1024
_HEADER = struct.Struct(">I")


class FrameTooLarge(Exception):
    def __init__(self, size: int) -> None:
        super().__init__(f"frame of {size} bytes exceeds {MAX_FRAME}")
        self.size = size


PICKLE_ERRORS: tuple[type[BaseException], ...] = (
    pickle.PicklingError,
    pickle.UnpicklingError,
    TypeError,
    AttributeError,
    ImportError,
    EOFError,
    ValueError,
    IndexError,
    KeyError,
    RecursionError,
)


def dumps(obj: object) -> bytes:
    return pickle.dumps(obj, protocol=5)


def loads(data: bytes) -> Any:
    return pickle.loads(data)


def dumps_payload(args: tuple[object, ...], kwargs: dict[str, object]) -> bytes:
    """Pickle one example. Raises one of PICKLE_ERRORS when it can't be sent."""
    return dumps((args, kwargs))


def loads_payload(payload: bytes) -> tuple[tuple[object, ...], dict[str, object]]:
    args, kwargs = loads(payload)
    return tuple(args), dict(kwargs)


def encode(obj: object) -> bytes:
    data = dumps(obj)
    if len(data) > MAX_FRAME:
        raise FrameTooLarge(len(data))
    return _HEADER.pack(len(data)) + data


def write_frame(stream: IO[bytes], obj: object) -> None:
    stream.write(encode(obj))
    stream.flush()


def read_frame(stream: IO[bytes]) -> Any:
    """Read one frame. Raises EOFError when the stream ends."""
    header = stream.read(_HEADER.size)
    if len(header) < _HEADER.size:
        raise EOFError("stream closed")
    (size,) = _HEADER.unpack(header)
    if size > MAX_FRAME:
        raise FrameTooLarge(size)
    data = stream.read(size)
    if len(data) < size:
        raise EOFError("stream closed mid-frame")
    return loads(data)


class FrameDecoder:
    """Incremental decoder for the parent, which reads with a deadline."""

    def __init__(self) -> None:
        self._buf = bytearray()

    def feed(self, data: bytes) -> Iterator[Any]:
        self._buf += data
        while len(self._buf) >= _HEADER.size:
            (size,) = _HEADER.unpack_from(self._buf)
            if size > MAX_FRAME:
                raise FrameTooLarge(size)
            if len(self._buf) < _HEADER.size + size:
                return
            data = bytes(self._buf[_HEADER.size : _HEADER.size + size])
            del self._buf[: _HEADER.size + size]
            yield loads(data)
