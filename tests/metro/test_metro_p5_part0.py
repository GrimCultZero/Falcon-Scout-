# -*- coding: utf-8 -*-
"""Metro P5 Part 0 (METRO_TASK.md, 1 Dec 2026): two small fixes from the P4d questions, accepted by Oleh on 1 Dec.

Pinned:
  1. a hook that is not about the agency's clients or work is not a usable fact: directory / review-site profiles, street addresses
     and office locations, awards, follower counts. Dropped at the hook stage (kept in the lead's notes with the reason, never
     stored as a hook to write from); a hook stored before the rule is never recited and the panel says why. Brian Dordevic's two
     examples ("showcase ... Upwork, UpCity, Clutch and Dribbble", "a Chicago studio on N Michigan Ave") are dropped; facts about
     clients and work stay.
  2. a second case for the agency Email 3 (and the email wave's own case after LinkedIn) must be CLOSE to the client niche: the
     niche's main tag, the same kind of client, a service we pitch. FIREBELLY (food and beverage brands) does not get "an Irish pub in
     Switzerland", Brian (law firms) does not get "Online service for masters search": Email 3 falls back to the short follow-up on
     the next unused fact. Brad's refrigerator repair case (home services) is kept.
A SCRATCH database, case pages copied from the real list (titles and tags), SYNTHETIC companies and people; no network, no model.
Run: python tests/metro/test_metro_p5_part0.py
"""
import json
import os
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


tmp = Path(tempfile.mkdtemp(prefix="metro-p5-0-"))
os.environ["METRO_ENV_FILE"] = str(tmp / "scratch.env")
eng = create_engine(f"sqlite:///{tmp / 'scratch.db'}", connect_args={"check_same_thread": False})
import db as app_db                             # noqa: E402
app_db.Base.metadata.create_all(eng)

from metro import cases                        # noqa: E402
from metro import chains as ch                 # noqa: E402
from metro import db as mdb                    # noqa: E402
from metro import hooks as hk                  # noqa: E402

mdb.set_engine(eng)
S = lambda: Session(mdb.get_engine())           # noqa: E731
DAY = datetime(2026, 12, 1, 12, 0, 0)

# ═════════════ 1. hooks that are not about clients or work ═════════════
BRIAN_DIR = "They showcase their work through Upwork, UpCity, Clutch and Dribbble profiles."
BRIAN_ADDR = "They design from a Chicago studio on N Michigan Ave and work with accounting firms across the country through a remote process."
for fact, kind, what in [
        (BRIAN_DIR, "partner_badge", "directory"),
        (BRIAN_ADDR, "geography", "street address"),
        ("They are based in downtown Raleigh, North Carolina, on Fayetteville St.", "geography", "street address"),
        ("Their office is at 233 S Wacker Dr, Suite 8400.", "geography", "street address"),
        ("They are based in Indianapolis, Indiana.", "geography", "office location"),
        ("They have offices in Providence, Boston and New York.", "geography", "office location"),
        ("They are headquartered in Carlsbad, CA with a hybrid-remote team across the US.", "geography", "office location"),
        ("Koby Luedtke is based in Greater Milwaukee.", "geography", "office location"),
        ("They are an Edison Award winner for an AI software solution, recognized alongside Cisco and Dow.", "public_voice", "award"),
        ("They describe their agency as award-winning.", "services", "award"),
        ("Brad has built a LinkedIn following of 8080 people.", "public_voice", "follower count"),
        ("Duncan has been featured in Forbes and Ad Age, and has 7198 followers.", "public_voice", "follower count"),
        ("They have 11249 LinkedIn followers.", "public_voice", "follower count"),
        ("They carry HubSpot Platinum Partner and Google Partner badges and are listed on Clutch.", "partner_badge", "directory")]:
    why = hk.not_about_work(fact, kind)
    check(bool(why) and why.startswith(hk.NOT_WORK_PREFIX) and what in why, f"dropped ({what}): {fact[:70]} -> {why}")

