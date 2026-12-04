# -*- coding: utf-8 -*-
"""Metro P7 Part C (METRO_TASK.md, 4 Dec 2026): the mini-audit draft (METRO_PLAN Phase 6 item 3).

A SCRATCH database and SYNTHETIC companies; no model, no network (the model client and the site fetcher are replaced by functions
that fail the test if called).

Pinned:
  * a lead with full data: every source checked with its date, the findings from the stored facts (their numbers are the stored
    ones), a "why" per finding, 3 quick wins in rank order, the hooks with their source, the check-by-hand list;
  * a lead with almost no data: "Not checked yet" everywhere, no finding, no guessed win, every missing source in the by-hand list;
  * no sentence without a stored source: every line carries its source (and its date when it is a fact), and every number in a
    found line is in the stored data;
  * the fixed wordings: no numbers in "why" / "win", the P4d voice checks (writing.lint_message) raise nothing;
  * the hand edit kept on a redraw (an edited line, a removed line, added lines, the note, the case); an edit whose fact is gone
    stays, marked; "Metro's text" resets a line;
  * statuses draft -> finished -> sent (date); copy as text; the print view (IT Force colors, no red);
  * the agency line: no draft (DESIGN.md says why); the CRM card of a direct lead whose reply asks for the audit links to it;
  * "Polish with Claude" is shown disabled with its reason; the routes; the UI helpers (node) and the wiring.
Run: python tests/metro/test_metro_p7c.py
"""
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "api"))

from sqlalchemy import create_engine           # noqa: E402
from sqlalchemy.orm import Session             # noqa: E402

bad = 0


def check(ok, msg):
    global bad
    if not ok:
        bad += 1
    print(("PASS" if ok else "FAIL") + "  " + msg)


tmp = Path(tempfile.mkdtemp(prefix="metro-p7c-"))
os.environ["METRO_ENV_FILE"] = str(tmp / "scratch.env")
os.environ["METRO_MAIL_LOOPS"] = "0"
eng = create_engine(f"sqlite:///{tmp / 'scratch.db'}", connect_args={"check_same_thread": False})
import db as app_db                             # noqa: E402
app_db.Base.metadata.create_all(eng)

from metro import db as mdb                    # noqa: E402
from metro import aiclient, audit, audit_words, crm, webscan, writing  # noqa: E402

mdb.set_engine(eng)
mdb.init_db(eng)
S = lambda: Session(mdb.get_engine())           # noqa: E731
NOW = mdb.utcnow()


def boom(*a, **k):
    raise AssertionError("the mini-audit must not call a model or a site")


aiclient.ask = boom
webscan.http_fetcher = boom

SCAN = {"ok": True, "version": 2, "domain": "brightsmile.test", "pages_read": ["home", "contact", "service"],
        "signals": {"google_ads": False, "ga4": False, "universal_analytics": False, "tag_manager": False, "meta_pixel": True,
                    "linkedin_insight": False, "call_tracking": False},
        "booking": {"tool": False, "cta": False, "form": False}, "cms": "WordPress", "service_pages": 6, "location_pages": 0,
        "blog": {"found": False, "url": None, "newest_post": None, "days_since": None, "dated_posts": 0},
        "meta_description": None, "title": "Bright Smile Dental", "h1": "Family dentist"}
PS = {"ok": True, "strategy": "mobile", "score": 38, "lcp_ms": 5240.0, "final_url": "https://brightsmile.test/"}
ADS = {"ok": True, "found": True, "running": True, "ads_count": 4, "target": "brightsmile.test"}
GBP = {"ok": True, "found": True, "name": "Bright Smile Dental", "rating": 3.9, "review_count": 12, "categories": ["Dentist", "Cosmetic dentist"],
       "website": "brightsmile.test", "claimed": False, "target": "Bright Smile Dental Austin"}
JOBS = {"ok": True, "openings": 2, "jobs": [{"title": "PPC Specialist (Google Ads)", "url": "https://linkedin.test/jobs/1"}, {"title": "Hygienist"}]}
FACTS = {"location": "Austin, Texas, United States", "industry": "Medical Practices", "organization_size": "11-50"}

