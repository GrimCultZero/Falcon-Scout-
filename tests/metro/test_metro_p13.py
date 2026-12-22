# -*- coding: utf-8 -*-
"""Metro P13 (METRO_TASK.md, 22 Dec 2026): true claims about our cases, one strong fact plus a case, no false flags from our own
wordings, the screen says why a lead is not written. A SCRATCH database, SYNTHETIC people; the case pages are IT Force's own public
ones (case_seed.py); the bad sentences are the ones quoted in the task. No network, no model (every answer is a stand-in).

Pinned:
  A 1  a number is used only with the service its page ties it to; a combined page says "SEO and Google Ads"; no metric = no number;
  A 2  the case fits the client the message NAMES and the bridge says the shared trait; the all-purpose bridges are flagged;
  B    one STRONG fact with a fitting case is a wave; a mixed list tells only the names on the niche; a hotel-only agency has a niche;
  C    "your <niche> clients" needs 2+ named clients or "we only serve"; career lines are weak facts;
  D    EVERY hand-written wording passes every check; names are masked; "email" never in a LinkedIn close; a stale draft can go;
  E    a lead the rules would not write is under Not written with its reason, and the Write button does not count it.
Run: .venv\\Scripts\\python tests\\metro\\test_metro_p13.py
"""
import json
import os
import re
import sys
import tempfile
from datetime import datetime, timezone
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


tmp = Path(tempfile.mkdtemp(prefix="metro-p13-"))
os.environ["METRO_ENV_FILE"] = str(tmp / "scratch.env")
os.environ["METRO_MAIL_LOOPS"] = "0"
eng = create_engine(f"sqlite:///{tmp / 'scratch.db'}", connect_args={"check_same_thread": False})
import db as app_db                             # noqa: E402
app_db.Base.metadata.create_all(eng)

from metro import caseid, case_results, chaincheck, chains as ch, claims, db as mdb, endings as en, named, writing as w   # noqa: E402

DAY = datetime(2026, 12, 1, 9, 0)
B = "https://itforce.ua/en/cases/"
SEO, PPC = "SEO search promotion", "PPC contextual advertising"


def case(cid, desc, sectors, services, results=(), slug=None, title=None):
    url = B + (slug or f"synthetic-{cid}/")
    return {"id": cid, "title": title or desc, "description": desc, "sectors": sectors, "industry_tags": [], "english_url": True,
            "service_tags": [{"seo": SEO, "ppc": PPC}[x] for x in services],
            "url": url, "results": case_results.annotate(url, list(results), set(services))}


# ═════════════ Part A 1: the number and the service it belongs to ═════════════
INS = case(14, "a car insurance seller", ["finance"], ["seo", "ppc"], slug="comprehensive-marketing-seo-ppc-for-an-insurance-company/",
           results=[{"label": "Conversions", "value": "+1171.40%"}, {"label": "Traffic (visits/month)", "value": "700"}])
UNK = case(901, "an online toy store", ["e-commerce"], ["seo", "ppc"], results=[{"label": "Growth in traffic", "value": "+64%"}])
ONE = case(902, "a law firm for IT companies", ["legal"], ["seo"], results=[{"label": "Organic traffic", "value": "+138%"}])
p_, s_ = caseid.case_sentence(INS, "ppc"), caseid.case_sentence(INS, "seo")
check("SEO and Google Ads" in p_ and "conversions from the ads grew about 13x" in p_, f"A1: the insurance page: both services, the number tied to the ads ({p_})")
check("SEO and Google Ads" in s_ and "13x" not in s_ and "%" not in s_, f"A1: ... and in an SEO message no number (the page ties it to the ads) ({s_})")
for svc in ("ppc", "seo", "both"):
    s_ = caseid.case_sentence(UNK, svc)
    check("SEO and Google Ads" in s_ and "%" not in s_, f"A1: a combined page that ties its number to nothing: both services, no number ({s_})")
s_ = caseid.case_sentence(ONE, "seo")
check("We ran SEO for a law firm" in s_ and "organic traffic grew 138%" in s_, f"A1: a one-service page keeps its number and its exact metric ({s_})")
check(caseid.sentence_issue(ONE, s_) is None, "A1: ... and passes the code check on the stored service")
check(caseid.sentence_issue(ONE, "We ran SEO for a law firm for IT companies; traffic grew 138%.") is not None, "A1: 'traffic' for organic traffic is caught")
check(caseid.sentence_issue(ONE, "We ran Google Ads for a law firm for IT companies; organic traffic grew 138%.") is not None, "A1: the other service is caught")
check(caseid.sentence_issue(UNK, "We ran SEO for an online toy store; organic traffic grew 64%.") is not None, "A1: one service for a combined page, with its number, is caught")
check(caseid.sentence_issue(UNK, caseid.case_sentence(UNK, "seo")) is None, "A1: the combined sentence written by code passes")


