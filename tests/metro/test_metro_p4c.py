# -*- coding: utf-8 -*-
"""Metro P4c (METRO_TASK.md, 30 Nov 2026): honest chain checks (METRO_PLAN 27) and the Review chains backend. A SCRATCH database,
SYNTHETIC companies and people; no network, no model (every model answer is a stand-in).

Pinned:
  B. each false positive of the 30 Nov live run now passes, and each real violation still fails:
     (a) price: "compare products and prices" / "exam fees" pass; "$40", "40 dollars", "per hour", "/month", "a month for" fail;
     (b) number: "215 Marketing" (the company's own name or domain) passes; "215 clients" still fails;
     (c) delivery: "demand jumps overnight" passes; "work done overnight", "overnight for you", "while you sleep" fail outside the
         approach email;
     (d) tagline: a plain list of their services in our own words passes (TriosCo, Digital Xplode shapes); a quoted or near-verbatim
         copy of their meta description fails;
     (e) this_company: a TIP email opening on a general tip for their client niche passes; the short company name counts ("Full
         Circle"); an approach that opens on nothing of theirs still fails;
     (f) names_list: places pass ("offices in Providence, Boston and New York"); services / platforms pass; three client names fail;
     and the real ones stay (call_ask, length).
     recheck_all: re-runs the checks only (texts, approvals and the Send anyway date unchanged); the start does it once per
     CHECKS_VERSION.
  A. the Review chains route: chip counts = the Write card's states (one helper), rows best fit first with the channel dot;
     Approve moves a lead from "review" to "approved" (counts update); Send anyway keeps its stored date; the Leads Chain filter.
Run: python tests/metro/test_metro_p4c.py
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


tmp = Path(tempfile.mkdtemp(prefix="metro-p4c-"))
os.environ["METRO_ENV_FILE"] = str(tmp / "scratch.env")
eng = create_engine(f"sqlite:///{tmp / 'scratch.db'}", connect_args={"check_same_thread": False})
import db as app_db                             # noqa: E402
app_db.Base.metadata.create_all(eng)

from metro import chaincheck as cc             # noqa: E402
from metro import chains as ch                 # noqa: E402
from metro import db as mdb                    # noqa: E402
from metro import writing as w                 # noqa: E402

mdb.set_engine(eng)
from metro.router import router                # noqa: E402
app = FastAPI()
app.include_router(router)
client = TestClient(app)
S = lambda: Session(mdb.get_engine())           # noqa: E731
DAY = datetime(2026, 11, 30, 12, 0, 0)


def lint(body, job="hook", channel="email", subject="Google Ads for Acme clients", company="Acme", taglines=None):
    t = {"job": job, "channel": channel, "subject": subject if channel == "email" and job in ("hook", "value", "value4") else None,
         "body": body, "company": company}
    return {f["rule"] for f in w.lint_message(t, tagline_texts=taglines or [])}


def touch_rules(body, *, subject="Google Ads for Acme clients", job="hook", hooks=None, own=None, channel="email"):
    t = {"step": 1, "channel": channel, "subject": subject if channel == "email" else None, "body": body, "hook_ids": list((hooks or {}).keys()), "job": job}
    return {f["rule"] for f in cc.check_touch(t, lead_first="Zak", hooks=hooks or {}, used_elsewhere=set(), segment="agency",
                                               allowed_numbers=set(), own_names=own)}


def mail(*paras):
    return "Hi Zak,\n\n" + "\n\n".join(paras) + "\n\nArtem"


# ═════════════ B. honest checks ═════════════
# (a) price
check("price" not in touch_rules(mail("For online stores, buyers compare products and prices there, and Shopping ads catch them.")),
      '(a) "buyers compare products and prices" passes')
check("price" not in touch_rules(mail("A page with a real breakdown of aircraft hours, instructor time and exam fees helps."), job="value4"),
      '(a) "exam fees" in a tip passes')
check("price" not in touch_rules(mail("Setting it up takes about an hour."), job="value4"), '(a) "takes about an hour" passes')
for bad_txt in ["Plans start at $40.", "It costs 40 dollars.", "We charge per hour.", "Reporting is 300/month.", "It's 500 a month for the whole account.",
                "Our hourly rate is low.", "That's €900 for setup."]:
    check("price" in touch_rules(mail(bad_txt)), f'(a) a real price still fails: "{bad_txt}"')

# (b) number
H = {1: {"fact": "They work nationally with franchise brands.", "kind": "clients_niche", "paths": ["website.niches"]}}
check("number" not in touch_rules(mail("Was looking at your site: 215 Marketing works nationally with franchise brands."),
                                  subject="Google Ads for 215 Marketing clients", hooks=H, own=["215 Marketing", "215marketing.com", "215marketing"]),
      "(b) the number inside the company's own name (subject and body) passes")
check("number" in touch_rules(mail("215 Marketing works with 40 franchise brands."), hooks=H, own=["215 Marketing"]),
      "(b) a number that is NOT part of the name still fails")
check("number" in touch_rules(mail("You manage 215 clients nationally."), hooks=H, own=["215 Marketing"]),
      '(b) "215 clients" is still checked (only the name\'s occurrence is taken out)')

# (c) delivery
check("delivery" not in lint(mail("In home services, demand jumps overnight: a storm sends searches up.")), '(c) "demand jumps overnight" passes')
for d in ["the work is done overnight for you.", "the work gets done overnight.", "it's handled while you sleep."]:
    check("delivery" in lint(mail(f"We're on European hours, so {d}")), f'(c) the delivery claim still fails outside the approach: "{d}"')
check("delivery" not in lint(mail("Your services are wide. We're on European hours, so the work gets done overnight for you."), job="approach"),
      "(c) the delivery claim is fine IN the approach email")

# (d) tagline
TRIOS = ["Ecommerce Management, Design & PPC Agency | TriosCo",
         "TriosCo helps brands scale with ecommerce management, Shopify store design, Google Ads, PPC campaigns, and social media marketing. "
         "From design to growth strategies we're your partner for online success."]
check("tagline" not in lint("Hi Ali,\n\nYour team already handles Shopify store design, Google Ads and PPC, so organic search is the one piece left.",
                            job="li_close", channel="linkedin", taglines=TRIOS),
      "(d) a plain list of their services in our own words passes (the approved FIREBELLY rule)")
XPL = ["Best Digital Marketing Agency in Noida | SEO, PPC & Web Development",
       "Looking for the best digital marketing agency in Noida? We are a growth-focused digital marketing service company in Noida helping "
       "businesses grow through SEO, PPC, and website development solutions."]
check("tagline" not in lint(mail("Noticed Digital Xplode's site offers SEO, PPC and website development to businesses in Noida."), job="approach",
                            company="Digital Xplode", taglines=XPL), "(d) a service list near their meta description passes")
GMP = ["Growth Marketing Pro is the best growth marketing agency on earth, helping businesses scale with SEO, paid search, and data-driven "
       "strategies. GMP works with companies like SentinelOne, HiBob, Cube, Smartrecruiters, and more."]
check("tagline" not in lint("Hi Mark,\n\nGrowth Marketing Pro works with companies like SentinelOne and HiBob.", job="li_hook", channel="linkedin", taglines=GMP),
      "(d) a short factual fragment passes")
check("tagline" in lint(mail("Growth Marketing Pro is the best growth marketing agency on earth, helping businesses scale."), taglines=GMP),
      "(d) a near-verbatim copy of their positioning line still fails")
check("tagline" in lint(mail('Your site says "the best growth marketing agency on earth", and it shows.'), taglines=GMP),
      "(d) a quoted copy of their slogan still fails")

# (e) this_company
TIP = mail("One setting that helps home services accounts on Google Ads: turn on call reporting for call assets.",
           "With the longer threshold, bidding learns from the calls that turn into booked jobs.",
           "I'm curious, how do your clients tell a real job call from a wasted one?")
check("this_company" not in lint(TIP, job="value4", subject="Counting the right calls in home services ads", company="Selfcraft Media"),
      "(e) a tip email opening on a general tip for their client niche passes")
check("this_company" not in lint(mail("Thinking more about Full Circle as a full-service agency in Grand Rapids, I'll leave it here for now.",
                                      "If a client ever needs help with Google Ads, a reply to this thread is all it takes."),
                                 job="close", company="Full Circle Marketing and Design"),
      '(e) the short company name ("Full Circle") counts as opening on the company')
check(w.short_company("Full Circle Marketing and Design") == "Full Circle" and w.short_company("Digital Results") == "Digital Results"
      and w.short_company("215 Marketing") == "215", f'(e) short names ({w.short_company("Digital Results")!r} stays whole)')
check("this_company" in lint(mail("Search work tends to pile up at the end of a quarter.", "We could be the extra team for that."),
                             job="approach", company="Acme Digital"),
      "(e) an approach that opens on nothing of theirs still fails")

# (f) names_list
check("names_list" not in lint(mail("Your team runs offices in Providence, Boston and New York, so I'll keep this short."), job="close", company="IMG"),
      "(f) three cities pass")
check("names_list" not in lint(mail("Your service list runs from technical SEO to paid search, Meta Ads, LinkedIn Ads, CRO and RevOps."), job="approach"),
      "(f) a list of services / platforms passes")
check("names_list" not in lint(mail("Thinking more about your social work on Facebook, Instagram, LinkedIn and TikTok, I'll leave it here."), job="close"),
      "(f) a list of platforms passes")
check("names_list" in lint(mail("You publish case studies for Smile Dental, Bright Teeth and Happy Molar.")),
      "(f) three client names still fail")
check("names_list" in lint(mail("Your clients include Feltman's Hotdogs, Classic Caladiums and Brooklyn Brew.")),
      "(f) three brand names still fail (even with a place word inside one)")

# the real ones stay
check("call_ask" in touch_rules(mail("Short calls are mostly wrong numbers and spam.")), "call_ask still fires (the task keeps it)")
check("length" in lint("Hi Brijesh,\n\n" + " ".join(["word"] * 91) + ".", job="li_hook", channel="linkedin"), "length still fires (L2 over 90 words)")
check("price" in touch_rules(mail("from $200")) and "url" in touch_rules(mail("see acme.com")), "price and URL Hard rules hold")

# ═════════════ recheck_all + Review chains backend ═════════════
SCAN = {"ok": True, "domain": "acme.example", "services": ["social media", "branding"], "industries": ["Food & Beverage"],
        "niches": {"food & beverage": 12}, "case_studies": ["Paleonola"], "title": "Acme", "h1": "Social first",
        "meta_description": "Acme makes social media and branding for food brands"}
FB = w.FIREBELLY_EXAMPLE
with S() as s:
    camp = mdb.MetroCampaign(name="Agency P4c", type="agency", status="active", brief_json="{}")
    s.add(camp)
    s.flush()
    leads = {}
    for i, (nm, kw) in enumerate([("Ann Alpha", dict(invite_status="connected")),
                                  ("Bob Beta", dict(invite_status="connected", fit_score=90)),
                                  ("Cat Gamma", dict(invite_status="connected")),
                                  ("Dan Delta", dict(invite_status="none"))]):
        co = mdb.MetroCompany(name=f"Co{i} Labs", name_key=f"co{i}", domain=f"co{i}.example", website_scan_json=json.dumps(dict(SCAN, domain=f"co{i}.example")),
                              website_scan_at=DAY)
        s.add(co)
        s.flush()
        for fact, kind, path in [("They publish a case study for a snack brand.", "case_study", "website.case_studies"),     # P8: client facts only
                                 ("Their client logos are mostly food and beverage brands.", "clients_niche", "website.client_logos"),
                                 ("They publish a case study for Paleonola.", "case_study", "website.case_studies")]:
            s.add(mdb.MetroHook(company_id=co.id, fact=fact, kind=kind, source_field=path, seen_at=DAY, scope="company", campaign_id=camp.id,
                                evidence_json=json.dumps([{"id": "E1", "path": path, "value": "x", "at": "2026-11-28"}])))
        l = mdb.MetroLead(campaign_id=camp.id, company_id=co.id, full_name=nm, first_name=nm.split()[0], last_name=nm.split()[-1], title="Founder",
                          company_name=co.name, status="new", persona_score=70, persona_verdict="keep", fit_score=kw.pop("fit_score", 70),
                          profile_url=f"https://www.linkedin.com/in/{nm.lower().replace(' ', '-')}", source_file="t.csv", created_at=DAY, **kw)
        s.add(l)
        s.flush()
        leads[nm.split()[0]] = l.id
    s.commit()
    CAMP = camp.id


def stand_in(prompt, **kw):
    first = re.search(r"THE PERSON: (\w+)", prompt).group(1)
    jobs = re.findall(r'^  (?:L\d \(job "(li_hook|li_close)"|(hook|approach|value|close) \()', prompt, re.M)
    out = []
    for j in [a_ or b_ for a_, b_ in jobs]:
        if j == "li_hook":
            out.append({"job": "li_hook", "subject": None, "body": (
                f"Hi {first},\n\nYour client logos are mostly food and beverage brands.\n\nWe can take on Google Ads work for food and drink "
                f"brands, as your behind-the-scenes Google Ads and SEO team, under your name.\n\nWhen a client asks you about Google Ads, how do you handle it?")})
        elif j == "li_close":
            out.append({"job": "li_close", "subject": None, "body": (
                f"Hi {first},\n\nYour Paleonola work is the kind of brand account we take on. If search comes up for a food client, we can "
                f"take it on. Worth a word?")})      # P9: the offer once per wave
    return json.dumps({"angle_check": {"verdict": "ok", "note": "none"}, "touches": out})


with S() as s:
    for nm in ("Ann", "Bob", "Cat"):
        r = ch.write_chain(s, s.get(mdb.MetroLead, leads[nm]), s.get(mdb.MetroCampaign, CAMP), ask=stand_in)
    s.commit()
rv = client.get(f"/metro/campaigns/{CAMP}/chains/review").json()
sm = client.get(f"/metro/campaigns/{CAMP}/chains/summary").json()
chip_from_states = {"review": sm["states"].get("written", 0), "flagged": sm["states"].get("issues", 0), "approved": sm["states"].get("approved", 0),
                    "held": sm["states"].get("held", 0), "waiting": sm["states"].get("waiting", 0),
                    "not_written": sm["states"].get("ready", 0) + sm["states"].get("none", 0)}
check(rv["counts"] == sm["chips"] == chip_from_states, f"chip counts = the Write card's states (one helper): {rv['counts']}")
check(rv["counts"]["review"] == 3 and rv["counts"]["waiting"] == 1, f"3 written chains are ready to review, the lead without a channel waits ({rv['counts']})")
check([x["id"] for x in rv["leads"]][0] == leads["Bob"], "rows: best fit first")
check({x["channel"] for x in rv["leads"]} == {"connected", None}, "rows carry the channel dot (connected / email / none)")
ids_review = client.get(f"/metro/leads/ids?campaign_id={CAMP}&chain=review").json()["ids"]
ids_wait = client.get(f"/metro/leads/ids?campaign_id={CAMP}&chain=waiting").json()["ids"]
check(sorted(ids_review) == sorted([leads["Ann"], leads["Bob"], leads["Cat"]]) and ids_wait == [leads["Dan"]],
      "the Leads table's Chain filter picks the same leads as the chips")

# Approve and next: the approved lead leaves "review"; the counts update
r = client.post(f"/metro/leads/{leads['Bob']}/chain/approve", json={"send_anyway": False})
rv2 = client.get(f"/metro/campaigns/{CAMP}/chains/review").json()
check(r.status_code == 200 and rv2["counts"]["review"] == 2 and rv2["counts"]["approved"] == 1
      and next(x for x in rv2["leads"] if x["id"] == leads["Bob"])["chip"] == "approved",
      f"Approve: the lead moves from Ready to review to Approved ({rv2['counts']})")

# Send anyway: make Cat's L2 fail (a price), approve with send anyway, then recheck_all keeps the date and the text
with S() as s:
    t2 = s.query(mdb.MetroTouch).filter(mdb.MetroTouch.lead_id == leads["Cat"], mdb.MetroTouch.step == 2).one()
    tid = t2.id
r = client.put(f"/metro/touches/{tid}", json={"body": "Hi Cat,\n\nYour services skip search. Setup is $400 for the first month."})
rv3 = client.get(f"/metro/campaigns/{CAMP}/chains/review").json()
check(rv3["counts"]["flagged"] == 1, "an edit that adds a price makes the lead Flagged (checks re-run on save)")
check(client.post(f"/metro/leads/{leads['Cat']}/chain/approve", json={"send_anyway": False}).status_code == 409, "a flagged chain cannot be approved plainly")
r = client.post(f"/metro/leads/{leads['Cat']}/chain/approve", json={"send_anyway": True}).json()
with S() as s:
    t2 = s.get(mdb.MetroTouch, tid)
    before = (t2.body, t2.send_anyway_at, t2.approved_at)
    texts_before = {t.id: (t.body, t.subject, t.approved_at, t.send_anyway_at) for t in s.query(mdb.MetroTouch).all()}
check(r["send_anyway"] and before[1] is not None, "Send anyway stores its date on the failing touch")
with S() as s:
    res = ch.recheck_all(s)
with S() as s:
    texts_after = {t.id: (t.body, t.subject, t.approved_at, t.send_anyway_at) for t in s.query(mdb.MetroTouch).all()}
    t2 = s.get(mdb.MetroTouch, tid)
check(texts_before == texts_after, "recheck_all: no text, subject, approval or Send anyway date changed")
check(res["leads"] == 3 and res["flagged_after"] == 1 and not t2.checks_passed, f"recheck_all re-ran the checks only ({res})")
rv4 = client.get(f"/metro/campaigns/{CAMP}/chains/review").json()
check(rv4["counts"]["approved"] == 2 and rv4["counts"]["review"] == 1, f"after Send anyway: 2 approved, 1 to review ({rv4['counts']})")

# the start re-checks once per CHECKS_VERSION
with S() as s:
    mdb.put_setting(s, "chain_checks_version", 0)
    s.commit()
r0 = mdb.p4c_recheck_chains(mdb.get_engine())
r1 = mdb.p4c_recheck_chains(mdb.get_engine())
with S() as s:
    v = mdb.get_setting(s, "chain_checks_version")
check(r0 is not None and r0["leads"] == 3 and r1 is None and v == ch.CHECKS_VERSION, "the start re-checks every stored chain once per checks version")
rr = client.post("/metro/chains/recheck").json()
check(rr["leads"] == 3, "POST /metro/chains/recheck re-checks on request")

print(f"\n{'all passed' if not bad else str(bad) + ' FAILED'}")
sys.exit(1 if bad else 0)
