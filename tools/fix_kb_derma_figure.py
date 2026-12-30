"""Task 25.4 (owner, 2026-12-29): correct the wrong Derma Solution users figure in KB entry #396.

Fact: organic search users 357 -> 7,001 (+1,861%), Sep 18-Oct 19, 2023 against Sep 19-Oct 20, 2022. Entry #396 says
"350->25,989 monthly users" and "357->26,000 monthly users (+1,861%)". Only that entry is written; the `sent_proposal`
rows are the record of what was sent and are never touched (scrubStaleFacts / _scrub_stale_facts correct them before a
prompt sees them). Dry run by default. On the live DB --apply needs --backup-ok <file made by tools/backup_db.py>.

  .venv\\Scripts\\python tools\\fix_kb_derma_figure.py --db <file> [--apply] [--backup-ok <backup>]
"""
from __future__ import annotations

import argparse
import re
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

ENTRY_ID = 396
ARROW = "\u2192"
RIGHT = f"357{ARROW}7,001 organic search users"
WRONG = re.compile(r"3[45]\d\s*(?:\u2192|->|to)\s*(?:25,?989|26,?000|26k)\s+(?:monthly\s+)?users", re.I)


def fix(text: str) -> tuple[str, int]:
    return WRONG.subn(RIGHT, text or "")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--backup-ok")
    a = ap.parse_args()
    db = Path(a.db)
    if not db.is_file():
        print(f"no such file: {db}")
        return 2
    if a.apply and db.name == "upwork_jobs.db" and not (a.backup_ok and Path(a.backup_ok).is_file()):
        print("REFUSED: the live database needs --backup-ok <existing backup file>")
        return 2
    con = sqlite3.connect(str(db), timeout=30)
    row = con.execute("select type, title, content from kb_entries where id = ?", (ENTRY_ID,)).fetchone()
    if not row or row[0] == "sent_proposal":
        print(f"KB #{ENTRY_ID} not found or not an editable entry; nothing written")
        return 1
    new, n = fix(row[2])
    print(f"KB #{ENTRY_ID} ({row[1]}): {n} wrong phrase(s)")
    for m in WRONG.finditer(row[2]):
        print("  -", m.group(0))
    if n and a.apply:
        with con:
            con.execute("update kb_entries set content = ?, updated_at = ? where id = ? and content = ?",
                        (new, datetime.now(timezone.utc).replace(tzinfo=None).isoformat(sep=" "), ENTRY_ID, row[2]))
        print("written")
    elif n:
        print("dry run: nothing written (--apply writes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
