# -*- coding: utf-8 -*-
"""Catch-up scan backend (Task 12, 2026-12-08): the owner's "opened" record and the analysis-call timing.

* jobs.opened_at: when the OWNER first opened the job in Falcon Scout. `last_viewed` is Upwork's "client
  last viewed" (scraped by the extension), so nothing recorded an owner open before this.
* /claude records how long each `analysis` call took (per provider) so the scan can estimate its time.

Runs the REAL handlers lifted out of api/main.py on a scratch SQLite file; the live upwork_jobs.db is
never opened.  Run: .venv\\Scripts\\python tests\\test_catch_up_backend.py
"""
import ast
import json
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fastapi import HTTPException                       # noqa: E402
from sqlalchemy import create_engine                    # noqa: E402
from sqlalchemy.orm import Session                      # noqa: E402
from db import Base, Job                                # noqa: E402

bad = 0


def check(ok, msg):
    global bad
    if not ok:
        bad += 1
    print(("PASS" if ok else "FAIL") + "  " + msg)


src = (ROOT / "api" / "main.py").read_text(encoding="utf-8")
tree = ast.parse(src)
fn = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
afn = {n.name: n for n in tree.body if isinstance(n, ast.AsyncFunctionDef)}

# ── schema + migration + serializer ────────────────────────────────────────────
check("opened_at" in Job.__table__.columns, "db.Job has an opened_at column")
mig = ast.unparse(fn["_ensure_job_columns"])
check("if 'opened_at' not in existing" in mig and "ALTER TABLE jobs ADD COLUMN opened_at DATETIME" in mig,
      "the startup migration adds opened_at to an existing DB")
check("'opened_at':" in ast.unparse(fn["_serialize"]), "every serialized job carries opened_at (the feed list and GET /jobs/{id})")

# ── POST /jobs/{id}/opened keeps the FIRST open ───────────────────────────────
n = fn["mark_job_opened"]
check(ast.unparse(n.decorator_list[0]) == "app.post('/jobs/{job_id}/opened')", "POST /jobs/{job_id}/opened is routed")
n.decorator_list = []
engine = create_engine(f"sqlite:///{Path(tempfile.mkdtemp(prefix='fs_catchup_')) / 'scratch.db'}")
Base.metadata.create_all(engine)
ns = {"Session": Session, "engine": engine, "Job": Job, "HTTPException": HTTPException, "datetime": datetime, "timezone": timezone}
exec(compile(ast.Module(body=[n], type_ignores=[]), "main_opened", "exec"), ns)
opened = ns["mark_job_opened"]
with Session(engine) as s:
    j = Job(title="Google Ads audit", raw_message="x", source="api")
    s.add(j)
    s.commit()
    jid = j.id
r1 = opened(jid)
check(r1["ok"] and r1["opened_at"].startswith("20"), "the first open is stamped")
r2 = opened(jid)
check(r2["opened_at"] == r1["opened_at"], "a later open keeps the first time")
try:
    opened(999999)
    check(False, "an unknown job is a 404")
except HTTPException as e:
    check(e.status_code == 404, "an unknown job is a 404")

# ── analysis timing ────────────────────────────────────────────────────────────
body = [fn[k] for k in ("_load_analysis_timings", "_record_analysis_timing", "_analysis_timing_summary")]
consts = [n for n in tree.body if isinstance(n, ast.Assign) and any(
    getattr(t, "id", "") in ("_ANALYSIS_TIMINGS_KEEP", "_ANALYSIS_TIMED_KINDS") for t in n.targets)]
tns = {"Path": Path, "_json_mod": json, "datetime": datetime, "timezone": timezone, "_ANALYSIS_TIMINGS_FILE": None}
exec(compile(ast.Module(body=consts + body, type_ignores=[]), "main_timing", "exec"), tns)
f = Path(tempfile.mkdtemp(prefix="fs_timing_")) / "t.json"
rec, load, summ = tns["_record_analysis_timing"], tns["_load_analysis_timings"], tns["_analysis_timing_summary"]
check(load(f) == [], "no file yet: no timings")
rec("proposal", "cli", 40.0, path=f)
rec("chat", "cli", 40.0, path=f)
check(load(f) == [], "only `analysis` calls are timed (not letters, not chat)")
for sec in (20.0, 30.0, 40.0):
    rec("analysis", "cli", sec, path=f)
rec("analysis", "api", 8.0, path=f)
s_cli = summ("cli", load(f))
check(s_cli["count"] == 3 and s_cli["avg_seconds"] == 30.0, "the CLI average is taken over CLI calls only")
check(summ("api", load(f))["avg_seconds"] == 8.0, "the API average is separate")
check(summ("cli", [])["count"] == 0 and summ("cli", [])["avg_seconds"] is None, "no calls: count 0, no average")
for i in range(70):
    rec("analysis", "cli", 10.0 + i, path=f)
check(len(load(f)) == 50, "only the last 50 timings are kept")
check(summ("cli", load(f))["count"] == 20, "the average uses the last 20 calls of the current provider")
f.write_text("not json", encoding="utf-8")
check(load(f) == [], "a damaged file reads as no timings (never breaks /claude)")

proxy = ast.unparse(afn["claude_proxy"])
check(proxy.count("_record_analysis_timing(kind,") == 2 and "'cli'" in proxy and "'api'" in proxy,
      "/claude records the timing on both the CLI-bridge and the API path")
check("_analysis_timing_summary(_get_ai_provider()" in ast.unparse(fn["analysis_timing"]), "GET /analysis-timing reports the CURRENT provider")
gi = (ROOT / ".gitignore").read_text(encoding="utf-8")
check("*.local.json" in gi and "_ANALYSIS_TIMINGS_FILE = ROOT / 'analysis_timings.local.json'" in src.replace('"', "'"),
      "the timings file is analysis_timings.local.json, which .gitignore already excludes")

print(f"\n{'all pass' if not bad else str(bad) + ' FAILURES'}")
sys.exit(1 if bad else 0)
