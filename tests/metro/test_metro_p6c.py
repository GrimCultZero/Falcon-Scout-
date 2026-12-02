# -*- coding: utf-8 -*-
"""Metro P6 Part C (METRO_TASK.md; METRO_PLAN 15): the Niche check. A SCRATCH database, SYNTHETIC companies and people; no
network, no model.

Pinned:
  C. a lead the AGENCY line rejects (fit under 50, or its site names no marketing service) is scored with the DIRECT line's
     rules (rule-based, by itself right after the agency fit) and gets a state: direct_candidate (50+), direct_unmeasured (under
     50 so far but unmeasured rules could lift it: never excluded on missing data), excluded_pending (under 50 on both lines
     even if every unmeasured rule matched); no readable company = needs_company; a lead the agency line keeps = agency;
  M. "Move N to the direct line": to a Direct campaign or the "Direct candidates" pool (made on the first move when none exists);
     the same row moves, so its LinkedIn state and email stay; scored again by the niche rules; a duplicate in the target is skipped;
  X. "Exclude N for good" (a click): status excluded, the person on the HARD suppression list (never contacted, never re-imported);
     the others are untouched; a later rescore never brings it back;
  T. the Leads table row carries the line state (which line rejected it and why); the UI words (node).
Run: python tests/metro/test_metro_p6c.py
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


tmp = Path(tempfile.mkdtemp(prefix="metro-p6c-"))
os.environ["METRO_ENV_FILE"] = str(tmp / "scratch.env")
eng = create_engine(f"sqlite:///{tmp / 'scratch.db'}", connect_args={"check_same_thread": False})
import db as app_db                             # noqa: E402
app_db.Base.metadata.create_all(eng)

from metro import db as mdb                    # noqa: E402
from metro import linecheck as lc              # noqa: E402
from metro import scoring                      # noqa: E402
from metro import suppression as sup           # noqa: E402

mdb.set_engine(eng)
from metro.router import router                # noqa: E402
app = FastAPI()
app.include_router(router)
client = TestClient(app)
S = lambda: Session(mdb.get_engine())           # noqa: E731
NOW = datetime.utcnow()


def site(terms=(), *, pages=4, ga4=False, tm=False, gads=False, calls=False, booking=False, blog_days=30):
    return json.dumps({"ok": True, "marketing_terms": list(terms), "service_pages": pages, "blog": {"days_since": blog_days},
                       "signals": {"ga4": ga4, "universal_analytics": False, "tag_manager": tm, "google_ads": gads, "call_tracking": calls},
                       "booking": {"tool": "calendly" if booking else None}, "emails_on_own_domain": ["hi@x.example"]})


with S() as s:
    ag = mdb.MetroCampaign(name="Agency C", type="agency", status="active", region="US/CA", brief_json="{}")
    s.add(ag)
    s.flush()
    AG = ag.id

    def company(name, domain=True, **kw):
        c = mdb.MetroCompany(name=name, name_key=name.lower(), domain=f"{name.lower().replace(' ', '')}.example" if domain else None, **kw)
        s.add(c)
        s.flush()
        return c

    def lead(name, comp, **kw):
        l = mdb.MetroLead(campaign_id=AG, company_id=comp.id if comp else None, full_name=name, first_name=name.split()[0],
                          title="Owner", company_name=(comp.name if comp else kw.pop("company_name", None)), status="new",
                          persona_score=70, persona_verdict="keep", source_file="t.csv",
                          profile_url=f"https://www.linkedin.com/in/{name.lower().replace(' ', '-')}",
                          profile_key=f"linkedin.com/in/{name.lower().replace(' ', '-')}", **kw)
        s.add(l)
        s.flush()
        return l.id

    A = lead("Amy Agency", company("Adcraft", website_scan_json=site(["ppc", "seo", "web_design", "white_label"]),
                                    ads_json=json.dumps({"ok": True, "running": True})))
    # a dental clinic: no marketing service on its site, every gap the direct line looks for -> a Direct candidate
    B = lead("Bob Dental", company("Smile Clinic", website_scan_json=site(), ads_json=json.dumps({"ok": True, "running": True}),
                                    gbp_json=json.dumps({"ok": True, "review_count": 20, "rating": 4.0}),
                                    pagespeed_json=json.dumps({"ok": True, "score": 41})),
             invite_status="connected", email="bob@smileclinic.example", email_status="domain_ok", email_type="business")
    # everything measured and in good shape: under 50 on both lines for sure
    C = lead("Cat Tidy", company("Tidy Co", website_scan_json=site(ga4=True, tm=True, gads=True, calls=True, booking=True),
                                 ads_json=json.dumps({"ok": True, "running": False}), gbp_json=json.dumps({"ok": True, "review_count": 300, "rating": 4.9}),
                                 pagespeed_json=json.dumps({"ok": True, "score": 92})), member_id="123456789")
    # gaps visible, PageSpeed and the Business Profile never measured: could still reach 50
    E = lead("Eve Maybe", company("Maybe Shop", website_scan_json=site(pages=1, calls=True, booking=True),
                                  ads_json=json.dumps({"ok": True, "running": False})))
    F = lead("Fay Stealth", company("Stealth Startup", website_scan_json=site()))
    G = lead("Gus Nosite", company("Nosite Ltd", domain=False, enrich_tried_at=NOW))
    J = lead("Jo Later", company("Later Inc", domain=False))          # not enriched yet: not checked
    H = lead("Hal Nocomp", None)
    s.commit()
    scoring.score_campaign(s, s.get(mdb.MetroCampaign, AG))


def line(lid):
    with S() as s:
        return lc.info(s.get(mdb.MetroLead, lid))


# ═════════════ C. the two-line check ═════════════
check(line(A).get("state") == "agency", f"an agency with a good fit stays on the agency line ({line(A)})")
b = line(B)
check(b.get("state") == "direct_candidate" and b["niche_score"] >= 50 and "names no marketing service" in b["agency_why"],
      f"a dental clinic: the agency line rejects it (not an agency), direct fit {b.get('niche_score')}: a Direct candidate")
c = line(C)
check(c.get("state") == "excluded_pending" and c["niche_possible"] < 50 and "under 50 on both lines" in c["why"],
      f"everything measured, no gap: under 50 on both lines ({c.get('niche_score')}/{c.get('niche_possible')})")
e = line(E)
check(e.get("state") == "direct_unmeasured" and e["niche_score"] < 50 <= e["niche_possible"] and "PageSpeed" in e["why"],
      f"gaps seen, PageSpeed / Business Profile not measured: could fit once measured, never excluded on missing data ({e.get('why')})")
check(line(F).get("state") == "needs_company" and "Stealth Startup" in line(F)["why"], "\"Stealth Startup\" = Needs a company")
check(line(G).get("state") == "needs_company" and "no website" in line(G)["why"], "no website found = Needs a company")
check(line(H).get("state") == "needs_company", "no company at all = Needs a company")
check(line(J) == {}, "a company not enriched yet is not checked (never 'Needs a company' just for being unread)")
with S() as s:
    check(lc.placeholder("Self-employed") and lc.placeholder("  stealth ") and not lc.placeholder("Smile Clinic"), "placeholder company names")

lc_ = client.get(f"/metro/campaigns/{AG}/line-check").json()
check(lc_["counts"]["direct_candidate"] == 1 and lc_["counts"]["excluded_pending"] == 1 and lc_["counts"]["direct_unmeasured"] == 1
      and lc_["counts"]["needs_company"] == 3 and lc_["targets"] == [], f"GET /line-check counts ({lc_['counts']})")
check(client.post(f"/metro/campaigns/{AG}/line-check/run").json()["checked"] == 7, "run checks every usable lead again (no model)")

# the Leads table row says which line rejected it and why
rows = {r["id"]: r for r in client.get(f"/metro/leads?campaign_id={AG}&limit=50").json().get("leads", [])}
check(rows and rows[B]["line"]["state"] == "direct_candidate" and rows[A]["line"]["state"] == "agency", "the lead rows carry the line state")

# ═════════════ M. move to the direct line ═════════════
r = client.post(f"/metro/campaigns/{AG}/line-check/move", json={}).status_code
check(r == 400, "a move says where to")
r = client.post(f"/metro/campaigns/{AG}/line-check/move", json={"target": AG})
check(r.status_code == 400 and "Direct" in r.json()["detail"], "the target must be a Direct (niche) campaign")
r = client.post(f"/metro/campaigns/{AG}/line-check/move", json={"target": "pool"}).json()
with S() as s:
    lb = s.get(mdb.MetroLead, B)
    pool = s.get(mdb.MetroCampaign, r["target"]["id"])
    check(r["moved"] == 1 and pool.name == "Direct candidates" and pool.type == "niche" and pool.status == "draft",
          "no Direct campaign yet: the 'Direct candidates' pool is made (a draft Direct campaign) and the candidate moves there")
    check(lb.campaign_id == pool.id and lb.invite_status == "connected" and lb.email == "bob@smileclinic.example" and lb.email_status == "domain_ok",
          "the same row moved: its LinkedIn state and email stay")
    notes = json.loads(lb.score_notes_json)
    check(lb.fit_score is not None and lb.fit_score >= 50 and any(m["id"] == "no_analytics" for m in notes["fit"]["matched"]),
          f"scored again by the niche rules there (fit {lb.fit_score})")
    check(lc.info(lb)["state"] == "moved" and lc.info(lb)["moved_from"] == AG, "the row remembers it came from the agency line")
lc_ = client.get(f"/metro/campaigns/{AG}/line-check").json()
check(lc_["counts"]["direct_candidate"] == 0 and lc_["counts"]["moved"] == 1 and lc_["targets"][0]["pool"], "the box: 1 moved; the pool is now a target")
check(client.post(f"/metro/campaigns/{AG}/line-check/move", json={"target": "pool"}).json()["moved"] == 0, "nothing left to move")
with S() as s:                                   # a duplicate in the target is skipped
    nd = mdb.MetroCampaign(name="Direct dental", type="niche", status="active", brief_json="{}")
    s.add(nd)
    s.flush()
    ND = nd.id
    dup = mdb.MetroLead(campaign_id=ND, full_name="Ivy Twice", status="new", profile_key="linkedin.com/in/ivy-twice")
    s.add(dup)
    ivy = mdb.MetroLead(campaign_id=AG, full_name="Ivy Twice", status="new", profile_key="linkedin.com/in/ivy-twice",
                        line_json=json.dumps({"state": "direct_candidate", "niche_score": 60}))
    s.add(ivy)
    s.commit()
    IVY = ivy.id
r = client.post(f"/metro/campaigns/{AG}/line-check/move", json={"target": ND}).json()
check(r["moved"] == 0 and r["already"] == 1, "a person already in the Direct campaign is not moved twice")

# ═════════════ X. exclude for good ═════════════
r = client.post(f"/metro/campaigns/{AG}/line-check/exclude", json={}).json()
with S() as s:
    lcat = s.get(mdb.MetroLead, C)
    hit = sup.is_suppressed(s, profile_url="https://www.linkedin.com/in/cat-tidy")
    hit2 = sup.is_suppressed(s, member_id="123456789")
    check(r["excluded"] == 1 and lcat.status == "excluded" and "under 50 on both lines" in lcat.suppressed_reason, "Exclude for good: status excluded, the reason kept")
    check(hit and hit[0].get("strength", "hard") == "hard" and hit2, f"the person is on the HARD suppression list (profile URL and member id) ({hit})")
    check(s.get(mdb.MetroLead, E).status == "new" and s.get(mdb.MetroLead, F).status == "new", "the others are untouched (could fit / needs a company)")
    scoring.score_campaign(s, s.get(mdb.MetroCampaign, AG))
    check(s.get(mdb.MetroLead, C).status == "excluded" and lc.info(s.get(mdb.MetroLead, C))["state"] == "excluded", "a later rescore never brings it back")
check(client.get(f"/metro/campaigns/{AG}/line-check").json()["counts"]["excluded"] == 1, "the box counts it under 'Excluded for good'")
check(client.post(f"/metro/campaigns/{ND}/line-check/run").status_code == 400, "the check runs on agency campaigns only")

# ═════════════ T. the UI words (node) ═════════════
js = r"""
import('./frontend/src/metro/lib/p6.js').then((m) => {
  const out = {
    cand: m.lineNote({ state: 'direct_candidate', agency_why: 'agency fit 30, under 50', niche_score: 62 }),
    unm: m.lineNote({ state: 'direct_unmeasured', agency_why: 'x', niche_score: 35, niche_possible: 68 }),
    need: m.lineNote({ state: 'needs_company', why: '"Stealth Startup" is not a readable company' }),
    ag: m.lineNote({ state: 'agency' }),
    lines: m.lineCheckLines({ counts: { direct_candidate: 2, direct_unmeasured: 1, needs_company: 3, excluded_pending: 4, excluded: 0, moved: 1 } }).map((x) => x.text),
    t0: m.moveTargets({ targets: [] }), t1: m.moveTargets({ targets: [{ id: 9, name: 'Direct candidates', pool: true }, { id: 4, name: 'Dental' }] }),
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
check(u.get("cand", {}).get("text") == "Agency line: no (agency fit 30, under 50) · direct fit 62: a Direct candidate" and u["cand"]["tone"] == "cyan",
      "the table line: which line rejected it and why")
check("up to 68 once measured" in u.get("unm", {}).get("text", "") and u.get("need", {}).get("text", "").startswith("Needs a company") and u.get("ag") is None,
      "could fit once measured / needs a company / nothing for an agency lead")
check(u.get("lines") == ["Direct candidates: 2", "Could fit the direct line once measured: 1", "Needs a company: 3", "Under 50 on both lines: 4",
                         "Moved to the direct line: 1"], f"the box lines ({u.get('lines')})")
check(u.get("t0") == [{"value": "pool", "label": "Direct candidates (pool, made now)"}] and [x["value"] for x in u.get("t1", [])] == ["9", "4"],
      "move targets: the pool is offered when no Direct campaign exists; an existing pool is not offered twice")
src = (ROOT / "frontend/src/metro/components/LeadsTab.jsx").read_text(encoding="utf-8")
box = (ROOT / "frontend/src/metro/components/LineCheckBox.jsx").read_text(encoding="utf-8")
check("<LineCheckBox" in src and "line-note" in src and "'excluded'" in src, "the Shortlist station carries the box; the table shows the line note; a status filter for excluded")
check("line-exclude-confirm" in box and "never re-imported" in box, "Exclude for good asks first")
check("json: { target: to }" in box and "body: JSON.stringify" not in box,
      "the box sends its body through api()'s json option (the browser check on the copy found a body api() drops)")

print(f"\n{'ALL PASS' if not bad else f'{bad} FAILED'}")
sys.exit(1 if bad else 0)
