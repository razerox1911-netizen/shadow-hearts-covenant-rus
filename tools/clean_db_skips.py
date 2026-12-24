"""Step 0 Hygiene Audit: mark engine identifiers, animation tags, debug maps, and non-text tokens as 'skip'."""
import json
import os
import re
import sqlite3
import sys

DRY_RUN = "--apply" not in sys.argv
DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "localization/sh2_ru.db")
CHAR_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "localization/characters/characters.json")

if DRY_RUN:
    print("[DRY RUN] Pass --apply to mutate localization/sh2_ru.db")

conn = sqlite3.connect(DB_PATH)
stats = {}

def mark_skip(reason: str, where_sql: str, params=()):
    cur = conn.execute(
        f"UPDATE strings SET status_tr='skip', comments=? WHERE status_tr='pending' AND ({where_sql})",
        (reason, *params),
    )
    stats[reason] = stats.get(reason, 0) + cur.rowcount

# 1. Animation/model IDs inside MSD Library (c21 p8+, c22 p4+)
mark_skip("anim_id_npc_lib", "id LIKE 'MSD:CMDMENU:att13:c21:r%' AND CAST(substr(id, instr(id, ':p')+2) AS INTEGER) >= 8")
mark_skip("anim_id_mon_lib", "id LIKE 'MSD:CMDMENU:att13:c22:r%' AND CAST(substr(id, instr(id, ':p')+2) AS INTEGER) >= 4")

# 2. Debug-only *_DB.MSC maps
mark_skip("debug_map_db", "scene LIKE '%_DB'")

# 3. Map IDs, LSD filenames, and internal script codes
map_re = re.compile(r"^[A-Z]{2}_[0-9]{2}_[A-Z0-9_]+$")
lsd_re = re.compile(r"^[A-Z0-9_]+\.(LSD|MPS|MSC|TEX|BIN|DAT|SSV|SSE|MDL|ANM|MSD|MDT|MTD)$", re.IGNORECASE)
code_re = re.compile(r"^[A-Z]{2,4}[0-9]{2,4}_[A-Z0-9_]+$")
rows = conn.execute("SELECT id, en_text FROM strings WHERE status_tr='pending' AND category IN ('msc_ui','msc_dialogue','msd_menu','msg_ui')").fetchall()
skip_ids_map = []
skip_ids_lsd = []
skip_ids_punct = []
skip_ids_dev = []
punct_re = re.compile(r"^[^A-Za-z0-9]+$")
for sid, txt in rows:
    t = txt.strip()
    if map_re.match(t):
        skip_ids_map.append(sid)
    elif lsd_re.match(t) or code_re.match(t):
        skip_ids_lsd.append(sid)
    elif punct_re.match(t):
        skip_ids_punct.append(sid)
    elif t.endswith(".h") or "scfunc.h" in t or t.endswith("\n") and not any(c in t for c in "?!."):
        skip_ids_dev.append(sid)

for reason, id_list in [
    ("map_id", skip_ids_map),
    ("asset_or_code_id", skip_ids_lsd),
    ("punctuation_only", skip_ids_punct),
    ("dev_header_or_printf", skip_ids_dev),
]:
    if id_list:
        conn.executemany("UPDATE strings SET status_tr='skip', comments=? WHERE id=?", [(reason, i) for i in id_list])
        stats[reason] = stats.get(reason, 0) + len(id_list)

# 4. PS2 HDD Installer (INSTALL.DAT) raw Shift-JIS entries
mark_skip("install_sjis", "id LIKE 'MSG:INST:%' AND en_text LIKE '%\\x81%'")

# 5. Unskip SSHMES:41_PAUS:0 (user-visible Skip Movie / Cancel Pause prompt!)
conn.execute("UPDATE strings SET status_tr='pending', comments='unskipped_paus_prompt' WHERE id='SSHMES:41_PAUS:0'")

# 6. Populate speaker_gender from characters.json
chars = json.load(open(CHAR_PATH, encoding="utf-8"))
plate_genders = chars.get("speaker_plates", {})
g_updated = 0
for spk, g in plate_genders.items():
    if g and g != "Unknown":
        cur = conn.execute("UPDATE strings SET speaker_gender=? WHERE speaker=? AND speaker_gender IS NULL", (g, spk))
        g_updated += cur.rowcount

if not DRY_RUN:
    conn.commit()

lines = ["DB Hygiene Audit Summary", "=" * 40]
for k, v in sorted(stats.items()):
    lines.append(f"  Skipped ({k:22s}): {v:6d}")
lines.append(f"  Speaker genders populated      : {g_updated:6d}")
lines.append("")
lines.append("Updated counts by category (pending / skip / total / unique_en_pending):")
tp = ts = tt = 0
for cat, p, s, t, u in conn.execute("""
    SELECT category,
           SUM(CASE WHEN status_tr='pending' THEN 1 ELSE 0 END),
           SUM(CASE WHEN status_tr='skip' THEN 1 ELSE 0 END),
           COUNT(*),
           COUNT(DISTINCT CASE WHEN status_tr='pending' THEN en_text ELSE NULL END)
    FROM strings GROUP BY category ORDER BY 2 DESC
""").fetchall():
    tp += p; ts += s; tt += t
    lines.append(f"  {cat:16s} pending={p:6d}  skip={s:6d}  total={t:6d}  unique_en={u:6d}")
tu = conn.execute("SELECT COUNT(DISTINCT en_text) FROM strings WHERE status_tr='pending'").fetchone()[0]
lines.append(f"  {'TOTAL':16s} pending={tp:6d}  skip={ts:6d}  total={tt:6d}  unique_en_overall={tu:6d}")

report = "\n".join(lines)
print(report)
open("logs/db_hygiene_audit.txt", "w", encoding="utf-8").write(report + "\n")
conn.close()
