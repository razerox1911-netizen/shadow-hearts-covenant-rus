"""Shadow Hearts: Covenant (PAL) `SBTD` subtitle pack parser & rebuilder.

PAL `SBTD` tracks contain 3 concatenated sub-packs (ENG, FRE, GER), each with its own
header, cue table, embedded `fnt3` (24x30 2bpp italic font), and string pool.
"""
import re
import struct
from typing import NamedTuple


class SbtdCue(NamedTuple):
    x0: int
    y0: int
    line0: bytes
    x1: int
    y1: int
    line1: bytes
    x2: int
    y2: int
    t_start: float
    t_end: float
    pad: int


def split_packs(raw: bytes) -> list[tuple[int, int]]:
    """Return [(start, end), ...] for the 3 concatenated sub-packs in a PAL SBTD track."""
    fo0 = struct.unpack_from("<I", raw, 0x18)[0]
    sig = raw[fo0:fo0 + 24]
    starts = []
    pos = 0
    while True:
        p = raw.find(sig, pos)
        if p < 0:
            break
        # Find header start (0x02020000 magic is at pack_start + 8)
        st = raw.rfind(b"\x00\x00\x02\x02", max(0, p - 0x4000), p)
        if st >= 8:
            starts.append(st - 8)
        pos = p + 24
    # Deduplicate and sort
    starts = sorted(set(starts))
    assert starts and starts[0] == 0, f"Unexpected SBTD pack starts: {[hex(x) for x in starts]}"
    ranges = []
    for i, s in enumerate(starts):
        e = starts[i + 1] if i + 1 < len(starts) else len(raw)
        ranges.append((s, e))
    return ranges


def parse_pack(pack: bytes):
    nl = struct.unpack_from("<I", pack, 0)[0]
    hdr_fields = pack[:0x20]
    lt = struct.unpack_from("<I", pack, 0x14)[0]
    fo = struct.unpack_from("<I", pack, 0x18)[0]
    cues = []
    first_str_off = len(pack)
    for i in range(nl):
        x0, y0, s0, x1, y1, s1, x2, y2, ts, te, pad = struct.unpack_from("<HHIHHIHHffI", pack, lt + i * 0x20)
        def gs(off):
            if off == 0 or off >= len(pack):
                return b""
            e = pack.find(b"\0", off)
            return pack[off:e if e >= 0 else len(pack)]
        if s0:
            first_str_off = min(first_str_off, s0)
        if s1:
            first_str_off = min(first_str_off, s1)
        cues.append(SbtdCue(x0, y0, gs(s0), x1, y1, gs(s1), x2, y2, ts, te, pad))
    font_and_pre = pack[fo:first_str_off]
    return hdr_fields, fo, font_and_pre, cues


def _visible_len(s: bytes) -> int:
    return len(re.sub(rb"%m-?\d+", b"", s))


def read_lsd_sbtd(iso, lf) -> tuple[int, list[tuple[int, int]], bytes] | None:
    """Read an LSD leaf's SBTD track from an IsoReader.

    Returns `(sbtd_track_index, pkt_locs, raw_sbtd_bytes)` or `None` if no SBTD track exists.
    """
    clba, _, _ = iso.info("LSD.PKB")
    base = clba * 2048 + lf.offset
    f = iso.f
    f.seek(base)
    hdr = f.read(0x40)
    if hdr[:4] != b"LSDH":
        return None
    ntracks = struct.unpack_from("<H", hdr, 0x0A)[0]
    p = 0x40
    sbtd_ti = None
    for i in range(ntracks):
        f.seek(base + p)
        th = f.read(0x30)
        if th[:4] == b"SBTD":
            sbtd_ti = i
        p += struct.unpack_from("<H", th, 0x10)[0] * 16
    if sbtd_ti is None:
        return None
    pos = p
    pkt_locs = []
    raw_sb = bytearray()
    while pos + 16 <= lf.size:
        f.seek(base + pos)
        ch = f.read(16)
        if ch[:4] == b"CTRL":
            pos += 16
            continue
        t, _, _, nb = struct.unpack_from("<HHII", ch, 0)
        sz = nb * 16
        if pos + 16 + sz > lf.size:
            break
        if t == sbtd_ti:
            pkt_locs.append((pos + 16, sz))
            raw_sb.extend(f.read(sz))
        pos += 16 + sz
    return sbtd_ti, pkt_locs, bytes(raw_sb)


def rebuild_pack(hdr_fields: bytes, fo: int, font_and_pre: bytes, cues: list[SbtdCue], pad_to: int | None = None) -> bytes:
    nl = len(cues)
    lt = struct.unpack_from("<I", hdr_fields, 0x14)[0]
    orig_max_chars = struct.unpack_from("<H", hdr_fields, 0x04)[0]
    needed_max_chars = orig_max_chars
    for c in cues:
        needed_max_chars = max(needed_max_chars, _visible_len(c.line0), _visible_len(c.line1))
    out = bytearray(fo + len(font_and_pre))
    out[:0x20] = hdr_fields
    struct.pack_into("<I", out, 0, nl)
    struct.pack_into("<H", out, 4, needed_max_chars)
    out[fo:fo + len(font_and_pre)] = font_and_pre
    cache: dict[bytes, int] = {}
    def put_str(s: bytes) -> int:
        if not s:
            return 0
        if s not in cache:
            cache[s] = len(out)
            out.extend(s + b"\0")
        return cache[s]
    for i, c in enumerate(cues):
        s0_off = put_str(c.line0)
        s1_off = put_str(c.line1)
        struct.pack_into("<HHIHHIHHffI", out, lt + i * 0x20,
                         c.x0, c.y0, s0_off, c.x1, c.y1, s1_off, c.x2, c.y2, c.t_start, c.t_end, c.pad)
    if pad_to is not None:
        assert len(out) <= pad_to, f"Rebuilt SBTD pack ({len(out)}) exceeds budget ({pad_to})"
        out += b"\0" * (pad_to - len(out))
    return bytes(out)
