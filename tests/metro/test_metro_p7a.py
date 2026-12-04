# -*- coding: utf-8 -*-
"""Metro P7 Part A (METRO_TASK.md; METRO_PLAN 34, Oleh's answers of 3 Dec). A SCRATCH database, SYNTHETIC people; no network, no
browser, no model.

Pinned:
  1 the Niche check is for NON-agencies only: an agency under 50 is dropped from the agency line and never routed to the direct line;
    the rules say agency / not an agency / unclear ("Agency? Check by hand", goes nowhere); Oleh's pick (stored with its date) beats
    the rules; a lead P6 moved to the direct line that is an agency goes back and says why (its drafts cancelled; one already
    approved or contacted stays, with a note); the re-check runs ONCE at start;
  2 the Prospect card's default next step "Look at them: reach out personally?" due 90 days after the card: new card, card in a
    wave (held), card in a rest (moved to 90 days after the rest), wave ends (moved), Oleh's own step kept (and his cleared one),
    a reply drops it, the "due today" pop-up lists it like any step and not while a wave runs;
  3 a catch-all email is not a channel until "I verified it" (stored with date and who); the panel says so; a new address clears it;
  4 LinkedIn posts: older ones are stored but only the last 90 days (from today) reach the hook writer;
  the UI helpers (node) and the wiring.
Run: python tests/metro/test_metro_p7a.py
"""
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta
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


tmp = Path(tempfile.mkdtemp(prefix="metro-p7a-"))
os.environ["METRO_ENV_FILE"] = str(tmp / "scratch.env")
eng = create_engine(f"sqlite:///{tmp / 'scratch.db'}", connect_args={"check_same_thread": False})
import db as app_db                             # noqa: E402
app_db.Base.metadata.create_all(eng)

from metro import db as mdb                    # noqa: E402
from metro import chains, crm, evidence, liscrape, scoring  # noqa: E402
from metro import linecheck as lc              # noqa: E402
from metro.gate import today as kyiv_today     # noqa: E402

mdb.set_engine(eng)
mdb.init_db(eng)
from metro.router import router                # noqa: E402
app = FastAPI()
app.include_router(router)
client = TestClient(app)
S = lambda: Session(mdb.get_engine())           # noqa: E731
NOW = datetime.utcnow()
TODAY = kyiv_today()


def plus(iso, days):
    from datetime import date
    return (date.fromisoformat(iso) + timedelta(days=days)).isoformat()


def site(terms=(), *, pages=4, ga4=False, tm=False, gads=False, calls=False, booking=False, blog_days=30):
    return json.dumps({"ok": True, "marketing_terms": list(terms), "service_pages": pages, "blog": {"days_since": blog_days},
                       "signals": {"ga4": ga4, "universal_analytics": False, "tag_manager": tm, "google_ads": gads, "call_tracking": calls},
                       "booking": {"tool": "calendly" if booking else None}, "emails_on_own_domain": ["hi@x.example"]})


GAPS = dict(ads_json=json.dumps({"ok": True, "running": True}), gbp_json=json.dumps({"ok": True, "review_count": 20, "rating": 4.0}),
            pagespeed_json=json.dumps({"ok": True, "score": 41}))

