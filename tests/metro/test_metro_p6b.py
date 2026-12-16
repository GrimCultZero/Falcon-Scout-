# -*- coding: utf-8 -*-
"""Metro P6 Part B (METRO_TASK.md; Oleh, 1 Dec): the DIRECT (niche) line writer. A SCRATCH database, SYNTHETIC companies and
people; no network, no model (the prompts are inspected, the model answers are stand-ins).

Pinned:
  P. the prompt of a direct wave: every message = ONE thing we noticed, why it costs them customers (the niche's WHY), a SMALL next
     step tied to that observation (a hint by the kind of fact); a matching case of ours as the PROOF; no agency words;
  A. the free mini-audit only LATER: Email 3 (marked [AUDIT]); a LinkedIn wave alone in the FIRST cycle offers no audit, in a later
     cycle its L3 does; never the first message; a message that offers it too early is flagged (audit_early);
  R. facts ranked by what they cost the business (no ads, reviews, booking, speed ...), not by the agency's order;
  T. tips are allowed on this line (Email 3 is a tip + the audit); the agency prompt is unchanged.
Run: python tests/metro/test_metro_p6b.py
"""
import json
import os
import re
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


tmp = Path(tempfile.mkdtemp(prefix="metro-p6b-"))
os.environ["METRO_ENV_FILE"] = str(tmp / "scratch.env")
eng = create_engine(f"sqlite:///{tmp / 'scratch.db'}", connect_args={"check_same_thread": False})
import db as app_db                             # noqa: E402
app_db.Base.metadata.create_all(eng)

from metro import chains as ch                 # noqa: E402
from metro import chaincheck as cc             # noqa: E402
from metro import db as mdb                    # noqa: E402
from metro import writing as w                 # noqa: E402

mdb.set_engine(eng)
mdb.migrate(eng) if hasattr(mdb, "migrate") else None
S = lambda: Session(mdb.get_engine())           # noqa: E731
NOW = datetime.utcnow()

SCAN = {"ok": True, "version": 2, "domain": "x.example", "services": ["General dentistry", "Implants", "Whitening"],
        "industries": ["Dental"], "niches": {"dental": 7}, "title": "Smile Studio", "h1": "Your family dentist"}
FACTS = [  # (fact, kind, source path)
    ("Their blog's last post is from 2023.", "site_content", "website.blog.last_post"),
    ("Their homepage scores 31 on mobile PageSpeed.", "site_speed", "pagespeed.score"),
    ("Their site has no online booking: the only way to book is a phone number.", "site_booking", "website.booking"),
    ("Their Google listing has 12 reviews.", "reviews", "gbp.reviews"),
    ("Ads Transparency shows no Google ads from them.", "runs_ads", "ads.count"),
]
with S() as s:
    niche = mdb.MetroCampaign(name="Direct dental", type="niche", status="active", brief_json="{}")
    agency = mdb.MetroCampaign(name="Agency", type="agency", status="active", brief_json="{}")
    s.add_all([niche, agency])
    s.flush()
    NI, AG = niche.id, agency.id
    s.add(mdb.MetroCaseLink(url="https://itforce.example/cases/dental-ppc", title="Google Ads for a dental clinic",
                            industry_tags="Dentistry, Local business", service_tags="PPC contextual advertising", country="USA"))
    s.add(mdb.MetroCaseLink(url="https://itforce.example/cases/shoes", title="SEO for a shoe store",
                            industry_tags="Online stores, Clothing", service_tags="SEO", country="USA"))

    def company(name):
        c = mdb.MetroCompany(name=name, name_key=name.lower(), domain=f"{name.lower()}.example",
                             website_scan_json=json.dumps(dict(SCAN, domain=f"{name.lower()}.example")), website_scan_at=NOW)
        s.add(c)
        s.flush()
        return c

    def lead(name, comp, cid, **kw):
        l = mdb.MetroLead(campaign_id=cid, company_id=comp.id, full_name=name, first_name=name.split()[0], last_name=name.split()[-1],
                          title="Owner", company_name=comp.name, status="new", persona_score=70, persona_verdict="keep", fit_score=70,
                          profile_url=f"https://www.linkedin.com/in/{name.lower().replace(' ', '-')}", source_file="t.csv", **kw)
        s.add(l)
        s.flush()
        return l.id

    def hooks(comp, cid, n):
        for fact, kind, path in FACTS[:n]:
            s.add(mdb.MetroHook(company_id=comp.id, fact=fact, kind=kind, source_field=path, seen_at=NOW, scope="company", campaign_id=cid,
                                evidence_json=json.dumps([{"id": "E1", "path": path, "value": "x", "at": "2026-12-01"}])))
    mail = dict(email_status="domain_ok", email_type="business")
    c1, c2, c3, c4 = company("Smile"), company("Bright"), company("Pearl"), company("Agencyco")
    dina = lead("Dina Smile", c1, NI, invite_status="connected", email="dina@smile.example", **mail)    # both waves
    lou = lead("Lou Bright", c2, NI, invite_status="connected")                                        # LinkedIn only
    pia = lead("Pia Pearl", c3, NI, invite_status="none", email="pia@pearl.example", **mail)           # the email wave alone
    ada = lead("Ada Agencyco", c4, AG, invite_status="none", email="ada@agencyco.example", **mail)    # the agency line, unchanged
    hooks(c1, NI, 5)
    hooks(c2, NI, 3)
    hooks(c3, NI, 3)
    s.add(mdb.MetroHook(company_id=c4.id, fact="Most of their clients are dental practices.", kind="clients_niche", source_field="website.niches",
                        seen_at=NOW, scope="company", campaign_id=AG, evidence_json="[]"))
    s.add(mdb.MetroHook(company_id=c4.id, fact="They publish a case study for a dental group.", kind="case_study", source_field="website.case_studies",
                        seen_at=NOW, scope="company", campaign_id=AG, evidence_json="[]"))
    s.commit()


