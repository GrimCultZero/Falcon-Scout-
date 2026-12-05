# -*- coding: utf-8 -*-
"""Metro P7.1 (METRO_TASK.md; METRO_PLAN 35, Oleh 5 Dec): the stronger agency rule. A SCRATCH database, SYNTHETIC companies; no
network, no browser, no model.

Pinned:
  * "Agency" or "Marketing" in the company NAME (whole word, any case) = an agency, even with no service on the site and whatever
    the industry says ("Blue Fox Marketing", "XYZ Agency", "Marketing Pros LLC", "Acme-Marketing");
  * the word inside another word does not count ("Marketingly", "Agencies", "Marketers", "DigitalMarketing");
  * "Media" / "Digital" alone change nothing: still "Agency? Check by hand" when the site names no service;
  * Oleh's pick (Agency / Not an agency) beats the rule;
  * the rules version is bumped, so the start-up re-check runs ONCE and reports the "check by hand" count before and after.
Run: python tests/metro/test_metro_p7_1.py
"""
import json
import os
import sys
import tempfile
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "api"))
os.environ["METRO_MAIL_LOOPS"] = "0"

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


tmp = Path(tempfile.mkdtemp(prefix="metro-p7-1-"))
os.environ["METRO_ENV_FILE"] = str(tmp / "scratch.env")
eng = create_engine(f"sqlite:///{tmp / 'scratch.db'}", connect_args={"check_same_thread": False})
import db as app_db                             # noqa: E402
app_db.Base.metadata.create_all(eng)

from metro import db as mdb                    # noqa: E402
from metro import scoring                      # noqa: E402
from metro import linecheck as lc              # noqa: E402

mdb.set_engine(eng)
mdb.init_db(eng)
from metro.router import router                # noqa: E402
app = FastAPI()
app.include_router(router)
client = TestClient(app)
S = lambda: Session(mdb.get_engine())           # noqa: E731

# ═════════════ the rule on its own ═════════════
K = lambda name, terms=(), ind=None, pick=None: lc.agency_kind(  # noqa: E731
    mdb.MetroCompany(name=name, industry=ind), {"website": {"marketing_terms": list(terms)}, "linkedin_company": None}, name, pick)

for n in ("Blue Fox Marketing", "XYZ Agency", "Marketing Pros LLC", "Acme-Marketing", "THE SMART AGENCY", "marketing hub"):
    k, why = K(n)
    check(k == "agency" and n in why, f"\"{n}\", no service on the site: an agency ({why})")
k, why = K("Blue Fox Marketing", ind="Construction")
check(k == "agency", f"the name wins over a non-marketing industry ({why})")
k, why = K("XYZ Agency", ["ppc", "seo"], ind="Retail")
check(k == "agency", f"2 services + a non-marketing industry + \"Agency\" in the name: an agency (was unclear) ({why})")
check(K("XYZ Agency", ["seo"], ind="Retail")[0] == "agency", "1 service + a non-marketing industry + \"Agency\" in the name: an agency")

# chosen: whole word only; the word inside another word does not count
for n in ("Marketingly", "Agencies United", "Marketers Hub", "DigitalMarketing Co", "Remarketing Labs", "Agencyx"):
    k, why = K(n)
    check(k != "agency", f"\"{n}\": not the whole word, the new rule does not fire ({k}: {why})")

# Media / Digital alone: unchanged
for n in ("Bluefin Media", "Acme Digital", "North Digital Media"):
    k, why = K(n)
    check(k == "unclear" and "names no marketing service" in why, f"\"{n}\", no service on the site: still Agency? Check by hand ({why})")
k, why = K("Acme Digital", ["seo"])
check(k == "agency" and "has the word" not in why, f"\"Digital\" + 1 service: an agency by the P7 rule as before, not by the new one ({why})")
check(K("Plain Co")[0] == "not_agency", "a plain name, no service: still not an agency")

# Oleh's pick wins
pick_no = {"value": "not_agency", "at": "2026-12-05T10:00:00Z"}
check(K("Blue Fox Marketing", pick=pick_no) == ("not_agency", "Oleh marked it not an agency (2026-12-05)"),
      "Oleh's \"Not an agency\" beats \"Marketing\" in the name")
check(K("Bluefin Media", pick={"value": "agency", "at": "2026-12-05T10:00:00Z"})[0] == "agency", "Oleh's \"Agency\" still wins too")
check(lc.RULES_VERSION >= 3, f"the rules version is bumped, so the start-up re-check runs once ({lc.RULES_VERSION})")


# ═════════════ the start-up re-check sorts the "check by hand" leads ═════════════
def site(terms=()):
    return json.dumps({"ok": True, "marketing_terms": list(terms), "service_pages": 4, "blog": {"days_since": 30},
                       "signals": {"ga4": False, "universal_analytics": False, "tag_manager": False, "google_ads": False, "call_tracking": False},
                       "booking": {"tool": None}, "emails_on_own_domain": ["hi@x.example"]})


GAPS = dict(ads_json=json.dumps({"ok": True, "running": True}), gbp_json=json.dumps({"ok": True, "review_count": 20, "rating": 4.0}),
            pagespeed_json=json.dumps({"ok": True, "score": 41}))

