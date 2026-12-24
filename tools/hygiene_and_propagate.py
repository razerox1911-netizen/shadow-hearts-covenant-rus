"""Step 1: Skip engine asset-filename templates and propagate gender-safe exact TM matches."""
import os
import re
import sqlite3
import sys

DRY_RUN = "--apply" not in sys.argv
DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "localization/sh2_ru.db")
if DRY_RUN:
    print("[DRY RUN] Pass --apply to mutate localization/sh2_ru.db")
ASSET_EXT_RE = re.compile(
    r"^(?:[A-Za-z0-9_%./\\\-]+)\.(SET|BCM|MPS|MSC|EFD|ANM|WPN|TEX|LSD|SSV|SSE|BIN|DAT|MSD|MDT|MTD|MDL|EFF|ICO|BBG|AIS|TAR|SND|TBL|CNF|ELF)$",
    re.IGNORECASE,
)

conn = sqlite3.connect(DB_PATH)

# 1. Scan ALL non-skipped rows for asset-filename templates
rows = conn.execute("SELECT id, en_text, status_tr FROM strings WHERE status_tr != 'skip'").fetchall()
skip_ids = []
for sid, en, st in rows:
    t = en.strip()
    if ASSET_EXT_RE.match(t) and " " not in t:
        skip_ids.append((sid, en, st))

if skip_ids:
    conn.executemany(
        "UPDATE strings SET status_tr='skip', ru_text=NULL, comments='asset_filename_template' WHERE id=?",
        [(s[0],) for s in skip_ids],
    )
    print(f"Marked {len(skip_ids)} asset filename templates as 'skip' (sample: {[x[1] for x in skip_ids[:10]]})")
else:
    print("No additional asset filename templates found.")

# 2. Gender-safe exact propagation within msc_dialogue
# Build dict (en_text, COALESCE(speaker_gender,'')) -> ru_text from already-translated rows
tm_rows = conn.execute("""
    SELECT en_text, COALESCE(speaker_gender, ''), ru_text
    FROM strings
    WHERE status_tr='translated' AND category='msc_dialogue' AND ru_text IS NOT NULL
""").fetchall()
tm_map = {}
for en, g, ru in tm_rows:
    key = (en, g)
    if key not in tm_map:
        tm_map[key] = ru

pend_rows = conn.execute("""
    SELECT id, en_text, COALESCE(speaker_gender, '')
    FROM strings
    WHERE status_tr='pending' AND category='msc_dialogue'
""").fetchall()
updates = []
for sid, en, g in pend_rows:
    if (en, g) in tm_map:
        updates.append((tm_map[(en, g)], sid))

if updates:
    conn.executemany(
        "UPDATE strings SET ru_text=?, status_tr='translated', status_edit='edited', status_qa='pass' WHERE id=?",
        updates,
    )
print(f"Gender-safe propagated {len(updates)} msc_dialogue rows from existing translations.")

if not DRY_RUN:
    conn.commit()

# 3. Report remaining pending
print("\nRemaining pending:")
tot_p = 0
for cat, cnt, uniq_pg in conn.execute("""
    SELECT category, COUNT(*),
           COUNT(DISTINCT (en_text || char(31) || COALESCE(speaker_gender, '')))
    FROM strings
    WHERE status_tr='pending'
    GROUP BY category
    ORDER BY 2 DESC
""").fetchall():
    tot_p += cnt
    print(f"  {cat:16s}: {cnt:6d} rows ({uniq_pg:5d} unique en+gender pairs)")
print(f"  TOTAL PENDING   : {tot_p:6d} rows")
conn.close()
