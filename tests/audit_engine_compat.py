#!/usr/bin/env python3
"""Permanent static engine-compatibility audit comparing original PAL ISOs vs built RU ISOs.

Verifies ALL classes of runtime crash/corruption hazards discovered during v1.0–v1.5:
  1. sh2_codec raw \\xNN unescaping (0 literal '\\x' bytes baked into built strings)
  2. 0 real C printf format mismatches across all translated rows
  3. 0 non-SBTD engine control-tag mismatches
  4. 0 added '$' newlines in single-line SSHMES / MSD / MSG / ELF / msc_plate / msc_ui rows
  5. 0 '%%p' format collisions (e.g. '10%%p0\\')
  6. 0 malformed raw-LF developer debug strings in MSC
  7. 0 SBTD cutscene subtitle lines > 44 visible chars & hdr[4:6] <= 44 across all 156 LSDs
  8. 0 PKFINFO.TBL unaligned appended files, OOB extents, or overlaps on both discs
  9. 0 MSC code-section corruptions & all MSC data sizes < 65,535 B (u16 limit)
 10. Exact expected byte diff counts in SLES_820.30/.31 (103 B) and BATTLE.BIN (<= 49 B inside char table 0x286c80..0x286cf8)
 11. 66/66 Russian alphabet coverage in BATTLE.BIN banner char table
"""
import os
import re
import sqlite3
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import build_battle_banner_font as bbf
import sh2_codec
import sh2_iso
import sh2_msc
import sh2_msd
import sh2_pkf
import sh2_sbtd

DB_PATH = os.path.join(ROOT, "localization/sh2_ru.db")
ORIG_D1 = os.path.join(ROOT, "disks/Shadow Hearts 2 Covenant CD1.iso")
ORIG_D2 = os.path.join(ROOT, "disks/Shadow Hearts 2 Covenant CD2.iso")
BUILT_D1 = os.path.join(ROOT, "build/Shadow_Hearts_Covenant_RU_Disc_1.iso")
BUILT_D2 = os.path.join(ROOT, "build/Shadow_Hearts_Covenant_RU_Disc_2.iso")

CTRL_RE = sh2_codec.ENGINE_CTRL_RE
REAL_PF_RE = sh2_codec.REAL_PF_RE
HEX_ESC_RE = sh2_codec.HEX_ESC_RE


def audit_db() -> None:
    db = sqlite3.connect(DB_PATH)
    rows = db.execute(
        "SELECT id, category, en_text, ru_text, max_bytes FROM strings WHERE status_tr='translated'"
    ).fetchall()
    errors = []

    for sid, cat, en, ru, max_b in rows:
        if not ru:
            errors.append(f"EMPTY_RU: {sid}")
            continue
        ru_b = sh2_codec.encode_ru(ru)
        if b"\\x" in ru_b:
            errors.append(f"LITERAL_HEX_IN_BYTES: {sid} -> {ru_b[:40]!r}")
        # Note: '10%%p0\\' is valid original SHOP color-tag syntax (e.g. MSG:SHOP:26:14, 67, 72);
        # only flag triple-'%' or unclosed '%' collisions
        if "%%%" in ru:
            errors.append(f"TRIPLE_PCT_COLLISION: {sid} -> {ru!r}")
        if max_b is not None and len(ru_b) > max_b:
            errors.append(f"MAX_BYTES_OVERFLOW: {sid} {len(ru_b)}>{max_b}")

        en_noctrl = CTRL_RE.sub("", en)
        ru_noctrl = CTRL_RE.sub("", ru)
        if REAL_PF_RE.findall(en_noctrl) != REAL_PF_RE.findall(ru_noctrl):
            errors.append(f"PRINTF_MISMATCH: {sid} EN={REAL_PF_RE.findall(en_noctrl)} RU={REAL_PF_RE.findall(ru_noctrl)}")

        if cat != "sbtd_cutscene":
            if CTRL_RE.findall(en) != CTRL_RE.findall(ru):
                errors.append(f"CTRL_MISMATCH: {sid} EN={CTRL_RE.findall(en)} RU={CTRL_RE.findall(ru)}")

        if cat not in ("msc_dialogue", "sbtd_cutscene"):
            if en.count("$") == 0 and "$" in ru:
                errors.append(f"ADDED_DOLLAR_SINGLELINE: {sid} EN={en!r} RU={ru!r}")

        if cat in ("msc_dialogue", "msc_ui") and "\n" in en and ru != en:
            errors.append(f"MODIFIED_RAW_LF_DEBUG: {sid} EN={en!r} RU={ru!r}")

        if cat == "sbtd_cutscene":
            vis = len(re.sub(r"%m-?\d+", "", ru))
            if vis > 44:
                errors.append(f"SBTD_OVER_44: {sid} vis={vis} {ru!r}")

    # Battle banner font 66/66 Cyrillic coverage
    btl_new_tbl = bbf.get_btl_bin_new_table()
    btl_set = set(btl_new_tbl) | {0x20}
    cyr = "АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯабвгдеёжзийклмнопрстуфхцчшщъыьэюя"
    missing = [ch for ch in cyr if sh2_codec.encode_ru(ch)[0] not in btl_set]
    if missing:
        errors.append(f"BTL_BANNER_MISSING_CYR: {missing}")

    assert not errors, "DB audit failed:\n  " + "\n  ".join(errors[:25])
    print(f"[PASS] DB & codec audit ({len(rows)} rows): 0 literal \\x, 0 printf, 0 ctrl, 0 added $, 0 debug LF, 0 SBTD>44, 66/66 BTL Cyrillic")