# ═════════════ 1. the Niche check, non-agencies only ═════════════
with S() as s:
    ag = mdb.MetroCampaign(name="Agency P7", type="agency", status="active", region="US/CA", brief_json="{}")
    s.add(ag)
    s.flush()
    AG = ag.id

    def company(name, **kw):
        c = mdb.MetroCompany(name=name, name_key=name.lower(), domain=f"{name.lower().replace(' ', '')}.example", **kw)
        s.add(c)
        s.flush()
        return c

    def lead(name, comp, camp=None, **kw):
        l = mdb.MetroLead(campaign_id=camp or AG, company_id=comp.id, full_name=name, first_name=name.split()[0], title="Owner",
                          company_name=comp.name, status="new", persona_score=70, persona_verdict="keep", source_file="t.csv",
                          profile_url=f"https://www.linkedin.com/in/{name.lower().replace(' ', '-')}",
                          profile_key=f"linkedin.com/in/{name.lower().replace(' ', '-')}", **kw)
        s.add(l)
        s.flush()
        return l.id

    # a small agency (PPC + SEO on its site), fit under 50: dropped from the agency line, NEVER the direct line (even with every gap)
    SMALL_AG = lead("Sam Smallagency", company("Northpeak", website_scan_json=site(["seo", "social_media"], pages=1, blog_days=900),
                                               gbp_json=GAPS["gbp_json"], pagespeed_json=GAPS["pagespeed_json"]))
    # a dental clinic, industry Hospitals: clearly not an agency -> the direct check
    DENTAL = lead("Dan Dental", company("Smile Clinic", industry="Hospitals and Health Care", website_scan_json=site(), **GAPS),
                  invite_status="connected", email="dan@smileclinic.example", email_status="domain_ok", email_type="business")
    # one service named, nothing else to go on: unclear
    ONE = lead("Una Oneterm", company("Brightway", website_scan_json=site(["seo"], pages=1, blog_days=900), **GAPS))
    # a marketing-sounding name, no service on the site: unclear
    NAMED = lead("Ned Named", company("Bluefin Media", website_scan_json=site(), **GAPS))
    # one service + a marketing industry: agency
    IND_AG = lead("Ivy Industry", company("Corner Co", industry="Marketing Services", website_scan_json=site(["seo"], pages=1)))
    # one service + another industry: not an agency (a footer credit "SEO by ...")
    IND_OTHER = lead("Olly Other", company("Roof Masters", industry="Construction", website_scan_json=site(["seo"]), **GAPS))
    s.commit()
    scoring.score_campaign(s, s.get(mdb.MetroCampaign, AG))
    s.commit()


def line(lid):
    with S() as s:
        return lc.info(s.get(mdb.MetroLead, lid))


x = line(SMALL_AG)
check(x.get("state") == "agency_rejected" and x.get("kind") == "agency" and "never the direct line" in x["why"],
      f"an agency under 50 is dropped from the agency line, never the direct line ({x.get('why')})")
d = line(DENTAL)
check(d.get("state") == "direct_candidate" and d.get("kind") == "not_agency" and "clearly not a marketing agency" in d["agency_why"],
      f"a dental clinic (industry Hospitals) is clearly not an agency: checked for the direct line ({d.get('state')})")
u = line(ONE)
check(u.get("state") == "agency_unclear" and "Check by hand" in u["why"] and "only seo" in u["kind_why"], f"one service named, nothing else: Agency? Check by hand ({u.get('kind_why')})")
check(line(NAMED).get("state") == "agency_unclear" and "Bluefin Media" in line(NAMED)["kind_why"], "a marketing name with no service on the site: unclear")
check(line(IND_AG).get("state") == "agency_rejected" and "Marketing Services" in line(IND_AG)["kind_why"], "one service + a marketing industry: an agency")
check(line(IND_OTHER).get("state", "").startswith("direct") and line(IND_OTHER)["kind"] == "not_agency",
      f"one service + another industry (a footer credit): not an agency ({line(IND_OTHER).get('state')})")

# the kind rules on their own
K = lambda terms=(), ind=None, name="Plain Co", li_ind=None, pick=None: lc.agency_kind(  # noqa: E731
    mdb.MetroCompany(name=name, industry=ind), {"website": {"marketing_terms": list(terms)}, "linkedin_company": {"industry": li_ind} if li_ind else None}, name, pick)
check(K(["white_label"])[0] == "agency" and K(["ppc", "seo"])[0] == "agency", "white label, or 2+ marketing services: an agency")
check(K(["ppc", "seo"], ind="Retail")[0] == "unclear", "2 services but a non-marketing industry: unclear")
check(K(["web_design", "ecommerce"])[0] == "not_agency", "web design / e-commerce alone never make an agency")
check(K([], li_ind="Advertising Services")[0] == "unclear" and K(["seo"], li_ind="Advertising Services")[0] == "agency",
      "the LinkedIn About page's industry counts")
check(K([], pick={"value": "agency", "at": "2026-12-04T10:00:00Z"}) == ("agency", "Oleh marked it an agency (2026-12-04)"), "a pick beats the rules")