def rules_of(body, job="approach", channel="email", first="Gil", **kw):
    t = {"step": 2, "job": job, "channel": channel, "body": f"Hi {first},\n\n{body}\n\nArtem" if channel == "email" else f"Hi {first},\n\n{body}",
         "hook_ids": kw.pop("hook_ids", []), "segment": "agency", "case": kw.pop("case", None), "service": kw.pop("service", None)}
    return {f["rule"] for f in claims.check_message(t, {"segment": "agency", "sender": "Artem", **kw})}


HK = lambda fact, kind="clients_niche", path="website.client_logos": {"fact": fact, "kind": kind, "paths": [path]}      # noqa: E731
ASK = "Happy to scope one account you're stretched on, if you send it over."
TOY = HK("Their client logos include Northside Toys.")
r = rules_of(f"Saw Northside Toys among your clients.\n\nNorthside Toys is close to work we've done in online retail. {caseid.case_sentence(UNK, 'seo')}\n\n{ASK}",
             case=UNK, service="seo", niche="e-commerce", client_niches=["e-commerce"], hooks={1: TOY}, hook_ids=[1])
check("two_services" not in r and "case_claim" not in r, f"A1: a combined sentence in an SEO message is no second service ({sorted(r)})")

# ═════════════ Part A 2: the shared trait ═════════════
DEVEL = case(903, "a residential complex developer", ["real estate"], ["ppc"])
SCHOOL = case(904, "an English language school", ["education"], ["seo"])
SHOP = case(905, "an online cosmetics store", ["beauty", "e-commerce"], ["ppc"])
BOTTLE = case(906, "a glass bottle printing company in the Czech Republic", ["manufacturing"], ["ppc"])
CAFE = case(907, "a coffee shop chain in Australia", ["restaurants / hospitality"], ["seo"])
DENTAL = case(908, "a dental clinic", ["dental"], ["seo"])
FRIDGE = case(909, "a refrigerator repair service in Orange County, California", ["home services"], ["ppc"])
BADS = [("Isadora", "Their case studies include consumer brands such as Razor USA and The Honest Company.", "Saw Razor USA and The Honest Company in your case studies.",
         "Accounts like that are the kind we know.", DEVEL, "ppc", "real estate"),
        ("Jesse", "They publish an MxD website redesign case study.", "Saw your MxD website redesign case study.", "Accounts like that are the kind we know.", SCHOOL, "seo", "education"),
        ("Edwin", "Their client logos include Perfect Bar.", "Saw Perfect Bar among your clients.", "Accounts like that are the kind we know best.", SHOP, "ppc", "beauty"),
        ("Julio", "They publish a case study with a 71% increase in Meta ROAS.", "Saw your case study with 71% more Meta ROAS.", "B2B accounts like that are the kind we know.", BOTTLE, "ppc", "manufacturing"),
        ("Agatha", "Their client logos are brands at critical stages.", "Saw you work with brands at the start-up, growth and exit stages.", "Brands at those stages are where we've done this.", CAFE, "seo", "restaurants / hospitality"),
        ("Gil", "They publish a case study with 10.6% LinkedIn engagement.", "Saw your case study with 10.6% LinkedIn engagement.", "Clients like that are where we've done this.", DENTAL, "seo", "dental")]
for who, fact, opener, bridge, c, svc, niche in BADS:
    r = rules_of(f"{opener}\n\n{bridge} {caseid.case_sentence(c, svc)}\n\n{ASK}", first=who, case=c, service=svc, niche=niche, client_niches=[],
                 hooks={1: HK(fact, "case_study", "website.case_studies")}, hook_ids=[1])
    check("no_shared_trait" in r and "empty_bridge" in r, f"A2: {who}: the named client and '{c['description']}' share nothing ({sorted(r)})")
    check(named.shared(c, [HK(fact, "case_study", "website.case_studies")], svc) is None, f"A2: {who}: code finds no trait, so it writes no bridge and no case")
