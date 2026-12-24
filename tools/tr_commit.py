"""Reusable validator & committer for Russian translations into localization/sh2_ru.db.

Usage:
  from tr_commit import commit_by_id, commit_by_en, wrap_to_px
  ok, rejected = commit_by_id({"MSC:AA_00_U:0x0010": "Привет!"}, block_id="w4_aa")
"""
import collections
import json
import os
import re
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(__file__))
import sh2_codec
import preview_text

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "localization/sh2_ru.db")
BAD_PATTERNS = sh2_codec.BAD_PATTERNS
SBTD_KERN_RE = sh2_codec.SBTD_KERN_RE


def wrap_to_px(text: str, font_name: str, max_px: int, max_lines: int) -> str:
    """Word-wrap text using '$' line breaks to fit within max_px per line (best effort)."""
    if not text or max_px <= 0:
        return text
    # If already wrapped and every line fits, keep as-is
    lines = text.split("$")
    if len(lines) <= max_lines and all(preview_text.measure_line_px(l, font_name) <= max_px for l in lines):
        return text
    # Preserve leading control prefix like %t0%p4 or %cN
    m = re.match(r"^((?:%[a-zA-Z]-?\d+)+)", text)
    prefix = m.group(1) if m else ""
    body = text[len(prefix):].replace("$", " ").strip()
    words = body.split()
    out_lines = []
    cur = ""
    for w in words:
        cand = f"{cur} {w}".strip() if cur else w
        if preview_text.measure_line_px(cand, font_name) <= max_px or not cur:
            cur = cand
        else:
            out_lines.append(cur)
            cur = w
    if cur:
        out_lines.append(cur)
    return prefix + "$".join(out_lines)


def validate_pair(cat: str, en_text: str, ru_text: str, max_bytes: int | None, max_lines: int | None, max_width_px: int | None) -> tuple[str | None, str | None]:
    """Validate (and optionally auto-wrap) ru_text. Returns (clean_ru, error_reason)."""
    if ru_text is None:
        return None, "null"
    ru_text = sh2_codec.normalize_ru_punctuation(ru_text).strip()
    if not ru_text:
        return None, "empty"
    if BAD_PATTERNS.search(ru_text):
        return None, f"bad_artifact: {ru_text!r}"
    # Check encoding strictly
    try:
        enc = sh2_codec.encode_ru(ru_text, strict=True)
    except ValueError as e:
        return None, f"encode_error: {e}"
    # Check max_bytes
    if max_bytes is not None and len(enc) > max_bytes:
        return None, f"too_long_bytes: {len(enc)} > {max_bytes}"
    # Check control codes (ignoring $ newlines & SBTD English kerning %mN)
    if cat == "sbtd_cutscene":
        en_c = [c for c in sh2_codec.extract_control_codes(en_text) if c != "$" and not SBTD_KERN_RE.match(c)]
        ru_c = [c for c in sh2_codec.extract_control_codes(ru_text) if c != "$" and not SBTD_KERN_RE.match(c)]
        ru_text = ru_text.replace("$", " ")
    else:
        en_c = [c for c in sh2_codec.ENGINE_CTRL_RE.findall(en_text)]
        ru_c = [c for c in sh2_codec.ENGINE_CTRL_RE.findall(ru_text)]
    if collections.Counter(en_c) != collections.Counter(ru_c):
        return None, f"ctrl_mismatch: en={en_c} vs ru={ru_c}"
    # Check real C printf specifiers (catches %.2f, %02d, %3.2f, %%, etc.)
    en_pf = sh2_codec.REAL_PF_RE.findall(sh2_codec.ENGINE_CTRL_RE.sub("", en_text))
    ru_pf = sh2_codec.REAL_PF_RE.findall(sh2_codec.ENGINE_CTRL_RE.sub("", ru_text))
    if en_pf != ru_pf:
        return None, f"printf_mismatch: en={en_pf} vs ru={ru_pf}"
    # Never add '$' line breaks to single-line UI/system/library/tutorial slots
    if cat not in ("msc_dialogue", "sbtd_cutscene") and en_text.count("$") == 0 and "$" in ru_text:
        return None, "added_dollar_singleline"
    # Auto-wrap only slots that already allow '$' multi-line breaks (or msc_dialogue)
    allow_wrap = cat == "msc_dialogue" or en_text.count("$") > 0
    if allow_wrap and cat in ("msc_dialogue", "msd_library", "msd_profile", "sshmes_desc", "sshmes_tuto") and max_width_px and max_lines:
        fnt = "fnt5" if cat == "msc_dialogue" else "fnt4"
        ru_text = wrap_to_px(ru_text, fnt, max_width_px, max_lines)
    return ru_text, None


