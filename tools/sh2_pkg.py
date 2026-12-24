"""Generic Nautilus PKG archive reader/repacker (SET, BCM, DAT, BIN, etc.).

Layout:
  u32 count
  u32 total_size
  count * { char ext[4]; u32 offset }
  (header padded to 16 bytes; entries contiguous and 16-byte aligned)
"""
import struct
from typing import NamedTuple


class PkgEntry(NamedTuple):
    ext: str      # up to 4 ASCII chars (without trailing NULs)
    ext_raw: bytes  # exact 4 bytes
    data: bytes


def unpack(raw: bytes) -> list[PkgEntry]:
    count, total_size = struct.unpack_from("<II", raw, 0)
    assert 0 < count < 10000 and total_size == len(raw), (
        f"Not a valid generic PKG: count={count}, total={total_size}, len={len(raw)}"
    )
    meta = []
    for i in range(count):
        ext_raw = raw[8 + i * 8:12 + i * 8]
        off = struct.unpack_from("<I", raw, 12 + i * 8)[0]
        meta.append((ext_raw, off))
    entries = []
    for i, (ext_raw, off) in enumerate(meta):
        end = meta[i + 1][1] if i + 1 < count else total_size
        assert off <= end <= total_size, f"Invalid entry bounds {off}..{end} > {total_size}"
        entries.append(PkgEntry(ext_raw.rstrip(b"\0").decode("ascii", "replace"), ext_raw, raw[off:end]))
    return entries


def pack(entries: list[PkgEntry], align: int = 16) -> bytes:
    count = len(entries)
    hdr_len = 8 + count * 8
    cur = hdr_len + (-hdr_len % align)
    hdr = bytearray(cur)
    body = bytearray()
    for i, e in enumerate(entries):
        struct.pack_into("<4sI", hdr, 8 + i * 8, e.ext_raw, cur)
        body += e.data
        cur += len(e.data)
        pad = -cur % align
        if pad:
            body += b"\0" * pad
            cur += pad
    struct.pack_into("<II", hdr, 0, count, cur)
    return bytes(hdr) + bytes(body)
