# -*- coding: utf-8 -*-
"""Task 22 (owner, 2026-12-16): fit and spend, RECORD-ONLY. Pins api/fit_spend.py (the audit price a letter offers, the
Kyiv-day Connects count, the weekly line, the crowded stats, the hire months) and tools/backfill_time_to_apply.py on a
scratch DB. The live upwork_jobs.db is never read or written.

Run: python tests/test_fit_spend.py
"""
import re
import sqlite3
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "api"))
sys.path.insert(0, str(ROOT / "tools"))
import fit_spend as F  # noqa: E402

bad = 0


def check(ok, msg):
    global bad
    if not ok:
        bad += 1
    print(("PASS  " if ok else "FAIL  ") + msg)


def dt(s):
    return datetime.fromisoformat(s).replace(tzinfo=timezone.utc)


# ── 22.1 the audit price a letter offers ─────────────────────────────────────
check(F.audit_price_stated("I can run a full audit of your Google Ads account. $150 flat, delivered in 1 working day.") == 150, "stated $150 (the price opens its own sentence)")
check(F.audit_price_stated("Google Ads audit: $300 flat, delivered within 1 working day.") == 300, "stated $300")
check(F.audit_price_stated("A technical SEO audit is $300 as part of the retainer.") is None, "an SEO audit price is not the Google Ads audit")
check(F.audit_price_stated("Typical budgets are $300/month for a local shop; the audit is separate.") is None, "a $300/month budget is not an audit price")
check(F.audit_price_offered("I can run a full audit of your Google Ads account within 1 working day.", "2026-12-17T10:00:00") == 150, "an audit offered with no figure, written after 2026-12-16: $150")
check(F.audit_price_offered("I can run a full audit of your Google Ads account within 1 working day.", "2026-11-20T10:00:00") == 300, "...written before 2026-12-16: $300")
check(F.audit_price_offered("I'd start with the checkout flow and the feed.", "2026-12-17T10:00:00") is None, "no Google Ads audit offered: nothing recorded")
check(F.audit_price_offered("Review of your account. Done by hand.", None) is None, "no audit wording: nothing recorded")

# the generation body
check(F.clean_fit({"fit_override": True, "fit_warnings": ["crowded", "must_have"]}) == {"fit_override": True, "fit_warnings": "crowded,must_have"}, "clean_fit: override + codes")
check(F.clean_fit({}) == {"fit_override": None, "fit_warnings": None}, "clean_fit: nothing sent = NULL (no warning shown)")

# the proposal snapshot: from the sent text first, else the linked generation; only into empty fields
p = SimpleNamespace(sent_text="I can run a full audit of your Google Ads account within 1 working day. $150 flat.", audit_price=None,
                    fit_override=None, fit_warnings=None, submitted_at=dt("2026-12-17T10:00:00"))
g = SimpleNamespace(audit_price=300, fit_override=True, fit_warnings="crowded")
wrote = F.fill_snapshot(p, g, p.submitted_at)
check(p.audit_price == 150 and p.fit_override is True and p.fit_warnings == "crowded" and set(wrote) == {"audit_price", "fit_override", "fit_warnings"}, "fill_snapshot: the sent text wins for the price; override and codes come from the generation")
p.audit_price = 150
check(F.fill_snapshot(p, SimpleNamespace(audit_price=300, fit_override=False, fit_warnings="x"), None) == [], "fill_snapshot never overwrites")

# the Dashboard line
rows = [
    {"status": "replied", "first_reply_at": None, "submitted_at": dt("2026-12-17T08:00:00"), "audit_price": 150, "sent_text": ""},
    {"status": "sent", "first_reply_at": None, "submitted_at": dt("2026-12-18T08:00:00"), "audit_price": None, "sent_text": "I can run a full audit of your Google Ads account within 1 working day."},
    {"status": "sent", "first_reply_at": None, "submitted_at": dt("2026-11-10T08:00:00"), "audit_price": 300, "sent_text": ""},
    {"status": "hired", "first_reply_at": None, "submitted_at": dt("2026-11-12T08:00:00"), "audit_price": None, "sent_text": "Audit: $300 flat, 1 working day."},
    {"status": "sent", "first_reply_at": None, "submitted_at": dt("2026-10-12T08:00:00"), "audit_price": 300, "sent_text": ""},
    {"status": "sent", "first_reply_at": None, "submitted_at": dt("2026-12-17T09:00:00"), "audit_price": None, "sent_text": "Nothing about audits."},
]
t = F.audit_price_test(rows)
check(t["new"]["letters"] == 2 and t["new"]["replies"] == 1 and t["old"]["letters"] == 2 and t["old"]["replies"] == 1, "audit test: $150 since 2026-12-16 vs $300 since 2026-11-01, with replies (the October $300 letter is outside the window)")
check(t["line"].startswith("Audit $150 test since 2026-12-16: 2 letters, 1 replies") and "$300 letters since 2026-11-01: 2 letters, 1 replies" in t["line"], "audit test: the Dashboard line")

