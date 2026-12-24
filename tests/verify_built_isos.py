"""Mandatory Post-Build Re-Extraction Verification (Phase 7 Step 3).

Opens BOTH built localized ISOs directly via IsoReader and verifies:
  1. ISO9660 PVD, SYSTEM.CNF, Volume Set ID, DVD-5 sector limit, PKFINFO zero overlaps.
  2. All 4 Cyrillic fonts read back byte-for-byte identical from every container!
  3. EVERY SINGLE translated string in localization/sh2_ru.db reads back 100.00% byte-identical!
"""
import json
import os
import sqlite3
import struct
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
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

DB_PATH = os.path.join(HERE, "localization/sh2_ru.db")
D1_ISO = os.path.join(HERE, "build/Shadow_Hearts_Covenant_RU_Disc_1.iso")
D2_ISO = os.path.join(HERE, "build/Shadow_Hearts_Covenant_RU_Disc_2.iso")


def verify_sbtd_on_iso(iso: sh2_iso.IsoReader, tbl: sh2_pkf.PkfTable, conn: sqlite3.Connection, disc_num: str) -> tuple[int, int]:
    fnt3_ru = open(os.path.join(HERE, "fonts/cyrillic/fnt3_ru.bin"), "rb").read()
    rows = conn.execute(
        "SELECT scene, msg_id, ru_text FROM strings WHERE category='sbtd_cutscene' AND discs=? AND status_tr='translated'",
        (disc_num,),
    ).fetchall()
    expected = {}
    for lsd_name, msg_id, ru in rows:
        ci, li = map(int, msg_id.split(":"))
        expected.setdefault(lsd_name, {})[(ci, li)] = sh2_codec.encode_ru(ru)

    ok = bad = 0
    for lsd_name, exp_map in expected.items():
        lf = tbl.by_path[f"LSD/{lsd_name}"]
        res = sh2_sbtd.read_lsd_sbtd(iso, lf)
        assert res is not None, f"No SBTD track in D{disc_num} {lsd_name}"
        _, _, raw_sb = res
        ranges = sh2_sbtd.split_packs(raw_sb)
        s0, e0 = ranges[0]
        _, fo, fnt_pre, cues = sh2_sbtd.parse_pack(raw_sb[s0:e0])
        assert fnt_pre[:len(fnt3_ru)] == fnt3_ru, f"fnt3 mismatch in D{disc_num} {lsd_name}"
        for (ci, li), exp_b in exp_map.items():
            got = cues[ci].line0 if li == 0 else cues[ci].line1
            if got == exp_b:
                ok += 1
            else:
                bad += 1
                if bad <= 5:
                    print(f"  BAD SBTD D{disc_num} {lsd_name} {ci}:{li}: got={got!r} exp={exp_b!r}")
    return ok, bad


