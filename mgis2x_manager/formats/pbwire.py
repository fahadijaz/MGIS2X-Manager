"""Protocol Buffers wire format: just enough to read and write MiniGIS projects.

A ``.mgis2x`` file is one protobuf message (``cProject``). This module only
knows the wire format (tags, varints, lengths); what the fields mean is in
:mod:`mgis2x_manager.formats.mgis2x_native`.

Reading works on offsets into one buffer, without copying: :func:`fields`
yields ``(number, wire_type, a, b)`` where

- wire type 0 (varint): ``a`` is the value, ``b`` is unused;
- wire type 1 (64-bit) and 5 (32-bit): ``a`` is the offset of the bytes;
- wire type 2 (length-delimited): ``a`` and ``b`` are the start and end
  offsets of the payload.
"""
from __future__ import annotations

import struct

VARINT, FIXED64, BYTES, FIXED32 = 0, 1, 2, 5


class WireError(ValueError):
    """The bytes are not valid protobuf wire format."""


def read_varint(buf, pos: int, end: int) -> tuple:
    result = 0
    shift = 0
    while True:
        if pos >= end:
            raise WireError('truncated varint')
        b = buf[pos]
        pos += 1
        result |= (b & 0x7F) << shift
        if not b & 0x80:
            return result, pos
        shift += 7
        if shift > 63:
            raise WireError('varint too long')


def fields(buf, start: int = 0, end: int = None):
    """Yield ``(number, wire_type, a, b)`` for each field in ``buf[start:end]``."""
    pos = start
    end = len(buf) if end is None else end
    while pos < end:
        key, pos = read_varint(buf, pos, end)
        num, wt = key >> 3, key & 7
        if num == 0:
            raise WireError('field number 0')
        if wt == VARINT:
            v, pos = read_varint(buf, pos, end)
            yield num, wt, v, 0
        elif wt == BYTES:
            n, pos = read_varint(buf, pos, end)
            if pos + n > end:
                raise WireError(f'field {num}: length {n} runs past the end')
            yield num, wt, pos, pos + n
            pos += n
        elif wt == FIXED64:
            if pos + 8 > end:
                raise WireError('truncated 64-bit value')
            yield num, wt, pos, 0
            pos += 8
        elif wt == FIXED32:
            if pos + 4 > end:
                raise WireError('truncated 32-bit value')
            yield num, wt, pos, 0
            pos += 4
        else:
            raise WireError(f'field {num}: unsupported wire type {wt}')


def double_at(buf, off: int) -> float:
    return struct.unpack_from('<d', buf, off)[0]


def fixed64_at(buf, off: int) -> int:
    return struct.unpack_from('<Q', buf, off)[0]


def text(buf, a: int, b: int) -> str:
    return bytes(buf[a:b]).decode('utf-8', errors='replace')


def signed32(v: int) -> int:
    """A varint read as int32/int64 (negative numbers are stored as 64-bit two's complement)."""
    return v - (1 << 64) if v >= (1 << 63) else v


# --- writing ---------------------------------------------------------------------

def enc_varint(v: int) -> bytes:
    if v < 0:
        v += 1 << 64
    out = bytearray()
    while True:
        b = v & 0x7F
        v >>= 7
        if v:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def enc_tag(num: int, wt: int) -> bytes:
    return enc_varint((num << 3) | wt)


def enc_int(num: int, v: int) -> bytes:
    return enc_tag(num, VARINT) + enc_varint(v)


def enc_bytes(num: int, payload: bytes) -> bytes:
    return enc_tag(num, BYTES) + enc_varint(len(payload)) + bytes(payload)


def enc_str(num: int, s: str) -> bytes:
    return enc_bytes(num, s.encode('utf-8'))


def enc_double(num: int, v: float) -> bytes:
    return enc_tag(num, FIXED64) + struct.pack('<d', v)


def enc_fixed64(num: int, v: int) -> bytes:
    return enc_tag(num, FIXED64) + struct.pack('<Q', v)