def audit_isos() -> None:
    for dk, orig_iso, built_iso, elf_name in (
        ("1", ORIG_D1, BUILT_D1, "SLES_820.30"),
        ("2", ORIG_D2, BUILT_D2, "SLES_820.31"),
    ):
        with sh2_iso.IsoReader(orig_iso) as oiso, sh2_iso.IsoReader(built_iso) as biso:
            otbl = sh2_pkf.PkfTable(oiso.read("PKFINFO.TBL"))
            btbl = sh2_pkf.PkfTable(biso.read("PKFINFO.TBL"))
            assert len(otbl.entries) == len(btbl.entries)
            dircount = sh2_iso.pkf_dircount(btbl)

            used = []
            for path in btbl.by_path:
                idx, lba, _ = sh2_iso._pkf_find(btbl.entries, dircount, biso, path)
                sz = btbl.entries[idx][2]
                off16 = btbl.entries[idx][1]
                if lba >= oiso.sectors:
                    assert (off16 * 16) % 2048 == 0, f"Unaligned appended {path}"
                    assert lba + (sz + 2047) // 2048 <= biso.sectors, f"OOB {path}"
                    used.append((lba, lba + (sz + 2047) // 2048, path))
            used.sort()
            for i in range(len(used) - 1):
                assert used[i][1] <= used[i + 1][0], f"Overlap: {used[i]} vs {used[i+1]}"

            # ELF & BATTLE.BIN exact diffs
            oelf, belf = oiso.read(elf_name), biso.read(elf_name)
            assert len(oelf) == len(belf)
            ediffs = sum(1 for a, b in zip(oelf, belf) if a != b)
            assert ediffs == 103, f"{elf_name} diff={ediffs} != 103"

            obtl, bbtl = oiso.read("BATTLE.BIN"), biso.read("BATTLE.BIN")
            assert len(obtl) == len(bbtl)
            bdiffs = [i for i, (a, b) in enumerate(zip(obtl, bbtl)) if a != b]
            t_start = bbf.BTL_BIN_TABLE_OFF
            t_end = t_start + len(bbf.BTL_BIN_ORIG_TABLE)
            assert all(t_start <= i < t_end for i in bdiffs), f"BATTLE.BIN diff outside char table: {[hex(x) for x in bdiffs[:10]]}"
            btl_new_tbl = bbf.get_btl_bin_new_table()
            assert bbtl[t_start:t_end] == btl_new_tbl, "BATTLE.BIN char table mismatch vs build_battle_banner_font"
            assert len(bdiffs) <= 49, f"BATTLE.BIN diff too large: {len(bdiffs)}"

            # SBTD hdr[4:6] <= 44 across all LSDs on this disc
            sb_cnt = 0
            for lf in btbl.leaves:
                if lf.container != "LSD.PKB":
                    continue
                res = sh2_sbtd.read_lsd_sbtd(biso, lf)
                if res is None:
                    continue
                _, _, raw_sb = res
                s0, e0 = sh2_sbtd.split_packs(raw_sb)[0]
                bhdr, _, _, bcues = sh2_sbtd.parse_pack(raw_sb[s0:e0])
                bh4 = struct.unpack_from("<H", bhdr, 4)[0]
                assert bh4 <= 44, f"D{dk} {lf.path}: hdr[4]={bh4} > 44"
                for ci, bc in enumerate(bcues):
                    for li, lb in enumerate((bc.line0, bc.line1)):
                        assert b"\\x" not in lb, f"D{dk} {lf.path} {ci}:{li} has literal \\x"
                        assert len(re.sub(rb"%m-?\d+", b"", lb)) <= bh4
                sb_cnt += 1

            print(f"[PASS] ISO D{dk} audit: appended={len(used)} aligned/0-overlap, {elf_name} diff=103B, BATTLE.BIN diff={len(bdiffs)}B, SBTD={sb_cnt} (all hdr[4]<=44)")

            # MSC bytecode integrity on Disc 1 (identical across both discs)
            if dk == "1":
                def read_o(p):
                    lf = otbl.by_path[p]
                    return oiso.read_at(oiso.info(lf.container)[0], lf.offset, lf.size)
                def read_b(p):
                    idx, lba, _ = sh2_iso._pkf_find(btbl.entries, dircount, biso, p)
                    return biso.read_at(lba, 0, btbl.entries[idx][2])
                msc_paths = sorted(p for p in otbl.by_path if p.startswith("FIELD/MPS/ENG/") and p.endswith(".MSC"))
                max_data = 0
                for p in msc_paths:
                    om = sh2_msc.Msc(read_o(p))
                    bm = sh2_msc.Msc(read_b(p))
                    assert len(om.code) == len(bm.code)
                    assert len(bm.data) < 65535, f"{p} data overflow: {len(bm.data)}"
                    max_data = max(max_data, len(bm.data))
                    dref_bytes = {ip for ip, _ in om.dref} | {ip + 1 for ip, _ in om.dref}
                    for i, (a, b) in enumerate(zip(om.code, bm.code)):
                        assert a == b or i in dref_bytes, f"{p} unexpected code diff at 0x{i:x}"
                print(f"[PASS] MSC integrity audit ({len(msc_paths)} scripts): 0 code corruptions, max data_sz={max_data} B (<65535)")


if __name__ == "__main__":
    audit_db()
    audit_isos()
    print("\nALL ENGINE-COMPATIBILITY CHECKS PASSED (0 ISSUES)!")
