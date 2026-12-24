"""Shadow Hearts: Covenant (PAL) PKFINFO.TBL parser, encoder, and verifier.

Entry format (16 bytes):
  name[8]  : base-40 packed filename (up to 12 chars from ".0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ_")
  off (u32): offset in 16-byte units, relative to parent directory base
  val (u32): if bit 31 set -> directory, (val & 0x7FFFFFFF) // 16 = first child index relative to parent block start
             if bit 31 clear -> leaf, val = file size in bytes
Header (16 bytes):
  u16 entry_count
  u16 entry_size (0x10)
  u32 table_bytes (entry_count * 16)
  8 bytes reserved
"""
import struct
from typing import NamedTuple


CHARSET = "\0.0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ_"
CHAR_IDX = {c: i for i, c in enumerate(CHARSET)}
TOP_COUNT = 14


def decode_name(raw8: bytes) -> str:
    w0, l0, l1, l2 = struct.unpack(">4H", raw8)
    his = [w0 % 40, (w0 // 40) % 40, w0 // 1600]
    s = ""
    for hi, lo in zip(his, (l0, l1, l2)):
        u = (hi << 16) | lo
        for _ in range(4):
            d = u % 40
            u //= 40
            if d:
                s += CHARSET[d]
    return s


def encode_name(name: str) -> bytes:
    name = name.upper()
    assert len(name) <= 12, f"Name too long for base-40 packing: {name}"
    digits = [CHAR_IDX[c] for c in name] + [0] * (12 - len(name))
    his = []
    los = []
    for i in range(3):
        chunk = digits[i * 4:(i + 1) * 4]
        u = chunk[0] + chunk[1] * 40 + chunk[2] * 1600 + chunk[3] * 64000
        his.append(u >> 16)
        los.append(u & 0xFFFF)
    w0 = his[0] + his[1] * 40 + his[2] * 1600
    return struct.pack(">4H", w0, los[0], los[1], los[2])


class Leaf(NamedTuple):
    path: str          # e.g. "FIELD/MPS/ENG/AA_00_U.MSC" or "FIELD.BIN"
    container: str     # e.g. "FIELD.PKB" or "FIELD.BIN"
    offset: int        # absolute byte offset within container
    size: int          # size in bytes
    entry_index: int   # index in PKFINFO.TBL entries[]
    parent_base_u16: int  # parent dir cumulative offset in 16-byte units


class PkfTable:
    def __init__(self, raw: bytes):
        self.raw = bytes(raw)
        self.entry_count, self.entry_size, self.table_bytes = struct.unpack_from("<HHI", raw, 0)
        assert self.entry_size == 16, f"Unexpected entry_size: {self.entry_size}"
        assert self.table_bytes == self.entry_count * 16
        assert len(raw) >= 16 + self.table_bytes
        self.header_tail = raw[8:16]
        self.entries = []
        for i in range(self.entry_count):
            o = 16 + i * 16
            name_raw = raw[o:o + 8]
            off, val = struct.unpack_from("<II", raw, o + 8)
            self.entries.append([name_raw, off, val])
        self.leaves: list[Leaf] = []
        self.by_path: dict[str, Leaf] = {}
        self.dir_bases: dict[str, int] = {}  # dir path -> (base_u16, child_block_start, child_limit)
        self._build_tree()

    def _build_tree(self):
        E = self.entries
        n = self.entry_count
        is_dir = lambda e: bool(e[2] & 0x80000000)
        child = lambda e: (e[2] & 0x7FFFFFFF) // 16

        top_dirs = [i for i in range(TOP_COUNT) if is_dir(E[i])]
        for i in range(TOP_COUNT):
            e = E[i]
            nm = decode_name(e[0])
            if not is_dir(e):
                leaf = Leaf(nm, nm, 0, e[2], i, 0)
                self.leaves.append(leaf)
                self.by_path[nm] = leaf

        def walk(parts, aoff_u16, s, limit, pk):
            dir_key = "/".join(parts)
            self.dir_bases[dir_key] = (aoff_u16, s, limit)
            end = limit
            for j in range(s, limit):
                if is_dir(E[j]):
                    end = s + child(E[j])
                    break
            subdirs = [j for j in range(s, end) if is_dir(E[j])]
            for j in range(s, end):
                e = E[j]
                if not is_dir(e):
                    p = "/".join(parts + [decode_name(e[0])])
                    leaf = Leaf(p, pk, (aoff_u16 + e[1]) * 16, e[2], j, aoff_u16)
                    self.leaves.append(leaf)
                    self.by_path[p] = leaf
            for k, j in enumerate(subdirs):
                nl = s + child(E[subdirs[k + 1]]) if k + 1 < len(subdirs) else limit
                walk(parts + [decode_name(E[j][0])], aoff_u16 + E[j][1], s + child(E[j]), nl, pk)

        for ti, i in enumerate(top_dirs):
            nm = decode_name(E[i][0])
            pk = nm + ".PKB"
            limit = child(E[top_dirs[ti + 1]]) if ti + 1 < len(top_dirs) else n
            walk([nm], 0, child(E[i]), limit, pk)

    def to_bytes(self) -> bytes:
        n = len(self.entries)
        hdr = struct.pack("<HHI", n, 16, n * 16) + self.header_tail
        body = b"".join(name_raw + struct.pack("<II", off, val) for name_raw, off, val in self.entries)
        return hdr + body

    def verify_no_overlaps(self, iso=None):
        from collections import defaultdict
        by_pkb = defaultdict(list)
        for lf in self.leaves:
            if lf.container.endswith(".PKB"):
                by_pkb[lf.container].append(lf)
        for pkb, items in sorted(by_pkb.items()):
            items.sort(key=lambda x: x.offset)
            for a, b in zip(items, items[1:]):
                if a.offset + a.size > b.offset:
                    raise ValueError(f"Overlap in {pkb}: {a.path} ({a.offset:#x}+{a.size}) > {b.path} ({b.offset:#x})")
            if iso is not None:
                _, pkb_sz, _ = iso.info(pkb)
                if items and items[-1].offset + items[-1].size > pkb_sz:
                    raise ValueError(f"Out of bounds in {pkb}: {items[-1].path} ends past {pkb_sz}")
        return True