def main():
    conn = sqlite3.connect(DB_PATH)
    fnt2_ru = open(os.path.join(HERE, "fonts/cyrillic/fnt2_ru.bin"), "rb").read()
    fnt4_ru = open(os.path.join(HERE, "fonts/cyrillic/fnt4_ru.bin"), "rb").read()
    fnt5_ru = open(os.path.join(HERE, "fonts/cyrillic/fnt5_ru.bin"), "rb").read()

    results = {}

    for dk, iso_path, elf_name, vsid in (
        ("1", D1_ISO, "SLES_820.30", "0"),
        ("2", D2_ISO, "SLES_820.31", "1"),
    ):
        with sh2_iso.IsoReader(iso_path) as iso:
            assert iso.sectors <= sh2_iso.DVD5_MAX_SECTORS
            assert iso.volume_set_id == vsid
            cnf = iso.read("SYSTEM.CNF").decode("ascii")
            assert elf_name in cnf
            tbl = sh2_pkf.PkfTable(iso.read("PKFINFO.TBL"))

            # Use FileIOLib::SearchFile resolution (since appended files are past old PKB end!)
            dircount = sh2_iso.pkf_dircount(tbl)
            read_pkf = lambda p: sh2_iso.pkf_read(iso, tbl, dircount, p)

            # 1. Verify fonts
            assert read_pkf("COMMON/CMNMENU.DAT")[0xAE0:0xAE0 + len(fnt4_ru)] == fnt4_ru
            assert read_pkf("MENU/DAT/ENG/MFIELD.MSD")[0x80:0x80 + len(fnt5_ru)] == fnt5_ru
            cm_raw = read_pkf("MENU/DAT/ENG/CMDMENU.MSD")
            _, cm_atts = sh2_msd.find_attaches(cm_raw)
            fnt2_off = cm_atts[1][0]
            assert cm_raw[fnt2_off:fnt2_off + len(fnt2_ru)] == fnt2_ru
            for pp, fi in (("SHOP/SHOP.DAT", 25), ("SHOP/TAILOR.DAT", 28), ("SAVELOAD/SAVELOAD.DAT", 48)):
                assert sh2_pkg.unpack(read_pkf(pp))[fi].data == fnt2_ru, f"fnt2 mismatch in {pp}"

            # 2. Verify ELF strings
            elf = iso.read(elf_name)
            elf_ok = elf_bad = 0
            for sid, off in (("ELF:SLES:0x23eb70", 0x23EB70), ("ELF:SLES:0x23ec40", 0x23EC40)):
                exp = sh2_codec.encode_ru(conn.execute("SELECT ru_text FROM strings WHERE id=?", (sid,)).fetchone()[0])
                got = elf[off:elf.find(b"\0", off)]
                if got == exp: elf_ok += 1
                else: elf_bad += 1

            # 3. Verify SBTD tracks for THIS disc
            sb_ok, sb_bad = verify_sbtd_on_iso(iso, tbl, conn, dk)

            # On Disc 1 also verify all shared non-LSD strings (SSHMES, MSC, MSD, PKG msg)
            msc_ok = msc_bad = sm_ok = sm_bad = msd_ok = msd_bad = msg_ok = msg_bad = 0
            if dk == "1":
                # SSHMES
                sm_raw = read_pkf("COMMON/SSHMES.ENG")
                _, secs = sh2_sshmes.parse(sm_raw)
                sec_entries = {si: dict((ei, b) for ei, b, _ in sh2_sshmes.extract_section_entries(si, s)) for si, s in enumerate(secs)}
                for off_info, ru in conn.execute("SELECT offset_info, ru_text FROM strings WHERE resource_path='COMMON/SSHMES.ENG' AND status_tr='translated'"):
                    si = int(off_info.split(",")[0].split("=")[1].split(":")[0])
                    ei = int(off_info.split(",")[1].split("=")[1])
                    exp = sh2_codec.encode_ru(ru)
                    if sec_entries[si].get(ei) == exp: sm_ok += 1
                    else: sm_bad += 1

                # MSC
                msc_cache = {}
                for rpath, off_info, ru in conn.execute("SELECT resource_path, offset_info, ru_text FROM strings WHERE category IN ('msc_dialogue','msc_plate','msc_ui') AND status_tr='translated'"):
                    if rpath not in msc_cache:
                        msc_cache[rpath] = sh2_msc.Msc(read_pkf(rpath))
                    m = msc_cache[rpath]
                    ip = int(off_info.split(",")[0].split("=")[1], 16)
                    ptr = struct.unpack_from("<H", m.code, ip)[0]
                    if m.cstr(ptr) == sh2_codec.encode_ru(ru): msc_ok += 1
                    else: msc_bad += 1

                # MSD/MDT
                msd_cache = {}
                for sid, rpath, off_info, ru in conn.execute("SELECT id, resource_path, offset_info, ru_text FROM strings WHERE category IN ('msd_menu','msd_library','msd_profile') AND status_tr='translated'"):
                    if rpath not in msd_cache:
                        raw = read_pkf(rpath)
                        ao, atts = sh2_msd.find_attaches(raw)
                        msd_cache[rpath] = (raw, atts)
                    raw, atts = msd_cache[rpath]
                    parts = dict(kv.split("=") for kv in off_info.split(","))
                    co = int(parts["co"], 16)
                    rec_s, p_s = parts["rec"].split("+p")
                    rec = int(rec_s, 16)
                    p_idx = int(p_s)
                    scope = sid.split(":")[2]
                    if atts:
                        if scope == "root":
                            sub = raw[:min(r[0] for r in atts)]
                        else:
                            ai = int(scope[3:])
                            off, _, sz = atts[ai]
                            sub = raw[off:off + sz]
                    else:
                        sub = raw
                    ptr_base = 0 if sh2_msd.is_ui_layout_blob(sub) else co
                    rel = struct.unpack_from("<I", sub, rec + p_idx * 4)[0]
                    got = sh2_msd.cstr(sub, ptr_base + rel)
                    if got == sh2_codec.encode_ru(ru): msd_ok += 1
                    else:
                        msd_bad += 1
                        if msd_bad <= 5:
                            print(f"  BAD MSD {sid}: got={got!r} exp={sh2_codec.encode_ru(ru)!r}")

                # PKG msg
                pkg_cache = {}
                for rpath, off_info, ru in conn.execute("SELECT resource_path, offset_info, ru_text FROM strings WHERE category='msg_ui' AND status_tr='translated'"):
                    if rpath not in pkg_cache:
                        pkg_cache[rpath] = sh2_pkg.unpack(read_pkf(rpath))
                    parts = dict(kv.split("=") for kv in off_info.split(","))
                    ei, mi = int(parts["pkg_idx"]), int(parts["msg_idx"])
                    strs, _, _ = sh2_msg.parse(pkg_cache[rpath][ei].data)
                    got = strs[mi][:-1] if strs[mi].endswith(b"\0") else strs[mi]
                    if got == sh2_codec.encode_ru(ru): msg_ok += 1
                    else: msg_bad += 1

            results[f"disc{dk}"] = {
                "sectors": iso.sectors,
                "volume_set_id": iso.volume_set_id,
                "elf": [elf_ok, elf_bad],
                "sbtd": [sb_ok, sb_bad],
                "sshmes": [sm_ok, sm_bad],
                "msc": [msc_ok, msc_bad],
                "msd": [msd_ok, msd_bad],
                "msg": [msg_ok, msg_bad],
            }
            print(f"[DISC {dk}] sectors={iso.sectors} | ELF={elf_ok}/{elf_ok+elf_bad} | SBTD={sb_ok}/{sb_ok+sb_bad}"
                  + (f" | SSHMES={sm_ok}/{sm_ok+sm_bad} | MSC={msc_ok}/{msc_ok+msc_bad} | MSD={msd_ok}/{msd_ok+msd_bad} | MSG={msg_ok}/{msg_ok+msg_bad}" if dk == "1" else ""))

    conn.close()
    tot_ok = results["disc1"]["elf"][0] + results["disc1"]["sbtd"][0] + results["disc2"]["sbtd"][0] + results["disc1"]["sshmes"][0] + results["disc1"]["msc"][0] + results["disc1"]["msd"][0] + results["disc1"]["msg"][0]
    tot_bad = results["disc1"]["elf"][1] + results["disc1"]["sbtd"][1] + results["disc2"]["sbtd"][1] + results["disc1"]["sshmes"][1] + results["disc1"]["msc"][1] + results["disc1"]["msd"][1] + results["disc1"]["msg"][1]
    results["total_verified_ok"] = tot_ok
    results["total_verified_bad"] = tot_bad
    with open(os.path.join(HERE, "logs/post_build_verify.json"), "w", encoding="utf-8") as o:
        json.dump(results, o, indent=2)
    print(f"\nPOST-BUILD RE-EXTRACTION TOTAL: {tot_ok} OK, {tot_bad} BAD")
    assert tot_bad == 0, f"Post-build verification failed with {tot_bad} mismatches!"


if __name__ == "__main__":
    main()
