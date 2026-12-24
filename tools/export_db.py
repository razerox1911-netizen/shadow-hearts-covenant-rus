"""Export localization/sh2_ru.db to JSONL, CSV, or TSV."""
import csv
import json
import sqlite3
import sys

DB = "localization/sh2_ru.db"


def export(fmt: str, out_path: str):
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("SELECT * FROM strings ORDER BY id").fetchall()
    cols = rows[0].keys() if rows else []
    if fmt == "jsonl":
        with open(out_path, "w", encoding="utf-8") as o:
            for r in rows:
                o.write(json.dumps(dict(r), ensure_ascii=False) + "\n")
    elif fmt in ("csv", "tsv"):
        delim = "," if fmt == "csv" else "\t"
        with open(out_path, "w", encoding="utf-8", newline="") as o:
            w = csv.DictWriter(o, fieldnames=cols, delimiter=delim)
            w.writeheader()
            for r in rows:
                w.writerow(dict(r))
    else:
        raise ValueError(f"Unknown format: {fmt}")
    print(f"Exported {len(rows)} rows to {out_path}")


if __name__ == "__main__":
    export(sys.argv[1], sys.argv[2])