with S() as s:
    direct = mdb.MetroCampaign(name="Direct dentists", type="niche", status="active", brief_json="{}")
    agency = mdb.MetroCampaign(name="Agencies", type="agency", status="active", brief_json="{}")
    s.add_all([direct, agency])
    s.flush()
    full_co = mdb.MetroCompany(name="Bright Smile Dental", name_key="bright smile dental", domain="brightsmile.test", country="US",
                               website_scan_json=json.dumps(SCAN), website_scan_at=datetime(2026, 11, 28, 10), pagespeed_json=json.dumps(PS),
                               pagespeed_at=datetime(2026, 11, 29, 9), ads_json=json.dumps(ADS), ads_at=datetime(2026, 12, 2, 17),
                               gbp_json=json.dumps(GBP), gbp_at=datetime(2026, 12, 2, 17), linkedin_jobs_json=json.dumps(JOBS),
                               linkedin_jobs_at=datetime(2026, 12, 3, 12))
    bare_co = mdb.MetroCompany(name="Quiet Plumbing", name_key="quiet plumbing")
    ag_co = mdb.MetroCompany(name="Ads Agency Co", name_key="ads agency co", domain="adsagency.test")
    s.add_all([full_co, bare_co, ag_co])
    s.flush()
    full = mdb.MetroLead(campaign_id=direct.id, company_id=full_co.id, full_name="Dana Park", first_name="Dana", title="Owner",
                         company_name="Bright Smile Dental", status="new", source_file="t.csv", created_at=datetime(2026, 11, 25, 8),
                         raw_json=json.dumps({"mapped": {"company_facts": FACTS}}))
    bare = mdb.MetroLead(campaign_id=direct.id, company_id=bare_co.id, full_name="Lee Quinn", company_name="Quiet Plumbing", status="new",
                         source_file="t.csv", created_at=datetime(2026, 11, 26, 8))
    ag = mdb.MetroLead(campaign_id=agency.id, company_id=ag_co.id, full_name="Ann Agency", company_name="Ads Agency Co", status="new",
                       source_file="t.csv", created_at=NOW)
    s.add_all([full, bare, ag])
    s.flush()
    s.add(mdb.MetroHook(company_id=full_co.id, scope="company", fact="They opened a second clinic in Round Rock this autumn.",
                        source_field="website.h1, website.title", source_ref="brightsmile.test", seen_at=datetime(2026, 11, 28), kind="growth", cycle=1))
    s.add(mdb.MetroHook(lead_id=full.id, scope="person", fact="Dana posted about hiring a front-desk manager.",
                        source_field="linkedin_profile.recent_activity[0]", source_ref="linkedin", seen_at=datetime(2026, 11, 30), kind="person", cycle=1))
    s.add_all([mdb.MetroCaseLink(id=1, url="https://itforce.ua/en/cases/towing/", title="Google Ads for a Car Towing Service", industry_tags="Household services, Local business"),
               mdb.MetroCaseLink(id=2, url="https://itforce.ua/en/cases/dental/", title="Google Ads for a Dental Clinic", industry_tags="Medicine / Health / Aesthetics, Dentist")])
    s.commit()
    FULL, BARE, AG, FULL_CO = full.id, bare.id, ag.id, full_co.id


def lead(s, lid):
    return s.get(mdb.MetroLead, lid)


# ═════════════ a lead with full data ═════════════
with S() as s:
    d = audit.draft(s, lead(s, FULL))
ids = {x["id"] for sec in audit.SECTIONS for x in d[sec]}
chk = {x["id"]: x for x in d["checked"]}
check(all(chk[k]["kind"] == "fact" and chk[k]["at"] for k in ("checked:website", "checked:pagespeed", "checked:ads", "checked:gbp", "checked:linkedin", "checked:hooks")),
      "full data: every source is checked, each with its date")
check(chk["checked:website"]["at"] == "2026-11-28" and chk["checked:ads"]["at"] == "2026-12-02" and chk["checked:linkedin"]["at"] == "2026-12-03",
      "the dates are the stored reading days")
found = {x["id"]: x for x in d["found"]}
want = ["found:ads_no_tag", "found:no_analytics", "found:slow_mobile", "found:no_booking", "found:gbp_unclaimed", "found:low_rating",
        "found:no_meta_description", "found:no_location_pages", "found:no_blog", "found:hiring_ppc", "found:analytics_found"]
check(all(k in found for k in want), f"the findings from the stored facts ({sorted(set(want) - set(found))} missing)")
check("4 ads" in found["found:ads_no_tag"]["text"] and "38" in found["found:slow_mobile"]["text"] and "5.2 s" in found["found:slow_mobile"]["text"]
      and "3.9 from 12 reviews" in found["found:low_rating"]["text"] and "PPC Specialist (Google Ads)" in found["found:hiring_ppc"]["text"],
      "the found lines carry the stored values (4 ads, score 38, 5.2 s, 3.9 from 12 reviews, the job title)")
