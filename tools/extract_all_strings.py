"""Extract ALL confirmed user-visible English strings from PAL Shadow Hearts: Covenant into SQLite.

Database: localization/sh2_ru.db
"""
import json
import os
import re
import sqlite3
import struct
import sys

sys.path.insert(0, os.path.dirname(__file__))
import sh2_codec
import sh2_msc
import sh2_msg
import sh2_msd
import sh2_pkg
import sh2_sbtd
import sh2_sshmes

DB_PATH = "localization/sh2_ru.db"

INTERNAL_PATH_RE = re.compile(
    r"^(MENU/|FIELD/|COMMON/|BTLDATA/|OPENING/|SAVELOAD/|SHOP/|SOLOMON/|WORLDMAP/|LSD/|"
    r"rom0:|cdrom0:|host:|CAP%05d|[A-Z0-9_]+\.(TEX|MSD|MDT|MTD|BIN|DAT|MSC|LSD|PKB|SSE|SSV|BMP|MDL))",
    re.IGNORECASE,
)
FMT_ONLY_RE = re.compile(r"^[\s%\d+\-./:xX?]+$")


def is_skip_string(text: str, raw: bytes) -> tuple[bool, str]:
    if not text or not text.strip():
        return True, "empty"
    if text.endswith("\n") or "%d" in text or "%f" in text:
        if any(w in text for w in ("HP", "MP", "SP", "Lv", "EXP", "Damage", "Cash", "Time", "Step", "Score", "Rating")):
            return False, ""
        if FMT_ONLY_RE.match(text):
            return True, "format_only"
        if text.endswith("\n") and not any(c in text for c in "?!."):
            return True, "debug_printf"
    if FMT_ONLY_RE.match(text):
        return True, "format_only"
    if INTERNAL_PATH_RE.search(text):
        return True, "internal_path"
    # Leftover untranslated Shift-JIS debug strings (2-byte lead 0x81..0x9F or 0xE0..0xFC followed by SJIS trail)
    sjis_pairs = 0
    i = 0
    while i < len(raw) - 1:
        b = raw[i]
        b2 = raw[i + 1]
        if ((0x81 <= b <= 0x9F) or (0xE0 <= b <= 0xFC)) and ((0x40 <= b2 <= 0x7E) or (0x80 <= b2 <= 0xFC)):
            sjis_pairs += 1
            i += 2
        else:
            i += 1
    if sjis_pairs >= 2:
        return True, "shift_jis_unused"
    # Single Shift-JIS punctuation like 0x81 0x46 (fullwidth colon) inside English PAUS is OK!
    return False, ""


def init_db(conn: sqlite3.Connection):
    conn.executescript("""
        DROP TABLE IF EXISTS strings;
        DROP TABLE IF EXISTS tm;
        DROP TABLE IF EXISTS blocks;

        CREATE TABLE strings (
            id TEXT PRIMARY KEY,
            discs TEXT NOT NULL,
            category TEXT NOT NULL,
            resource_path TEXT NOT NULL,
            archive_id TEXT,
            offset_info TEXT,
            msg_id TEXT,
            scene TEXT,
            en_raw_hex TEXT NOT NULL,
            en_text TEXT NOT NULL,
            ru_text TEXT,
            speaker TEXT,
            speaker_gender TEXT,
            addressee TEXT,
            addressee_gender TEXT,
            emotion_context TEXT,
            prev_id TEXT,
            next_id TEXT,
            control_codes TEXT,
            max_bytes INTEGER,
            max_lines INTEGER,
            max_width_px INTEGER,
            status_tr TEXT NOT NULL DEFAULT 'pending',
            status_edit TEXT NOT NULL DEFAULT 'pending',
            status_qa TEXT NOT NULL DEFAULT 'pending',
            context_confidence TEXT DEFAULT 'auto',
            comments TEXT DEFAULT ''
        );

        CREATE INDEX idx_cat ON strings(category);
        CREATE INDEX idx_res ON strings(resource_path);
        CREATE INDEX idx_status ON strings(status_tr);
        CREATE INDEX idx_en ON strings(en_text);

        CREATE TABLE tm (
            en_text TEXT PRIMARY KEY,
            ru_text TEXT NOT NULL,
            category TEXT,
            notes TEXT
        );

        CREATE TABLE blocks (
            block_id TEXT PRIMARY KEY,
            title TEXT,
            category TEXT,
            total_count INTEGER DEFAULT 0,
            translated_count INTEGER DEFAULT 0,
            edited_count INTEGER DEFAULT 0
        );
    """)


