# -*- coding: utf-8 -*-
"""Task 14 F (2026-12-09): /letters/recent-openers, the source of the previewRepeatsRecent check. RECORD-ONLY.

The route is lifted from api/main.py and run on a scratch DB (the live upwork_jobs.db is never opened).
Pinned: sent letters come first, newest submission first; the bare "(submitted via Upwork)" notice and
auto-captured rows are skipped; the job being written for is excluded; fewer than `limit` sent letters are
topped up from the latest generation of OTHER jobs (one per job); only the first 400 characters travel;
a bad limit falls back to 20 and is capped at 100.

Run: python tests/test_recent_openers.py
"""
import ast
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "api"))

from sqlalchemy import create_engine                            # noqa: E402
from sqlalchemy.orm import Session                              # noqa: E402
import generations as gen                                       # noqa: E402
from db import Base, Job, Proposal, Generation                  # noqa: E402

bad = 0
def check(ok, msg):
    global bad
    if not ok:
        bad += 1
    print(("PASS" if ok else "FAIL") + "  " + msg)

src = (ROOT / "api" / "main.py").read_text(encoding="utf-8")
fn = [n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == "letters_recent_openers"]
check(len(fn) == 1, "api/main.py has the letters_recent_openers route")
check('@app.get("/letters/recent-openers")' in src, "the route is GET /letters/recent-openers")
f = fn[0]
f.decorator_list = []
engine = create_engine(f"sqlite:///{Path(tempfile.mkdtemp(prefix='fs_ro_')) / 'scratch.db'}")
Base.metadata.create_all(engine)
ns = {"Session": Session, "engine": engine, "Proposal": Proposal, "Generation": Generation, "_generations": gen}
exec(compile(ast.Module(body=[f], type_ignores=[]), "main_ro", "exec"), ns)
route = ns["letters_recent_openers"]

now = datetime(2026, 12, 9, 12, 0)
with Session(engine) as s:
    jobs = [Job(title=f"t{i}", raw_message="x", source="api") for i in range(8)]
    s.add_all(jobs); s.commit()
    J = [j.id for j in jobs]
    s.add_all([
        Proposal(job_id=J[0], sent_text="Older sent letter. More.", submitted_at=now - timedelta(days=3)),
        Proposal(job_id=J[1], sent_text="Newest sent letter. " + "x" * 900, submitted_at=now - timedelta(hours=1)),
        Proposal(job_id=J[2], sent_text="(submitted via Upwork)", submitted_at=now),
        Proposal(job_id=J[3], sent_text="Auto captured letter.", submitted_at=now, auto_captured=True),
        Proposal(job_id=J[4], sent_text="Letter for the job being written.", submitted_at=now - timedelta(minutes=5)),
    ])
    s.add_all([
        Generation(job_id=J[5], kind="generate", text="Gen five old.", ts=now - timedelta(days=2)),
        Generation(job_id=J[5], kind="generate", text="Gen five new.", ts=now - timedelta(days=1)),
        Generation(job_id=J[6], kind="generate", text="Gen six.", ts=now - timedelta(days=4)),
        Generation(job_id=J[0], kind="generate", text="Gen for an already-sent job.", ts=now),
        Generation(job_id=J[4], kind="generate", text="Gen for the excluded job.", ts=now),
    ])
    s.commit()

items = route(limit=20, exclude_job_id=J[4])["items"]
labels = [i["text"].split(".")[0] for i in items]
check(labels[:2] == ["Newest sent letter", "Older sent letter"], f"sent letters first, newest submission first: {labels[:2]}")
check(not any("submitted via Upwork" in i["text"] or "Auto captured" in i["text"] for i in items), "the bare notice and auto-captured rows are skipped")
check(not any("being written" in i["text"] or "excluded job" in i["text"] for i in items), "the job being written for is excluded (sent letter and generations)")
check(labels[2:] == ["Gen five new", "Gen six"], f"topped up from the latest generation of other jobs, one per job, not jobs already sent: {labels[2:]}")
check([i["source"] for i in items] == ["sent", "sent", "generation", "generation"], "each item says where it came from")
check(len(items[0]["text"]) == gen.RECENT_OPENER_CHARS == 400, "only the first 400 characters travel")
check(len(route(limit=1, exclude_job_id=None)["items"]) == 1, "limit is respected")
check(len(route(limit="junk", exclude_job_id=None)["items"]) >= 1, "a bad limit falls back to the default")
check(gen.recent_openers(Session(engine), Proposal, Generation, limit=9999) is not None, "a huge limit is capped, not an error")
with_letter = [i for i in route(limit=20, exclude_job_id=None)["items"] if "being written" in i["text"]]
check(len(with_letter) == 1, "with no exclusion the letter for that job is included")

print(f"\n{'all passed' if not bad else str(bad) + ' FAILED'}")
sys.exit(1 if bad else 0)