def prompt_of(lid, cycle=None):
    with S() as s:
        l = s.get(mdb.MetroLead, lid)
        if cycle:
            l.current_cycle = cycle
        camp = s.get(mdb.MetroCampaign, l.campaign_id)
        ctx = ch.wave_context(s, l, camp)
        return ch.build_prompt(s, l, camp, ctx), ctx


def job_line(prompt, label):
    m = re.search(r"^  " + re.escape(label) + r".*$", prompt, re.M)
    return m.group(0) if m else ""


# ═════════════ R. facts ranked by what they cost the business ═════════════
p1, ctx = prompt_of(dina)
kinds = [ch._kind(ctx["fact_for"][j]) for j in ch.SLOT_ORDER if j in ctx["fact_for"]]
check(kinds[:4] == ["runs_ads", "reviews", "site_booking", "site_speed"], f"direct facts by cost to them: no ads, reviews, booking, speed ({kinds})")
with S() as s:
    hs = s.query(mdb.MetroHook).filter_by(company_id=1).all()
    ag = [ch._kind(h) for h in ch.usable_facts(hs, "agency")]
    dr = [ch._kind(h) for h in ch.usable_facts(hs, "niche")]
# P9 Part B 1 (16 Dec): on the agency line a fact about their own site, ads or reviews has no bridge to the offer: never used there
check(not [k for k in ag if k.startswith("site_") or k in ("runs_ads", "reviews")] and dr.index("site_speed") < dr.index("site_content"),
      f"the direct order is unchanged; the agency line uses none of these facts (P9: no bridge to the offer) ({ag})")

# ═════════════ P. the prompt of a direct wave ═════════════
check("direct: a business owner (not a marketer)" in p1 and "behind-the-scenes" not in p1 and "under their name" not in p1,
      "the campaign line is the direct one; no agency words")
check("WHY IT COSTS THEM CUSTOMERS" in p1 and w.niche_why("dental") in p1, "the WHY block carries the niche's reason (dental: near me, Maps)")
for label in ('L2 (job "li_hook"', "hook (email", "approach (email"):
    ln = job_line(p1, label)
    check("ONE thing we noticed" in ln or "SECOND thing we noticed" in ln, f"{label}: one observation")
    check("costs them customers" in ln, f"{label}: why it costs them customers")
    check("SMALL next step tied to" in ln and "for example:" in ln, f"{label}: a small next step tied to the observation")
    check("No audit" in ln and "[AUDIT]" not in ln, f"{label}: no audit")
