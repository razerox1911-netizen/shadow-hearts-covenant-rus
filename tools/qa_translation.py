"""Automated Linguistic, Gender, Terminology & Technical QA Audit on localization/sh2_ru.db."""
import collections
import json
import os
import re
import sqlite3
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import sh2_codec
import preview_text

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(ROOT, "localization/sh2_ru.db")
SBTD_KERN_RE = sh2_codec.SBTD_KERN_RE
BAD_HACKS = sh2_codec.BAD_PATTERNS

F_WRONG_M = re.compile(r"\bя\s+(был|сам|готов|уверен|сказал|сделал|знал|видел|думал|хотел|рад|должен|мог|пришёл|стал|ошибся|понял)\b", re.IGNORECASE)
M_WRONG_F = re.compile(r"\bя\s+(была|сама|готова|уверена|сказала|сделала|знала|видела|думала|хотела|рада|должна|могла|пришла|стала|ошиблась|поняла)\b", re.IGNORECASE)


def main():
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute("""
        SELECT id, category, en_text, ru_text, speaker, speaker_gender, max_bytes, max_lines, max_width_px, status_tr
        FROM strings
    """).fetchall()
    conn.close()

    by_status = collections.Counter(r[9] for r in rows)
    pending_by_cat = collections.Counter(r[1] for r in rows if r[9] == "pending")
    enc_errors = []
    ctrl_errors = []
    byte_errors = []
    hack_errors = []
    gender_flags = []
    overflow_flags = []

    for sid, cat, en, ru, spk, g, max_b, max_l, max_w, st in rows:
        if st != "translated":
            continue
        if not ru:
            enc_errors.append((sid, "empty_ru"))
            continue
        try:
            enc = sh2_codec.encode_ru(ru, strict=True)
        except ValueError as e:
            enc_errors.append((sid, str(e)))
            continue
        if max_b is not None and len(enc) > max_b:
            byte_errors.append((sid, f"{len(enc)} > {max_b}", ru))
        if BAD_HACKS.search(ru):
            hack_errors.append((sid, ru))
        if cat == "sbtd_cutscene":
            ec = [c for c in sh2_codec.extract_control_codes(en) if c != "$" and not SBTD_KERN_RE.match(c)]
            rc = [c for c in sh2_codec.extract_control_codes(ru) if c != "$" and not SBTD_KERN_RE.match(c)]
        else:
            ec = sh2_codec.ENGINE_CTRL_RE.findall(en)
            rc = sh2_codec.ENGINE_CTRL_RE.findall(ru)
        if collections.Counter(ec) != collections.Counter(rc):
            ctrl_errors.append((sid, ec, rc))
        en_pf = sh2_codec.REAL_PF_RE.findall(sh2_codec.ENGINE_CTRL_RE.sub("", en))
        ru_pf = sh2_codec.REAL_PF_RE.findall(sh2_codec.ENGINE_CTRL_RE.sub("", ru))
        if en_pf != ru_pf:
            ctrl_errors.append((sid, en_pf, ru_pf))
        if g == "F" and F_WRONG_M.search(ru):
            gender_flags.append((sid, spk, "F_with_M", ru))
        elif g == "M" and M_WRONG_F.search(ru):
            gender_flags.append((sid, spk, "M_with_F", ru))
        if max_w and max_l:
            fnt = "fnt3" if cat == "sbtd_cutscene" else ("fnt5" if cat == "msc_dialogue" else "fnt4")
            ok, widths = preview_text.check_box_fit(ru, fnt, max_w, max_l)
            if not ok:
                overflow_flags.append((sid, cat, widths, max_w, max_l, ru[:60]))

    report = {
        "status_counts": dict(by_status),
        "pending_by_category": dict(pending_by_cat),
        "encode_errors": len(enc_errors),
        "ctrl_errors": len(ctrl_errors),
        "byte_limit_errors": len(byte_errors),
        "bad_hack_errors": len(hack_errors),
        "gender_flags": len(gender_flags),
        "overflow_flags": len(overflow_flags),
        "sample_gender_flags": gender_flags[:25],
        "sample_byte_errors": byte_errors[:15],
        "sample_ctrl_errors": ctrl_errors[:15],
        "sample_overflows": overflow_flags[:15],
    }
    os.makedirs(os.path.join(ROOT, "logs"), exist_ok=True)
    with open(os.path.join(ROOT, "logs/qa_translation_report.json"), "w", encoding="utf-8") as o:
        json.dump(report, o, ensure_ascii=False, indent=2)

    print("=== TRANSLATION QA REPORT ===")
    print(f"Status counts      : {dict(by_status)}")
    print(f"Pending by category: {dict(pending_by_cat)}")
    print(f"Encoding errors    : {len(enc_errors)}")
    print(f"Control-code errors: {len(ctrl_errors)}")
    print(f"Byte-limit errors  : {len(byte_errors)}")
    print(f"Bad artifact hacks : {len(hack_errors)}")
    print(f"Gender audit flags : {len(gender_flags)}")
    print(f"Pixel overflow flags: {len(overflow_flags)}")


if __name__ == "__main__":
    main()