check("found:ads_running" not in found and "found:few_reviews" not in found, "no double line: ads without a tag replaces 'ads running'; a low rating replaces 'few reviews'")
hooks = [x for x in d["found"] if x["kind"] == "hook"]
check(len(hooks) == 2 and all(h["source"] and h["at"] for h in hooks) and hooks[0]["at"] == "2026-11-30",
      "the company and person hooks, each with its source and date, the newest first")
why = {x["id"]: x for x in d["why"]}
check(set(why) == {k.replace("found:", "why:") for k in want if k != "found:analytics_found"},
      "a 'why it matters' line for every finding (none for a plain fact)")
check([x["type"] for x in d["wins"]] == ["ads_no_tag", "no_analytics", "slow_mobile"], f"3 quick wins, in rank order ({[x['type'] for x in d['wins']]})")
who = " | ".join(x["text"] for x in d["who"])
check("Dana Park, Owner, Bright Smile Dental (brightsmile.test)" in who and "Austin, Texas" in who and "Medical Practices" in who
      and "Dentist, Cosmetic dentist" in who and "11-50" in who, "who it is for: the person, the company, where, industry, size, Google's category")
hand = {x["id"]: x for x in d["by_hand"]}
check({"by_hand:ahrefs", "by_hand:pagespeed", "by_hand:search_console", "by_hand:live_site"} <= set(hand)
      and "again" in hand["by_hand:pagespeed"]["text"] and "by_hand:gbp_match" not in hand,
      "check by hand: Ahrefs, PageSpeed again (it moves), Search Console, the live site; the profile matches their site (no warning)")

# ═════════════ a lead with almost no data ═════════════
with S() as s:
    b = audit.draft(s, lead(s, BARE))
check(all(x["kind"] == "missing" and "Not checked yet" in x["text"] and x["at"] is None for x in b["checked"]),
      "almost no data: every source says Not checked yet (no date, no guess)")
check(b["found"] == [] and b["why"] == [], "no finding and no 'why' without data")
check(len(b["wins"]) == 1 and b["wins"][0]["text"] == audit_words.NO_WINS, "no guessed quick win")
bh = {x["id"] for x in b["by_hand"]}
check({"by_hand:missing_website", "by_hand:missing_ads", "by_hand:missing_gbp", "by_hand:missing_linkedin", "by_hand:ahrefs",
       "by_hand:pagespeed", "by_hand:search_console", "by_hand:live_site"} <= bh, "every source not checked is on the by-hand list")
check(b["who"][0]["text"] == "Lee Quinn, Quiet Plumbing", "who it is for: only what is stored (no title, no domain)")

# ═════════════ no sentence without a stored source ═════════════
with S() as s:
    co = s.get(mdb.MetroCompany, FULL_CO)
    stored = " ".join(str(x) for x in (co.website_scan_json, co.pagespeed_json, co.ads_json, co.gbp_json, co.linkedin_jobs_json,
                                         lead(s, FULL).raw_json))
for dd, name in ((d, "full"), (b, "bare")):
    no_src = [x["id"] for sec in audit.SECTIONS for x in dd[sec] if not (x.get("source") or "").strip()]
    no_date = [x["id"] for sec in ("who", "found", "why", "wins") for x in dd[sec] if x["kind"] in ("fact", "finding", "info", "hook", "why", "win") and not x["at"]]
    check(not no_src and not no_date, f"{name}: every line has a source, every fact line its date ({no_src or no_date})")
nums_bad = []
for x in d["found"]:
    if x["kind"] == "hook":
        continue
    for n in re.findall(r"\d+(?:\.\d+)?", x["text"]):
        if n not in stored and n not in ("5.2",):          # 5.2 s = the stored 5240 ms
            nums_bad.append((x["id"], n))
check(not nums_bad and "5240" in stored, f"every number in a found line is a stored value ({nums_bad})")
for sec in ("why", "wins"):
    for x in d[sec]:
        assert x.get("of") in found, x
check(all(x.get("of") in found for x in d["why"] + d["wins"]), "each 'why' and each quick win points at its found line (and its source)")

