"""Shadow Hearts: Covenant (PAL) bitmap font decoder & encoder.

Supports:
  - fnt1 (12x12, 2bpp variable row pitch, no 4-byte prefix, 378 glyphs)
  - prefixed fonts fnt2 (22x20), fnt3 (24x30), fnt4 (20x20), fnt5 (22x22):
    4-byte zero prefix, followed by header where pal_off, pix_off, rng_off, met_off
    are offsets relative to byte 0 of the font blob.
    Glyphs 0..94 map to ASCII 0x20..0x7E; glyphs 95..152 map to 0xA6..0xDF.
"""
import struct


def decode_glyph_2bpp(gb: bytes, w: int, h: int) -> list[list[int]]:
    if w == 0:
        return [[0] * 0 for _ in range(h)]
    rb = (w * 2 + 7) // 8
    rows = []
    for y in range(h):
        row = []
        for x in range(w):
            bi = y * rb + (x // 4)
            v = (gb[bi] >> ((x % 4) * 2)) & 3 if bi < len(gb) else 0
            row.append(v)
        rows.append(row)
    return rows


def encode_glyph_2bpp(grid: list[list[int]], w: int, h: int, bpg: int) -> bytes:
    buf = bytearray(bpg)
    if w == 0:
        return bytes(buf)
    rb = (w * 2 + 7) // 8
    assert rb * h <= bpg, f"Glyph {w}x{h} (rb={rb}) exceeds slot {bpg} bytes"
    for y in range(h):
        for x in range(w):
            v = grid[y][x] & 3
            bi = y * rb + (x // 4)
            buf[bi] |= v << ((x % 4) * 2)
    return bytes(buf)


class PrefixedFont:
    def __init__(self, blob: bytes):
        self.raw = bytearray(blob)
        assert self.raw[:4] == b"\x00\x00\x00\x00", "Expected 4-byte zero prefix"
        o = 4
        self.wmax, self.h = self.raw[o], self.raw[o + 1]
        self.bpg2, self.bpg = struct.unpack_from("<HH", self.raw, o + 4)
        self.n1, self.n2, self.n3, self.ntot = struct.unpack_from("<4H", self.raw, o + 10)
        self.pal_off, self.pix_off, self.rng_off, self.met_off = struct.unpack_from("<4I", self.raw, o + 0x14)

    def code_to_index(self, code: int) -> int:
        if 0x20 <= code < 0x20 + self.n1:
            return code - 0x20
        if 0xA6 <= code < 0xA6 + self.n2:
            return self.n1 + (code - 0xA6)
        raise KeyError(f"Code {code:#x} not in font single-byte range")

    def get_metric(self, code: int) -> tuple[int, int]:
        g = self.code_to_index(code)
        return self.raw[self.met_off + g * 2], self.raw[self.met_off + g * 2 + 1]

    def set_metric(self, code: int, lp: int, w: int):
        g = self.code_to_index(code)
        self.raw[self.met_off + g * 2] = lp
        self.raw[self.met_off + g * 2 + 1] = w

    def get_glyph(self, code: int) -> tuple[int, int, list[list[int]]]:
        g = self.code_to_index(code)
        lp, w = self.get_metric(code)
        gb = bytes(self.raw[self.pix_off + g * self.bpg:self.pix_off + (g + 1) * self.bpg])
        return lp, w, decode_glyph_2bpp(gb, w, self.h)

    def set_glyph(self, code: int, lp: int, w: int, grid: list[list[int]]):
        g = self.code_to_index(code)
        enc = encode_glyph_2bpp(grid, w, self.h, self.bpg)
        self.set_metric(code, lp, w)
        st = self.pix_off + g * self.bpg
        self.raw[st:st + len(enc)] = enc

    def to_bytes(self) -> bytes:
        return bytes(self.raw)