with S() as s:
    ag = mdb.MetroCampaign(name="Agency P7.1", type="agency", status="active", region="US/CA", brief_json="{}")
    s.add(ag)
    s.flush()
    AG = ag.id

    def lead(name, cname, **kw):
        c = mdb.MetroCompany(name=cname, name_key=cname.lower(), domain=f"{cname.lower().replace(' ', '')}.example",
                             website_scan_json=site(), **GAPS)
        s.add(c)
        s.flush()
        l = mdb.MetroLead(campaign_id=AG, company_id=c.id, full_name=name, first_name=name.split()[0], title="Owner",
                          company_name=cname, status="new", persona_score=70, persona_verdict="keep", source_file="t.csv",
                          profile_url=f"https://www.linkedin.com/in/{name.lower().replace(' ', '-')}",
                          profile_key=f"linkedin.com/in/{name.lower().replace(' ', '-')}", **kw)
        s.add(l)
        s.flush()
        return l.id

    FOX = lead("Fay Fox", "Blue Fox Marketing")
    XYZ = lead("Xan Xyz", "XYZ Agency")
    MEDIA = lead("Mel Media", "Bluefin Media")
    DIGI = lead("Dig Digital", "Acme Digital")
    LY = lead("Lyn Ly", "Marketingly")
    PICKED = lead("Pia Picked", "Marketing Pros LLC")
    s.commit()
    scoring.score_campaign(s, s.get(mdb.MetroCampaign, AG))
    s.commit()
    # as the app stood on P7 Part A: these leads were "Agency? Check by hand"; Oleh had already picked "Not an agency" on one
    for lid in (FOX, XYZ, MEDIA, DIGI, PICKED):
        l = s.get(mdb.MetroLead, lid)
        j = {"state": "agency_unclear", "kind": "unclear", "why": "Agency? Check by hand: ..."}
        if lid == PICKED:
            j["agency_pick"] = {"value": "not_agency", "at": "2026-12-04T09:00:00Z"}
        l.line_json = json.dumps(j)
    mdb.put_setting(s, "line_rules_version", 2)
    s.commit()


def line(lid):
    with S() as s:
        return lc.info(s.get(mdb.MetroLead, lid))


r = mdb.p7_line_recheck(eng)
check(r is not None and r["unclear_before"] == 5 and r["unclear_after"] == 2 and r["unclear_sorted"] == 3,
      f"at start, once: \"Agency? Check by hand\" 5 -> 2, 3 sorted ({r})")
check(r and r["unclear_went"].get("agency_rejected", 0) + r["unclear_went"].get("agency", 0) == 2,
      f"2 of them went to the agencies ({r and r['unclear_went']})")
check(mdb.p7_line_recheck(eng) is None, "the re-check runs only once (rules version stored)")
with S() as s:
    last = mdb.get_setting(s, "line_recheck_last", {})
check(last.get("unclear_before") == 5 and last.get("unclear_after") == 2 and last.get("version") == lc.RULES_VERSION,
      "the before / after count is stored with the re-check (line_recheck_last)")
for lid, nm in ((FOX, "Blue Fox Marketing"), (XYZ, "XYZ Agency")):
    j = line(lid)
    check(j.get("state") in ("agency", "agency_rejected") and j.get("kind") == "agency" and nm in j.get("kind_why", ""),
          f"{nm}: an agency now, never the direct line ({j.get('state')}: {j.get('kind_why')})")
for lid, nm in ((MEDIA, "Bluefin Media"), (DIGI, "Acme Digital")):
    check(line(lid).get("state") == "agency_unclear", f"{nm}: still Agency? Check by hand")
j = line(PICKED)
check(j.get("kind") == "not_agency" and j.get("agency_pick", {}).get("value") == "not_agency" and j.get("state") != "agency_unclear",
      f"Marketing Pros LLC: Oleh's \"Not an agency\" kept and wins ({j.get('state')}: {j.get('kind_why')})")
check(line(LY).get("kind") != "agency", f"Marketingly: not an agency by name ({line(LY).get('kind')}: {line(LY).get('kind_why')})")

lcs = client.get(f"/metro/campaigns/{AG}/line-check").json()
check(lcs["counts"]["agency_unclear"] == 2, f"the Shortlist box counts 2 \"check by hand\" ({lcs['counts']})")

# Oleh clears his pick: the new rule decides (Marketing in the name = an agency)
r = client.post(f"/metro/leads/{PICKED}/agency-pick", json={"value": None}).json()
check(r["line"].get("kind") == "agency" and r["line"]["state"] in ("agency", "agency_rejected"),
      f"pick cleared: \"Marketing Pros LLC\" is an agency by its name ({r['line'].get('state')})")

# DESIGN.md records the change and Oleh's OK of the P7 decisions
d = (ROOT / "DESIGN.md").read_text(encoding="utf-8")
check("P7.1" in d and "accepted by Oleh" in d, "DESIGN.md: the P7.1 rule and Oleh's OK of the P7 decisions")

print("\nALL PASSED" if not bad else f"\n{bad} FAILED")
sys.exit(1 if bad else 0)