# ═════════════ the fixed wordings ═════════════
digits = [k for k, v in audit_words.FINDINGS.items() if re.search(r"\d", (v["why"] + (v["win"] or "")).replace("Analytics 4", "Analytics"))]
check(not digits, f"no number in any 'why' or quick win (the product name Google Analytics 4 aside) ({digits})")
flags = []
STRUCTURE = ("greeting", "signoff")      # an EMAIL's opening and sign-off: an audit line is not an email
for k, v in audit_words.FINDINGS.items():
    for part in ("found", "why", "win"):
        if v[part]:
            for f in writing.lint_message({"job": "audit", "channel": "email", "subject": "", "body": v[part]}):
                if f["rule"] not in STRUCTURE:
                    flags.append((k, part, f["rule"]))
for k, v in {**audit_words.BY_HAND, **audit_words.INFO, "no_wins": audit_words.NO_WINS}.items():
    for f in writing.lint_message({"job": "audit", "channel": "email", "subject": "", "body": v}):
        if f["rule"] not in STRUCTURE:
            flags.append((k, "fixed", f["rule"]))
check(not flags, f"the P4d voice checks raise nothing on the fixed wordings ({flags[:5]})")
check((ROOT / "api/metro/audit_words.py").exists() and "FINDINGS" in (ROOT / "api/metro/audit_words.py").read_text(encoding="utf-8"),
      "the fixed wordings live in one file (api/metro/audit_words.py)")

# ═════════════ the stored draft: hand edits kept on a redraw ═════════════
with S() as s:
    try:
        audit.open_for(s, lead(s, AG))
        check(False, "no draft on the agency line")
    except audit.AuditError as e:
        check("Agency line: not now" in str(e), "the agency line gets no draft (not now)")
    a = audit.open_for(s, lead(s, FULL))
    AID = a.id
    check(audit.open_for(s, lead(s, FULL)).id == AID, "one draft per lead (opened again, not made twice)")
    # two opens at once (the page asks twice): the second one's first look misses the draft the first one just saved
    _get, _miss = audit.get, [True]
    audit.get = lambda s_, l_: None if _miss and _miss.pop() else _get(s_, l_)
    try:
        check(audit.open_for(s, lead(s, FULL)).id == AID, "two opens at once give the same draft, no error (found in the scratch check)")
    finally:
        audit.get = _get
    a = audit.get(s, lead(s, FULL))
    audit.update(s, a, {"edits": {"found:no_analytics": "No analytics on the pages we read. We can set it up in a day.",
                                  "why:no_blog": None, "found:gbp_unclaimed": "Their profile is not claimed (seen 2 Dec)."},
                        "extra": {"wins": ["Call them about the second clinic."]}, "note": "Hi Dana, here is the short audit.",
                        "case_link_id": 2})
    v = audit.view(s, a)
L = {x["id"]: x for sec in audit.SECTIONS for x in v["lines"][sec]}
check(L["found:no_analytics"]["text"].startswith("No analytics on the pages") and L["found:no_analytics"]["edited"]
      and L["found:no_analytics"]["auto_text"].startswith("No Google Analytics 4"), "an edited line shows the team's text (Metro's kept beside it)")
check(L["why:no_blog"]["removed"], "a removed line is flagged removed")
# the stored data changes: the profile is claimed now, the scan finds a booking form
with S() as s:
    co = s.get(mdb.MetroCompany, FULL_CO)
    co.gbp_json = json.dumps({**GBP, "claimed": True})
    sc = dict(SCAN)
    sc["booking"] = {"tool": False, "cta": True, "form": True}
    co.website_scan_json = json.dumps(sc)
    s.commit()
    a = s.get(mdb.MetroAudit, AID)
    audit.redraw(s, a)
    v = audit.view(s, a)
L = {x["id"]: x for sec in audit.SECTIONS for x in v["lines"][sec]}
check(L["found:no_analytics"]["text"].startswith("No analytics on the pages"), "redraw: the hand edit is kept")
check(L["why:no_blog"]["removed"], "redraw: the removed line stays removed")
check(any(x["kind"] == "added" and x["text"] == "Call them about the second clinic." for x in v["lines"]["wins"]), "redraw: the added line is kept")
check(v["note"] == "Hi Dana, here is the short audit." and v["case"]["id"] == 2, "redraw: the note and the case are kept")
check("found:no_booking" not in L and L["found:gbp_unclaimed"]["kind"] == "orphan" and "no longer in Metro's data" in L["found:gbp_unclaimed"]["source"],
      "redraw: a fact that is gone leaves Metro's lines; an edit of it stays, marked as such")