lcs = client.get(f"/metro/campaigns/{AG}/line-check").json()
check(lcs["counts"]["agency_unclear"] == 2 and lcs["counts"]["agency_rejected"] == 2 and lcs["counts"]["direct_candidate"] >= 1,
      f"the box counts agencies and unclear ones apart ({lcs['counts']})")
check(all(x["id"] != SMALL_AG for x in lcs["direct_candidate"]), "the small agency is not in the direct candidates")

# move: only direct candidates move; an unclear lead never does
r = client.post(f"/metro/campaigns/{AG}/line-check/move", json={"target": "pool", "lead_ids": [ONE, SMALL_AG]}).json()
check(r["moved"] == 0, "an unclear lead and an agency are never moved to the direct line")

# Oleh's pick, stored with its date
r = client.post(f"/metro/leads/{ONE}/agency-pick", json={"value": "not_agency"})
check(r.status_code == 200 and r.json()["line"]["agency_pick"]["value"] == "not_agency" and r.json()["line"]["agency_pick"]["at"][:10] == NOW.strftime("%Y-%m-%d")
      and r.json()["line"]["state"].startswith(("direct", "excluded")), f"Not an agency: stored with its date, checked for the direct line ({r.json()['line'].get('state')})")
with S() as s:
    lc.run(s, AG)
check(line(ONE).get("agency_pick", {}).get("value") == "not_agency", "a re-check keeps Oleh's pick")
r = client.post(f"/metro/leads/{ONE}/agency-pick", json={"value": "agency"}).json()
check(r["line"]["state"] == "agency_rejected" and "Oleh marked it an agency" in r["line"]["kind_why"], "Agency: dropped from the agency line, never the direct line")
r = client.post(f"/metro/leads/{ONE}/agency-pick", json={"value": None}).json()
check(r["line"]["state"] == "agency_unclear" and "agency_pick" not in r["line"], "Clear: the rules decide again (unclear)")
check(client.post(f"/metro/leads/{ONE}/agency-pick", json={"value": "maybe"}).status_code == 400, "a bad pick is refused")

# ═════════════ 1b. the leads P6 already routed wrongly ═════════════
with S() as s:
    pool = lc.pool(s, s.get(mdb.MetroCampaign, AG))
    POOL = pool.id

    def moved(name, comp, **kw):
        lid = lead(name, comp, camp=POOL, **kw)
        l = s.get(mdb.MetroLead, lid)
        l.line_json = json.dumps({"state": "moved", "moved_from": AG, "moved_to": POOL, "agency_score": 40, "niche_score": 55})
        return lid

    BACK = moved("Bea Back", company("Adwise", website_scan_json=site(["ppc", "seo", "social_media"]), **GAPS))
    s.add(mdb.MetroTouch(lead_id=BACK, cycle=1, step=1, channel="email", subject="x", body="direct draft", status="draft"))
    s.get(mdb.MetroLead, BACK).chain_written_at = NOW
    STAY = moved("Sid Stay", company("Pine Dental", industry="Medical Practices", website_scan_json=site(), **GAPS))
    SENT = moved("Tia Sent", company("Clickhouse Ads", website_scan_json=site(["ppc", "google_ads"]), **GAPS))
    s.add(mdb.MetroTouch(lead_id=SENT, cycle=1, step=1, channel="email", subject="x", body="sent", status="sent", sent_at=NOW))
    s.commit()
    put = mdb.put_setting
    put(s, "line_rules_version", 1)                         # as if the app last ran on P6
    s.commit()