def commit_by_id(mapping: dict[str, str], block_id: str | None = None, db_path: str = DB_PATH) -> tuple[int, list[tuple[str, str]]]:
    conn = sqlite3.connect(db_path)
    ok = 0
    rejected = []
    updates = []
    for sid, ru_text in mapping.items():
        row = conn.execute(
            "SELECT category, en_text, max_bytes, max_lines, max_width_px FROM strings WHERE id=?",
            (sid,),
        ).fetchone()
        if not row:
            rejected.append((sid, "id_not_found"))
            continue
        cat, en_text, max_b, max_l, max_w = row
        clean, err = validate_pair(cat, en_text, ru_text, max_b, max_l, max_w)
        if err:
            rejected.append((sid, err))
            continue
        updates.append((clean, sid))
        ok += 1
    if updates:
        conn.executemany(
            "UPDATE strings SET ru_text=?, status_tr='translated', status_edit='edited', status_qa='pass' WHERE id=?",
            updates,
        )
        if block_id:
            conn.execute(
                "INSERT OR REPLACE INTO blocks (block_id, title, category, total_count, translated_count, edited_count) VALUES (?,?,?,?,?,?)",
                (block_id, block_id, "batch", len(mapping), ok, ok),
            )
        conn.commit()
    conn.close()
    return ok, rejected


def commit_by_en(mapping: dict[str, str], categories: list[str] | None = None, block_id: str | None = None, db_path: str = DB_PATH) -> tuple[int, list[tuple[str, str]]]:
    conn = sqlite3.connect(db_path)
    ok = 0
    rejected = []
    cat_filter = ""
    if categories:
        ph = ",".join("?" for _ in categories)
        cat_filter = f" AND category IN ({ph})"
    for en_text, ru_text in mapping.items():
        rows = conn.execute(
            f"SELECT id, category, max_bytes, max_lines, max_width_px FROM strings WHERE status_tr='pending' AND en_text=?{cat_filter}",
            (en_text, *(categories or [])),
        ).fetchall()
        for sid, cat, max_b, max_l, max_w in rows:
            clean, err = validate_pair(cat, en_text, ru_text, max_b, max_l, max_w)
            if err:
                rejected.append((sid, err))
                continue
            conn.execute(
                "UPDATE strings SET ru_text=?, status_tr='translated', status_edit='edited', status_qa='pass' WHERE id=?",
                (clean, sid),
            )
            ok += 1
        # Save in TM
        if rows and not any(r[0] in [x[0] for x in rejected] for r in rows[:1]):
            conn.execute(
                "INSERT OR REPLACE INTO tm (en_text, ru_text, category, notes) VALUES (?,?,?,?)",
                (en_text, ru_text, rows[0][1], block_id or ""),
            )
    if block_id:
        conn.execute(
            "INSERT OR REPLACE INTO blocks (block_id, title, category, total_count, translated_count, edited_count) VALUES (?,?,?,?,?,?)",
            (block_id, block_id, "tm_batch", len(mapping), ok, ok),
        )
    conn.commit()
    conn.close()
    return ok, rejected
