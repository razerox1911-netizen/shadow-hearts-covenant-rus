"""Shadow Hearts: Covenant (PAL) `MSD` / `MDT` / `MTD` chunk parser & compact lossless rebuilder."""
import struct


def is_ui_layout_blob(sub: bytes) -> bool:
    """True for UI layout MSD blobs where all string pointers are blob-relative (ptr_base = 0).

    Data-table blobs (e.g. CMDMENU att13, SAVELIST.MDT) contain chunk types 18..95 and use `co + ptr`.
    ALL UI-layout blobs (root prefixes and att blobs with ty in 0..12, regardless of `fl`) use `0 + ptr`.
    """
    try:
        chs = chunks(sub)
    except Exception:
        return False
    if not chs:
        return False
    return not any(18 <= ty <= 95 for _, ty, *_ in chs)


def chunks(d: bytes):
    out = []
    o = 0
    while o < len(d):
        ty, pc, fl, base, stride, count, nxt = struct.unpack_from("<HBBHHII", d, o)
        out.append((o, ty, pc, fl, base, stride, count, nxt))
        if nxt == 0:
            break
        o += nxt
    return out


def find_attaches(d: bytes):
    for o, ty, pc, fl, base, stride, count, nxt in chunks(d):
        if stride == 12 and count > 5:
            recs = [struct.unpack_from("<III", d, o + 16 + 12 * i) for i in range(count)]
            if all(r[0] + r[2] <= len(d) for r in recs):
                return o, recs
    return None, []


def cstr(d: bytes, p: int) -> bytes:
    e = d.find(b"\0", p)
    return d[p:e if e >= 0 else len(d)]


def _patch_sub_blob(sub: bytes, patches: list[tuple[int, int, int, bytes]]) -> bytes:
    """Update string pointers in `sub` safely and compactly.

    Addressing rule (confirmed across all PAL MENU/*.MSD files):
      - UI-layout blobs (`is_ui_layout_blob(sub) == True`, no chunk types 18..95) store
        pointers relative to the start of `sub` (`ptr_base = 0`), regardless of `fl`.
      - Data-table blobs (e.g. CMDMENU att13, SAVELIST.MDT) store pointers relative to
        chunk start (`ptr_base = co`).

    To avoid corrupting shared strings, non-string fields, or texture/sprite data (e.g.
    `ty == 12` in UI-layout blobs), we NEVER zero existing pools:
      - If a new string fits inside its original slot (`len(new_b) <= len(old_s)`) and
        no other patch wrote a different string to that same address (nor overlaps another
        string's suffix), we overwrite it in-place (zero growth, pointer unchanged).
      - Otherwise we append it (4-byte aligned, deduplicated) to the end of `sub` and
        update the pointer to `abs_off - ptr_base`.
    """
    buf = bytearray(sub)
    use_blob0 = is_ui_layout_blob(sub)

    # Detect both exact address sharing with different targets AND suffix-overlap sharing
    addr_targets: dict[int, set[bytes]] = {}
    addr_spans: dict[int, int] = {}
    resolved: list[tuple[int, int, int, int, int, int, bytes]] = []
    for co, rec, p_idx, new_b in patches:
        ptr_base = 0 if use_blob0 else co
        old_v = struct.unpack_from("<I", sub, rec + p_idx * 4)[0]
        old_abs = ptr_base + old_v if old_v and old_v != 0xFFFFFFFF else -1
        old_len = len(cstr(sub, old_abs)) if 0 < old_abs < len(sub) else -1
        if old_abs > 0:
            addr_targets.setdefault(old_abs, set()).add(new_b)
            addr_spans[old_abs] = max(addr_spans.get(old_abs, -1), old_len)
        resolved.append((co, rec, p_idx, ptr_base, old_abs, old_len, new_b))

    # Any two distinct old_abs whose [start, start+len] ranges overlap cannot be overwritten in-place
    overlapped: set[int] = set()
    prev_addr: int | None = None
    prev_end = -1
    for addr in sorted(addr_spans):
        end = addr + addr_spans[addr]
        if prev_addr is not None and addr <= prev_end:
            overlapped.add(prev_addr)
            overlapped.add(addr)
        if end >= prev_end:
            prev_addr, prev_end = addr, end

    overflow_cache: dict[bytes, int] = {}

    def alloc_overflow(s: bytes) -> int:
        if s not in overflow_cache:
            pad = -len(buf) % 4
            if pad:
                buf.extend(b"\0" * pad)
            overflow_cache[s] = len(buf)
            buf.extend(s + b"\0")
        return overflow_cache[s]

    written_inplace: set[int] = set()
    for co, rec, p_idx, ptr_base, old_abs, old_len, new_b in resolved:
        if (
            old_abs > 0
            and old_len >= 0
            and len(new_b) <= old_len
            and old_abs not in overlapped
            and len(addr_targets.get(old_abs, ())) == 1
        ):
            if old_abs not in written_inplace:
                buf[old_abs:old_abs + len(new_b) + 1] = new_b + b"\0"
                written_inplace.add(old_abs)
            # Pointer already equals old_abs - ptr_base; leave intact
        else:
            abs_off = alloc_overflow(new_b)
            assert abs_off >= ptr_base, f"Invalid relative ptr: abs={abs_off} < base={ptr_base}"
            struct.pack_into("<I", buf, rec + p_idx * 4, abs_off - ptr_base)

    # Pad sub-blob to 16 bytes ONLY if it grew past original size
    if len(buf) > len(sub):
        pad16 = -len(buf) % 16
        if pad16:
            buf.extend(b"\0" * pad16)
    return bytes(buf)


def rebuild_msd(raw: bytes, items: list[tuple[str, int, int, int, bytes]]) -> bytes:
    """Rebuild an MSD/MDT file with updated strings.

    `items`: list of (scope, co, rec, p_idx, new_bytes)
      where `scope` is 'root' or 'att<N>'.
    """
    if not items:
        return raw
    ao, atts = find_attaches(raw)
    if not atts:
        patches = [(co, rec, p_idx, nb) for scope, co, rec, p_idx, nb in items if scope == "root"]
        return _patch_sub_blob(raw, patches)

    root_patches: list[tuple[int, int, int, bytes]] = []
    by_att: dict[int, list[tuple[int, int, int, bytes]]] = {}
    for scope, co, rec, p_idx, nb in items:
        if scope == "root":
            root_patches.append((co, rec, p_idx, nb))
        elif scope.startswith("att"):
            ai = int(scope[3:])
            by_att.setdefault(ai, []).append((co, rec, p_idx, nb))
        else:
            raise AssertionError(f"Unexpected scope {scope} in multi-attach MSD")

    min_off = min(r[0] for r in atts)
    prefix = raw[:min_off]
    if root_patches:
        prefix = _patch_sub_blob(prefix, root_patches)
        if len(prefix) > min_off:
            pad = -len(prefix) % 16
            if pad:
                prefix += b"\0" * pad
    out = bytearray(prefix)
    order = sorted(range(len(atts)), key=lambda i: atts[i][0])
    new_atts = list(atts)
    for ai in order:
        off, idn, sz = atts[ai]
        sub = raw[off:off + sz]
        if ai in by_att:
            sub = _patch_sub_blob(sub, by_att[ai])
        pad = -len(out) % 16
        if pad:
            out.extend(b"\0" * pad)
        new_off = len(out)
        out.extend(sub)
        new_atts[ai] = (new_off, idn, len(sub))

    for ai, (no, idn, nsz) in enumerate(new_atts):
        struct.pack_into("<III", out, ao + 16 + 12 * ai, no, idn, nsz)
    return bytes(out)