r = mdb.p7_line_recheck(eng)
check(r and r["moved_back"] == 1 and r["left_on_direct"] == 1, f"at start, once: 1 agency moved back, 1 already contacted left there ({r})")
check(mdb.p7_line_recheck(eng) is None, "the start-up re-check runs only once (rules version stored)")
with S() as s:
    b = s.get(mdb.MetroLead, BACK)
    j = lc.info(b)
    t = s.query(mdb.MetroTouch).filter(mdb.MetroTouch.lead_id == BACK).first()
    check(b.campaign_id == AG and j["state"] in ("agency", "agency_rejected"), f"the agency is back on its agency campaign ({j.get('state')})")
    check("moved back from the direct line: it is a marketing agency" in j["moved_back"]["why"] and j["moved_back"]["drafts_cancelled"] == 1,
          "it says why, and its direct-line draft is cancelled")
    check(t.status == "cancelled" and b.chain_written_at is None, "the draft is kept as history, never sent; the chain is 'not written'")
    check(s.get(mdb.MetroLead, STAY).campaign_id == POOL, "a moved clinic (not an agency) stays on the direct line")
    st = s.get(mdb.MetroLead, SENT)
    check(st.campaign_id == POOL and "check it by hand" in lc.info(st).get("wrong_line", ""), "an agency already contacted there stays, with a note")
lcs = client.get(f"/metro/campaigns/{AG}/line-check").json()
check(lcs["counts"]["moved_back"] == 1 and lcs["moved_back"][0]["id"] == BACK, "the box lists the lead moved back")
# Oleh picks "Agency" on a lead still on the direct line: it goes back too
r = client.post(f"/metro/leads/{STAY}/agency-pick", json={"value": "agency"}).json()
check(r["campaign_id"] == AG and "Oleh marked it an agency" in r["line"]["moved_back"]["why"], "Agency on a moved lead brings it back")

# ═════════════ 2. the Prospect card's default next step ═════════════
with S() as s:
    camp = mdb.MetroCampaign(name="Agency CRM", type="agency", status="active", brief_json="{}")
    s.add(camp)
    s.flush()

    def card_lead(name, days_ago=0):
        co = mdb.MetroCompany(name=name, domain=f"{name.lower()}.example")
        s.add(co)
        s.flush()
        l = mdb.MetroLead(campaign_id=camp.id, company_id=co.id, full_name=name, company_name=name, status="new", fit_score=10)
        s.add(l)
        s.flush()
        c = mdb.MetroCrmCard(lead_id=l.id, company_id=co.id, campaign_id=camp.id, stage="prospect", created_at=NOW - timedelta(days=days_ago))
        s.add(c)
        s.flush()
        return l.id, c.id

    NEW_L, NEW_C = card_lead("Fresh")
    WAVE_L, WAVE_C = card_lead("Wavy")
    s.add(mdb.MetroTouch(lead_id=WAVE_L, cycle=1, step=1, channel="email", subject="x", body="draft", status="draft"))
    REST_L, REST_C = card_lead("Resty")
    s.add(mdb.MetroTouch(lead_id=REST_L, cycle=1, step=1, channel="email", subject="x", body="sent", status="sent", sent_at=NOW - timedelta(days=10)))
    OWN_L, OWN_C = card_lead("Ownstep")
    OLD_L, OLD_C = card_lead("Oldcard", days_ago=95)
    s.commit()
    crm.sync(s)
    s.commit()
    created = kyiv_today(s.get(mdb.MetroCrmCard, NEW_C).created_at)
    c = s.get(mdb.MetroCrmCard, NEW_C)
    check(c.next_step == crm.DEFAULT_STEP and c.next_due == plus(created, 90) and c.next_step_origin == "default" and not c.next_step_held,
          f"a new Prospect card: \"{crm.DEFAULT_STEP}\" due 90 days after it was made ({c.next_due})")
    w = s.get(mdb.MetroCrmCard, WAVE_C)
    check(w.next_step == crm.DEFAULT_STEP and w.next_due is None and "held while wave 1 runs" in (w.next_step_held or ""),
          f"a card whose lead is in a wave: held, no date ({w.next_step_held})")
    r_ = s.get(mdb.MetroCrmCard, REST_C)
    from metro import waves
    until = waves.cycle_state(s, s.get(mdb.MetroLead, REST_L))["rest_until"]
    check(r_.next_due == plus(until, 90) and "resting until" in (r_.next_step_held or ""),
          f"a card whose lead rests: due 90 days after the rest ends ({until} -> {r_.next_due})")
    # the wave ends: its message goes out today -> the lead rests -> the date moves to 90 days after that rest
    t = s.query(mdb.MetroTouch).filter(mdb.MetroTouch.lead_id == WAVE_L).first()
    t.status, t.sent_at = "sent", NOW
    s.commit()
    crm.sync(s)
    s.commit()
    w = s.get(mdb.MetroCrmCard, WAVE_C)
    until_w = waves.cycle_state(s, s.get(mdb.MetroLead, WAVE_L))["rest_until"]
    check(w.next_due == plus(until_w, 90) and w.next_due > plus(TODAY, 90), f"the wave ends: the date moves to 90 days after its rest ({w.next_due})")
    # the rest is over (long ago): 90 days after that rest ended, or card + 90, the later
    t = s.query(mdb.MetroTouch).filter(mdb.MetroTouch.lead_id == REST_L).first()
    t.sent_at = NOW - timedelta(days=200)
    s.commit()
    crm.sync(s)
    s.commit()
    r_ = s.get(mdb.MetroCrmCard, REST_C)
    check(r_.next_step_held is None and r_.next_due == max(plus(created, 90), plus(waves.cycle_state(s, s.get(mdb.MetroLead, REST_L))["rest_until"], 90)),
          f"after the rest: no longer held, the later of card + 90 and rest end + 90 ({r_.next_due})")