def main():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    conn = sqlite3.connect(DB_PATH)
    init_db(conn)
    rows = []

    def add_row(sid, discs, category, res_path, archive_id, offset_info, msg_id, scene, raw,
                speaker=None, max_bytes=None, max_lines=None, max_width_px=None, force_skip=None):
        en_text = sh2_codec.decode_orig_en(raw)
        ctrls = json.dumps(sh2_codec.extract_control_codes(en_text), ensure_ascii=False)
        if force_skip:
            skip, reason = True, force_skip
        else:
            skip, reason = is_skip_string(en_text, raw)
        rows.append((
            sid, discs, category, res_path, archive_id, offset_info, msg_id, scene,
            raw.hex(), en_text, None, speaker, None, None, None, None, None, None,
            ctrls, max_bytes, max_lines, max_width_px,
            "skip" if skip else "pending", "pending", "pending", "auto", reason,
        ))

    # 1. FIELD/MPS/ENG/*.MSC (546 files) — track speaker plates & prev/next chain!
    msc_dir = "extracted/disc1/FIELD/MPS/ENG"
    for fn in sorted(os.listdir(msc_dir)):
        if not fn.upper().endswith(".MSC"):
            continue
        scene = os.path.splitext(fn)[0]
        raw_msc = open(os.path.join(msc_dir, fn), "rb").read()
        m = sh2_msc.Msc(raw_msc)
        cur_speaker = None
        msc_row_indices = []
        for ip, off in m.dref:
            raw_s = m.cstr(off)
            if not raw_s:
                continue
            txt = sh2_codec.decode_orig_en(raw_s)
            sid = f"MSC:{scene}:0x{ip:04x}"
            if txt.startswith("%t0%p4"):
                cur_speaker = txt[6:].strip()
                cat = "msc_plate"
                max_w = 240
                max_l = 1
            elif "$" in txt or any(p in txt for p in (".", "!", "?", "...")):
                cat = "msc_dialogue"
                max_w = 500
                max_l = 3
            else:
                cat = "msc_ui"
                max_w = 460
                max_l = 2
            msc_row_indices.append(len(rows))
            add_row(sid, "1,2", cat, f"FIELD/MPS/ENG/{fn}", "FIELD.PKB", f"ip=0x{ip:04x},off=0x{off:04x}",
                    None, scene, raw_s, speaker=cur_speaker, max_bytes=None, max_lines=max_l, max_width_px=max_w)
        # Link prev/next chain inside each MSC
        for idx_i, r_idx in enumerate(msc_row_indices):
            prev_id = rows[msc_row_indices[idx_i - 1]][0] if idx_i > 0 else None
            next_id = rows[msc_row_indices[idx_i + 1]][0] if idx_i + 1 < len(msc_row_indices) else None
            lst = list(rows[r_idx])
            lst[16] = prev_id
            lst[17] = next_id
            rows[r_idx] = tuple(lst)

    # 2. SBTD cutscene subtitles (Disc 1: 86, Disc 2: 70 — ENG sub-pack [0])
    for dk, disc_num in (("disc1", "1"), ("disc2", "2")):
        sdir = f"extracted/{dk}/lsd_sbtd"
        for fn in sorted(os.listdir(sdir)):
            # fn = LSD_M01.LSD_t2.sbtd
            lsd_name = fn.split("_t")[0].replace("LSD_", "", 1)
            raw_sb = open(os.path.join(sdir, fn), "rb").read()
            ranges = sh2_sbtd.split_packs(raw_sb)
            s0, e0 = ranges[0]
            _, _, _, cues = sh2_sbtd.parse_pack(raw_sb[s0:e0])
            sb_indices = []
            for ci, cue in enumerate(cues):
                for li, lb in enumerate((cue.line0, cue.line1)):
                    if not lb:
                        continue
                    sid = f"SBTD:D{disc_num}:{lsd_name}:{ci}:{li}"
                    sb_indices.append(len(rows))
                    add_row(sid, disc_num, "sbtd_cutscene", f"LSD/{lsd_name}", "LSD.PKB",
                            f"pack0,cue={ci},line={li},t={cue.t_start:.2f}-{cue.t_end:.2f}",
                            f"{ci}:{li}", lsd_name, lb, max_bytes=None, max_lines=1, max_width_px=560)
            for idx_i, r_idx in enumerate(sb_indices):
                lst = list(rows[r_idx])
                lst[16] = rows[sb_indices[idx_i - 1]][0] if idx_i > 0 else None
                lst[17] = rows[sb_indices[idx_i + 1]][0] if idx_i + 1 < len(sb_indices) else None
                rows[r_idx] = tuple(lst)

    # 3. COMMON/SSHMES.ENG (47 sections)
    sm_raw = open("extracted/disc1/COMMON/SSHMES.ENG", "rb").read()
    _, secs = sh2_sshmes.parse(sm_raw)
    for si, sec in enumerate(secs):
        entries = sh2_sshmes.extract_section_entries(si, sec)
        if si in sh2_sshmes.FIXED_18_SECTIONS:
            cat = "sshmes_name"
        elif si in sh2_sshmes.TUTO_SECTIONS:
            cat = "sshmes_tuto"
        elif si in (42, 43, 44):
            cat = "sshmes_battle"
        else:
            cat = "sshmes_desc"
        for ei, raw_s, max_b in entries:
            if not raw_s:
                continue
            sid = f"SSHMES:{si:02d}_{sec.tag}:{ei}"
            add_row(sid, "1,2", cat, "COMMON/SSHMES.ENG", "COMMON.PKB",
                    f"sec={si}:{sec.tag},idx={ei}", str(ei), sec.tag, raw_s,
                    max_bytes=max_b, max_lines=2 if max_b is None else 1, max_width_px=420 if max_b is None else 200)

    # 4. PKG embedded `msg` tables (ENG slot ONLY!)
    eng_msgs = [
        ("OPENING/INSTALL.DAT", "OPENING.PKB", "INST", [13]),
        ("OPENING/OPENING.DAT", "OPENING.PKB", "OPEN", [32]),
        ("OPENING/THEATER.DAT", "OPENING.PKB", "THET", [17, 20, 23]),
        ("SAVELOAD/SAVELOAD.DAT", "SAVELOAD.PKB", "SVLD", [49]),
        ("SHOP/SHOP.DAT", "SHOP.PKB", "SHOP", [26, 29]),
        ("SHOP/TAILOR.DAT", "SHOP.PKB", "TAIL", [29, 32]),
        ("SOLOMON/SOLOMON.DAT", "SOLOMON.PKB", "SOLO", [28, 31]),
        ("WORLDMAP/WMAP0.DAT", "WORLDMAP.PKB", "WMAP", [14, 17]),  # identical across WMAP0..4
    ]
    for rel, pkb, tag, indices in eng_msgs:
        pkg = sh2_pkg.unpack(open(os.path.join("extracted/disc1", rel), "rb").read())
        for ei in indices:
            strs, _, _ = sh2_msg.parse(pkg[ei].data)
            for mi, sb in enumerate(strs):
                clean = sb[:-1] if sb.endswith(b"\0") else sb
                sid = f"MSG:{tag}:{ei}:{mi}"
                add_row(sid, "1,2", "msg_ui", rel, pkb, f"pkg_idx={ei},msg_idx={mi}",
                        str(mi), tag, clean, max_bytes=None, max_lines=2, max_width_px=480)

    # 5. MENU/DAT/ENG/{CMDMENU.MSD, CMDMENUS.MSD, SAVELIST.MDT} and MENU/MSD/ENG/*.MSD
    def extract_msd_file(rel, tag, cat_default="msd_menu"):
        path = os.path.join("extracted/disc1", rel)
        d = open(path, "rb").read()
        seen_strs = set()
        ao, atts = sh2_msd.find_attaches(d)

        def walk_blob(blob, scope, base_off):
            try:
                chs = sh2_msd.chunks(blob)
            except Exception:
                return
            use_0 = sh2_msd.is_ui_layout_blob(blob)
            for co, ty, pc, fl, base, stride, count, nxt in chs:
                if pc == 0 or stride == 0 or count == 0:
                    continue
                if ty == 12 and stride == 12 and pc == 1:
                    continue  # binary texture/sprite pointers, not text
                if scope == "root" and atts and co == ao:
                    continue  # attach table itself
                ptr_base = 0 if use_0 else co
                for r in range(count):
                    rec = co + 16 + r * stride
                    for k in range(min(pc, stride // 4)):
                        if rec + k * 4 + 4 > len(blob):
                            break
                        ptr = struct.unpack_from("<I", blob, rec + k * 4)[0]
                        if ptr == 0 or ptr == 0xFFFFFFFF:
                            continue
                        ap = ptr_base + ptr
                        if 0 < ap < len(blob):
                            s = sh2_msd.cstr(blob, ap)
                            if len(s) >= 1 and all(0x20 <= b < 0x7F or 0xA6 <= b <= 0xDF or b == 0x0A for b in s):
                                key = (scope, co, r, k)
                                if key in seen_strs:
                                    continue
                                seen_strs.add(key)
                                # Skip false-positive garbage like repeated ÔÔÔÔ
                                if s.count(b"\xd4") >= 3 or (len(s) >= 2 and all(b == s[0] for b in s) and s[0] not in (ord("?"), ord("-"), ord("."))):
                                    continue
                                sid = f"MSD:{tag}:{scope}:c{ty}:r{r}:p{k}"
                                cat = "msd_library" if ty in (21, 22) else ("msd_profile" if ty == 63 else cat_default)
                                add_row(sid, "1,2", cat, rel, "MENU.PKB",
                                        f"base=0x{base_off:x},co=0x{co:x},ty={ty},rec=0x{rec:x}+p{k},ap=0x{ap:x}",
                                        f"{ty}:{r}:{k}", tag, s, max_bytes=None, max_lines=7 if cat == "msd_library" else 3, max_width_px=480)

        if atts:
            min_off = min(r[0] for r in atts)
            walk_blob(d[:min_off], "root", 0)
            for idx, (off, idn, sz) in enumerate(atts):
                if sz >= 16:
                    walk_blob(d[off:off + sz], f"att{idx}", off)
        else:
            walk_blob(d, "root", 0)

    extract_msd_file("MENU/DAT/ENG/CMDMENU.MSD", "CMDMENU")
    extract_msd_file("MENU/DAT/ENG/CMDMENUS.MSD", "CMDMENUS")
    extract_msd_file("MENU/DAT/ENG/SAVELIST.MDT", "SAVELIST")
    msd_eng_dir = "extracted/disc1/MENU/MSD/ENG"
    for fn in sorted(os.listdir(msd_eng_dir)):
        if fn.upper().endswith(".MSD"):
            extract_msd_file(f"MENU/MSD/ENG/{fn}", os.path.splitext(fn)[0])

    # 6. Executable system messages (SLES_820.30 == SLES_820.31)
    elf = open("extracted/disc1/root/SLES_820.30", "rb").read()
    for off in (0x23EB70, 0x23EC40):
        nul = elf.find(b"\0", off)
        raw_s = elf[off:nul]
        add_row(f"ELF:SLES:0x{off:06x}", "1,2", "elf_system", "SLES_820.30/.31", "ISO",
                f"off=0x{off:06x}", None, "SYSTEM", raw_s, max_bytes=0x23EBB0 - 0x23EB70 - 1, max_lines=2, max_width_px=520)

    conn.executemany("""
        INSERT INTO strings VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, rows)
    conn.commit()

    # Summary stats
    print(f"Created {DB_PATH} with {len(rows)} total rows.")
    print("\nBreakdown by category (pending / skip / total / unique_en_pending):")
    cur = conn.execute("""
        SELECT category,
               SUM(CASE WHEN status_tr='pending' THEN 1 ELSE 0 END) AS pend,
               SUM(CASE WHEN status_tr='skip' THEN 1 ELSE 0 END) AS skp,
               COUNT(*) AS tot,
               COUNT(DISTINCT CASE WHEN status_tr='pending' THEN en_text ELSE NULL END) AS uniq_p
        FROM strings
        GROUP BY category
        ORDER BY pend DESC
    """)
    tp = ts = tt = 0
    for cat, p, s, t, u in cur.fetchall():
        tp += p; ts += s; tt += t
        print(f"  {cat:18s} pending={p:6d}  skip={s:5d}  total={t:6d}  unique_en={u:6d}")
    tot_uniq = conn.execute("SELECT COUNT(DISTINCT en_text) FROM strings WHERE status_tr='pending'").fetchone()[0]
    print(f"  {'TOTAL':18s} pending={tp:6d}  skip={ts:5d}  total={tt:6d}  unique_en_overall={tot_uniq:6d}")
    conn.close()


if __name__ == "__main__":
    main()
