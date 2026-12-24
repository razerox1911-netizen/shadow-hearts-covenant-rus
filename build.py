#!/usr/bin/env python3
"""Unified reproducible build script for Shadow Hearts: Covenant (PAL) Russian Localization.

Usage:
  python3 build.py --disc1 input/disc1.iso --disc2 input/disc2.iso --out-dir build

Reads translations from localization/sh2_ru.db and Cyrillic fonts from fonts/cyrillic/.
Never modifies source ISOs. Builds both localized ISOs into --out-dir.
"""
import argparse
import hashlib
import json
import os
import sqlite3
import struct
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "tools"))

import sh2_codec
import sh2_iso
import sh2_msc
import sh2_msd
import sh2_msg
import sh2_pkf
import sh2_pkg
import sh2_sbtd
import sh2_sshmes
import sh2_tex


def sha256_file(path: str) -> tuple[str, str, str]:
    s256 = hashlib.sha256()
    s1 = hashlib.sha1()
    crc = 0
    with open(path, "rb") as f:
        while True:
            chunk = f.read(4 * 1024 * 1024)
            if not chunk:
                break
            s256.update(chunk)
            s1.update(chunk)
            crc = zlib.crc32(chunk, crc)
    return s256.hexdigest(), s1.hexdigest(), f"{crc & 0xFFFFFFFF:08X}"


