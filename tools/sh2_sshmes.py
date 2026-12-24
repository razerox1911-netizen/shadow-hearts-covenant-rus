"""Shadow Hearts: Covenant (PAL) `COMMON/SSHMES.ENG` parser & rebuilder.

Section formats (47 total):
  - [0..23], [42]: fixed 18-byte NUL-padded records (max 17 bytes + NUL; [15] PHOT is 20B padded)
  - [24..38], [43..46]: u32 offset tables pointing to NUL-terminated 4-byte-aligned strings
  - [39..40] TUTO: u16 id, u16 count, count * (u32 offset, u32 len), then 4-byte-aligned strings
  - [41] PAUS: 64-byte NUL-padded single string slot
"""
import struct
from typing import NamedTuple


FIXED_18_SECTIONS = set(range(0, 24)) | {42}
U32_OFF_SECTIONS = set(range(24, 39)) | set(range(43, 47))
TUTO_SECTIONS = {39, 40}
PAUS_SECTIONS = {41}


class Section(NamedTuple):
    tag: str
    tag_raw: bytes
    data: bytes


def parse(raw: bytes) -> tuple[bytes, list[Section]]:
    count, total_size = struct.unpack_from("<II", raw, 0)
    assert total_size == len(raw), f"SSHMES total_size mismatch: {total_size} vs {len(raw)}"
    meta = []
    for i in range(count):
        tag_raw = raw[8 + i * 8:12 + i * 8]
        off = struct.unpack_from("<I", raw, 12 + i * 8)[0]
        meta.append((tag_raw, off))
    first_off = meta[0][1]
    header_pad = raw[8 + count * 8:first_off]
    sections = []
    for i, (tag_raw, off) in enumerate(meta):
        end = meta[i + 1][1] if i + 1 < count else len(raw)
        sections.append(Section(tag_raw.decode("ascii", "replace"), tag_raw, raw[off:end]))
    return header_pad, sections


def build(header_pad: bytes, sections: list[Section]) -> bytes:
    count = len(sections)
    first_off = 8 + count * 8 + len(header_pad)
    hdr = bytearray(first_off)
    hdr[8 + count * 8:first_off] = header_pad
    cur = first_off
    body = bytearray()
    for i, sec in enumerate(sections):
        struct.pack_into("<4sI", hdr, 8 + i * 8, sec.tag_raw, cur)
        body += sec.data
        cur += len(sec.data)
    struct.pack_into("<II", hdr, 0, count, cur)
    return bytes(hdr) + bytes(body)


def extract_section_entries(idx: int, sec: Section) -> list[tuple[int, bytes, int | None]]:
    """Return list of (entry_index, raw_bytes, max_bytes_or_None) for a section."""
    d = sec.data
    out = []
    if idx in FIXED_18_SECTIONS:
        # Handle trailing 4-byte section padding (e.g. 256 = 14*18 + 4)
        stride = 18
        n = len(d) // stride
        for i in range(n):
            chunk = d[i * stride:(i + 1) * stride]
            nul = chunk.find(b"\0")
            s = chunk[:nul] if nul >= 0 else chunk
            out.append((i, s, 17))
    elif idx in U32_OFF_SECTIONS:
        first_off = struct.unpack_from("<I", d, 0)[0]
        n = first_off // 4
        for i in range(n):
            off = struct.unpack_from("<I", d, i * 4)[0]
            if off >= len(d):
                out.append((i, b"", None))
                continue
            nul = d.find(b"\0", off)
            s = d[off:nul if nul >= 0 else len(d)]
            out.append((i, s, None))
    elif idx in TUTO_SECTIONS:
        _, count = struct.unpack_from("<HH", d, 0)
        for i in range(count):
            off, slen = struct.unpack_from("<II", d, 4 + i * 8)
            nul = d.find(b"\0", off)
            s = d[off:nul if nul >= 0 else off + slen]
            out.append((i, s, None))
    elif idx in PAUS_SECTIONS:
        nul = d.find(b"\0")
        s = d[:nul] if nul >= 0 else d
        out.append((0, s, len(d) - 1))
    return out


def rebuild_section(idx: int, sec: Section, replacements: dict[int, bytes]) -> Section:
    """Rebuild a section with {entry_index: new_raw_bytes}."""
    if not replacements:
        return sec
    d = sec.data
    if idx in FIXED_18_SECTIONS:
        buf = bytearray(d)
        stride = 18
        for i, new_b in replacements.items():
            assert len(new_b) <= 17, f"SSHMES[{idx}] {sec.tag}[{i}] too long: {len(new_b)} > 17 ({new_b!r})"
            buf[i * stride:(i + 1) * stride] = new_b + b"\0" * (stride - len(new_b))
        return sec._replace(data=bytes(buf))
    elif idx in U32_OFF_SECTIONS:
        first_off = struct.unpack_from("<I", d, 0)[0]
        n = first_off // 4
        items = []
        for i in range(n):
            if i in replacements:
                items.append(replacements[i])
            else:
                off = struct.unpack_from("<I", d, i * 4)[0]
                nul = d.find(b"\0", off)
                items.append(d[off:nul if nul >= 0 else len(d)])
        hdr = bytearray(n * 4)
        body = bytearray()
        for i, s in enumerate(items):
            struct.pack_into("<I", hdr, i * 4, len(hdr) + len(body))
            body += s + b"\0"
            pad = -len(body) % 4
            if pad:
                body += b"\0" * pad
        return sec._replace(data=bytes(hdr) + bytes(body))
    elif idx in TUTO_SECTIONS:
        tid, count = struct.unpack_from("<HH", d, 0)
        items = []
        for i in range(count):
            if i in replacements:
                items.append(replacements[i])
            else:
                off, slen = struct.unpack_from("<II", d, 4 + i * 8)
                nul = d.find(b"\0", off)
                items.append(d[off:nul if nul >= 0 else off + slen])
        hdr = bytearray(4 + count * 8)
        struct.pack_into("<HH", hdr, 0, tid, count)
        body = bytearray()
        for i, s in enumerate(items):
            struct.pack_into("<II", hdr, 4 + i * 8, len(hdr) + len(body), len(s))
            body += s + b"\0"
            pad = -len(body) % 4
            if pad:
                body += b"\0" * pad
        return sec._replace(data=bytes(hdr) + bytes(body))
    elif idx in PAUS_SECTIONS:
        new_b = replacements[0]
        assert len(new_b) < len(d), f"PAUS too long: {len(new_b)} >= {len(d)}"
        return sec._replace(data=new_b + b"\0" * (len(d) - len(new_b)))
    return sec