ROOFS = HK("Their client logos include trade businesses such as Sentry Roofing & Solar, Rebel Roofing and Alpine Tree Service.")
for bridge in ["This one comes from home services, the same field as your clients.", "This one comes from home services, the same field as Rebel Roofing."]:
    r = rules_of(f"Saw Sentry Roofing & Solar and Rebel Roofing among your clients.\n\n{bridge} {caseid.case_sentence(FRIDGE, 'ppc')}\n\n{ASK}",
                 first="Glen", case=FRIDGE, service="ppc", niche="home services", client_niches=["home services"], backed=caseid.backed([FRIDGE]), hooks={1: ROOFS}, hook_ids=[1])
    check(not ({"no_shared_trait", "empty_bridge", "case_bridge", "unbacked"} & r), f"A2: Glen's model passes: '{bridge}' ({sorted(r)})")
OYA = HK("They publish client work for Oya Beauty.", "case_study", "website.case_studies")
check(named.shared(SHOP, [OYA], "ppc")[1] == "beauty", "A2: Oya Beauty and a cosmetics store share beauty")
check(len(named.BRIDGES) >= 6, f"A2: {len(named.BRIDGES)} bridge wordings: rotated, one is in at most about 1 of 6 chains")
check(named.trait("fashion", case(910, "a pre-owned luxury watch buyer", ["fashion"], ["ppc"]), "Crocs") is None, "A2: a watch buyer is no peer of a shoe brand")
check(named.trait("finance", FRIDGE) is None, "A2: a repair service is never 'financial services', whatever tag its page has")

# the real-model trial (22 Dec): two false flags of these very checks
check(not named.EMPTY_BRIDGE.search("For accounts like those, when your team is full, we can be your behind-the-scenes Google Ads team."), "trial: Joe's offer sentence is no empty bridge")
check(named.clients_in(HK("Edwin says their team runs growth for brands like Nuun and Jinx across Meta, Google, TikTok, email/SMS, CRO and SEO.", "case_study", "website.case_studies"))
      and "SEO" not in [c["name"].strip(".") for c in named.clients_in(HK("Their team runs growth for brands like Nuun and Jinx across Meta, CRO and SEO.", "case_study", "website.case_studies"))],
      "trial: 'SEO' at a sentence's end is no client (it was masked, so Edwin's true case sentence was flagged)")

# the full rewrite on a copy (22 Dec): five flags that came from the code, not from the model
CO2 = case(990, "an online cosmetics store", ["beauty", "e-commerce"], ["seo", "ppc"])
SHORTENED = "Hi Bernie,\n\nThat's all from me on this. We've also done SEO for an online cosmetics store, not far from your online store work. If that work ever piles up, a reply here is enough.\n\nArtem"
got_close, by = ch.finish_close(SHORTENED, "email", first="Bernie", sender="Artem", variant=1, case=CO2, svc="seo", angle={}, niche="e-commerce", company="PPC Ninja", earlier_shapes=set())
check(by == "code" and "Google Ads and SEO for an online cosmetics store" in got_close, "A1: a close the model shortened to one service of a combined case goes back to the hand-written one")
VULCAN = HK("They work with industrial and B2B clients like Vulcan Materials alongside their consumer brands.", "case_study", "website.client_logos")
check("their_clients" not in rules_of("You work with industrial and B2B clients like Vulcan Materials alongside your consumer brands.", hooks={1: VULCAN}, hook_ids=[1], names=["Vulcan Materials"])
      and "their_clients" in rules_of("You work with industrial and B2B clients alongside your consumer brands.", hooks={1: VULCAN}, hook_ids=[1], names=["Vulcan Materials"]),
      "C1: 'industrial clients like <the client>' is told by the client it names; without the name it still needs 2+")
check(w.fix_marks("we can take that on as a SEO desk") == "we can take that on as an SEO desk", "'a SEO desk' -> 'an SEO desk'")
check(caseid.said_kind("restaurants / hospitality", "They led marketing for hotel brands. Hotel openings and renovations.") == "hotels"
      and caseid.said_kind("restaurants / hospitality", "Hotels like Arlo. Peter Piper Pizza.") == "restaurants / hospitality"
      and "a hotel account" in en.close(0, service="ppc", niche="hotels", company="Lotus"), "B3: a hotel-only agency is offered help with a hotel account, no restaurant")
_two = [{"step": 1, "job": "hook", "channel": "email", "subject": "x", "body": "Hi Daniel,\n\nWas looking at your dental case studies, including Crooked Oak Dental Associates.\n\nArtem", "mask": ["Crooked Oak Dental Associates"]},
        {"step": 2, "job": "approach", "channel": "email", "subject": None, "body": "Hi Daniel,\n\nFor Crooked Oak Dental Associates, the fitting example from our side is in dental care.\n\nArtem", "mask": ["Crooked Oak Dental Associates"]}]