r = client.patch(f"/metro/crm/cards/{OWN_C}", json={"next_step": "Call the founder", "next_due": plus(TODAY, 3)})
check(r.status_code == 200 and r.json()["next_step_origin"] == "oleh", "Oleh sets his own step")
client.post("/metro/crm/sync")
with S() as s:
    o = s.get(mdb.MetroCrmCard, OWN_C)
    check(o.next_step == "Call the founder" and o.next_due == plus(TODAY, 3), "a sync never overwrites Oleh's own step")
r = client.patch(f"/metro/crm/cards/{OWN_C}", json={"next_step": "", "next_due": ""})
client.post("/metro/crm/sync")
with S() as s:
    o = s.get(mdb.MetroCrmCard, OWN_C)
    check(o.next_step is None and o.next_due is None and o.next_step_origin == "oleh", "Oleh clears it: it stays cleared")
# the pop-up: a default step that is due shows like any step; one whose lead started a wave since the last sync does not
due = client.get("/metro/crm/due").json()
names = [x["person"] for x in due["next_steps"]]
check("Oldcard" in names and any(x["next_step"] == crm.DEFAULT_STEP for x in due["next_steps"]),
      f"a due default step is in the 'due today' pop-up like any other ({names})")
with S() as s:
    s.add(mdb.MetroTouch(lead_id=OLD_L, cycle=1, step=1, channel="email", subject="x", body="draft", status="draft"))
    s.commit()
due = client.get("/metro/crm/due").json()
check("Oldcard" not in [x["person"] for x in due["next_steps"]], "a wave written after the last sync: no 'due today' noise")
# a reply turns it into a Replied card without the default; an opt-out archives the card
from metro.mail import sweep                   # noqa: E402
with S() as s:
    sweep.record_inbound(s, s.get(mdb.MetroLead, NEW_L), channel="email", kind="reply", message_id="<p7r@x>", snippet="Sounds good",
                         tag="interested", received_at=NOW)
    s.commit()
    c = s.get(mdb.MetroCrmCard, NEW_C)
    check(c.stage == "replied" and c.next_step is None and c.next_step_origin is None, "a reply: a Replied card, the default step dropped")
    sweep.record_inbound(s, s.get(mdb.MetroLead, REST_L), channel="email", kind="opt_out", message_id="<p7o@x>", snippet="Remove me", received_at=NOW)
    s.commit()
    check(s.get(mdb.MetroCrmCard, REST_C).archived, "an opt-out archives the card (as P6)")
card = client.get(f"/metro/crm/cards/{WAVE_C}").json()
check(card["next_step_origin"] == "default" and "next_step_held" in card, "the card says the step is the default (and why it is held)")