for fact, kind in [
        ("Their listed industries include moving companies, HVAC, plumbing, roofing, solar companies, portable storage and self storage.", "clients_niche"),
        ("Legal is the niche they name most often, and they have dedicated pages for law firm and personal injury lawyer websites.", "clients_niche"),
        ("They started in Lancaster, PA and serve businesses across the US and Canada.", "geography"),
        ("They are based in Irvine, California and serve healthcare clients coast to coast across the U.S.", "geography"),
        ("They are a Google Partner agency based in Houston.", "partner_badge"),
        ("They carry Google Partner, HubSpot Partner and Meta Business Partner badges.", "partner_badge"),
        ("Their case studies include moving clients such as Cordmoving, Chicagomover and Ahmed moving.", "case_study"),
        ("Their client list includes hotels such as The Marmara Park Avenue Hotel and Hotel ZaZa.", "clients_niche"),
        ("Eric Ritter hosts The Search Bar Podcast on legal marketing growth.", "public_voice"),
        ("They have been delivering digital marketing since 2008.", "agency_age")]:
    check(hk.not_about_work(fact, kind) is None, f"kept (about clients or work): {fact[:80]}")

# verify_hook refuses them with the reason (both the segment path and the content-only path)
ev = {"E1": {"id": "E1", "path": "website.profiles", "value": "Upwork, UpCity, Clutch, Dribbble", "at": "2026-11-25"},
      "E2": {"id": "E2", "path": "website.address", "value": "N Michigan Ave, Chicago; accounting firms", "at": "2026-11-25"},
      "E3": {"id": "E3", "path": "website.industries", "value": "law firms, dentists", "at": "2026-11-25"}}
ok, why = hk.verify_hook({"fact": BRIAN_DIR, "evidence": ["E1"], "kind": "partner_badge"}, ev, [], "agency")
check(not ok and "directory" in why, f"verify_hook drops Brian's directory hook ({why})")
ok, why = hk.verify_hook({"fact": BRIAN_ADDR, "evidence": ["E2"], "kind": "geography"}, ev, [], "agency")
check(not ok and "street address" in why, f"verify_hook drops Brian's studio address hook ({why})")
ok, why = hk.verify_hook({"fact": BRIAN_ADDR, "evidence": ["E2"], "kind": "geography"}, ev)
check(not ok and "street address" in why, "the content-only path (no segment) drops it too")
ok, why = hk.verify_hook({"fact": "Their clients are mostly law firms and dentists.", "evidence": ["E3"], "kind": "clients_niche"}, ev, [], "agency")
check(ok, f"a clients hook still passes ({why})")
check("street address or office" in hk.PROMPT and "no awards" in hk.PROMPT, "the hook prompt asks for client / work facts only")

# write_company_hooks: the two are not stored; the lead's notes keep them with the reason
SCAN = {"ok": True, "version": 2, "domain": "alpha.example", "services": ["Web Design", "SEO", "PPC"], "industries": ["Law firms", "Dentists"],
        "niches": {"legal": 9}, "title": "Alpha", "h1": "Websites for law firms",
        "case_studies": ["A law firm website"], "partners": ["Clutch"]}
with S() as s:
    camp = mdb.MetroCampaign(name="Agency P5-0", type="agency", status="active", brief_json="{}")
    s.add(camp)
    s.flush()
    co = mdb.MetroCompany(name="Alpha Efficiency", name_key="alpha efficiency", domain="alpha.example",
                          website_scan_json=json.dumps(SCAN), website_scan_at=DAY)
    s.add(co)
    s.flush()
    br = mdb.MetroLead(campaign_id=camp.id, company_id=co.id, full_name="Brian Test", first_name="Brian", title="Founder",
                       company_name=co.name, status="new", persona_score=70, persona_verdict="keep", fit_score=70, source_file="t.csv",
                       created_at=DAY, invite_status="connected", email="brian@alpha.example", email_status="domain_ok", email_type="business")
    s.add(br)
    s.commit()
    CAMP, BR, CO = camp.id, br.id, co.id
    items = hk.build_evidence(s, br, co, camp)
    eids = [e["id"] for e in items if e["id"].startswith("E")]