check(not [f for f in w.lint_wave(_two, names=["Daniel"])["chain"] if f["rule"] == "repeat"], "D2: the bridge naming message 1's client again is no repeated wording")

PUB = case(991, "an Irish pub in Switzerland", ["restaurants / hospitality"], ["seo", "ppc"])
HOTEL = case(992, "a small hotel in Italy", ["restaurants / hospitality"], ["ppc"])
FIELD = "You've led marketing for hotel brands for nearly 30 years. We do Google Ads for clients in that field, and we can take that work on."
_kw = dict(job="hook", first="April", service="ppc", niche="restaurants / hospitality", said_kind="hotels", client_niches=["restaurants / hospitality"])
check("unbacked" in rules_of(FIELD, backed=caseid.backed([PUB]), **_kw) and "unbacked" not in rules_of(FIELD, backed=caseid.backed([PUB, HOTEL]), **_kw),
      "A: 'we do Google Ads for clients in that field' to a hotel agency needs a hotel case, a pub is none")
check(not ch.field_backed({"said_kind": "hotels", "backed": caseid.backed([PUB])}, "ppc") and ch.field_backed({"said_kind": "hotels", "backed": caseid.backed([HOTEL])}, "ppc")
      and not ch.field_backed({"said_kind": "hotels", "backed": caseid.backed([HOTEL])}, None), "A: ... and the prompt offers that sentence only when it is backed")

# ═════════════ Part B: strong facts, mixed lists, one niche ═════════════
for fact, kind, path, want in [
        ("Their client logos include Rebel Roofing.", "clients_niche", "website.client_logos", "client"),
        ("They publish a case study where leads grew 71%.", "case_study", "website.case_studies", "result"),
        ("Their careers page lists an open Google Ads Specialist role.", "hiring", "website.careers", "role"),
        ("Their CEO has over 14 years in digital marketing.", "founder_background", "person.summary", None),
        ("They publish case studies on their site.", "case_study", "website.case_studies", None),
        ("Their clients span medical, dental and wellness.", "clients_niche", "website.client_logos", None)]:
    check(named.strong_fact(HK(fact, kind, path), "ppc") == want, f"B1: strong = {want}: {fact}")
MIX = HK("Their client logos include Harbor Realty, Colorado Advanced Orthopedics, Kestrel and Rebel Roofing.")
told = named.told_fact(MIX, "medical")
check("Colorado Advanced Orthopedics" in told and "Realty" not in told and "Kestrel" not in told, f"B2: a mixed list tells only the names on the wave's niche ({told})")
check(named.name_niche("Kestrel") is None and named.name_niche("Harbor Realty") == "real estate", "B2: a name that says no industry has none (never a guess)")
check(named.only_serves([HK("They are a hotel-only marketing agency.", "services", "website.h1")]) == ["restaurants / hospitality"],
      "B3: 'a hotel-only marketing agency' gives the niche, with no logos on the site")

# ═════════════ Part C ═════════════
check(named.stated_niches([HK("They publish client work for Paws Veterinary Clinic.")], {}) == [], "C1: Grant: one client is not 'your veterinary clients'")
check(named.stated_niches([HK("Their client logos include Lakeside Credit Union.")], {}) == [], "C1: Steve: one credit union is not 'financial services clients'")
check("fitness" not in named.stated_niches([HK("Their case studies feature sports organizations such as Diamond Baseball Holdings and Clemson Football.")], {}), "C1: ball clubs are not fitness")
WELL = HK("Their published case studies are almost all wellness and health practices: naturopathic medicine, mental health therapy, physical therapy, yoga.", "case_study", "website.case_studies")
sn = named.stated_niches([WELL], {})
check(bool({"medical", "wellness"} & set(sn)) and "fitness" not in sn, f"C1: Carly's practices are healthcare, so our clinic cases fit ({sn})")
check(named.stated_niches([HK("Their client logos include Midtown Dental and Aurora Family Dentistry.")], {}) == ["dental"], "C1: two named dentists are a niche")
check(named.stated_niches([HK("They publish client work for Allied Public Adjusters.")], {"client_logos": ["Insurance allied public adjusters"], "case_studies": ["Healthcare ppc marketing case study"]}) == []
      and named.stated_niches([HK("Their client logos include LPL Financial.")], {"client_logos": ["Lpl-financial"]}) == [],
      "C1 (the trial: Aaron, Joe): one client written two ways, or a case title with no name, is not a second client")