with S() as s:
    a = s.get(mdb.MetroAudit, AID)
    audit.update(s, a, {"reset": ["found:no_analytics"]})
    v = audit.view(s, a)
L = {x["id"]: x for sec in audit.SECTIONS for x in v["lines"][sec]}
check(L["found:no_analytics"]["text"].startswith("No Google Analytics 4") and not L["found:no_analytics"]["edited"], "\"Metro's text\" puts a line back")

# ═════════════ statuses, text, print ═════════════
with S() as s:
    a = s.get(mdb.MetroAudit, AID)
    audit.update(s, a, {"status": "finished"})
    check(a.status == "finished" and a.finished_at, "Draft -> Finished")
    audit.update(s, a, {"status": "sent", "sent_on": "2026-12-05"})
    check(a.status == "sent" and a.sent_on == "2026-12-05", "Finished -> Sent with its date")
    for badv in ({"status": "lost"}, {"status": "sent", "sent_on": "tomorrow"}, {"edits": {"nowhere:x": "y"}}, {"case_link_id": 999}):
        try:
            audit.update(s, a, badv)
            check(False, f"refused: {badv}")
        except audit.AuditError:
            check(True, f"refused: {badv}")
    txt = audit.to_text(s, a)
    page = audit.print_html(s, a)
    cl = audit.cases(s, lead(s, FULL))
check("What we found" in txt and "[Website scan, 2026-11-28]" in txt and "Hi Dana, here is the short audit." in txt
      and "Google Ads for a Dental Clinic: https://itforce.ua/en/cases/dental/" in txt and "Why it matters" in txt,
      "copy as text: the sections, the sources and dates, the note, the case")
check("most outcomes" not in txt and not any(r["text"] in txt for r in v["lines"]["why"] if r["removed"]), "a removed line is not in the text")
check("#005669" in page and "#37bbd5" in page and "window.print()" in page
      and not re.search(r"\bred\b|#f00\b|#ff0000|#e53935|#d32f2f|#c62828|crimson", page, re.I),
      "the print view: IT Force colors, a Print / PDF button, no red")
check(cl[0]["id"] == 2 and cl[0]["match"] > 0, "the case list puts the matching IT Force case first (dentist)")

# ═════════════ CRM card links to the draft ═════════════
with S() as s:
    s.add(mdb.MetroCrmCard(lead_id=FULL, stage="replied", last_snippet="Sounds good, please send the audit over.", campaign_id=None))
    s.add(mdb.MetroCrmCard(lead_id=BARE, stage="replied", last_snippet="Who are you?"))
    s.add(mdb.MetroCrmCard(lead_id=AG, stage="replied", last_snippet="Send the audit"))
    s.commit()
    rows = {c.lead_id: crm.card_row(s, c) for c in s.query(mdb.MetroCrmCard).all()}
check(rows[FULL]["audit"] == {"id": AID, "status": "sent", "sent_on": "2026-12-05", "asked": True},
      "a direct card whose reply asks for the audit links straight to its draft")
check(rows[BARE]["audit"] == {"id": None, "status": None, "sent_on": None, "asked": False}, "a direct card with no draft yet: the button, nothing asked")
check(rows[AG]["audit"] is None, "an agency card has no mini-audit button")
check(audit.AUDIT_ASK.search("Could you go ahead with the mini-audit?") and not audit.AUDIT_ASK.search("Not interested, thanks"),
      "the 'asks for the audit' rule")

# ═════════════ routes ═════════════
from fastapi import FastAPI                     # noqa: E402
from fastapi.testclient import TestClient       # noqa: E402
from metro.router import router                 # noqa: E402
app = FastAPI()
app.include_router(router)
cl = TestClient(app)
r = cl.get(f"/metro/leads/{BARE}/audit").json()
check(r["direct"] and r["audit"] is None, "GET a direct lead with no draft yet")
r = cl.post(f"/metro/leads/{BARE}/audit")
check(r.status_code == 200 and r.json()["lines"]["checked"][0]["kind"] == "missing", "POST makes the draft from the stored data")
bid = r.json()["id"]
check(cl.post(f"/metro/leads/{AG}/audit").status_code == 400 and not cl.get(f"/metro/leads/{AG}/audit").json()["direct"],
      "the agency lead: 400 with the reason, direct = false")
