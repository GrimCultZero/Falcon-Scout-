# -*- coding: utf-8 -*-
"""Task 16.2: tools/fix_kb_letter_typos.py corrects ONLY the typo tokens in the cover-letter section of the KB
copies of sent letters, never the posting / messages, never proposals.sent_text, never updated_at, and refuses
--apply on the live DB without a backup. Runs against a throwaway database in a temp folder.

Run: .venv\\Scripts\\python tests\\test_fix_kb_letter_typos.py
"""
import importlib.util
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("fix_kb_letter_typos", ROOT / "tools" / "fix_kb_letter_typos.py")
F = importlib.util.module_from_spec(spec)
spec.loader.exec_module(F)

bad = 0


def check(ok, msg):
    global bad
    if not ok:
        bad += 1
    print(("PASS" if ok else "FAIL") + "  " + msg)


# ── fix_text: each pattern, case kept, apostrophe style kept ──
for src, want in [
    ("and thats the number", "and that's the number"),
    ("Thats the fix.", "That's the fix."),
    ("so you can see whats moving", "so you can see what's moving"),
    ("its the first thing I verify", "it's the first thing I verify"),
    ("its not the bids", "it's not the bids"),
    ("Im attaching a sample", "I'm attaching a sample"),
    ("Ive run this play", "I've run this play"),
    ("everything that cant meet policy", "everything that can't meet policy"),
    ("There is alot of spend", "There is a lot of spend"),
    ("Alot of it is brand", "A lot of it is brand"),
    ("fix the the tracking", "fix the tracking"),
    ("There is some thing off", "There is something off"),
    ("I do not see any thing wrong", "I do not see anything wrong"),
    ("it’s fine and thats it", "it’s fine and that’s it"),           # the letter's curly style
]:
    got = F.fix_text(src)[0]
    check(got == want, f"fix_text {src!r} -> {want!r}" + ("" if got == want else f" (got {got!r})"))

for src in [
    "The account and its campaigns.", "Its conversion data is thin.", "IM channels", "That that is fine.",
    "They had had two agencies.", "any thing that moves the number", "Something and anything.", "caller id",
]:
    check(F.fix_text(src)[0] == src, f"fix_text leaves {src!r} unchanged")

# 17.2 (owner, 2026-12-14): "its" before all / usually / hard / more / one / that / where / ... is now "it's"
for src, want in [
    ("Its all built around leads, and thats why.", "It's all built around leads, and that's why."),   # KB #802
    ("so its hard to tell which channel", "so it's hard to tell which channel"),                     # KB #598
    ("Its usually cheaper to split", "It's usually cheaper to split"),                               # KB #818
    ("and its more in the first month", "and it's more in the first month"),                         # KB #841
    ("Its one person doing the work", "It's one person doing the work"),                             # KB #901
    ("its that review that decides", "it's that review that decides"),                               # KB #812
    ("Its usually where a seasonal business", "It's usually where a seasonal business"),             # KB #855
    ("its still worth a look", "it's still worth a look"),
    ("its worth checking", "it's worth checking"),
]:
    got = F.fix_text(src)[0]
    check(got == want, f"17.2 fix_text {src!r} -> {want!r}" + ("" if got == want else f" (got {got!r})"))
for src in ["The feed and its budget.", "its feed is thin", "Google at its best.", "on its own, it works",
            "its campaigns and its conversions"]:
    check(F.fix_text(src)[0] == src, f"17.2 the possessive stays: {src!r}")
new, fixes, amb = F.fix_text("Its fine, and thats why.")
check(new == "Its fine, and that's why." and amb, "an ambiguous 'Its fine' (outside the list) is reported, never changed")

# ── only the Cover Letter section ──
ENTRY = ("## Job Posting\nanything else youd like to share? the the posting\n\n"
         "## Cover Letter\nthats the fix, and alot of it is brand.\n\nArtem\n\n"
         "## Messages\nClient: whats next?\n\n## Client\nUS")
fixed, fx, _ = F.fix_entry(ENTRY)
check("## Cover Letter\nthat's the fix, and a lot of it is brand." in fixed, "the cover letter section is corrected")
check("anything else youd like to share? the the posting" in fixed, "the posting section is left as it is")
check("Client: whats next?" in fixed, "the messages section is left as it is")
check(sum(fx.values()) == 2, "two tokens counted")
check(F.fix_entry("## Job Posting\nthats\n\n## Client\nUS")[0] == "## Job Posting\nthats\n\n## Client\nUS", "no Cover Letter heading but other headings: nothing changed")

# ── run(): dry run, apply, sent_text and updated_at untouched, live-DB guard ──
with tempfile.TemporaryDirectory() as d:
    db = Path(d) / "copy.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE kb_entries (id INTEGER PRIMARY KEY, type TEXT, title TEXT, content TEXT, updated_at TEXT)")
    con.execute("CREATE TABLE proposals (id INTEGER PRIMARY KEY, sent_text TEXT)")
    con.execute("INSERT INTO kb_entries VALUES (1, 'sent_proposal', 'A', ?, '2026-11-01')", (ENTRY,))
    con.execute("INSERT INTO kb_entries VALUES (2, 'case_study', 'B', '## Cover Letter\nthats a case', '2026-11-02')")
    con.execute("INSERT INTO kb_entries VALUES (3, 'sent_proposal', 'C', '## Cover Letter\nThat''s clean.', '2026-11-03')")
    con.execute("INSERT INTO proposals VALUES (1, 'thats the fix, and alot of it is brand.')")
    con.commit()
    con.close()
    r = F.run(db, apply=False)
    check(r["entries_scanned"] == 2 and r["entries_changed"] == 1, "dry run: 2 example entries scanned, 1 to change (case studies are not letter copies)")
    con = sqlite3.connect(db)
    check(con.execute("SELECT content FROM kb_entries WHERE id=1").fetchone()[0] == ENTRY, "dry run writes nothing")
    con.close()
    r = F.run(db, apply=True)
    con = sqlite3.connect(db)
    c1, u1 = con.execute("SELECT content, updated_at FROM kb_entries WHERE id=1").fetchone()
    check("that's the fix, and a lot of it" in c1, "apply corrects the KB copy")
    check(u1 == "2026-11-01", "apply leaves updated_at alone (it orders the prompt's example picks)")
    check(con.execute("SELECT content FROM kb_entries WHERE id=2").fetchone()[0] == "## Cover Letter\nthats a case", "a case_study entry is not touched")
    check(con.execute("SELECT sent_text FROM proposals WHERE id=1").fetchone()[0] == "thats the fix, and alot of it is brand.", "proposals.sent_text is never touched")
    con.close()
    check(F.run(db, apply=True)["entries_changed"] == 0, "a second apply changes nothing (idempotent)")

# the live DB needs a named backup before --apply
orig = F.LIVE_DB
try:
    with tempfile.TemporaryDirectory() as d:
        live = Path(d) / "upwork_jobs.db"
        sqlite3.connect(live).execute("CREATE TABLE kb_entries (id INTEGER, type TEXT, title TEXT, content TEXT)").connection.close()
        F.LIVE_DB = live
        try:
            F.run(live, apply=True)
            check(False, "apply on the live DB without a backup is refused")
        except SystemExit:
            check(True, "apply on the live DB without a backup is refused")
        bk = Path(d) / "backup.db"
        bk.write_bytes(b"x")
        check(F.run(live, apply=True, backup_ok=str(bk))["applied"], "apply on the live DB with a named backup runs")
finally:
    F.LIVE_DB = orig

print("\nall passed" if not bad else f"\n{bad} failed")
sys.exit(1 if bad else 0)
