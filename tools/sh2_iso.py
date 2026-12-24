"""Shadow Hearts: Covenant (PAL) ISO9660 reader and safe patcher.

Reads files directly from ISO9660 images without modifying the source image.
Preserves original PVD, Volume Set ID, SYSTEM.CNF, and LBA layout.
"""
import os
import struct


SECTOR_SIZE = 2048
DVD5_MAX_SECTORS = 2295104


class IsoReader:
    def __init__(self, path: str, mode: str = "rb"):
        self.path = path
        self.f = open(path, mode)
        self.f.seek(0, os.SEEK_END)
        self.size = self.f.tell()
        assert self.size % SECTOR_SIZE == 0, f"ISO size not multiple of 2048: {self.size}"
        self.sectors = self.size // SECTOR_SIZE
        self.f.seek(16 * SECTOR_SIZE)
        self.pvd = self.f.read(SECTOR_SIZE)
        assert self.pvd[0:6] == b"\x01CD001", "Invalid ISO9660 PVD magic"
        self.root_lba = struct.unpack_from("<I", self.pvd, 158)[0]
        self.root_len = struct.unpack_from("<I", self.pvd, 166)[0]
        self.volume_id = self.pvd[40:72].decode("ascii", "replace").strip()
        self.volume_set_id = self.pvd[190:318].decode("ascii", "replace").strip()
        self.entries = {}  # upper path -> (lba, size, dir_rec_offset)
        self._scan_dir(self.root_lba, self.root_len, "")

    def close(self):
        if self.f:
            self.f.close()
            self.f = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def _scan_dir(self, lba: int, length: int, prefix: str):
        base = lba * SECTOR_SIZE
        self.f.seek(base)
        data = self.f.read(length)
        pos = 0
        while pos < len(data):
            rlen = data[pos]
            if rlen == 0:
                pos = ((pos // SECTOR_SIZE) + 1) * SECTOR_SIZE
                continue
            flba = struct.unpack_from("<I", data, pos + 2)[0]
            flen = struct.unpack_from("<I", data, pos + 10)[0]
            flags = data[pos + 25]
            nlen = data[pos + 32]
            name = data[pos + 33:pos + 33 + nlen].decode("ascii", "replace")
            if name not in ("\x00", "\x01"):
                clean = name.split(";")[0]
                full = f"{prefix}{clean}".upper()
                if flags & 2:
                    self._scan_dir(flba, flen, full + "/")
                else:
                    self.entries[full] = (flba, flen, base + pos)
            pos += rlen

    def info(self, path: str):
        return self.entries[path.upper()]

    def read(self, path: str, offset: int = 0, size: int | None = None) -> bytes:
        lba, flen, _ = self.info(path)
        if size is None:
            size = flen - offset
        assert 0 <= offset and offset + size <= flen, f"Out of range read on {path}: {offset}+{size} > {flen}"
        self.f.seek(lba * SECTOR_SIZE + offset)
        return self.f.read(size)

    def read_at(self, lba: int, byte_offset: int, size: int) -> bytes:
        self.f.seek(lba * SECTOR_SIZE + byte_offset)
        return self.f.read(size)


def _pkf_search(entries, start: int, dircount: int, key: bytes) -> int:
    for i in range(start, len(entries)):
        if start == 0 and dircount < i:
            break
        if entries[i][0] == key:
            return i
    return -1


def _pkf_find(entries, dircount: int, iso: IsoReader, path: str) -> tuple[int, int, int]:
    """Return (entry_index, file_lba, dir_base_lba) matching FileIOLib::SearchFile."""
    lst = 0
    lba = 0
    base_lba = 0
    from sh2_pkf import encode_name
    for comp in path.split("/"):
        key = encode_name(comp)
        i = _pkf_search(entries, lst, dircount, key)
        assert i >= 0, f"PKF path not found: {path} (component {comp})"
        _, off, sz = entries[i]
        if lst == 0:
            iso_name = comp if "." in comp else comp + ".PKB"
            lba = iso.info(iso_name)[0]
            base_lba = 0
        else:
            base_lba = lba
            lba += off >> 7
        if sz & 0x80000000:
            lst += (sz & 0x7FFFFFFF) // 16
    return i, lba, base_lba


def pkf_dircount(tbl) -> int:
    return next((e[2] & 0x7FFFFFFF) // 16 for e in tbl.entries if e[2] & 0x80000000) - 1


def pkf_read(iso: IsoReader, tbl, dircount: int, path: str) -> bytes:
    """Read a PKFINFO.TBL leaf via FileIOLib::SearchFile (works for appended files too)."""
    idx, lba, _ = _pkf_find(tbl.entries, dircount, iso, path)
    return iso.read_at(lba, 0, tbl.entries[idx][2])


def patch_iso(
    src_iso: str,
    dst_iso: str,
    file_overrides: dict[str, bytes],
    root_overrides: dict[str, bytes] | None = None,
    lsd_sbtd_patches: dict[str, list[tuple[int, bytes]]] | None = None,
) -> dict:
    """Copy `src_iso` to `dst_iso` atomically and apply all localized overrides safely.

    - `root_overrides`: exact-size in-place overwrites for root ISO files (e.g. SLES_820.30).
    - `lsd_sbtd_patches`: {lsd_pkf_path: [(sbtd_pkt_payload_rel_off, new_bytes), ...]} written in-place!
    - `file_overrides`: PKFINFO.TBL leaf replacements (written in-place when fitting old sectors, else appended).
    """
    import shutil
    from sh2_pkf import PkfTable

    os.makedirs(os.path.dirname(os.path.abspath(dst_iso)), exist_ok=True)
    tmp_iso = dst_iso + ".tmp"
    shutil.copyfile(src_iso, tmp_iso)

    inplace = appended = sbtd_ok = root_ok = 0
    try:
        with IsoReader(tmp_iso) as iso:
            tbl_lba, tbl_size, _ = iso.info("PKFINFO.TBL")
            tbl = PkfTable(iso.read("PKFINFO.TBL"))
            dircount = pkf_dircount(tbl)
            root_lbas = {r: iso.info(r) for r in (root_overrides or {})}
            lsd_lbas = {p: _pkf_find(tbl.entries, dircount, iso, p)[1] for p in (lsd_sbtd_patches or {})}
            ovr_locs = {p: _pkf_find(tbl.entries, dircount, iso, p) for p in sorted(file_overrides)}
            pvd_orig = bytearray(iso.pvd)

        with open(tmp_iso, "r+b") as f:
            # 1. Root overrides (must be exact same size — in-place!)
            for rpath, data in (root_overrides or {}).items():
                lba, old_sz, _ = root_lbas[rpath]
                assert len(data) == old_sz, f"Root override {rpath} size mismatch: {len(data)} != {old_sz}"
                f.seek(lba * SECTOR_SIZE)
                f.write(data)
                root_ok += 1

            # 2. In-place LSD SBTD patches
            for lsd_path, patches in (lsd_sbtd_patches or {}).items():
                lsd_lba = lsd_lbas[lsd_path]
                for rel_off, new_bytes in patches:
                    f.seek(lsd_lba * SECTOR_SIZE + rel_off)
                    f.write(new_bytes)
                    sbtd_ok += 1

            # 3. PKFINFO leaf overrides (in-place if fits old sectors, else append)
            f.seek(0, os.SEEK_END)
            end_lba = f.tell() // SECTOR_SIZE
            for p, data in sorted(file_overrides.items()):
                idx, lba, base_lba = ovr_locs[p]
                key, off, old_sz = tbl.entries[idx]
                new_secs = (len(data) + SECTOR_SIZE - 1) // SECTOR_SIZE
                old_secs = (old_sz + SECTOR_SIZE - 1) // SECTOR_SIZE
                padded = data + b"\0" * (-len(data) % SECTOR_SIZE)
                if new_secs <= old_secs:
                    f.seek(lba * SECTOR_SIZE)
                    f.write(padded)
                    tbl.entries[idx][2] = len(data)
                    inplace += 1
                else:
                    at = end_lba
                    f.seek(at * SECTOR_SIZE)
                    f.write(padded)
                    end_lba += new_secs
                    tbl.entries[idx][1] = (at - base_lba) << 7
                    tbl.entries[idx][2] = len(data)
                    appended += 1

            assert end_lba <= DVD5_MAX_SECTORS, f"ISO exceeded DVD-5 limit: {end_lba} > {DVD5_MAX_SECTORS}"

            # 4. Rewrite PKFINFO.TBL in-place
            new_tbl = tbl.to_bytes()
            assert len(new_tbl) == tbl_size, f"PKFINFO.TBL size changed: {len(new_tbl)} != {tbl_size}"
            f.seek(tbl_lba * SECTOR_SIZE)
            f.write(new_tbl)

            # 5. Update PVD Volume Space Size (LE u32 @ 80, BE u32 @ 84)
            struct.pack_into("<I", pvd_orig, 80, end_lba)
            struct.pack_into(">I", pvd_orig, 84, end_lba)
            f.seek(16 * SECTOR_SIZE)
            f.write(pvd_orig)
            f.flush()
        os.replace(tmp_iso, dst_iso)
    except BaseException:
        if os.path.exists(tmp_iso):
            os.remove(tmp_iso)
        raise

    return {
        "dst_iso": dst_iso,
        "sectors": end_lba,
        "size_bytes": end_lba * SECTOR_SIZE,
        "inplace": inplace,
        "appended": appended,
        "sbtd_patches": sbtd_ok,
        "root_overrides": root_ok,
    }