def hooks_answer(prompt, **kw):
    e = eids[0]
    return json.dumps({"company_hooks": [
        {"fact": BRIAN_DIR, "evidence": [e], "kind": "partner_badge"},
        {"fact": BRIAN_ADDR, "evidence": [e], "kind": "geography"},
        {"fact": "Their clients are mostly law firms, and their pages are built around them.", "evidence": [e], "kind": "clients_niche"}],
        "people": {}, "angle": "law-firm websites, PPC a single line", "case_tag": None})


with S() as s:
    r = hk.write_company_hooks(s, s.get(mdb.MetroCompany, CO), [s.get(mdb.MetroLead, BR)], s.get(mdb.MetroCampaign, CAMP), ask=hooks_answer)
    stored = [h.fact for h in s.query(mdb.MetroHook).filter(mdb.MetroHook.company_id == CO).all()]
    notes = json.loads(s.get(mdb.MetroLead, BR).score_notes_json)
check(stored == ["Their clients are mostly law firms, and their pages are built around them."], f"only the clients hook is stored ({stored})")
dropped = {d["fact"]: d["why"] for d in notes.get("hooks_dropped") or []}
check(BRIAN_DIR in dropped and "directory" in dropped[BRIAN_DIR] and BRIAN_ADDR in dropped and "street address" in dropped[BRIAN_ADDR],
      "both are kept in the lead's notes WITH the reason (hooks_dropped)")
check(len(r["rejected"]) == 2, "the run result lists them as thrown away by the checks")

# a hook stored BEFORE the rule: never recited, the panel says why
with S() as s:
    for fact, kind in [(BRIAN_DIR, "partner_badge"), (BRIAN_ADDR, "geography")]:
        s.add(mdb.MetroHook(company_id=CO, fact=fact, kind=kind, source_field="website.partners", seen_at=DAY, scope="company", campaign_id=CAMP))
    s.commit()
    hs = hk.hooks_query(s, s.get(mdb.MetroLead, BR)).all()
    usable = [h.fact for h in ch.usable_facts(hs)]
    view = {h["fact"]: h for h in hk.hooks_for(s, BR)}
check(BRIAN_DIR not in usable and BRIAN_ADDR not in usable and len(usable) <= 1, f"old stored hooks of that sort are not usable facts ({usable})")
check(view[BRIAN_DIR]["not_usable"] and "directory" in view[BRIAN_DIR]["not_usable"] and view[stored[0]]["not_usable"] is None,
      "hooks_for marks them not_usable with the reason (the panel strikes them through)")

# ═════════════ 2. a second case must be CLOSE ═════════════
REAL_CASES = [  # id, title, industry tags, service tags, country (from itforce.ua/en/cases, as imported)
    (11, "Google Ads Optimization for a Refrigeration Equipment Repair website", "Household services, Industry / Equipment, Local business", "PPC contextual advertising", "USA"),
    (29, "SEO promotion for a company providing legal services for IT", "B2B, Legal services, Online services, SEO search promotion", None, "Ukraine"),
    (30, "Google Ads for a Household Refrigerator Repair Service", "Household services, Local business", "PPC contextual advertising", "USA"),
    (56, "Comprehensive promotion of an Irish pub in Switzerland from scratch", "Alcohol-related topics, Local business, SEO search promotion", "PPC contextual advertising, Targeted Advertising", "Switzerland"),
    (74, "SEO for a coffee shop chain in Australia", "Coffee accessories / Establishments, SEO search promotion", None, "Australia"),
    (81, 'SEO for a website subject to "Online service for masters search"', "Household services, Online services, SEO search promotion", None, "Ukraine"),
    (88, "51% increase in sales with Facebook and Instagram targeted advertising", "Alcohol-related topics", "Targeted Advertising", "Ukraine"),
]
with S() as s:
    for cid, title, tags, svc, country in REAL_CASES:
        s.add(mdb.MetroCaseLink(id=cid, url=f"https://itforce.ua/en/cases/c{cid}/", title=title, industry_tags=tags, service_tags=svc, country=country,
                                # P8 Part A: 11 and 30 are the same client (fridgefix.us), one identity; Part F: 81 is excluded
                                client_domain="fridgefix.us" if cid in (11, 30) else None,
                                excluded_at=DAY if cid == 81 else None, excluded_reason="poor translation, weak visuals" if cid == 81 else None))
    s.commit()
    byid = {c.id: cases.case_dict(c) for c in s.query(mdb.MetroCaseLink).all()}