for who, fact, kind in [
        ("Grant", "Grant has been CEO of Digital Position since 2023.03 and lists Pay Per Click (PPC) and Google Analytics among their skills.", "founder_background"),
        ("David", "They lead ATAK's technical direction and partnership strategy.", "founder_background"),
        ("Frank", "Frank has over 14 years of digital marketing experience and has built strategies for 175+ clients.", "founder_background"),
        ("Michael", "Their focus is connecting brand strategy to real business outcomes and long-term client retention.", "founder_background"),
        ("Bob", "They describe a team of experts only, where every member is a battle-ready professional.", "team_size")]:
    check(claims.is_weak_fact(HK(fact, kind, "person.summary")) and bool(ch.no_bridge_reason(HK(fact, kind, "person.summary"), "agency")), f"C2: {who}'s bio is a weak fact, not used")
for fact in ["Tim describes themself as a pilot who runs the digital marketing agency for flight schools.",
             "Their principal is a nearly 30-year hotel marketing veteran who has led marketing strategies across dozens of hotel brands."]:
    check(not claims.is_weak_fact(HK(fact, "founder_background", "person.summary")), f"C2: a background in the clients' own field stays: {fact[:60]}")

# ═════════════ Part D 2-3 ═════════════
NAMES = named.name_forms("215 Marketing") + named.name_forms("i5 Web Works") + ["The Honest Company", "Texas Mattress Makers"]
m = named.mask("215 has room, i5 too; The Honest Company and Texas Mattress Makers are clients.", NAMES)
check("215" not in m and "i5" not in m and "Honest" not in m and "Texas" not in m, f"D2: company and client names are masked ({m})")
t = {"step": 1, "job": "hook", "channel": "email", "subject": None, "hook_ids": [], "mask": NAMES,
     "body": "Hi Sam,\n\nSaw that 215 Marketing works with law firms.\n\nExtra SEO hands for 215 are here, and i5 knows it.\n\nArtem"}
r = {f["rule"] for f in chaincheck.check_touch(t, lead_first="Sam", hooks={}, used_elsewhere=set(), segment="agency", allowed_numbers=set(), own_names=NAMES)}
r |= {f["rule"] for f in w.lint_message(t)}
check(not ({"number", "lowercase_i"} & r), f"D2: '215' is no unknown number and 'i5' no lowercase i ({sorted(r)})")
li = [en.close(i, service="seo", niche=None, company="Acme", case_words=x, channel="linkedin") for i in range(len(en.CLOSES)) for x in (None, "a dental clinic")]
check(not any(re.search(r"\bemail\b", x) for x in li), "D3: no LinkedIn close says 'email'")
check("last email" in en.close(4, service="seo", niche=None, company="Acme", channel="email"), "D3: the email close still says 'my last email'")

# ═════════════ the campaign (for D 1, D 4, E and the one-fact wave) ═════════════
mdb.set_engine(eng)
mdb.MetroBase.metadata.create_all(eng)
from metro.router import router                # noqa: E402
app = FastAPI()
app.include_router(router)
api = TestClient(app)
S = lambda: Session(mdb.get_engine())           # noqa: E731
SCAN = {"ok": True, "version": 2, "services": ["SEO", "PPC", "Google Ads"], "industries": [], "niches": {}, "title": "x", "client_logos": [], "case_studies": []}


def lead(s, camp, company, first, facts, **kw):
    n = s.query(mdb.MetroLead).count() + 1
    c = mdb.MetroCompany(name=company, name_key=company.lower(), domain=f"co{n}.example", website_scan_json=json.dumps(SCAN), website_scan_at=DAY)
    s.add(c)
    s.flush()
    base = dict(status="new", persona_score=70, persona_verdict="keep", fit_score=70, email=f"p{n}@co{n}.example", email_status="domain_ok", email_type="business")
    x = mdb.MetroLead(campaign_id=camp, company_id=c.id, full_name=f"{first} Test{n}", first_name=first, last_name=f"Test{n}", title="Founder", company_name=company,
                      source_file="t.csv", profile_url=f"https://www.linkedin.com/in/p13-{n}", **{**base, **kw})
    s.add(x)
    s.flush()
    for fact, kind, path in facts:
        s.add(mdb.MetroHook(company_id=c.id, fact=fact, kind=kind, source_field=path, seen_at=DAY, scope="company", campaign_id=camp,
                            evidence_json=json.dumps([{"id": "E1", "path": path, "value": "x", "at": "2026-12-01"}])))
    s.flush()
    return x.id


