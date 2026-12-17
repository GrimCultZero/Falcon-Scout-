# -*- coding: utf-8 -*-
"""Task 22.6: backfill minutes_post_to_send, connects_bid and boosted on proposals, and print the 22.6 report tables.
RECORD-ONLY. Fills ONLY empty fields. Nothing is overwritten, nothing is scraped.

  minutes_post_to_send  jobs.posted_date -> proposals.submitted_at, whole minutes (NULL when either is unknown or the
                        send is before the posting). The time-zone check (Task 22.6, 17 Dec) found both are UTC: the
                        API's posted_date carries "+0000", the bot's is naive UTC; submitted_at is UTC.
  connects_bid          the Connects the owner bid (bid_amount when the currency is Connects)
  boosted               connects_bid > jobs.connects_required (NULL when either is unknown)

DRY RUN by default. `--apply` refuses unless a database backup newer than --max-backup-age-min (default 60) exists
(python tools/backup_db.py --min-age 0). `--db PATH` points at a copy (analysis); `--tables` prints the report tables.

Usage:  python tools/backfill_time_to_apply.py [--db PATH] [--tables] [--apply]
"""
import argparse
import sqlite3
import sys
import time
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "api"))
sys.path.insert(0, str(ROOT / "tools"))
import bid_signals  # noqa: E402
import fit_spend  # noqa: E402
import letters_experiment as lx  # noqa: E402

FIELDS = ("minutes_post_to_send", "connects_bid", "boosted")


def plan(con):
    con.row_factory = sqlite3.Row
    rows = con.execute(
        "SELECT p.id AS pid, p.submitted_at, p.bid_amount, p.bid_currency, p.connects_bid, p.minutes_post_to_send, p.boosted, "
        "j.posted_date, j.connects_required FROM proposals p JOIN jobs j ON j.id = p.job_id").fetchall()
    todo, counts = [], {f: 0 for f in FIELDS}
    for r in rows:
        bid = r["connects_bid"]
        if bid is None:
            bid = bid_signals.connects_bid_of(SimpleNamespace(bid_amount=r["bid_amount"], bid_currency=r["bid_currency"]))
        want = {
            "minutes_post_to_send": lx.minutes_post_to_send(r["posted_date"], r["submitted_at"]),
            "connects_bid": bid,
            "boosted": lx.boosted(bid, r["connects_required"]),
        }
        sets = {f: v for f, v in want.items() if v is not None and r[f] is None}
        if sets:
            todo.append((r["pid"], sets))
            for f in sets:
                counts[f] += 1
    return todo, counts, len(rows)


def tables(con, since="2026-05-01"):
    """The report tables (May-Dec): reply rate by time to apply, boosted vs not, applicants band. Computed as if the
    backfill had been applied, so a dry run on a copy shows the final numbers."""
    con.row_factory = sqlite3.Row
    todo, _, _ = plan(con)
    fill = dict(todo)
    rows = []
    for r in con.execute("SELECT p.id, p.status, p.first_reply_at, p.submitted_at, p.sent_at, p.minutes_post_to_send, p.boosted, "
                         "p.applicants_band FROM proposals p"):
        d = dict(r)
        d.update(fill.get(d["id"], {}))
        rows.append(d)
    return fit_spend.data_tables(rows, since)


def print_tables(t):
    print(f"\nProposals sent since {t['since']}: {t['n']}   (a reply = the client's first message; small sample = n < {fit_spend.LOW_SAMPLE_N})")
    for key, title in (("time_to_apply", "Reply rate by time from posting to sending"), ("boosted", "Boosted vs not boosted (bid above the job's base Connects)"),
                       ("applicants", "Reply rate by applicants band at send (read before the send)")):
        print(f"\n{title}\n  {'group':<12}{'proposals':>10}{'replies':>9}{'reply %':>9}  note")
        for c in t[key]:
            pct = "-" if c["reply_rate_pct"] is None else f"{c['reply_rate_pct']}%"
            print(f"  {c['group']:<12}{c['proposals']:>10}{c['replies']:>9}{pct:>9}  {'SMALL SAMPLE' if c['low_sample'] else ''}")


def newest_backup_age_min(backup_dir):
    files = sorted(Path(backup_dir).glob("upwork_jobs-*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
    return None if not files else (time.time() - files[0].stat().st_mtime) / 60


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--db")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--tables", action="store_true")
    ap.add_argument("--max-backup-age-min", type=int, default=60)
    ap.add_argument("--backup-dir")
    a = ap.parse_args(argv)
    db = Path(a.db or ROOT / "upwork_jobs.db")
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    todo, counts, total = plan(con)
    print(f"proposals: {total}   proposals that would get at least one field: {len(todo)}")
    for f, n in counts.items():
        print(f"  {f}: {n}")
    if a.tables:
        print_tables(tables(con))
    con.close()
    if not a.apply:
        print("DRY RUN: nothing written. Re-run with --apply after backing up the database.")
        return 0
    import backup_db
    bdir = a.backup_dir or backup_db.backup_dir()
    age = newest_backup_age_min(bdir)
    if age is None or age > a.max_backup_age_min:
        print(f"REFUSED: no database backup newer than {a.max_backup_age_min} min in {bdir} (run: python tools/backup_db.py --min-age 0).")
        return 1
    con = sqlite3.connect(db)
    have = {r[1] for r in con.execute("PRAGMA table_info(proposals)")}
    missing = [f for f in FIELDS if f not in have]
    if missing:
        print(f"REFUSED: proposals has no column(s) {missing}. Restart the backend once (it adds them), then run this again.")
        con.close()
        return 1
    with con:
        for pid, sets in todo:
            for f, v in sets.items():
                con.execute(f"UPDATE proposals SET {f} = ? WHERE id = ? AND {f} IS NULL", (v, pid))
    con.close()
    print(f"APPLIED to {len(todo)} proposals (backup {age:.0f} min old).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