ok, why = cases.close_case(byid[56], "food & beverage", {"seo"})
check(not ok and "brands" in why, f"FIREBELLY (food and beverage brands): the Irish pub is FAR ({why})")
ok, why = cases.close_case(byid[81], "legal", {"ppc", "seo"})
check(not ok and "Legal services" in why, f"Brian (law firms): 'Online service for masters search' is FAR ({why})")
ok, why = cases.close_case(byid[30], "legal", {"ppc", "seo"})
check(not ok, "Brian: the refrigerator repair case is far from law firms too")
ok, why = cases.close_case(byid[11], "home services", {"ppc", "seo"})
check(ok, f"Brad (home services): the refrigeration equipment repair case is CLOSE ({why or 'close'})")
check(cases.close_case(byid[30], "home services", {"ppc"})[0], "Brad: the household refrigerator repair case is close")
check(not cases.close_case(byid[81], "home services", {"ppc", "seo"})[0], "an online service is not the same kind of client as home-service businesses")
check(not cases.close_case(byid[88], "food & beverage", {"ppc", "seo"})[0], "a social-ads case is not PPC / SEO work")
check(not cases.close_case(byid[11], None, None)[0], "no client niche: nothing is close")

# the waves: Brad keeps Email 3's second case; FIREBELLY and Brian fall back to the short follow-up on the next unused fact
FACTS = {
    "home services": [("Their client logos include moving companies, HVAC, plumbing and roofing firms.", "clients_niche", "website.client_logos"),
                      ("Their case studies include moving clients such as two Chicago movers.", "case_study", "website.case_studies"),
                      ("They carry Google Partner and Meta Business Partner badges.", "partner_badge", "website.partners"),
                      ("They have been delivering digital marketing since 2008.", "agency_age", "website.founded_year")],
    "food & beverage": [("Their clients are mainly food and beverage brands, and their site also mentions e-commerce.", "clients_niche", "website.niches"),
                        ("They publish case studies for food and beverage brands including a granola and a spirits brand.", "case_study", "website.case_studies"),
                        ("Their services include Retail Media, which focuses on driving product sales for consumer brands.", "services", "website.services"),
                        ("They run Google ads themselves, with 25 ads found.", "runs_ads", "ads.count")],
    # P8 Part G 2/3/7: client facts only ("the niche they name most often" is Metro's counting; a menu is not a client)
    "legal": [("Their client logos are mostly law firms.", "clients_niche", "website.client_logos"),
              ("Their case studies include websites for two personal injury law firms.", "case_study", "website.case_studies"),
              ("Their service list is built around niche website pages for law firms and dentists, with PPC as a single line.", "services", "website.services"),
              ("They are running Google ads themselves, with 65 ads in the Ads Transparency Center.", "runs_ads", "ads.count"),
              ("Brian lists SEO, Google Adwords and SEM among their own skills.", "founder_background", "person.skills")],
}
SCANS = {
    "home services": {"services": ["Web Design", "Social Media", "Branding", "Content"], "industries": ["Moving", "HVAC", "Plumbing"], "niches": {"home services": 9}},
    "food & beverage": {"services": ["Social Media", "Paid Social", "Content", "Influencers", "Retail Media"], "industries": ["Food and beverage brands"], "niches": {"food & beverage": 9}},
    "legal": {"services": ["Web Design", "SEO", "PPC", "Branding"], "industries": ["Law firms", "Dentists", "Plumbers"], "niches": {"legal": 9, "home services": 4}},
}
with S() as s:
    def mk(name, niche, **kw):
        c = mdb.MetroCompany(name=name, name_key=name.lower(), domain=f"{name.lower()}.example",
                             website_scan_json=json.dumps(dict(ok=True, version=2, domain=f"{name.lower()}.example", title=name, **SCANS[niche])),
                             website_scan_at=DAY)
        s.add(c)
        s.flush()
        for fact, kind, path in FACTS[niche]:
            s.add(mdb.MetroHook(company_id=c.id, fact=fact, kind=kind, source_field=path, seen_at=DAY, scope="company", campaign_id=CAMP,
                                evidence_json=json.dumps([{"id": "E1", "path": path, "value": "x", "at": "2026-11-30"}])))
        l = mdb.MetroLead(campaign_id=CAMP, company_id=c.id, full_name=f"{name} Lead", first_name=name, title="Founder", company_name=name,
                          status="new", persona_score=70, persona_verdict="keep", fit_score=70, source_file="t.csv", created_at=DAY,
                          email=f"x@{name.lower()}.example", email_status="domain_ok", email_type="business", **kw)
        s.add(l)
        s.flush()
        return l.id
    BRAD, FIRE, BRIAN = mk("Netconnect", "home services"), mk("Firebelly", "food & beverage"), mk("Alphaeff", "legal", invite_status="connected")
    s.commit()