hook_ln = job_line(p1, "hook (email")
check(any(x in hook_ln for x in w.DIRECT_NEXT_STEP["reviews"] + w.DIRECT_NEXT_STEP["site_booking"] + w.DIRECT_NEXT_STEP["runs_ads"]),
      "the hook's next-step hint fits the kind of fact it carries")
check(job_line(p1, 'L2 (job "li_hook"').count("CASE for this message") == 1 and "Google Ads for a dental clinic" in p1 and "shoe store" not in p1,
      "the matching case (same niche) is the proof; a case from another niche is not used")
check("\"we've run Google Ads for dental practices\" is backed" in p1,
      "P8 Part D 1: with a stored dental Google Ads case we may say we've run Google Ads for dental practices")

# ═════════════ A. the mini-audit only later ═════════════
e3 = job_line(p1, "value (email")
check("[AUDIT]" in e3 and "FIRST time" in e3 and "tip" in e3, "Email 3 = a tip + the free mini-audit for the first time [AUDIT]")
check("ONLY in the message marked AUDIT" in p1 and "never in the first message" in p1, "THE OFFER rule: only the AUDIT message, never first")
check(ctx["plan"]["steps"][-1].get("audit") and not any(x.get("audit") for x in ctx["plan"]["steps"][:-1]), "the plan marks E3 alone as the audit")
check("only later" in ctx["angle"]["text"] and "we offer a free mini-audit" not in ctx["angle"]["text"], "the angle no longer opens on the audit")

p2, ctx2 = prompt_of(lou)
check(len(ctx2["plan"]["steps"]) == 3 and "[AUDIT]" not in p2 and "NOT in this wave" in p2 and "No audit offer here" in job_line(p2, 'L3 (job "li_close"'),
      "a LinkedIn wave alone in the FIRST cycle offers no audit (the next wave will)")
p2b, ctx2b = prompt_of(lou, cycle=2)
check("[AUDIT]" in job_line(p2b, 'L3 (job "li_close"') and "FIRST time" in job_line(p2b, 'L3 (job "li_close"'),
      "in a later cycle (the next wave) L3 offers it")
p3, ctx3 = prompt_of(pia)
check([x["job"] for x in ctx3["plan"]["steps"]] == ["hook", "approach", "value"] and "[AUDIT]" in job_line(p3, "value (email")
      and "[AUDIT]" not in job_line(p3, "hook (email"), "the email wave alone: E3 offers it, E1 never")

# the check: an audit too early is flagged, in E3 it is not
base = dict(channel="email", subject="Your booking page", hook_ids=[], reply=False)
f_early = cc.check_touch(dict(base, job="hook", body="Hi Dina,\n\nWant a free mini-audit of your site?\n\nArtem"), lead_first="Dina", hooks={},
                         used_elsewhere=set(), segment="niche", allowed_numbers=set())
f_ok = cc.check_touch(dict(base, job="value", audit=True, body="Hi Dina,\n\nHappy to do a free mini-audit of your listing.\n\nArtem"),
                      lead_first="Dina", hooks={}, used_elsewhere=set(), segment="niche", allowed_numbers=set())
f_ag = cc.check_touch(dict(base, job="approach", body="Hi Ada,\n\nOr start with a free pilot audit on one account.\n\nArtem"), lead_first="Ada",
                      hooks={}, used_elsewhere=set(), segment="agency", allowed_numbers=set())
check(any(f["rule"] == "audit_early" for f in f_early), "E1 offering the mini-audit is flagged (audit_early)")
check(not any(f["rule"] == "audit_early" for f in f_ok) and not any(f["rule"] == "audit_early" for f in f_ag),
      "the AUDIT message and the agency line's pilot audit are not flagged")