# ═════════════ 3. catch-all emails ═════════════
with S() as s:
    co = mdb.MetroCompany(name="Catchy", domain="catchy.example")
    s.add(co)
    s.flush()
    cl = mdb.MetroLead(campaign_id=AG, company_id=co.id, full_name="Cat Chall", company_name="Catchy", status="new",
                       email="cat@catchy.example", email_status="catch_all", email_source="hunter", invite_status="none")
    s.add(cl)
    s.commit()
    CL = cl.id
    check(not chains.has_channel(cl) and not liscrape.has_channel(cl) and "catch-all" in chains.waiting_reason(cl),
          "a catch-all address is not a channel: the lead counts as having no email")
    cl.invite_status = "connected"
    check(chains.track_of(cl) == ("linkedin_first", "LinkedIn goes first; an email wave (only if no reply) needs an email address"),
          "connected + catch-all = LinkedIn only (no email wave)")
    cl.invite_status = "none"
    s.commit()
p = client.get(f"/metro/leads/{CL}/panel").json()["lead"]
check(p["email_status"] == "catch_all" and p["email_verified_by"] is None, "the panel has the status (the panel says 'Catch-all: not used until verified')")
r = client.post(f"/metro/leads/{CL}/email-status", json={"status": "verified"})
with S() as s:
    cl = s.get(mdb.MetroLead, CL)
    check(r.status_code == 200 and cl.email_verified_by == "Oleh" and cl.email_verified_at is not None and chains.has_channel(cl),
          "\"I verified it\": stored with who (Oleh) and when; now a channel")
p = client.get(f"/metro/leads/{CL}/panel").json()["lead"]
check(p["email_verified_by"] == "Oleh" and p["email_verified_at"][:10] == NOW.strftime("%Y-%m-%d"), "the panel shows who verified it and when")
with S() as s:
    cl = s.get(mdb.MetroLead, CL)
    cl.email = "cat@catchy.example"                         # the same address again (an import): kept
    s.commit()
    check(s.get(mdb.MetroLead, CL).email_verified_by == "Oleh", "the same address again keeps who verified it")
    cl = s.get(mdb.MetroLead, CL)
    cl.email, cl.email_status = "c.hall@catchy.example", "catch_all"
    s.commit()
    cl = s.get(mdb.MetroLead, CL)
    check(cl.email_verified_by is None and cl.email_verified_at is None and not chains.has_channel(cl), "a different address clears it")
src = (ROOT / "api" / "metro" / "emailfinder.py").read_text(encoding="utf-8")
design = (ROOT / "DESIGN.md").read_text(encoding="utf-8")
check("REVIEW this with the 25 Dec 2026" in src and "25 Dec" in design and "Catch-all: not used until verified" in design,
      "the note in the code and in DESIGN.md: review with the 25 Dec email-verification decision")

# ═════════════ 4. LinkedIn posts: only the last 90 days count ═════════════
posts = [{"text": "Our agency launched a Google Ads campaign for a dental client.", "ago": "3w"},
         {"text": "Five lessons from a year of SEO for our clients.", "ago": "4mo"},
         {"text": "Marketing note without a date.", "ago": None}]
kept = liscrape.keep_posts(posts, NOW)
check(len(kept) == 3 and kept[1]["posted_on"] == (NOW - timedelta(days=120)).strftime("%Y-%m-%d") and "posted_on" not in kept[2],
      "every on-topic post is stored (older and undated ones too), dated by the reading")
check([p["ago"] for p in liscrape.usable_posts(kept, NOW)] == ["3w"], "only the post from the last 90 days is usable")
check(liscrape.usable_posts(kept, NOW + timedelta(days=80)) == [], "a post ages out by itself: 21 + 80 days later it is not used")
with S() as s:
    pl = s.get(mdb.MetroLead, CL)
    pl.raw_json = json.dumps({"linkedin_profile": {"ok": True, "fetched_at": NOW.strftime("%Y-%m-%dT%H:%M:%SZ"), "headline": "Founder",
                                                  "recent_activity": kept}})
    s.commit()
    pe = evidence.person_evidence(pl)
    texts = " | ".join(str(e["value"]) for e in pe if e["path"].startswith("linkedin_profile.recent_activity"))
    check("dental client" in texts and "Five lessons" not in texts and "without a date" not in texts,
          "the hook writer gets only the recent post as evidence; the older and undated ones stay stored, unused")