def build_shared_overrides(conn: sqlite3.Connection, iso_d1: sh2_iso.IsoReader) -> tuple[dict[str, bytes], bytes]:
    """Build all non-LSD localized assets shared identically between Disc 1 and Disc 2."""
    tbl = sh2_pkf.PkfTable(iso_d1.read("PKFINFO.TBL"))

    def read_leaf(pkf_path: str) -> bytes:
        lf = tbl.by_path[pkf_path]
        return iso_d1.read(lf.container, lf.offset, lf.size)

    fnt2_ru = open(os.path.join(HERE, "fonts/cyrillic/fnt2_ru.bin"), "rb").read()
    fnt4_ru = open(os.path.join(HERE, "fonts/cyrillic/fnt4_ru.bin"), "rb").read()
    fnt5_ru = open(os.path.join(HERE, "fonts/cyrillic/fnt5_ru.bin"), "rb").read()

    ovr: dict[str, bytes] = {}

    # 1. Root ELF (2 disc-change system messages patched in-place, identical on D1 & D2)
    elf = bytearray(iso_d1.read("SLES_820.30"))
    for sid, off, max_len in (
        ("ELF:SLES:0x23eb70", 0x23EB70, 64),
        ("ELF:SLES:0x23ec40", 0x23EC40, 64),
    ):
        row = conn.execute("SELECT ru_text FROM strings WHERE id=? AND status_tr='translated'", (sid,)).fetchone()
        assert row, f"Missing ELF translation: {sid}"
        enc = sh2_codec.encode_ru(row[0])
        assert len(enc) < max_len, f"ELF string too long: {len(enc)} >= {max_len}"
        elf[off:off + max_len] = enc + b"\0" * (max_len - len(enc))
    elf_bytes = bytes(elf)
    print(f"  [ELF] Patched 2 disc messages in-place ({len(elf_bytes)} B)")

    # 2. Font-only containers: COMMON/CMNMENU.DAT (fnt4) and MENU/DAT/ENG/MFIELD.MSD (fnt5)
    cmn = bytearray(read_leaf("COMMON/CMNMENU.DAT"))
    cmn[0xAE0:0xAE0 + len(fnt4_ru)] = fnt4_ru
    ovr["COMMON/CMNMENU.DAT"] = bytes(cmn)

    mfield = bytearray(read_leaf("MENU/DAT/ENG/MFIELD.MSD"))
    mfield[0x80:0x80 + len(fnt5_ru)] = fnt5_ru
    ovr["MENU/DAT/ENG/MFIELD.MSD"] = bytes(mfield)
    print("  [FONTS] Patched fnt4 into COMMON/CMNMENU.DAT & fnt5 into MENU/DAT/ENG/MFIELD.MSD")

    # 3. COMMON/SSHMES.ENG (47 sections)
    sm_raw = read_leaf("COMMON/SSHMES.ENG")
    hdr_pad, secs = sh2_sshmes.parse(sm_raw)
    sm_rows = conn.execute(
        "SELECT offset_info, ru_text FROM strings WHERE resource_path='COMMON/SSHMES.ENG' AND status_tr='translated'"
    ).fetchall()
    by_sec: dict[int, dict[int, bytes]] = {}
    for off_info, ru in sm_rows:
        # sec=0:PC_N,idx=0
        sec_idx = int(off_info.split(",")[0].split("=")[1].split(":")[0])
        ent_idx = int(off_info.split(",")[1].split("=")[1])
        by_sec.setdefault(sec_idx, {})[ent_idx] = sh2_codec.encode_ru(ru)
    new_secs = [
        sh2_sshmes.rebuild_section(si, sec, by_sec.get(si, {}))
        for si, sec in enumerate(secs)
    ]
    ovr["COMMON/SSHMES.ENG"] = sh2_sshmes.build(hdr_pad, new_secs)
    print(f"  [SSHMES] Patched {len(sm_rows)} entries ({len(sm_raw)} -> {len(ovr['COMMON/SSHMES.ENG'])} B)")

    # 4. All FIELD/MPS/ENG/*.MSC scripts
    msc_rows = conn.execute(
        "SELECT resource_path, offset_info, ru_text FROM strings WHERE category IN ('msc_dialogue','msc_plate','msc_ui') AND status_tr='translated'"
    ).fetchall()
    msc_by_path: dict[str, dict[int, bytes]] = {}
    for rpath, off_info, ru in msc_rows:
        ip = int(off_info.split(",")[0].split("=")[1], 16)
        msc_by_path.setdefault(rpath, {})[ip] = sh2_codec.encode_ru(ru)
    for rpath, repl in sorted(msc_by_path.items()):
        raw = read_leaf(rpath)
        m = sh2_msc.Msc(raw)
        ovr[rpath] = m.rebuild(repl)
    print(f"  [MSC] Patched {len(msc_by_path)} field scripts ({len(msc_rows)} string sites)")

    # 5. MENU/DAT/ENG/* & MENU/MSD/ENG/*.MSD (+ fnt2 inside CMDMENU.MSD att1!)
    msd_rows = conn.execute(
        "SELECT id, resource_path, offset_info, ru_text FROM strings WHERE category IN ('msd_menu','msd_library','msd_profile') AND status_tr='translated'"
    ).fetchall()
    msd_by_path: dict[str, list[tuple[str, int, int, int, bytes]]] = {}
    for sid, rpath, off_info, ru in msd_rows:
        # base=0x...,co=0x...,ty=...,rec=0x...+p0,ap=0x...
        parts = dict(kv.split("=") for kv in off_info.split(","))
        co = int(parts["co"], 16)
        rec_s, p_s = parts["rec"].split("+p")
        rec = int(rec_s, 16)
        p_idx = int(p_s)
        scope = sid.split(":")[2]
        msd_by_path.setdefault(rpath, []).append((scope, co, rec, p_idx, sh2_codec.encode_ru(ru)))

    for rpath, items in sorted(msd_by_path.items()):
        raw = read_leaf(rpath)
        rebuilt = bytearray(sh2_msd.rebuild_msd(raw, items))
        if rpath == "MENU/DAT/ENG/CMDMENU.MSD":
            # Locate att1 dynamically in case root prefix ever grows
            _, new_atts = sh2_msd.find_attaches(bytes(rebuilt))
            fnt2_off = new_atts[1][0]
            assert new_atts[1][2] == len(fnt2_ru), f"CMDMENU att1 size mismatch: {new_atts[1][2]}"
            rebuilt[fnt2_off:fnt2_off + len(fnt2_ru)] = fnt2_ru
        ovr[rpath] = bytes(rebuilt)
    print(f"  [MSD/MDT] Patched {len(msd_by_path)} menu files ({len(msd_rows)} string sites + fnt2 in CMDMENU.MSD)")

    # 6. PKG embedded `msg` tables (+ fnt2 in SHOP/TAILOR/SAVELOAD!)
    msg_rows = conn.execute(
        "SELECT resource_path, offset_info, ru_text FROM strings WHERE category='msg_ui' AND status_tr='translated'"
    ).fetchall()
    msg_by_pkg: dict[str, dict[int, dict[int, bytes]]] = {}
    for rpath, off_info, ru in msg_rows:
        parts = dict(kv.split("=") for kv in off_info.split(","))
        pkg_idx = int(parts["pkg_idx"])
        msg_idx = int(parts["msg_idx"])
        msg_by_pkg.setdefault(rpath, {}).setdefault(pkg_idx, {})[msg_idx] = sh2_codec.encode_ru(ru) + b"\0"

    fnt2_pkg_map = {
        "SHOP/SHOP.DAT": 25,
        "SHOP/TAILOR.DAT": 28,
        "SAVELOAD/SAVELOAD.DAT": 48,
    }
    for rpath in sorted(set(msg_by_pkg) | set(fnt2_pkg_map)):
        entries = sh2_pkg.unpack(read_leaf(rpath))
        if rpath in msg_by_pkg:
            for ei, repl in msg_by_pkg[rpath].items():
                strs, cnt, _ = sh2_msg.parse(entries[ei].data)
                for mi, nb in repl.items():
                    strs[mi] = nb
                new_m = sh2_msg.build(strs, align=16)
                entries[ei] = sh2_pkg.PkgEntry(entries[ei].ext, entries[ei].ext_raw, new_m)
        if rpath in fnt2_pkg_map:
            fi = fnt2_pkg_map[rpath]
            assert len(entries[fi].data) == len(fnt2_ru)
            entries[fi] = sh2_pkg.PkgEntry(entries[fi].ext, entries[fi].ext_raw, fnt2_ru)
        ovr[rpath] = sh2_pkg.pack(entries)

    # Mirror WMAP0.DAT msg blobs identically into WMAP1..4.DAT!
    wmap_msgs = msg_by_pkg.get("WORLDMAP/WMAP0.DAT", {})
    for wi in range(1, 5):
        wp = f"WORLDMAP/WMAP{wi}.DAT"
        entries = sh2_pkg.unpack(read_leaf(wp))
        for ei, repl in wmap_msgs.items():
            strs, cnt, _ = sh2_msg.parse(entries[ei].data)
            for mi, nb in repl.items():
                strs[mi] = nb
            new_m = sh2_msg.build(strs, align=16)
            entries[ei] = sh2_pkg.PkgEntry(entries[ei].ext, entries[ei].ext_raw, new_m)
        ovr[wp] = sh2_pkg.pack(entries)
    print(f"  [PKG/msg] Patched {len(msg_by_pkg) + 4} PKG archives (+ fnt2 in SHOP/TAILOR/SAVELOAD)")

    # 7. Localized UI textures: OPENING/OPENING.DAT[0] (disclaimer + credit) and [10] ("Нажмите START")
    # Reuse ovr["OPENING/OPENING.DAT"] if msg[32] was already patched in step 6!
    op_disc_png = os.path.join(HERE, "graphics/localized/opening_0_ru.png")
    op_ru_png = os.path.join(HERE, "graphics/localized/opening_10_ru.png")
    if os.path.exists(op_disc_png) or os.path.exists(op_ru_png):
        from PIL import Image
        op_base = ovr.get("OPENING/OPENING.DAT") or read_leaf("OPENING/OPENING.DAT")
        op_entries = sh2_pkg.unpack(op_base)
        if os.path.exists(op_disc_png):
            im_disc = Image.open(op_disc_png)
            new_disc = sh2_tex.encode_tex_8bpp(im_disc, op_entries[0].data, 0)
            op_entries[0] = sh2_pkg.PkgEntry(op_entries[0].ext, op_entries[0].ext_raw, new_disc)
            print("  [TEX] Patched OPENING/OPENING.DAT[0] (RU disclaimer + credit)")
        if os.path.exists(op_ru_png):
            im_ru = Image.open(op_ru_png)
            new_tex = sh2_tex.encode_tex_8bpp(im_ru, op_entries[10].data, 0)
            op_entries[10] = sh2_pkg.PkgEntry(op_entries[10].ext, op_entries[10].ext_raw, new_tex)
            print("  [TEX] Patched OPENING/OPENING.DAT[10] ('Нажмите START')")
        ovr["OPENING/OPENING.DAT"] = sh2_pkg.pack(op_entries)

    # 8. Cyrillic battle banner font: BTLDATA/BTL_000.ENG[0] + BATTLE.BIN table remap (5 bytes)
    btl_banner_bin = os.path.join(HERE, "fonts/cyrillic/btl_banner_tex0_ru.bin")
    battle_bin_bytes = None
    if os.path.exists(btl_banner_bin):
        import build_battle_banner_font as bbf
        btl_entries = sh2_pkg.unpack(read_leaf("BTLDATA/BTL_000.ENG"))
        tex0_ru = open(btl_banner_bin, "rb").read()
        assert len(tex0_ru) == len(btl_entries[0].data)
        btl_entries[0] = sh2_pkg.PkgEntry(btl_entries[0].ext, btl_entries[0].ext_raw, tex0_ru)
        ovr["BTLDATA/BTL_000.ENG"] = sh2_pkg.pack(btl_entries)

        btl_raw = bytearray(iso_d1.read("BATTLE.BIN"))
        t_off = bbf.BTL_BIN_TABLE_OFF
        new_tbl = bbf.get_btl_bin_new_table()
        assert bytes(btl_raw[t_off:t_off + len(bbf.BTL_BIN_ORIG_TABLE)]) == bbf.BTL_BIN_ORIG_TABLE
        btl_raw[t_off:t_off + len(new_tbl)] = new_tbl
        battle_bin_bytes = bytes(btl_raw)
        n_diff = sum(a != b for a, b in zip(bbf.BTL_BIN_ORIG_TABLE, new_tbl))
        print(f"  [BTL FONT] Patched BTLDATA/BTL_000.ENG[0] + BATTLE.BIN banner char table ({n_diff} bytes)")

    return ovr, elf_bytes, battle_bin_bytes


