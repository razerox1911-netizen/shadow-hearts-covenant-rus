"""Shadow Hearts: Covenant (PAL) generic `msg` string table parser & rebuilder.

Layout:
  u32 count
  count * u16 relative_offset   (relative to end of offset table? Wait: let's support exact offset base!)
Actually let's inspect exact base inside parse() dynamically:
  offset table = u32 count, followed by (count - 1) * u16? Or count * u16!
  In SHOP.DAT[26]: 0x7b (123), 0x008b, 0x008f, ... -> 123 strings, first string starts at 4 + 123*2 = 250 or 4 + 122*2!
"""
import struct


def parse(raw: bytes) -> tuple[list[bytes], int, bytes]:
    """Parse a `msg` blob.

    Returns (strings, table_bytes, trailer_pad) where rebuilding reproduces `raw` byte-for-byte.
    """
    count = struct.unpack_from("<I", raw, 0)[0]
    # Table has (count - 1) u16 cumulative end offsets starting at string 0 = offset 0, OR count u16 offsets
    # Check offset[0]..offset[count-2] relative to base = 4 + (count - 1) * 2 vs 4 + count * 2
    offs = struct.unpack_from(f"<{count - 1}H", raw, 4) if count > 1 else ()
    # First string starts right after (count-1) u16s? Check if byte right before first offset is NUL:
    # Actually: header = u32 count, followed by (count-1) u16 offsets relative to byte 4!
    base = 4
    # In THEATER.DAT[17]: 08 00 00 00 | 08 00 | 0c 00 | 10 00 | 40 00 | 72 00 | 79 00 | 80 00 | 'Theatre\0'
    # count = 8, 7 u16s -> base of string 0 = 4 + 7*2 = 18 = 0x12!
    # Check offs[0] = 0x08 == len("Theatre\0")!!
    # So each u16 is the byte length/end offset of string i relative to `str_start = 4 + (count - 1) * 2`!
    str_start = 4 + (count - 1) * 2
    ends = list(offs)
    strings = []
    pos = str_start
    for e in ends:
        abs_e = str_start + e
        # Strip single trailing NUL if present
        chunk = raw[pos:abs_e]
        strings.append(chunk)
        pos = abs_e
    # Final string runs until trailing zero-padding (or next NUL)
    last_nul = raw.find(b"\0", pos)
    if last_nul >= 0:
        strings.append(raw[pos:last_nul + 1])
        trailer = raw[last_nul + 1:]
    else:
        strings.append(raw[pos:])
        trailer = b""
    return strings, count, trailer


def build(strings: list[bytes], align: int = 16) -> bytes:
    count = len(strings)
    hdr = bytearray()
    hdr += struct.pack("<I", count)
    body = bytearray()
    for i, s in enumerate(strings):
        body += s
        if i < count - 1:
            assert len(body) < 0x10000, f"msg table overflow: {len(body)} >= 65536"
            hdr += struct.pack("<H", len(body))
    out = bytes(hdr) + bytes(body)
    pad = -len(out) % align
    return out + b"\0" * pad