def ctx_of(lid):
    with S() as s:
        c = ch.wave_context(s, s.get(mdb.MetroLead, lid), s.get(mdb.MetroCampaign, CAMP))
        steps = {x["job"]: x["step"] for x in c["plan"]["steps"]}
        out = {j: (c["case_for"].get(st) or {}).get("id") for j, st in steps.items()}
        out["value"] = out.get("value") or out.pop("value4", None)          # a 4-email wave calls Email 3 "value4"
        return c, out


c, cs = ctx_of(BRAD)
check(c["angle"]["niche"] == "home services" and cs.get("approach") in (11, 30) and cs.get("value") is None and c["value_kind"] != "case2"
      and 81 not in cs.values(),
      f"P8 Part A: Brad's approach carries one refrigerator repair case; the other is the SAME client, so Email 3 has no second case "
      f"(and never the excluded masters-search one) ({c['value_kind']}, {cs})")
c, cs = ctx_of(FIRE)
check(c["angle"]["niche"] == "food & beverage" and c["angle"]["services"] == ["ppc", "seo"],
      f"P8 Part E 5: FIREBELLY's niche is from its case studies; no services page read, so no likely gap: capacity ({c['angle']['niche']}, {c['angle']['services']})")
# P10 Part F 2: a coffee shop chain whose HAND-SET sectors name food & beverage may prove it (none here: no sectors set); P10 Part C 1:
# with no second case Email 3 is the plain close (no fact, no callback)
check(56 not in cs.values() and cs.get("value") is None and c["value_kind"] == "close",
      f"P8 Part G 15: no pub for food BRANDS (fit by niche and service, or none); Email 3 is the close ({c['value_kind']}, {cs})")
from api.metro import caseid  # noqa: E402
check(caseid.fits(byid[56], "food & beverage", "both") == (False, "a local business, their clients are brands"),
      "the reason a case does not fit is said in words")
c, cs = ctx_of(BRIAN)
check(c["plan"].get("shape") == "linkedin_first" and cs.get("li_hook") == 29, f"Brian (connected): L2 carries the legal case ({cs})")
check(cs.get("approach") is None and 81 not in cs.values() and 30 not in cs.values(),
      f"P8 Part A: L2 linked the legal case, so the approach links no case at all, never a far one like 'masters search' ({cs})")
# P9 Part B 1 (16 Dec): his own ads and his skills list have no bridge to the offer, so the 2 client facts go to the LinkedIn wave and
# the email wave has none of its own: no Email 3 at all (never a far case)
check(cs.get("value") is None and not [x for x in c["plan"]["steps"] if x["channel"] == "email"],
      f"Brian: no Email 3 and no far case; P9: no email wave without facts of its own ({c['value_kind']}, {[x['job'] for x in c['plan']['steps']]})")

print(f"\n{'ALL PASSED' if not bad else f'{bad} FAILED'}")
sys.exit(1 if bad else 0)