# ── 22.2 crowded ─────────────────────────────────────────────────────────────
rows = [{"status": "sent", "first_reply_at": None, "submitted_at": dt("2026-10-05T08:00:00"), "applicants_band": "50+"} for _ in range(43)]
rows[0]["status"] = "replied"
rows += [{"status": "replied", "first_reply_at": None, "submitted_at": dt("2026-09-05T08:00:00"), "applicants_band": "50+"},
         {"status": "replied", "first_reply_at": None, "submitted_at": dt("2026-11-05T08:00:00"), "applicants_band": "20-50"}]
c = F.crowded(rows)
check(c["proposals"] == 43 and c["replies"] == 1 and c["since"] == "2026-10-01", "crowded: 50+ proposals since October, replies (September and other bands are not counted)")

# ── 22.3 Connects: the Kyiv day, the weekly line ─────────────────────────────
# Kyiv is UTC+2 in December: 2026-12-17 00:00 Kyiv = 2026-12-16 22:00 UTC
now = dt("2026-12-17T12:00:00")
rows = [
    {"submitted_at": dt("2026-12-16T21:59:00"), "connects_bid": 50},       # 23:59 Kyiv on the 16th: yesterday
    {"submitted_at": dt("2026-12-16T22:01:00"), "connects_bid": 40},       # 00:01 Kyiv on the 17th: today
    {"submitted_at": dt("2026-12-17T09:00:00"), "connects_bid": 30},
    {"submitted_at": dt("2026-12-17T10:00:00"), "connects_bid": None, "bid_amount": "20", "bid_currency": "Connects"},
    {"submitted_at": dt("2026-12-17T10:30:00"), "connects_bid": None, "bid_amount": "900", "bid_currency": "USD"},
]
d = F.connects_today(rows, now)
check(d["day"] == "2026-12-17" and d["spent"] == 90 and d["proposals"] == 3 and d["limit"] == 200 and d["level"] == "ok", "connects today: the Kyiv day starts at 22:00 UTC; Connects bid, or the bid amount when its currency is Connects")
check(F.connects_today([{"submitted_at": dt("2026-12-17T09:00:00"), "connects_bid": 150}], now)["level"] == "amber" and F.connects_today([{"submitted_at": dt("2026-12-17T09:00:00"), "connects_bid": 200}], now)["level"] == "red", "chip: amber at 150, red at 200")
# summer time: Kyiv is UTC+3, so the day starts at 21:00 UTC
d = F.connects_today([{"submitted_at": dt("2026-07-10T20:30:00"), "connects_bid": 10}, {"submitted_at": dt("2026-07-10T21:30:00"), "connects_bid": 20}], dt("2026-07-11T08:00:00"))
check(d["spent"] == 20 and d["day"] == "2026-07-11", "connects today: summer time (UTC+3)")
rows = [{"submitted_at": dt("2026-12-15T09:00:00"), "connects_bid": 40, "status": "replied"}, {"submitted_at": dt("2026-12-16T09:00:00"), "connects_bid": 60, "status": "sent"},
        {"submitted_at": dt("2026-12-08T09:00:00"), "connects_bid": 30, "status": "sent"}, {"submitted_at": dt("2026-11-01T09:00:00"), "connects_bid": 99, "status": "sent"}]
w = F.connects_weekly(rows, now)["weeks"]
check(len(w) == 4 and w[-1]["week_start"] == "2026-12-14" and w[-1]["connects"] == 100 and w[-1]["proposals"] == 2 and w[-1]["replies"] == 1 and w[-1]["connects_per_reply"] == 100.0, "weekly: the last 4 Kyiv weeks (Monday), Connects, proposals, replies, Connects per reply")
check(w[-2]["week_start"] == "2026-12-07" and w[-2]["connects"] == 30 and w[-2]["connects_per_reply"] is None, "weekly: a week with no reply has no Connects-per-reply")