LOGO, CASES = "website.client_logos", "website.case_studies"
DENT2 = [("Their client logos include Midtown Dental and Aurora Family Dentistry.", "clients_niche", LOGO),
         ("They publish client work for Orchard Dental Care.", "case_study", CASES),
         ("They publish client work for Harbor Smiles.", "case_study", CASES)]
with S() as s:
    camp = mdb.MetroCampaign(name="Agency P13", type="agency", status="active", brief_json="{}")
    s.add(camp)
    s.flush()
    CID = camp.id
    for slug, desc, tags, svc in [("a/", "SEO for a dental clinic", "Medicine", SEO), ("b/", "SEO for a second dental clinic in Toronto", "Medicine", SEO),
                                  ("c/", "SEO for a dental laboratory", "Medicine", SEO), ("d/", "Google Ads for a dental clinic in Austin", "Medicine", PPC)]:
        s.add(mdb.MetroCaseLink(url=B + slug, title=desc, description=desc.split(" for ")[1], industry_tags=tags, service_tags=svc, country="USA",
                                sectors="dental"))
    one = lead(s, CID, "Onefact Agency", "Una", [("Their client logos include Midtown Dental.", "clients_niche", LOGO)])
    far = lead(s, CID, "Farcase Agency", "Fay", [("Their client logos include Harbor Realty.", "clients_niche", LOGO)])
    bio = lead(s, CID, "Bio Agency", "Bo", [("Their CEO has over 14 years of digital marketing experience and lists SEO among their skills.", "founder_background", "person.summary")])
    two = lead(s, CID, "Full Agency", "Tia", DENT2)
    non = lead(s, CID, "Nohooks Agency", "Nia", [])
    old = lead(s, CID, "Stale Agency", "Ola", DENT2[:1], email_status="catch_all")
    for i in range(1, 5):
        s.add(mdb.MetroTouch(lead_id=old, cycle=1, step=i, channel="email", day=i, subject="x", body=f"Hi Ola,\n\nOld message {i}.\n\nArtem", status="draft", checks_passed=True))
    s.get(mdb.MetroLead, old).chain_json = json.dumps({"plan": {"version": 3, "shape": "email"}})
    s.get(mdb.MetroLead, old).chain_written_at = DAY
    s.commit()

CTX = {}
real_build = ch.build_prompt


def grab(s, l, c, ctx, *a, **k):
    CTX["now"] = ctx
    return real_build(s, l, c, ctx, *a, **k)


ch.build_prompt = grab


def stand_in(prompt, **kw):
    """The plain answer a model gives: the fact, the offer line and the ask the plan chose, in their own words, nothing else."""
    ctx = CTX["now"]
    v, first, out = ctx["variants"], ctx["first"], []
    for st in ctx["plan"]["steps"]:
        j, li_ = st["job"], st["channel"] == "linkedin"
        if j in ("intro", "pointer"):
            continue
        h = ctx["fact_for"].get(j)
        svc = (ctx.get("svc_for") or {}).get(j)
        cs = [c["name"] for c in named.clients_in(ch._hd(h))] if h is not None else []
        lead_ = f"Saw {cs[0]} on your client list." if cs else "Saw your client list."
        ask = w.offer_hint(v.get("ask", 0))
        if j in ("li_hook", "hook"):
            cap = w.CAPACITY[v.get("capacity" if li_ else "capacity_email", 0)]
            paras = [lead_, f"{cap[:1].upper() + cap[1:]}, we can be {w.role_words(svc, v.get('offer' if li_ else 'offer_email', 0))}."]
        elif j == "approach":
            paras = [lead_, ask[:1].upper() + ask[1:] + "."]
        else:
            paras = ["Shall we talk?"]                     # no close: code writes the hand-written one
        text = f"Hi {first},\n\n" + "\n\n".join(paras)
        out.append({"job": j, "subject": "x" if not li_ else None, "body": text if li_ else text + "\n\nArtem"})
    return json.dumps({"angle_check": {"verdict": "ok", "note": "none"}, "touches": out})


def write(lid):
    with S() as s:
        r = ch.write_chain(s, s.get(mdb.MetroLead, lid), s.get(mdb.MetroCampaign, CID), ask=stand_in)
        s.commit()
        return r, ch.chain_view(s, s.get(mdb.MetroLead, lid))