def build_lsd_sbtd_patches(conn: sqlite3.Connection, iso: sh2_iso.IsoReader, disc_num: str) -> dict[str, list[tuple[int, bytes]]]:
    """Build in-place SBTD ENG sub-pack patches for every LSD on a disc."""
    fnt3_ru = open(os.path.join(HERE, "fonts/cyrillic/fnt3_ru.bin"), "rb").read()
    rows = conn.execute(
        "SELECT scene, msg_id, ru_text FROM strings WHERE category='sbtd_cutscene' AND discs=? AND status_tr='translated'",
        (disc_num,),
    ).fetchall()
    tr_map: dict[tuple[str, int, int], bytes] = {}
    for lsd_name, msg_id, ru in rows:
        ci, li = map(int, msg_id.split(":"))
        tr_map[(lsd_name, ci, li)] = sh2_codec.encode_ru(ru)

    tbl = sh2_pkf.PkfTable(iso.read("PKFINFO.TBL"))
    lsd_leaves = [lf for lf in tbl.leaves if lf.container == "LSD.PKB"]
    patches: dict[str, list[tuple[int, bytes]]] = {}

    for lf in lsd_leaves:
        lsd_name = lf.path.split("/")[-1]
        res = sh2_sbtd.read_lsd_sbtd(iso, lf)
        if res is None:
            continue
        _, pkt_locs, raw_sb = res

        ranges = sh2_sbtd.split_packs(raw_sb)
        s0, e0 = ranges[0]
        eng_budget = e0 - s0
        phdr, fo, fnt_pre, cues = sh2_sbtd.parse_pack(raw_sb[s0:e0])
        new_fnt_pre = fnt3_ru + fnt_pre[len(fnt3_ru):]
        new_cues = [
            c._replace(
                line0=tr_map.get((lsd_name, ci, 0), c.line0),
                line1=tr_map.get((lsd_name, ci, 1), c.line1),
            )
            for ci, c in enumerate(cues)
        ]
        new_eng_pack = sh2_sbtd.rebuild_pack(phdr, fo, new_fnt_pre, new_cues, pad_to=eng_budget)
        assert len(new_eng_pack) == eng_budget

        # Slice `new_eng_pack` back across the exact original packet locations (in-place!)
        cursor = 0
        file_patches = []
        for pkt_off, pkt_sz in pkt_locs:
            if cursor >= len(new_eng_pack):
                break
            take = min(pkt_sz, len(new_eng_pack) - cursor)
            file_patches.append((pkt_off, new_eng_pack[cursor:cursor + take]))
            cursor += take
        assert cursor == len(new_eng_pack)
        patches[lf.path] = file_patches

    print(f"  [SBTD D{disc_num}] Built in-place patches for {len(patches)} LSD cutscenes")
    return patches


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--disc1", default=os.path.join(HERE, "input/disc1.iso"))
    ap.add_argument("--disc2", default=os.path.join(HERE, "input/disc2.iso"))
    ap.add_argument("--out-dir", default=os.path.join(HERE, "build"))
    ap.add_argument("--db", default=os.path.join(HERE, "localization/sh2_ru.db"))
    args = ap.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    conn = sqlite3.connect(args.db)

    print("=== Building shared localized assets ===")
    with sh2_iso.IsoReader(args.disc1) as iso1:
        ovr, elf_bytes, battle_bin_bytes = build_shared_overrides(conn, iso1)
        sbtd_d1 = build_lsd_sbtd_patches(conn, iso1, "1")
    with sh2_iso.IsoReader(args.disc2) as iso2:
        sbtd_d2 = build_lsd_sbtd_patches(conn, iso2, "2")
    conn.close()

    results = {}
    for disc_num, src_iso, elf_name, sbtd_p, out_name in (
        ("1", args.disc1, "SLES_820.30", sbtd_d1, "Shadow_Hearts_Covenant_RU_Disc_1.iso"),
        ("2", args.disc2, "SLES_820.31", sbtd_d2, "Shadow_Hearts_Covenant_RU_Disc_2.iso"),
    ):
        dst_iso = os.path.join(args.out_dir, out_name)
        print(f"\n=== Patching Disc {disc_num}: {dst_iso} ===")
        root_ovr = {elf_name: elf_bytes}
        if battle_bin_bytes is not None:
            root_ovr["BATTLE.BIN"] = battle_bin_bytes
        info = sh2_iso.patch_iso(
            src_iso=src_iso,
            dst_iso=dst_iso,
            file_overrides=ovr,
            root_overrides=root_ovr,
            lsd_sbtd_patches=sbtd_p,
        )
        s256, s1, crc = sha256_file(dst_iso)
        info.update({"sha256": s256, "sha1": s1, "crc32": crc})
        results[f"disc{disc_num}"] = info
        print(f"  DONE: {info['size_bytes']} B ({info['sectors']} sectors), inplace={info['inplace']}, appended={info['appended']}, sbtd={info['sbtd_patches']}")
        print(f"  SHA-256: {s256}")

    os.makedirs(os.path.join(HERE, "logs"), exist_ok=True)
    with open(os.path.join(HERE, "logs/build_report.json"), "w", encoding="utf-8") as o:
        json.dump(results, o, indent=2)
    print("\nBuild report saved to logs/build_report.json")


if __name__ == "__main__":
    main()