# ── 22.6 tables and hires ────────────────────────────────────────────────────
check([F.time_band(m) for m in (0, 59, 60, 179, 180, 719, 720, 1439, 1440, None)] == ["<1h", "<1h", "1-3h", "1-3h", "3-12h", "3-12h", "12-24h", "12-24h", ">24h", None], "time bands: <1h / 1-3h / 3-12h / 12-24h / >24h")
rows = [{"submitted_at": dt("2026-06-01T08:00:00"), "status": "replied", "minutes_post_to_send": 30, "boosted": True, "applicants_band": "<5"},
        {"submitted_at": dt("2026-06-02T08:00:00"), "status": "sent", "minutes_post_to_send": 90, "boosted": False, "applicants_band": "50+"},
        {"submitted_at": dt("2026-02-02T08:00:00"), "status": "replied", "minutes_post_to_send": 30, "boosted": True, "applicants_band": "<5"}]
tb = F.data_tables(rows)
check(tb["n"] == 2 and tb["time_to_apply"][0]["group"] == "<1h" and tb["time_to_apply"][0]["replies"] == 1 and tb["time_to_apply"][0]["low_sample"], "tables: May onwards only; a small sample is flagged")
check(F.parse_money("1,200") == 1200 and F.parse_money("$1.2k") == 1200 and F.parse_money("600/mo") == 600 and F.parse_money("") is None, "contract value parsing")
check(F.clean_hire({"hired": True, "contract_type": "Retainer", "contract_value": " 600 "}) == {"hired": True, "contract_value": "600", "contract_type": "retainer"} and F.clean_hire({"contract_type": "weird"})["contract_type"] is None, "hire body: type is hourly / fixed / retainer or nothing")
rows = [{"status": "hired", "hired_at": dt("2026-11-30T22:30:00"), "contract_value": "600", "contract_type": "retainer"},     # 00:30 on 1 Dec in Kyiv
        {"status": "hired", "hired_at": dt("2026-12-03T10:00:00"), "contract_value": "$1,200", "contract_type": "fixed"},
        {"status": "hired", "hired_at": None, "status_updated_at": dt("2026-12-09T10:00:00"), "contract_value": None, "contract_type": None},
        {"status": "sent", "hired_at": None}]
h = F.hires_by_month(rows)["months"]
check(len(h) == 1 and h[0]["month"] == "2026-12" and h[0]["hires"] == 3 and h[0]["revenue"] == 1800 and h[0]["no_value"] == 1 and h[0]["by_type"] == {"retainer": 600.0, "fixed": 1200.0}, "hires and revenue by month (Kyiv month; a hire without a value is counted and listed)")
pr = SimpleNamespace(status="replied", status_updated_at=None, hired_at=None, contract_value=None, contract_type=None)
F.apply_hire(pr, {"hired": True, "contract_value": "900", "contract_type": "hourly"}, now=dt("2026-12-17T10:00:00"))
check(pr.status == "hired" and pr.hired_at == dt("2026-12-17T10:00:00") and pr.contract_value == "900" and pr.contract_type == "hourly", "apply_hire: status, stamp, value and type")
F.apply_hire(pr, {"hired": True, "contract_value": "950"}, now=dt("2026-12-20T10:00:00"))
check(pr.hired_at == dt("2026-12-17T10:00:00") and pr.contract_value == "950", "apply_hire: the hire date is kept, the value can be corrected")

