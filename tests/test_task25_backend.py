# -*- coding: utf-8 -*-
"""Task 25 (owner, 2026-12-29), backend side: the owner's own audit price on the proposal, the open job's applied state,
the KB correction tool. (The restart is in test_restart_button.py, the Derma scrub in test_letter_cleanup.py.)

Run: python tests/test_task25_backend.py
"""
import ast
import contextlib
import re
import sqlite3
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace as NS

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "api"))
from sqlalchemy import create_engine                            # noqa: E402
from sqlalchemy.orm import Session                              # noqa: E402
from fastapi import HTTPException                               # noqa: E402
import db as dbmod                                              # noqa: E402
import fit_spend as fit                                         # noqa: E402

bad = 0


def check(ok, msg):
    global bad
    bad += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + msg)


# 25.5: the price he chose is what the proposal records, but only when the sent letter really has it
now = datetime(2026, 12, 30, 12)
P = lambda text, **k: NS(sent_text=text, submitted_at=now, audit_price=None, fit_override=None, fit_warnings=None, **k)   # noqa: E731
price = lambda text, chosen: (lambda p: (fit.fill_snapshot(p, NS(audit_price=chosen, fit_override=None, fit_warnings=None)), p.audit_price)[1])(P(text))   # noqa: E731
check(price("Google Ads audit: $750\nTotal: $1,300", 750) == 750, "25.5 $750 chosen and in the letter: recorded")
check(price("Google Ads audit: $1,200", 1200) == 1200, "25.5 a price with a thousands comma is found")
check(price("I can run a full audit of your Google Ads account for $150 flat.", 750) == 150, "25.5 he edited it back to $150 before sending: $150 is recorded")
row = lambda d, pr: {"submitted_at": d, "status": "sent", "audit_price": pr, "sent_text": ""}   # noqa: E731
t = fit.audit_price_test([row("2026-12-10T10:00:00", 300), row("2026-12-30T10:00:00", 300), row("2026-12-30T10:00:00", 150)])
check(t["old"]["letters"] == 1 and t["new"]["letters"] == 1, "25.5 a $300 he chose for one client is not counted as the old price")

# 25.7: GET /jobs/{id} carries the applied state
src = (ROOT / "api" / "main.py").read_text(encoding="utf-8")
fn = next(n for n in ast.parse(src).body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
          and any(isinstance(d, ast.Call) and d.args and getattr(d.args[0], "value", None) == "/jobs/{job_id}" and d.func.attr == "get" for d in n.decorator_list))
fn.decorator_list = []
tmp = Path(tempfile.mkdtemp())
engine = create_engine(f"sqlite:///{(tmp / 't.db').as_posix()}")
dbmod.Base.metadata.create_all(engine)


@contextlib.contextmanager
def session_scope():
    with Session(engine) as s:
        yield s


ns = {"get_session": lambda: Session(engine), "Session": Session, "engine": engine, "Job": dbmod.Job, "Proposal": dbmod.Proposal, "HTTPException": HTTPException,
      "_serialize": lambda j: {"id": j.id}}
exec(compile(ast.Module([fn], []), "main.py", "exec"), ns)
with Session(engine) as s:
    s.add_all([dbmod.Job(id=1, title="a", raw_message="x"), dbmod.Job(id=2, title="b", raw_message="x")])
    s.flush()
    s.add(dbmod.Proposal(job_id=1, status="replied", sent_text="x"))
    s.commit()
check(ns[fn.name](1)["proposal_status"] == "replied" and ns[fn.name](2)["proposal_status"] is None, "25.7 the open job says it was applied to, and the status follows Outcomes")
engine.dispose()

# 25.4: the KB tool
A = "\u2192"
OLD = f"DERMA (YMYL, +1,861% traffic, 350{A}25,989 monthly users, +14,342%).\nRecent: 357{A}26,000 monthly users (+1,861%). Spent $26K."
kb = tmp / "upwork_jobs.db"
con = sqlite3.connect(kb)
con.execute("create table kb_entries (id integer primary key, type text, title text, content text, updated_at text)")
con.executemany("insert into kb_entries values (?,?,?,?,null)", [(396, "note", "n", OLD), (546, "sent_proposal", "s", OLD)])
con.commit()
get = lambda i: con.execute("select content from kb_entries where id=?", (i,)).fetchone()[0]   # noqa: E731
run = lambda *a: subprocess.run([sys.executable, str(ROOT / "tools" / "fix_kb_derma_figure.py"), "--db", str(kb), *a], capture_output=True, text=True, encoding="utf-8")   # noqa: E731
r = run()
check(r.returncode == 0 and "2 wrong phrase(s)" in r.stdout and get(396) == OLD, "25.4 dry run finds both phrases and writes nothing")
check(run("--apply").returncode == 2 and get(396) == OLD, "25.4 the live file name is refused without a backup")
(tmp / "b.db").write_bytes(b"x")
r = run("--apply", "--backup-ok", str(tmp / "b.db"))
check(r.returncode == 0 and get(396).count(f"357{A}7,001 organic search users") == 2 and not re.search(r"25,989|26,000", get(396)) and "$26K" in get(396), "25.4 both phrases corrected, other figures kept")
check(get(546) == OLD, "25.4 a sent letter is never edited")
con.close()

print("ALL PASS" if not bad else f"{bad} FAILURES")
sys.exit(1 if bad else 0)
