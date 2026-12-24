"""Dry-run build budget check for all 156 Russian SBTD tracks & all 546 Russian MSC scripts."""
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(__file__))
import sh2_codec
import sh2_msc
import sh2_sbtd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(ROOT, "localization/sh2_ru.db")


def check_sbtd_budgets(conn):
    fnt3_ru = open(os.path.join(ROOT, "fonts/cyrillic/fnt3_ru.bin"), "rb").read()
    # Fetch all translated sbtd lines grouped by (disc, lsd_name)
    rows = conn.execute(
        "SELECT id, discs, scene, msg_id, ru_text FROM strings WHERE category='sbtd_cutscene' AND status_tr='translated'"
    ).fetchall()
    tr_map = {}
    for sid, disc, lsd_name, msg_id, ru in rows:
        ci, li = map(int, msg_id.split(":"))
        tr_map[(disc, lsd_name, ci, li)] = sh2_codec.encode_ru(ru)

    over = []
    tot = 0
    for dk, disc_num in (("disc1", "1"), ("disc2", "2")):
        sdir = os.path.join(ROOT, f"extracted/{dk}/lsd_sbtd")
        for fn in sorted(os.listdir(sdir)):
            lsd_name = fn.split("_t")[0].replace("LSD_", "", 1)
            raw_sb = open(os.path.join(sdir, fn), "rb").read()
            ranges = sh2_sbtd.split_packs(raw_sb)
            s0, e0 = ranges[0]
            budget = e0 - s0
            hdr, fo, fnt_pre, cues = sh2_sbtd.parse_pack(raw_sb[s0:e0])
            new_fnt_pre = fnt3_ru + fnt_pre[len(fnt3_ru):]
            new_cues = []
            for ci, c in enumerate(cues):
                l0 = tr_map.get((disc_num, lsd_name, ci, 0), c.line0)
                l1 = tr_map.get((disc_num, lsd_name, ci, 1), c.line1)
                new_cues.append(c._replace(line0=l0, line1=l1))
            re_p = sh2_sbtd.rebuild_pack(hdr, fo, new_fnt_pre, new_cues)
            tot += 1
            if len(re_p) > budget:
                over.append((disc_num, lsd_name, len(re_p), budget, len(re_p) - budget, len(raw_sb)))
    print(f"SBTD budget check: {tot} tracks, over_eng_budget={len(over)}")
    if over:
        over.sort(key=lambda x: -x[4])
        for item in over[:10]:
            print(f"  OVER D{item[0]}:{item[1]:12s} rebuilt={item[2]:5d} eng_budget={item[3]:5d} (+{item[4]:4d} B) total_room={item[5]}")
    return over


def check_msc_budgets(conn):
    rows = conn.execute(
        "SELECT scene, offset_info, ru_text FROM strings WHERE category IN ('msc_dialogue','msc_plate','msc_ui') AND status_tr='translated'"
    ).fetchall()
    by_scene = {}
    for sc, off_info, ru in rows:
        # off_info = "ip=0x1234,off=0x5678"
        ip = int(off_info.split(",")[0].split("=")[1], 16)
        by_scene.setdefault(sc, {})[ip] = sh2_codec.encode_ru(ru)

    msc_dir = os.path.join(ROOT, "extracted/disc1/FIELD/MPS/ENG")
    over = []
    max_data = (0, "")
    tot = 0
    for fn in sorted(os.listdir(msc_dir)):
        if not fn.upper().endswith(".MSC"):
            continue
        sc = os.path.splitext(fn)[0]
        raw = open(os.path.join(msc_dir, fn), "rb").read()
        m = sh2_msc.Msc(raw)
        repl = by_scene.get(sc, {})
        tot += 1
        try:
            rebuilt = m.rebuild(repl)
            m2 = sh2_msc.Msc(rebuilt)
            if len(m2.data) > max_data[0]:
                max_data = (len(m2.data), sc)
        except AssertionError as e:
            over.append((sc, str(e), len(m.data), len(repl)))
    print(f"MSC 64KB budget check: {tot} files, max_data={max_data[0]} B ({max_data[1]}), over_64kb={len(over)}")
    if over:
        for item in over[:10]:
            print(f"  OVER {item[0]}: {item[1]} (orig_data={item[2]}, repl={item[3]})")
    return over


if __name__ == "__main__":
    conn = sqlite3.connect(DB_PATH)
    check_sbtd_budgets(conn)
    check_msc_budgets(conn)
    conn.close()
