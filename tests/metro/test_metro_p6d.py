# -*- coding: utf-8 -*-
"""Metro P6 Part D (METRO_TASK.md): small fixes. A SCRATCH database, SYNTHETIC people; no network, no model.

Pinned:
  1. "LinkedIn wave done (Linked Helper)": only an APPROVED wave can be marked (the endpoint refuses a draft); its LinkedIn
     messages become sent today, so the email wave after it gets its dates; the button is in the lead panel and the Review chains
     header, asks first, and hides when nothing is left; Approve hides when no draft message is left (a resting wave);
  2. the Metro header wraps its right group onto a second row instead of clipping it (7 tabs at 1440 px);
  3. METRO_PLAN 28's leftover: the Write card's counts are clickable and open their Review chains chip; the Waves box refreshes
     with the chain counts; the line-check box can run the check now.
Run: python tests/metro/test_metro_p6d.py
"""
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "api"))

from fastapi import FastAPI                     # noqa: E402
from fastapi.testclient import TestClient      # noqa: E402
from sqlalchemy import create_engine           # noqa: E402
from sqlalchemy.orm import Session             # noqa: E402

bad = 0


def check(ok, msg):
    global bad
    if not ok:
        bad += 1
    print(("PASS" if ok else "FAIL") + "  " + msg)


tmp = Path(tempfile.mkdtemp(prefix="metro-p6d-"))
os.environ["METRO_ENV_FILE"] = str(tmp / "scratch.env")
eng = create_engine(f"sqlite:///{tmp / 'scratch.db'}", connect_args={"check_same_thread": False})
import db as app_db                             # noqa: E402
app_db.Base.metadata.create_all(eng)

from metro import db as mdb                    # noqa: E402
from metro import writing as w                 # noqa: E402
from metro.mail import sender as snd           # noqa: E402

mdb.set_engine(eng)
from metro.router import router                # noqa: E402
app = FastAPI()
app.include_router(router)
client = TestClient(app)
S = lambda: Session(mdb.get_engine())           # noqa: E731

steps = w.linkedin_first_steps(email=True)
with S() as s:
    camp = mdb.MetroCampaign(name="Agency D", type="agency", status="active", brief_json="{}")
    s.add(camp)
    s.flush()
    l = mdb.MetroLead(campaign_id=camp.id, full_name="Ann Test", first_name="Ann", status="new", invite_status="connected",
                      email="ann@x.example", email_status="domain_ok", chain_written_at=datetime.utcnow(),
                      chain_json=json.dumps({"plan": {"version": 4, "shape": "linkedin_first", "email_part": True, "steps": steps}}))
    s.add(l)
    s.flush()
    LID = l.id
    for st in steps:
        s.add(mdb.MetroTouch(lead_id=LID, cycle=1, step=st["step"], channel=st["channel"], body="Hi Ann,\n\nx", status="draft",
                             subject="S" if st["channel"] == "email" and not st.get("reply") else None))
    s.commit()

r = client.post(f"/metro/mail/leads/{LID}/linkedin-done")
check(r.status_code == 400 and "approve the chain first" in r.json()["detail"], "a draft wave cannot be marked done (only an approved one went to Linked Helper)")
with S() as s:
    for t in s.query(mdb.MetroTouch).filter_by(lead_id=LID).all():
        t.approved_at = datetime.utcnow()
    s.commit()
r = client.post(f"/metro/mail/leads/{LID}/linkedin-done").json()
with S() as s:
    ts = s.query(mdb.MetroTouch).filter_by(lead_id=LID).order_by(mdb.MetroTouch.step).all()
    li = [t for t in ts if t.channel == "linkedin"]
    em = [t for t in ts if t.channel == "email"]
    check(r["marked"] == 3 and all(t.status == "sent" and t.sent_at for t in li) and all(t.status == "draft" for t in em),
          "approved: the 3 LinkedIn messages are marked sent today; the emails stay")
    today = li[-1].sent_at.date().isoformat()
    sm = {x["step"]: x for x in steps}
    due = snd.due_date(sm, em[0], ts, [], today)
check(due is not None and due > today, f"the email wave now has its date (E1 due {due}, L3 + 3 working days)")
check(client.post(f"/metro/mail/leads/{LID}/linkedin-done").json()["marked"] == 0, "a second click marks nothing")

# ═════════════ the UI (node + source) ═════════════
js = r"""
import('./frontend/src/metro/lib/p6.js').then((m) => {
  const T = (channel, status) => ({ channel, status })
  const out = {
    show: m.liDone({ status: { state: 'approved' }, touches: [T('linkedin', 'draft'), T('linkedin', 'draft'), T('email', 'draft')] }),
    draft: m.liDone({ status: { state: 'written' }, touches: [T('linkedin', 'draft')] }),
    gone: m.liDone({ status: { state: 'approved' }, touches: [T('linkedin', 'sent'), T('email', 'draft')] }),
    parts: m.stateParts({ written: 2, issues: 1, ready: 3, none: 0, resting: 4 }),
  }
  console.log(JSON.stringify(out))
})
"""
res = subprocess.run(["node", "--input-type=module", "-e", js], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
try:
    u = json.loads(res.stdout.strip().splitlines()[-1])
except Exception:
    u = {}
    print(res.stderr[:600])
check(u.get("show", {}).get("show") and u["show"]["n"] == 2 and u["show"]["label"] == "LinkedIn wave done (Linked Helper)"
      and "email wave then follows" in u["show"]["confirm"], "the button shows on an approved chain with LinkedIn messages left, and asks first")
check(not u.get("draft", {}).get("show") and not u.get("gone", {}).get("show"), "hidden for a draft chain and when the LinkedIn wave is out")
check(u.get("parts") == [{"key": "written", "text": "2 ready to review", "chip": "review"}, {"key": "issues", "text": "1 flagged", "chip": "flagged"},
                         {"key": "ready", "text": "3 ready to write", "chip": "not_written"}, {"key": "resting", "text": "4 resting after their wave", "chip": None}],
      f"the Write card's counts and the chip each opens ({u.get('parts')})")
read = lambda *p: (ROOT / "frontend/src/metro" / Path(*p)).read_text(encoding="utf-8")  # noqa: E731
panel, review, leads, app_ = read("components", "LeadPanel.jsx"), read("components", "ReviewChains.jsx"), read("components", "LeadsTab.jsx"), read("MetroApp.jsx")
check("<LinkedInDoneButton" in panel and "<LinkedInDoneButton" in review, "the button is in the lead panel and the Review chains header")
check("t.status === 'draft'" in review and "t.status === 'draft'" in panel, "Approve shows only while a draft message is left")
check("flexWrap: 'wrap'" in app_ and "metro-header-right" in app_ and "overflow: 'hidden', whiteSpace" not in app_,
      "the header wraps its right group instead of clipping it")
check("write-count-" in leads and "startChip={reviewChip}" in leads and "startChip" in review, "the Write card's counts open their Review chains chip")
check("JSON.stringify(chainSum?.states" in leads, "the Waves box refreshes with the chain counts")
check("line-check-run" in read("components", "LineCheckBox.jsx"), "the line-check box can run the check now")

print(f"\n{'ALL PASS' if not bad else f'{bad} FAILED'}")
sys.exit(1 if bad else 0)