# ── the backfill, on a scratch DB ────────────────────────────────────────────
import backfill_time_to_apply as B  # noqa: E402
tmp = Path(tempfile.mkdtemp()) / "scratch.db"
con = sqlite3.connect(tmp)
con.executescript("""
CREATE TABLE jobs (id INTEGER PRIMARY KEY, posted_date TEXT, connects_required INTEGER);
CREATE TABLE proposals (id INTEGER PRIMARY KEY, job_id INTEGER, submitted_at TEXT, bid_amount TEXT, bid_currency TEXT,
  connects_bid INTEGER, minutes_post_to_send INTEGER, boosted BOOLEAN, status TEXT, first_reply_at TEXT, sent_at TEXT, applicants_band TEXT);
INSERT INTO jobs VALUES (1, '2026-12-09T20:00:00+0000', 16), (2, '2026-12-09 20:00:00', 16), (3, NULL, 16);
INSERT INTO proposals (id, job_id, submitted_at, bid_amount, bid_currency, status) VALUES
  (1, 1, '2026-12-09 20:25:17', '30', 'Connects', 'sent'),   -- api posted_date (+0000): 25 min, boosted
  (2, 2, '2026-12-09 22:00:00', '16', 'Connects', 'sent'),   -- bot posted_date (naive UTC): 120 min, not boosted
  (3, 3, '2026-12-09 22:00:00', '16', 'Connects', 'sent'),   -- no posted_date: nothing for minutes
  (4, 1, '2026-12-09 19:00:00', NULL, NULL, 'sent');          -- sent before the posting: no minutes
INSERT INTO proposals (id, job_id, submitted_at, bid_amount, bid_currency, status, minutes_post_to_send) VALUES (5, 1, '2026-12-09 21:00:00', '40', 'Connects', 'sent', 7);
""")
con.commit()
todo, counts, total = B.plan(con)
got = dict(todo)
check(got[1] == {"minutes_post_to_send": 25, "connects_bid": 30, "boosted": True}, "backfill: API posted_date (+0000) and submitted_at are both UTC: 25 min, bid 30 > 16 = boosted")
check(got[2] == {"minutes_post_to_send": 120, "connects_bid": 16, "boosted": False}, "backfill: the bot's naive posted_date is UTC too: 120 min, 16 is not above 16")
check(got[3] == {"connects_bid": 16, "boosted": False} and 4 not in got, "backfill: no posting date or a send before the posting: no minutes; no bid: nothing")
check(got[5] == {"connects_bid": 40, "boosted": True}, "backfill: an existing minutes value is never overwritten")
con.close()
# the dry run writes nothing; --apply refuses without a recent backup
import io as _io, contextlib as _cl
buf = _io.StringIO()
with _cl.redirect_stdout(buf):
    rc = B.main(["--db", str(tmp)])
con = sqlite3.connect(tmp)
check(rc == 0 and con.execute("SELECT COUNT(*) FROM proposals WHERE minutes_post_to_send IS NOT NULL").fetchone()[0] == 1 and "DRY RUN" in buf.getvalue(), "backfill: the dry run writes nothing")
con.close()
bdir = Path(tempfile.mkdtemp())
buf = _io.StringIO()
with _cl.redirect_stdout(buf):
    rc = B.main(["--db", str(tmp), "--apply", "--backup-dir", str(bdir)])
check(rc == 1 and "REFUSED" in buf.getvalue(), "backfill: --apply refuses without a recent backup")
(bdir / "upwork_jobs-test.db").write_bytes(b"x")
buf = _io.StringIO()
with _cl.redirect_stdout(buf):
    rc = B.main(["--db", str(tmp), "--apply", "--backup-dir", str(bdir)])
con = sqlite3.connect(tmp)
check(rc == 0 and con.execute("SELECT minutes_post_to_send, boosted FROM proposals WHERE id = 1").fetchone() == (25, 1) and con.execute("SELECT minutes_post_to_send FROM proposals WHERE id = 5").fetchone()[0] == 7, "backfill: --apply with a backup fills only the empty fields")
con.close()

# ── wiring in api/main.py (read as text: the module imports the live DB when imported) ──
main_src = (ROOT / "api" / "main.py").read_text(encoding="utf-8")
for route in ('@app.get("/fit/stats")', '@app.get("/connects/today")', '@app.get("/fit-spend/dashboard")', '@app.post("/proposals/{proposal_id}/hire")'):
    check(route in main_src, f"main.py serves {route}")
check('("audit_price", "INTEGER"), ("fit_override", "BOOLEAN"), ("fit_warnings", "TEXT")' in main_src and '("contract_type", "TEXT"), ("hired_at", "DATETIME")' in main_src, "main.py migrates the Task 22 columns (proposals and generations)")
db_src = (ROOT / "db.py").read_text(encoding="utf-8")
check(db_src.count("audit_price") == 2 and "hired_at" in db_src and "contract_type" in db_src, "db.py models carry the Task 22 columns")
check("_scrub_stale_facts" in main_src and "Derma" in main_src and "_audit300_to_150" in main_src, "main.py scrubs stale facts from the KB text the /chat route builds")
print(f"\n{bad} FAILURES" if bad else "\nall pass")
sys.exit(1 if bad else 0)