# ═════════════ the UI (node) and the wiring ═════════════
js = r"""
const p6 = await import('./frontend/src/metro/lib/p6.js')
const p7 = await import('./frontend/src/metro/lib/p7.js')
const crm = await import('./frontend/src/metro/lib/crm.js')
const out = {}
out.rejected = p6.lineNote({ state: 'agency_rejected', agency_why: 'agency fit 40, under 50' })
out.unclear = p6.lineNote({ state: 'agency_unclear', kind_why: 'its site names only seo' })
out.back = p6.lineNote({ state: 'agency', moved_back: { why: 'moved back from the direct line: it is a marketing agency (its site sells ppc, seo)' } })
out.wrong = p6.lineNote({ state: 'moved', wrong_line: 'it was already approved' })
out.lines = p6.lineCheckLines({ counts: { agency_unclear: 2, agency_rejected: 3, moved_back: 1 } }).map((l) => l.text)
out.pickUnclear = p7.agencyPick({ campaign_type: 'agency', line: { state: 'agency_unclear', kind_why: 'x' } })
out.pickAgency = p7.agencyPick({ campaign_type: 'agency', line: { state: 'agency' } })
out.pickDone = p7.agencyPick({ campaign_type: 'agency', line: { state: 'direct_candidate', agency_pick: { value: 'not_agency', at: '2026-12-04T09:00:00Z' } } })
out.pickMoved = p7.agencyPick({ campaign_type: 'niche', line: { state: 'moved' } })
out.verified = p7.verifiedLine({ email_verified_by: 'Oleh', email_verified_at: '2026-12-04T10:00:00' })
out.origin = p7.stepOrigin({ next_step_origin: 'default', next_step_held: 'held while wave 1 runs' })
out.originOleh = p7.stepOrigin({ next_step_origin: 'oleh' })
out.next = crm.nextLine({ next_step: 'Look at them: reach out personally?', next_due: null, next_step_held: 'held while wave 1 runs' }, '2026-12-04')
console.log(JSON.stringify(out))
"""
res = subprocess.run(["node", "--input-type=module", "-e", js], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
if res.returncode != 0:
    check(False, "node: " + res.stderr[-600:])
else:
    o = json.loads(res.stdout.strip().splitlines()[-1])
    check("never the direct line" in o["rejected"]["text"], f"the Leads table: an agency under 50 says never the direct line ({o['rejected']['text']})")
    check(o["unclear"]["text"].startswith("Agency? Check by hand"), "the Leads table: Agency? Check by hand")
    check(o["back"]["text"].startswith("moved back from the direct line") and o["wrong"]["text"].startswith("On the direct line, but"),
          "the Leads table: moved back (and why), or left there with a note")
    check(o["lines"] == ["Agency? Check by hand: 2", "Agencies under 50: 3", "Moved back from the direct line: 1"], f"the box lines ({o['lines']})")
    check(o["pickUnclear"]["show"] and o["pickUnclear"]["ask"] and not o["pickAgency"]["show"], "the pick asks on an unclear lead, not on a shortlisted agency")
    check(o["pickDone"]["current"] == "not_agency" and "2026-12-04" in o["pickDone"]["picked"] and o["pickMoved"]["show"], "the pick shows its date; a moved lead can be picked")
    check(o["verified"] == "Verified by hand: Oleh, 2026-12-04", "who verified the address, and when")
    check(o["origin"].startswith("Default step") and o["originOleh"] == "", "the card says when its step is the default")
    check(o["next"].endswith("held while a wave runs"), "the card list says a held default step is held")
panel = (ROOT / "frontend/src/metro/components/LeadPanel.jsx").read_text(encoding="utf-8")
check("agency-pick" in panel and "data-testid=\"pick-agency\"" in panel and "data-testid=\"pick-not-agency\"" in panel and "CATCH_ALL_PANEL" in panel,
      "the lead panel has Agency / Not an agency and the catch-all line")
check("stepOrigin(c)" in (ROOT / "frontend/src/metro/components/CrmTab.jsx").read_text(encoding="utf-8"), "the CRM card shows the default step's note")

print()
print("ALL PASS" if not bad else f"{bad} FAILED")
sys.exit(1 if bad else 0)