# ── E: before anything is written
summ = api.get(f"/metro/campaigns/{CID}/chains/summary").json()
rows = {x["id"]: x for x in api.get(f"/metro/campaigns/{CID}/chains/review").json()["leads"]}
check(rows[far]["label"] == "not written: 1 usable fact, no fitting case" and rows[far]["chip"] == "not_written", f"E: the row says why ({rows[far]['label']})")
check(rows[bio]["label"] == "not written: 0 usable facts", f"E: a career line is no usable fact ({rows[bio]['label']})")
check("Write hooks first" in rows[non]["label"], f"E: no facts read yet says so ({rows[non]['label']})")
check(rows[one]["state"] == rows[two]["state"] == "ready", "E: one strong fact with a fitting case is ready to write, and so is a lead with three")
check(summ["to_write"] == 2 and summ["too_few"] == 3 and summ["ready"] == 2, f"E: the Write button counts only the 2 it will write ({summ['to_write']} to write, {summ['too_few']} not)")
check(summ["chips"]["not_written"] == 5, f"E: they are all under Not written ({summ['chips']})")

# ── B 1: the one-fact wave
r, v = write(one)
by = {t["job"]: t for t in v["touches"]}
check(r["written"] and list(by) == ["hook", "approach", "value"], f"B1: Una's one strong fact gives a wave of 3 ({r.get('reason')})")
check("Midtown Dental" in by["hook"]["text"] and by["hook"]["case"] is None, "B1: message 1 = the fact")
ap = by["approach"]["text"]
paras = w.split_email(ap)
check(by["approach"]["case"] and "Midtown Dental" in paras[0] and "dental care" in paras[0].lower() and "We ran" in paras[0], f"B1: message 2 opens on the case's relevance: bridge, then the case ({paras[0]})")
check(sum(claims.is_cta(x) for p in paras for x in w.split_sentences(p)) == 1 and "Saw" not in ap, f"B1: one ask, and the first fact is not told again ({paras})")
check(v["status"]["state"] == "written", f"B1: it passes every check ({[(t['step'], [f['text'] for f in t['checks']]) for t in v['touches'] if t['checks']]} {v['notes'].get('chain_flags')})")
for lid, why in ((far, "no fitting case"), (bio, "0")):
    r, v = write(lid)
    check(not r["written"] and r["too_few"] and not v["touches"], f"B1: not written ({r['reason'][:110]})")

# ── D 4: the stale draft no button reached
st = rows[old]
check(st["chip"] == "flagged" and "Rewrite flagged removes it" in st["label"], f"D4: a pre-P6 draft of a lead with no channel is under Flagged ({st['label']})")
check(summ["flagged_rewrite"] == 1, "D4: 'Rewrite flagged' counts it")
with S() as s:
    from metro import routes_p3
    check(routes_p3.flagged_ids(s, CID) == [old], "D4: ... and its click takes it")
out = ch.start_chains_run(CID, [old], ask=stand_in, background=False)
with S() as s:
    left = s.query(mdb.MetroTouch).filter(mdb.MetroTouch.lead_id == old, mdb.MetroTouch.status != "cancelled").count()
    check(out["started"] and left == 0 and ch.chain_status(s, s.get(mdb.MetroLead, old))["state"] == "waiting", f"D4: the old draft is gone and the lead waits for a channel ({left} left)")
with S() as s:
    s.add(mdb.MetroTouch(lead_id=old, cycle=1, step=1, channel="email", day=1, subject="x", body="Hi Ola,\n\nMine.\n\nArtem", status="draft", checks_passed=False, edited_at=DAY))
    s.get(mdb.MetroLead, old).chain_json = json.dumps({"plan": {"version": 3, "shape": "email"}})
    s.commit()
    r = ch.write_chain(s, s.get(mdb.MetroLead, old), s.get(mdb.MetroCampaign, CID), ask=stand_in)
    check(s.query(mdb.MetroTouch).filter(mdb.MetroTouch.lead_id == old).count() == 1, "D4: a draft Oleh edited is never removed")

# ═════════════ Part D 1: EVERY hand-written wording through EVERY check ═════════════
# whole waves written by write_chain with the plain stand-in: variant i of every pool at once, on both channels, for names that broke
# checks before; each wave is checked by everything a real one is (chaincheck, lint_wave, claims.check_chain).
POOL = {"intro": len(w.INTRO_AGENCY), "ending": len(en.ENDINGS), "close": max(len(en.CLOSES), len(en.CLOSES_CASE)), "offer": len(w.OFFER_LINES),
        "ask": len(w.OFFER_HINTS), "bridge": len(named.BRIDGES), "capacity": len(w.CAPACITY), "subject_hook": len(w.SUBJECTS_HOOK), "subject_close": len(w.SUBJECTS_CLOSE)}