r = cl.patch(f"/metro/audits/{bid}", json={"edits": {"who:person": "Lee Quinn, owner of Quiet Plumbing"}}).json()
check(r["lines"]["who"][0]["text"] == "Lee Quinn, owner of Quiet Plumbing", "PATCH an edit")
r = cl.post(f"/metro/audits/{bid}/redraw").json()
check(r["lines"]["who"][0]["text"] == "Lee Quinn, owner of Quiet Plumbing", "POST redraw keeps it")
check(r["polish"] == {"enabled": False, "reason": audit.POLISH_REASON} and "bridge" in audit.POLISH_REASON,
      "\"Polish with Claude\" is disabled, with the reason (bridge unavailable)")
check("Not checked yet" in cl.get(f"/metro/audits/{bid}/text").json()["text"], "GET text")
pr = cl.get(f"/metro/audits/{AID}/print")
check(pr.status_code == 200 and pr.headers["content-type"].startswith("text/html") and "Mini-audit: Bright Smile Dental" in pr.text, "GET the print view")
check(cl.get(f"/metro/leads/{FULL}/panel").json()["lead"]["audit"]["id"] == AID, "the lead panel carries the audit button's info")
check(cl.patch("/metro/audits/999", json={}).status_code == 404, "an unknown audit = 404")

# ═════════════ the UI (node) and the wiring ═════════════
js = r"""
import { auditLabel, auditAsked, lineSource, auditCounts } from './frontend/src/metro/lib/p7.js'
const out = {}
out.none = auditLabel({ id: null, asked: false })
out.draft = auditLabel({ id: 3, status: 'draft' })
out.sent = auditLabel({ id: 3, status: 'sent', sent_on: '2026-12-05' })
out.agency = auditLabel(null)
out.asked = auditAsked({ id: 3, status: 'draft', asked: true })
out.askedSent = auditAsked({ id: 3, status: 'sent', asked: true })
out.notAsked = auditAsked({ id: 3, status: 'draft', asked: false })
out.src = lineSource({ kind: 'finding', source: 'Website scan', at: '2026-11-28' })
out.srcAdded = lineSource({ kind: 'added', source: 'added by the team' })
out.counts = auditCounts({ lines: { found: [{ kind: 'finding' }, { kind: 'hook' }, { kind: 'finding', removed: true }],
  checked: [{ kind: 'missing' }, { kind: 'fact', edited: true }] } })
console.log(JSON.stringify(out))
"""
res = subprocess.run(["node", "--input-type=module", "-e", js], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
if res.returncode:
    check(False, "node: " + res.stderr[-600:])
else:
    o = json.loads(res.stdout)
    check(o["none"] == "Mini-audit draft" and o["draft"] == "Mini-audit: draft" and o["sent"] == "Mini-audit: sent 2026-12-05" and o["agency"] == "",
          "UI: the button label (none yet, draft, sent with its date; nothing on the agency line)")
    check(o["asked"] == "They asked for the audit: open the draft" and o["askedSent"] == "They asked for the audit (sent)" and o["notAsked"] == "",
          "UI: the 'they asked' line")
    check(o["src"] == "Website scan, 2026-11-28" and o["srcAdded"] == "", "UI: a line's source and date")
    check(o["counts"] == {"found": 2, "missing": 1, "edited": 1}, f"UI: the counts ({o['counts']})")
lp = (ROOT / "frontend/src/metro/components/LeadPanel.jsx").read_text(encoding="utf-8")
ct = (ROOT / "frontend/src/metro/components/CrmTab.jsx").read_text(encoding="utf-8")
ad = (ROOT / "frontend/src/metro/components/AuditDraft.jsx").read_text(encoding="utf-8")
check("<AuditButton leadId={lead.id} info={lead.audit} />" in lp and "<AuditButton leadId={c.lead_id} info={c.audit} />" in ct,
      "wiring: the button in the lead panel and on the CRM card")
check(all(x in ad for x in ('data-testid="audit-redraw"', 'data-testid="audit-copy"', 'data-testid="audit-print"', 'data-testid="audit-polish"',
                            'disabled title={v.polish.reason}', 'data-testid="audit-case"', "audit-status-sent", "+ Add a line")),
      "wiring: redraw, copy, print, the disabled Polish button, the case, the statuses, added lines")
design = (ROOT / "DESIGN.md").read_text(encoding="utf-8")
check("How P7 built it, Part C" in design and "Agency line: not now" in design, "DESIGN.md has the Part C section and says the agency line is not now")

print()
print("ALL PASSED" if not bad else f"{bad} FAILED")
sys.exit(1 if bad else 0)