def stand_in(early=False):
    def m(prompt, **kw):
        first = re.search(r"THE PERSON: (\w+)", prompt).group(1)
        jobs = re.findall(r'^  (?:L[23] \(job "(li_hook|li_close)"|(hook|approach|value|close) \()', prompt, re.M)
        out = []
        for x, y in jobs:
            j = x or y
            body = {
                "li_hook": f"Hi {first},\n\nI couldn't find any Google ads from you.\n\nPeople nearby who search for a dentist see someone else first.\n\nWant the searches where that happens?",
                "li_close": f"Hi {first},\n\nOn the listing, in short: fewer reviews means fewer calls. I'm around if it helps.",
                "hook": (f"Hi {first},\n\nYou can only book by phone.\n\nPeople who look in the evening move on to a clinic they can book online."
                         + ("\n\nWant a free mini-audit?" if early else "\n\nShould I send what a customer sees when they try to book?") + "\n\nArtem"),
                "approach": f"Hi {first},\n\nYour homepage loads slowly on a phone, and people leave before it opens.\n\nWe would fix the speed.\n\nWant the two slowest pages?\n\nArtem",
                "value": f"Hi {first},\n\nOne tip: answer every review, even the short ones.\n\nIf you'd like, we can do a free mini-audit of your listing and site.\n\nArtem",
            }[j]
            out.append({"job": j, "subject": ("Booking at Smile" if j in ("hook", "value") else None), "body": body})
        return json.dumps({"angle_check": {"verdict": "ok", "note": "none"}, "touches": out})
    return m


with S() as s:
    r = ch.write_chain(s, s.get(mdb.MetroLead, dina), s.get(mdb.MetroCampaign, NI), ask=stand_in())
    v = ch.chain_view(s, s.get(mdb.MetroLead, dina))
rules = [(t["job"], f["rule"]) for t in v["touches"] for f in t["checks"]]
check(r["written"] and [t["job"] for t in v["touches"]] == ["intro", "li_hook", "li_close", "hook", "approach", "value"],
      "a direct chain is written: the LinkedIn wave, then the email wave")
check(not any(rr == "audit_early" for _, rr in rules), f"E3's audit is not flagged ({rules})")
with S() as s:
    r = ch.write_chain(s, s.get(mdb.MetroLead, dina), s.get(mdb.MetroCampaign, NI), ask=stand_in(early=True))
    v = ch.chain_view(s, s.get(mdb.MetroLead, dina))
rules = [(t["job"], f["rule"]) for t in v["touches"] for f in t["checks"]]
check(("hook", "audit_early") in rules, "a model that offers the audit in E1 gets the message flagged")

check("THEIR BUSINESS (its niche): dental" in p1 and "THEIR CLIENTS:" not in p1, "the direct prompt names THEIR BUSINESS's niche, not their clients")
hints = [x for v in w.DIRECT_NEXT_STEP.values() for x in v] + w.DIRECT_NEXT_STEP_DEFAULT
check(not any(ch_.isdigit() for x in hints for ch_ in x), "the next-step hints carry no digits (a digit in L2 / E1 / E2 would be an unsourced number)")
st = w.style_rules_text("Artem", "niche")
check("BUSINESS OWNERS, NOT MARKETERS" in st and "THEY ARE THE EXPERTS" not in st and "behind-the-scenes Google Ads and SEO team for agencies" not in st
      and "Hi Brad" not in st and "Contractions always" in st and "em dash" in st, "the direct style: the voice rules kept, the agency bullets and models swapped")
check(w.style_rules_text("Artem") == w.style_rules_text("Artem", "agency") and "THEY ARE THE EXPERTS" in w.style_rules_text("Artem"),
      "the agency style text is unchanged")

# ═════════════ T. the agency prompt is unchanged ═════════════
pa, ctxa = prompt_of(ada)
check("OUR VIEW (what WE see in our own work with accounts like those" not in pa and w.NO_TIP_AGENCY in pa and "behind-the-scenes" in pa and "[AUDIT]" not in pa and "WHY IT COSTS THEM" not in pa and "THE OFFER (in the approach email only" in pa
      , "the agency prompt keeps its own rules (no direct words, no AUDIT mark); P8 Part G 1: no niche tip, no OUR VIEW")
check(not any(x.get("audit") for x in ctxa["plan"]["steps"]), "agency plans carry no audit mark")

print(f"\n{'ALL PASS' if not bad else f'{bad} FAILED'}")
sys.exit(1 if bad else 0)