N = max(POOL.values())
real_choose = ch.choose_variants
FORCE = {"i": 0}


def forced(s, lead_, segment, p, seed, *, fact_for=None):
    v, i = real_choose(s, lead_, segment, p, seed, fact_for=fact_for), FORCE["i"]
    v.update(intro=i % POOL["intro"], ending=i % POOL["ending"], ending_email=(i + 1) % POOL["ending"], close_li=i % N, close_email=(i + 1) % N, offer=i % N,
             offer_email=(i + 1) % N, ask=i % N, bridge=i % POOL["bridge"], capacity=i % N, capacity_email=(i + 1) % N, subject_hook=i % N, subject_close=i % N)
    return v


ch.choose_variants = forced
seen, dirty = {}, []
FACTSETS = {"dental": DENT2, "one": DENT2[:1][:0] + [("Their client logos include Midtown Dental.", "clients_niche", LOGO)],
            "plain": [("Their client logos include Kestrel and Bluefin.", "clients_niche", LOGO), ("They publish client work for Tamarack.", "case_study", CASES),
                      ("They publish client work for Quillmore.", "case_study", CASES)]}
for name in ("215 Marketing", "i5 Web Works", "PPC Ninja"):
    for kind, facts in FACTSETS.items():
        for conn in (False, True):
            if kind == "one" and conn:
                continue
            with S() as s:
                lid = lead(s, CID, name, "Sam", facts, **({"invite_status": "connected"} if conn else {}))
                s.commit()
            for i in range(N):
                FORCE["i"] = i
                r, v = write(lid)
                if not r["written"]:
                    dirty.append((name, kind, conn, i, "not written: " + str(r.get("reason"))))
                    continue
                for t in v["touches"]:
                    seen.setdefault(t["job"], set()).add(t["text"])
                    dirty += [(name, kind, conn, i, t["job"], f["rule"], f["text"][:150]) for f in t["checks"]]
                dirty += [(name, kind, conn, i, "chain", f["rule"], f["text"][:150]) for f in v["notes"].get("chain_flags") or []]
            with S() as s:                       # one company name, one lead at a time: the next one is no colleague
                s.get(mdb.MetroLead, lid).status = "removed"
                s.commit()
for x in list(dict.fromkeys((d[4], d[5], d[6]) if len(d) > 5 else d for d in dirty))[:25]:
    print("   dirty:", x)
check(not dirty, f"D1: every hand-written wording passes every check ({len(dirty)} flags over {sum(len(x) for x in seen.values())} different messages)")
alltext = "\n".join(t for x in seen.values() for t in x)
for pool, words in (("closes", [c.split(".")[0] for c in en.CLOSES if "{" not in c.split(".")[0]]), ("endings", [e.split(".")[0] for e in en.ENDINGS if "{" not in e.split(".")[0]]),
                    ("asks", [a[:30] for a in w.OFFER_HINTS]), ("capacity", [c[:30] for c in w.CAPACITY])):
    miss = [x for x in words if x.lower() not in alltext.lower()]
    check(not miss, f"D1: every one of the {pool} was in a checked message ({miss})")
used = [i for i, b in enumerate(named.BRIDGES) if re.search(re.escape(b.split("{")[1].split("}")[1].strip(" .,'")[:18]) if "}" in b else b, alltext)]
check(len(used) == len(named.BRIDGES), f"D1: every bridge wording was in a checked message ({used})")
check(not any("done quietly" in x for x in w.SUBJECTS_HOOK + w.SUBJECTS_CLOSE), "D1: '... , done quietly' is gone from the subjects")
bridge_bad = []
for word in sorted(set(named.TRAIT.values()) | {x for _g, x in named.SHARED_WORD}):
    for cl in ("Rebel Roofing", "Harbor Smiles", "those clients"):
        for i in range(len(named.BRIDGES)):
            b = named.bridge(named.bridge_index(i, cl == "those clients"), cl, word)
            fl = [f["rule"] for f in claims.phrase_hits(b)] + (["not a bridge"] if not named.is_bridge(b) else []) + (["empty"] if named.EMPTY_BRIDGE.search(b) else [])
            if fl:
                bridge_bad.append((b, fl))
check(not bridge_bad, f"D1: every bridge with every trait word is clean ({bridge_bad[:4]})")

check(ch.CHECKS_VERSION == 7, "the checks version is 7: every stored chain is checked again once at the next start")
print()
print("ALL PASSED" if bad == 0 else f"{bad} FAILED")
sys.exit(1 if bad else 0)
