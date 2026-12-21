# -*- coding: utf-8 -*-
"""Metro P10 (METRO_TASK.md, 18 Dec 2026): holidays, the closing message, how messages end, a claim needs its link, the CEO intro.
A SCRATCH database; the case pages are IT Force's own public ones (case_seed.py); the chains below are the real ones Oleh quoted
(Tim / Right Rudder, Jason / The Profound Agency, Onur / Gourmet Marketing, Agatha / GRAIN Group, Mark / Growth Marketing Pro, Hayley /
Digital Hot Sauce, Joe / Digitopia, Chris / KickStart, and P9's AGENCY NEXT and ATAK), word for word EXCEPT the names of their
clients, which are replaced by made-up ones. No network, no model (the model answer is a stand-in).
Run: python tests/metro/test_metro_p10.py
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


tmp = Path(tempfile.mkdtemp(prefix="metro-p10-"))
os.environ["METRO_ENV_FILE"] = str(tmp / "scratch.env")
eng = create_engine(f"sqlite:///{tmp / 'scratch.db'}", connect_args={"check_same_thread": False})
import db as app_db                             # noqa: E402
app_db.Base.metadata.create_all(eng)

from metro import caseid, claims               # noqa: E402
from metro import chains as ch                 # noqa: E402
from metro import db as mdb                    # noqa: E402
from metro import writing as w                 # noqa: E402


def S():
    return Session(mdb.get_engine())


DAY = datetime(2026, 12, 18, 12, 0, 0)
B = "https://itforce.ua/en/cases/"
PPC = "PPC contextual advertising"
PAGES = [
    (11, "google-ads-fridge-repair/", "Google Ads for a Household Refrigerator Repair Service", "Household services, Local business", PPC, "USA"),
    (14, "comprehensive-marketing-seo-ppc-for-an-insurance-company/", "Comprehensive marketing (SEO + PPC) for an insurance company",
     "Household services, Local business, SEO search promotion", PPC, "Ukraine"),
    (56, "kompleksne-prosuvannia-irlandskoho-pabu-u-shvejtsarii/", "Comprehensive promotion of an Irish pub in Switzerland from scratch",
     "Alcohol-related topics, Local business, SEO search promotion", PPC + ", Targeted Advertising", "Switzerland"),
    (59, "seo-prodvizhenie-sajta-stomatologicheskoj-kliniki/", "SEO promotion for a dental clinic website", "Dentistry, Local business, SEO search promotion", None, "Ukraine"),
    (62, "seo-promotion-for-a-medical-center/", "SEO promotion for a Medical center", "Local business, Medicine / Health / Aesthetics, SEO search promotion", None, "Ukraine"),
    (74, "seo-for-a-coffee-shop-chain-in-australia/", "SEO for a coffee shop chain in Australia", "Coffee accessories / Establishments, SEO search promotion", None, "Australia"),
    (77, "search-engine-promotion-for-an-english-school/", "Search Engine Promotion for an English School", "Education, SEO search promotion", None, "Ukraine"),
    (90, "google-ads-residential-complex-kyiv/", "Google Ads for a residential complex in Kyiv", "Local business, Real estate", PPC, "Ukraine"),
]
with Session(eng) as s:
    mdb.MetroBase.metadata.create_all(eng)
    for cid, slug, title, tags, svc, country in PAGES:
        s.add(mdb.MetroCaseLink(id=cid, url=B + slug, title=title, industry_tags=tags, service_tags=svc, country=country))
    s.commit()
mdb.set_engine(eng)
mdb.init_db(eng)                               # the P8 seed fills the descriptions, sectors and results
with S() as s:
    ROWS = caseid.all_rows(s)
C = {r["id"]: r for r in ROWS}
IDENT = caseid.identities(ROWS)
BACKED = caseid.backed(ROWS)
FRIDGE, INSURANCE, PUB, DENTAL, LASER, COFFEE, SCHOOL, HOMES = (C[x] for x in (11, 14, 56, 59, 62, 74, 77, 90))


def mail(*paras, first="Sam"):
    return f"Hi {first},\n\n" + "\n\n".join(paras) + "\n\nArtem"


def li(*paras, first="Sam"):
    return f"Hi {first},\n\n" + "\n\n".join(paras)


H = {
    1: {"fact": "Their site shows flight school client logos such as Skyway Flight, Blue Field Aviation and Mesa Flight Training.", "kind": "clients_niche",
        "paths": ["website.client_logos"]},
    2: {"fact": "Tim describes themself as a pilot who runs the digital marketing agency for flight schools.", "kind": "founder_background",
        "paths": ["person.summary"]},
    3: {"fact": "Their site shows publication logos including Fortune, GQ, VentureBeat, The Times and the Miami Herald.", "kind": "public_voice",
        "paths": ["website.client_logos"]},
    4: {"fact": "Their summary says they guide the agency's vision, team and partnerships, and have built processes that help the team do its best work.",
        "kind": "founder_background", "paths": ["person.summary"]},
    5: {"fact": "Their summary says they have worked for more than a decade across paid media, email, CRO, SEO and marketing strategy.",
        "kind": "founder_background", "paths": ["person.summary"]},
    6: {"fact": "Their site shows an Inc 5000 logo among its client and recognition logos.", "kind": "public_voice", "paths": ["website.client_logos"]},
    7: {"fact": "Their careers page lists an open SEO Specialist role.", "kind": "hiring", "paths": ["website.careers.ppc_seo_roles"]},
    8: {"fact": "Their client logos are mostly food and beverage brands such as Oatfield, Honeybee Bars, Lantern Creamery and Go Grain.", "kind": "clients_niche",
        "paths": ["website.niches", "website.client_logos"]},
    9: {"fact": "Jason's LinkedIn summary describes more than two decades of building technology startups and PR firms before founding The Profound Agency.",
        "kind": "founder_background", "paths": ["person.summary"]},
}


def ctx_(**kw):
    return {"segment": "agency", "backed": BACKED, "client_niches": [], "hooks": H, "niche": None, "service": None, "sells_both": False, "company": "Acme",
            "proper": {"Acme"}, "sender": "Artem", "ident": IDENT, "earlier": {}, **kw}


def msg(body, *, job="hook", channel="email", hooks=(), case=None, subject="", **kw):
    t = {"step": 2, "job": job, "channel": channel, "subject": subject, "body": body, "hook_ids": list(hooks), "case": case,
         "segment": kw.pop("segment", "agency"), "full_body": kw.pop("full_body", body), "last": kw.pop("last", job in ("value", "li_close"))}
    return claims.check_message(t, ctx_(**kw))


def rules(body, **kw):
    return {f["rule"] for f in msg(body, **kw)}


def wave(bodies, *, jobs, channel="email", cases_=(), hooks=None, subjects=None, **kw):
    ts = [{"step": i + 1, "job": jobs[i], "channel": channel, "subject": (subjects or [""] * len(bodies))[i], "body": b,
           "hook_ids": list((hooks or [()] * len(bodies))[i]), "wave": channel, "segment": "agency",
           "case": cases_[i] if i < len(cases_) else None, "case_id": cases_[i]["id"] if i < len(cases_) and cases_[i] else None,
           "full_body": b, "last": i == len(bodies) - 1} for i, b in enumerate(bodies)]
    return claims.check_chain(ts, ctx_(**kw))


def chain_rules(res):
    return {f["rule"] for f in res["chain"]} | {f["rule"] for v in res["by_step"].values() for f in v}


# ═════════════ Part A. leftovers from P9 ═════════════
KOBY_L2 = li("Saw that your case studies cover assisted living, a local service business and coaching.",
             "When your team is full, we can take on Google Ads for clients like those, as your behind-the-scenes team and under your name.",
             caseid.case_sentence(HOMES, "ppc"), first="Koby")
check(claims.niches_named("assisted living, a local service business and coaching") == ["senior living", "professional services"],
      f"A1: assisted living and coaching are client niches now ({claims.niches_named('assisted living, a local service business and coaching')})")
check(claims.niches_named("mortgage clients such as Pine Mortgage") == ["finance"], "A1: mortgage is finance")
check(claims.niches_named("a case study for Hawkins Flight Academy") == ["education"] and claims.niches_named("vet offices in many cities") == ["veterinary"],
      "A1: a flight academy is education; vet offices are veterinary")
r = rules(KOBY_L2, job="li_hook", channel="linkedin", case=HOMES, niche="real estate", client_niches=["real estate"], service="ppc")
check("two_industries" in r, f"A1: AGENCY NEXT's L2 (assisted living and coaching, then a real-estate case) is caught now ({sorted(r)})")
ATAK_E2 = mail("Read that you're pursuing Anthropic Claude Development Partner status, with your team working through certification coursework.",
               "While that takes their hours, we can carry part of the Google Ads work on your client accounts.",
               "We work on a European time zone, so what you hand over at the end of your day is back by your morning.",
               "Send us one account you're stretched on and we'll scope it.", first="David")
check("pronoun" in rules(ATAK_E2, job="approach"), "A2: ATAK Email 2, 'While that takes their hours' is caught")
check("pronoun" not in rules(mail("While that takes your team's hours, we can carry part of the Google Ads work.")),
      "A2: 'your team's hours' passes")
check(all("their team" not in v and "their name" not in v for v in ch.AGENCY_BRIDGE.values()) and "your" in w.role_words("ppc")
      and all("they're" not in x for x in w.OFFER_HINTS), "A2: the bridges, the role and the asks in the prompt speak to the reader ('your team')")


# ═════════════ Part B. Oleh's review of Tim's chain (Right Rudder Marketing) ═════════════
from types import SimpleNamespace                # noqa: E402
from metro import holidays                       # noqa: E402
from metro.mail import sender as msend           # noqa: E402

# B 1: the holidays. Tim's wave started Fri 18 Dec 2026: Email 2 (working day 4) was Thu 24 Dec, Email 3 (working day 9) Thu 31 Dec
steps = w.email_wave_steps()
d = w.step_dates(steps, "2026-12-18")
check([d[1], d[2], d[3]] == ["2026-12-18", "2026-12-28", "2027-01-06"],
      f"B1: Tim's wave from Fri 18 Dec: Email 2 Mon 28 Dec (not Thu 24), Email 3 Wed 6 Jan (not Thu 31) ({d})")
check(w.add_working_days("2026-12-23", 1) == "2026-12-28" and w.add_working_days("2026-12-24", 0) == "2026-12-28"
      and w.add_working_days("2026-12-30", 1) == "2027-01-04", "B1: 24-26 Dec and 31 Dec-1 Jan are skipped; a send ON one moves to the next working day")
check(w.add_working_days("2026-11-25", 1) == "2026-11-30" and w.add_working_days("2026-11-26", 0) == "2026-11-30",
      "B1: Thanksgiving (Thu 26 Nov 2026) and the Friday after")
check(w.add_working_days("2026-05-22", 1) == "2026-05-26" and w.add_working_days("2026-09-04", 1) == "2026-09-08"
      and w.add_working_days("2028-07-03", 1) == "2028-07-05" and w.add_working_days("2027-07-02", 1) == "2027-07-05",
      "B1: Memorial Day (25 May 2026), Labor Day (7 Sep 2026), 4 July (Tue 2028); a holiday on a weekend adds no day off (Mon 5 Jul 2027 is a working day)")
check(w.add_working_days("2026-06-30", 1) == "2026-07-01" and w.add_working_days("2026-06-30", 1, canada=True) == "2026-07-02",
      "B1: Canada Day (Wed 1 Jul 2026) only for a Canadian lead")
check(holidays.canadian("Toronto, Ontario, Canada") and holidays.canadian(None, "Canada") and not holidays.canadian("Denver, Colorado", "United States"),
      "B1: a lead in Canada (location or company country)")
# the scheduler: the first email of a wave due on 24 Dec goes on Mon 28 Dec; the LinkedIn wizard and the cards use the same function
t1 = SimpleNamespace(id=1, step=1, status="draft", sent_at=None)
check(msend.due_date({1: {"step": 1, "day": 0, "wd": 0}}, t1, [t1], [], "2026-12-24") == "2026-12-28",
      "B1: the email scheduler moves a send due on Christmas Eve to Monday 28 Dec")
check(ch.touch_dates({"plan": {"steps": steps}}, [], "2026-12-18")[2]["date"] == "2026-12-28", "B1: the dates on the cards skip the holidays too")
t2 = SimpleNamespace(id=2, step=2, status="draft", sent_at=None)
sent1 = SimpleNamespace(id=1, step=1, status="sent", sent_at=datetime(2026, 6, 24, 9, 0))
check(msend.due_date({1: {"step": 1, "day": 0, "day_unit": "working"}, 2: {"step": 2, "day": 5, "day_unit": "working"}}, t2, [sent1, t2], [], "2026-06-25", canada=True)
      == "2026-07-02", "B1: a Canadian lead's next email skips Canada Day (sent Wed 24 Jun + 5 working days = Thu 2 Jul, not Wed 1 Jul)")

# B 2: the offer said in near-identical words in all 3 emails (Tim's wave as written, client names made up)
TIM = [mail("Saw that Right Rudder Marketing's client logos include flight schools like Skyway Flight and Blue Field Aviation.",
            "We can take on Google Ads and SEO for clients like those when your team is full, as your behind-the-scenes team, under your name.",
            "We've run SEO for schools.", "How do you handle it when several of those clients want more search work at the same time?", first="Tim"),
       mail("Was reading about Mesa Flight Academy going from 22 to 53 inquiries a month from form fills and phone calls.",
            "We can take on Google Ads and SEO for accounts like that one when your team is full.",
            "You keep the client relationship and the strategy; we do the hands-on work in the account.",
            "We ran SEO for an English language school; it grew 155% since we started.",
            "Send us one account that needs more than your team has hours for, and we'll scope it.", first="Tim"),
       mail("You describe yourself as a pilot who runs the digital marketing agency for flight schools.",
            "When one of those schools needs more Google Ads and SEO capacity than your team has, send it our way and we'll take the work from there.",
            first="Tim")]
res = wave(TIM, jobs=["hook", "approach", "value"], cases_=[None, SCHOOL, None], hooks=[(1,), (), (2,)],
           subjects=["Google Ads and SEO for your Flight school clients", "", "Right Rudder Marketing and Flight schools"],
           niche="education", client_niches=["education"], company="Right Rudder Marketing", proper={"Tim", "Skyway Flight", "Blue Field Aviation"})
cr = chain_rules(res)
check("offer_repeat" in {f["rule"] for f in res["chain"]}, f"B2: Tim's Emails 1 and 2 both offer ('we can take on ... when your team is full'): offer_repeat")
check("close_repeat" in cr, "B2 / H2: Email 3 says the offer again in the wave's words ('more ... than your team has'): close_repeat")
check({"we can take on", "when your team is full"} <= claims.offer_shapes(TIM[0]) and "more than your team has" in claims.offer_shapes(TIM[2]),
      "B2: the offer's shapes: 'we can take on', 'when your team is full', 'more ... than your team has'")
check(not claims.offer_shapes(mail("Saw that your client logos include flight schools.", "Send us one account you're stretched on and we'll scope it.")),
      "B2: an ask ('Send us one account ...') is not the offer")
# B 3: the case result names its metric
check(caseid.case_sentence(SCHOOL, "seo") == "We ran SEO for an English language school; organic traffic grew 155% since we started.",
      f"B3: #77's growth names the metric stored before it ({caseid.case_sentence(SCHOOL, 'seo')})")
check(caseid.result_phrase({"results": [{"label": "Growth since the start of work", "value": "+155%"}], "service_tags": ["SEO"]}) is None,
      "B3: a growth with no metric before it: no number at all")
check("case_metric" in rules(TIM[1], job="approach", case=SCHOOL, niche="education", client_niches=["education"]),
      "B3: 'it grew 155%' is caught")
# B 4: subjects in Title Case
props = w.proper_words(H[1]["fact"].replace("Skyway Flight, Blue Field Aviation and Mesa Flight Training", "Skyway Flight, Blue Field Aviation and Mesa Flight Training")) | {"Right Rudder Marketing", "Tim"}
check(w.subject_case("Google Ads and SEO for your Flight school clients", props) == "Google Ads and SEO for your flight school clients"
      and w.subject_case("Right Rudder Marketing and Flight schools", props) == "Right Rudder Marketing and flight schools"
      and w.subject_case("Skyway Flight and your other accounts", props) == "Skyway Flight and your other accounts",
      "B4: code lower-cases common nouns after the first word ('flight' is written in lower case in the fact) and keeps names whole")
check("subject_case" in cr, "B4: the check catches Tim's two subjects")
r_ok = msg(mail("x"), subject="Right Rudder Marketing and flight schools", job="value", company="Right Rudder Marketing", proper=props)
check("subject_case" not in {f["rule"] for f in r_ok}, "B4: the company's own name keeps its capitals")
# B 5 is superseded by Part E 4 (no closing question at all)
# B 6: a thin proof line: "We've run SEO for schools." with the English language school linked in Email 2
check("thin_proof" in cr, "B6: 'We've run SEO for schools.' is caught (say it in the case's words or leave it to the case sentence)")
res2 = wave([TIM[0].replace("We've run SEO for schools.", "We've done SEO for an English language school."), TIM[1]], jobs=["hook", "approach"],
            cases_=[None, SCHOOL], niche="education", client_niches=["education"])
check("thin_proof" not in chain_rules(res2), "B6: the same line in the case's words passes")


# ═════════════ Parts C, D, E: the close, Jason's slips, how a message ends ═════════════
from metro import endings as en                  # noqa: E402

# C 1: the last message carries no new fact; a short close that knows it is the last one
TIM_E3 = TIM[2]
r = rules(TIM_E3, job="value", hooks=(2,), niche="education", client_niches=["education"])
check({"close_fact", "bio", "close_open"} <= r, f"C1 / C4: Tim's Email 3 (his bio read back, a fact in the last message) is caught ({sorted(r)})")
JASON_L3 = li("You spent more than two decades building tech startups and PR firms before The Profound Agency.",
              "Would spare Google Ads and SEO capacity for your SaaS clients be useful this quarter?", first="Jason")
r = rules(JASON_L3, job="li_close", channel="linkedin", hooks=(9,), client_niches=[])
check({"close_fact", "close_question", "date_bound", "assumed_niche", "their_clients"} & r >= {"close_fact", "close_question", "date_bound"}
      and ("assumed_niche" in r or "their_clients" in r), f"C1 / D1 / D4: Jason's L3 (a bio, SaaS, 'this quarter', a question) ({sorted(r)})")
OLEH_TIM = mail("Last note from me on this. If a flight school account ever needs more Google Ads or SEO hands than your team has, just reply here. "
                "Happy to help under Right Rudder's name.", first="Tim")
r = rules(OLEH_TIM, job="value", niche="education", client_niches=["education"], company="Right Rudder Marketing")
check(not r & {"close_fact", "close_question", "close_long", "close_open", "framing", "date_bound"}, f"C1: Oleh's own close for Tim passes ({sorted(r)})")
OLEH_CHRIS = mail("Last note from me. We also ran SEO for a laser medicine and surgery clinic, close to your dental work. If an account ever needs extra hands, "
                  "just reply here.", first="Chris")
r = rules(OLEH_CHRIS, job="value", case=LASER, niche="dental", client_niches=["dental"], company="KickStart Dental Marketing")
check(not r & {"close_fact", "close_question", "close_long", "close_open", "framing", "case_sentence", "case_opener", "blocker"},
      f"C1: Oleh's close with a second case for Chris passes ({sorted(r)})")
check(len(en.CLOSES) >= 6 and len(en.CLOSES_CASE) >= 6 and len(en.ENDINGS) >= 6 and len(w.INTRO_AGENCY) >= 4,
      "C1 / E1 / G1: 6+ closes (with and without a case), 6+ endings, 4+ intros, all hand-written")
for i in range(len(en.CLOSES)):
    t_ = mail(en.close(i, service=None, niche="dental", company="KickStart"), first="Chris")
    rr = rules(t_, job="value", niche="dental", client_niches=["dental"], company="KickStart")
    rr |= {f["rule"] for f in w.lint_message({"job": "value", "channel": "email", "body": t_, "segment": "agency"})}
    check(not rr - {"this_company"}, f"C1: close {i} passes every check ({sorted(rr)}): {en.close(i, service=None, niche='dental', company='KickStart')}")
for i in range(len(en.CLOSES_CASE)):
    t_ = mail(en.close(i, service="seo", niche="dental", company="KickStart", case_words=caseid.wording(LASER)), first="Chris")
    rr = rules(t_, job="value", case=LASER, niche="dental", client_niches=["dental"], company="KickStart")
    rr |= {f["rule"] for f in w.lint_message({"job": "value", "channel": "email", "body": t_, "segment": "agency"})}
    check(not rr - {"this_company"}, f"C1: close {i} with a case passes every check ({sorted(rr)})")
for i in range(len(en.ENDINGS)):
    e_ = en.ending(i, service="seo")
    t_ = mail("Saw that your client logos include dental practices like Midtown Dental and Elite Smiles.",
              "We can take on SEO for practices like those, as your behind-the-scenes team, under your name.", e_, first="Chris")
    rr = rules(t_, job="hook", hooks=(), niche="dental", client_niches=["dental"])
    rr |= {f["rule"] for f in w.lint_message({"job": "hook", "channel": "email", "body": t_, "segment": "agency"})}
    check(not rr and "?" not in e_, f"E1: ending {i} passes every check, no question ({sorted(rr)}): {e_}")

# C 2: facts for messages 1-2 only: the LinkedIn wave needs 1 (L2), the email wave 2 (E1, E2); the close takes none
L = lambda **kw: mdb.MetroLead(**{"status": "new", **kw})                     # noqa: E731
p = ch.plan(L(invite_status="connected"), 1)
check(not p["too_few"] and [x["job"] for x in p["steps"]] == ["intro", "li_hook", "li_close"], "C2: a connected lead with 1 fact gets its LinkedIn wave")
p = ch.plan(L(invite_status="connected", email="a@b.example", email_status="domain_ok"), 3)
check(p["email_part"], "C2: connected + email + 3 facts: both waves (L2 takes 1, E1 and E2 take 2)")
p = ch.plan(L(invite_status="invited", email="a@b.example", email_status="domain_ok"), 1)
check(p["too_few"], "C2: the email wave still needs 2 facts (E1, E2)")
p = ch.plan(L(invite_status="connected"), 0)
check(p["too_few"] and "1 usable fact" in p["waiting"], f"C2: no fact at all: not written ({p['waiting'][:60]})")
mk = lambda i, kind, fact, path="website.case_studies": mdb.MetroHook(id=i, kind=kind, fact=fact, source_field=path, scope="company")  # noqa: E731
facts = [mk(1, "case_study", "They publish a case study for Orchard Dental Care."), mk(2, "clients_niche", "Their client logos include Midtown Dental.", "website.client_logos"),
         mk(3, "hiring", "They are hiring an SEO specialist.", "website.careers")]
a = ch.allocate(facts, w.linkedin_first_steps(email=True))
check("li_close" not in a and "value" not in a and [a[j].id for j in ("li_hook", "hook", "approach")] == [1, 2, 3], "C2: L3 and Email 3 carry no fact")
d = w.direct_next_step  # the direct line keeps P6's slots
check("li_close" in ch.allocate(facts, w.linkedin_first_steps(email=False), segment="direct"), "C2: the direct line keeps its L3 fact")
# C 3: the strongest founder fact (the field their clients are in) opens message 1
tim_f = [mk(1, "clients_niche", H[1]["fact"], "website.client_logos"), mk(2, "founder_background", H[2]["fact"], "person.summary")]
check(ch.strong_founder(tim_f[1]) and ch.order_facts(tim_f)[0].id == 2, "C3: Tim's 'a pilot who runs the agency for flight schools' goes first")
joe_f = mk(3, "founder_background", "Joe is a programmer-turned-marketer who later worked as lead programmer at a San Diego agency.", "person.summary")
check(not ch.strong_founder(joe_f), "C3: a career line that names no field is not the strongest fact")
# C 4 / H 3: bios
check("bio" in rules(mail("You spent more than two decades building tech startups and PR firms.", "Send us one account."), job="approach")
      and "bio" not in rules(mail("You spent two decades building tech startups, so we can take on the SEO for accounts like those while your team is full.")),
      "C4: a bio sentence not tied to the offer is caught; tied in the same sentence it passes")
check(claims.is_weak_fact(H[4]) and claims.is_weak_fact(H[5]), "H3: Hayley's generic leadership bios are weak facts (not used)")

# D 1: SaaS assumed from press logos
check(claims.client_niches({}, {"client_logos": ["Tech Advisor", "Tech Crunch", "Fortune", "GQ", "VentureBeat"]}) == [],
      "D1: press logos (Tech Crunch, Tech Advisor) never make 'your SaaS clients'")
JASON_L2 = li("Your site shows publication logos including Fortune and VentureBeat.",
              "If that coverage brings in more SaaS work, we can be your behind-the-scenes Google Ads and SEO team, under your name.",
              "We can take on Google Ads and SEO work for SaaS companies.", "How do you handle it when several new clients start at once?", first="Jason")
r = rules(JASON_L2, job="li_hook", channel="linkedin", hooks=(3,), client_niches=[])
check({"assumed_niche", "two_offers", "weak_fact", "probe"} <= r, f"D1-3 / E4: Jason's L2: SaaS assumed, two offers, press logos, a probing question ({sorted(r)})")
check(claims.is_weak_fact(H[3]) and claims.is_weak_fact(H[6]), "D3 / G2: press logos and an Inc 5000 logo are weak facts")
for phrase in ("this quarter", "this month", "this year", "rest of the year", "before the holidays"):
    check("date_bound" in rules(mail(f"Happy to help {phrase}.")), f'D4: "{phrase}" is caught')

# E 4: probing shapes; E 5: instead of the hire
for q in ("How do you handle it when several clients want more SEO?", "How do you cover your clients' SEO until that seat is filled?",
          "Who looks after Google Ads for your clients?", "Where does your team get stretched?", "What happens on your side when a launch lands?",
          "Do your dental clients ask you about Google Ads?"):
    check("probe" in rules(mail(q), client_niches=["dental"]), f"E4: '{q}' is caught")
ONUR_E1 = mail("I see that Gourmet Marketing has an open SEO Specialist role on its careers page.",
               "While you hire, or instead of the hire, we can take that work on as your behind-the-scenes SEO team, under your name.", first="Onur")
check("instead_of_hire" in rules(ONUR_E1, hooks=(7,)), "E5: 'or instead of the hire' is caught")
check("instead_of_hire" not in rules(mail("While you hire, we can take that work on as your behind-the-scenes SEO team, under your name.")), "E5: 'while you hire' passes")
# E 1: code puts the ending on message 1 (any question goes)
b = w.place_ending(TIM[0], "email", en.ending(0, service=None), first="Tim")
check(b.rstrip().endswith("Artem") and "?" not in b and en.ending(0, service=None) in w.split_email(b)[-1], f"E1: code ends message 1 on the ending, no question\n{b}")


# ═════════════ the writer end to end (stand-in model): Chris's email wave, Mark's LinkedIn wave ═════════════
SCAN = {"ok": True, "version": 2, "services": ["SEO", "Paid search", "Web Design"], "pages_read": ["home", "services"], "industries": [], "title": "KickStart"}
CHRIS_HOOKS = [("Their client logos include Midtown Dental, Aurora Family Dentistry and Elite Smiles of Louisville.", "clients_niche", "website.client_logos"),
               ("They publish an Orchard Dental Care case study showing +40% new-patient leads after an acquisition.", "case_study", "website.case_studies"),
               ("Their summary says they guide the agency's vision, team and partnerships, and have built processes that help the team do its best work.",
                "founder_background", "person.summary")]
MARK_HOOKS = [("They publish case studies for Bonfire Ventures, KOHA, Point One Navigation and Smartrecruiters.", "case_study", "website.case_studies"),
              ("Their site shows an Inc 5000 logo among its client and recognition logos.", "public_voice", "website.client_logos")]
with S() as s:
    camp = mdb.MetroCampaign(name="P10 agency", type="agency", status="active", brief_json="{}")
    s.add(camp)
    s.flush()
    ids = {}
    for key, name, first, hooks_, extra in (("chris", "KickStart Dental Marketing", "Chris", CHRIS_HOOKS,
                                             {"invite_status": "invited", "email": "c@kickstart.example", "email_status": "domain_ok", "email_type": "business"}),
                                            ("mark", "Growth Marketing Pro", "Mark", MARK_HOOKS, {"invite_status": "connected",
                                             "profile_url": "https://www.linkedin.com/in/example-mark"})):
        c = mdb.MetroCompany(name=name, name_key=name.lower(), domain=key + ".example", website_scan_json=json.dumps(SCAN), website_scan_at=DAY)
        s.add(c)
        s.flush()
        x = mdb.MetroLead(campaign_id=camp.id, company_id=c.id, full_name=f"{first} Test", first_name=first, last_name="Test", title="Founder",
                          company_name=name, status="new", persona_score=70, persona_verdict="keep", fit_score=70, source_file="t.csv",
                          created_at=DAY, **extra)
        s.add(x)
        s.flush()
        for fact, kind, path in hooks_:
            s.add(mdb.MetroHook(company_id=c.id, fact=fact, kind=kind, source_field=path, seen_at=DAY, scope="company", campaign_id=camp.id,
                                evidence_json=json.dumps([{"id": "E1", "path": path, "value": "x", "at": "2026-12-01"}])))
        ids[key] = x.id
    s.commit()
    CAMP10 = camp.id
prompts = []


def model(text_for):
    def m(prompt, **kw):
        prompts.append(prompt)
        jobs = re.findall(r"^  (hook|approach|value|L2|L3) \((?:job|email)", prompt, re.M)
        out = []
        for j in jobs:
            k = {"L2": "li_hook", "L3": "li_close"}.get(j, j)
            out.append({"job": k, "subject": "Google Ads and SEO for your Dental clients" if k in ("hook", "value") else None, "body": text_for[k]})
        return json.dumps({"angle_check": {"verdict": "ok"}, "touches": out})
    return m


# the model's answer, as the P9 writer wrote Chris's chain (a closing question, "One more thought", the offer again)
CHRIS_ANSWER = {"hook": mail("Saw that Midtown Dental and Aurora Family Dentistry are among KickStart's clients.",
                             "When your team is full, we can take on Google Ads and SEO for clients like those as your behind-the-scenes team, under your name.",
                             "How do you handle it when several of those practices want more at the same time?", first="Chris"),
                "approach": mail("Was reading about your Orchard Dental Care case study, with new-patient leads up 40% after an acquisition.",
                                 "We ran SEO for a dental clinic.", "Send us one account you're stretched on and we'll scope it.", first="Chris"),
                "value": mail("One more thought on the dental practices you work for.", "We ran SEO for a laser medicine and surgery clinic.",
                              "If one of those accounts ever needs more search work than your team can carry, send it over.", first="Chris")}
with S() as s:
    lead = s.get(mdb.MetroLead, ids["chris"])
    wc = ch.wave_context(s, lead, s.get(mdb.MetroCampaign, CAMP10))
    check([h.kind for h in wc["facts"]] == ["clients_niche", "case_study"] and "value" not in wc["fact_for"],
          f"C2 / H3: Chris's wave: E1 and E2 carry a fact, Email 3 none, the generic bio is not used ({[h.kind for h in wc['facts']]})")
    r = ch.write_chain(s, lead, s.get(mdb.MetroCampaign, CAMP10), ask=model(CHRIS_ANSWER))
    s.commit()
    v = ch.chain_view(s, s.get(mdb.MetroLead, ids["chris"]))
    ts = {t.step: t for t in s.query(mdb.MetroTouch).filter_by(lead_id=ids["chris"])}
    notes = json.loads(s.get(mdb.MetroLead, ids["chris"]).chain_json)
P = prompts[-1] if prompts else ""
e1, e2, e3 = (ch._model_text(ts[k]) for k in (1, 2, 3))
check("?" not in e1 and any(x in w.split_email(e1)[-1] for x in ("case stud",)), f"E1: Email 1 ends on the ending, no question\n{e1}")
check(ts[2].case_link_id == 59 and "?" not in e2, f"F3: Email 2 carries the dental clinic case and one ask\n{e2}")
check(ts[3].case_link_id == 62 and en.CLOSE_OPEN_RX.search(e3) and "One more thought" not in e3 and "?" not in e3
      and caseid.wording(LASER) in e3, f"C1 / H1: Email 3 is the close, the laser clinic named plainly ({notes.get('close_source')})\n{e3}")
check(notes.get("variants", {}).get("ending") is not None and notes.get("variants", {}).get("close_email") is not None,
      f"E1 / C1: the chain stores which wordings it used ({notes.get('variants')})")
check('word for word, as its own last paragraph' in P and 'Last note' in P or 'last note' in P.lower(), "the prompt gives the ending and the close")
flags = [(t["step"], f["rule"]) for t in v["touches"] for f in t["checks"]]
chain_f = [f["rule"] for f in v["notes"].get("chain_flags") or []]
print("   Chris flags:", flags, chain_f)
check(not {"ending", "question", "probe", "close_fact", "close_question", "close_long", "close_open", "framing", "close_repeat"}
      & ({x[1] for x in flags} | set(chain_f)), "E1 / C1 / H1-2: none of the P10 ending and close flags is left")
check("offer_repeat" not in chain_f and "proof_repitch" not in chain_f, "B2 / F3: Email 2 as written (proof, one ask) does not pitch again")

MARK_ANSWER = {"li_hook": li("I saw Growth Marketing Pro publishes case studies for Bonfire Ventures and KOHA.",
                             "When accounts like those fill your team's week, we can be your behind-the-scenes Google Ads and SEO team, under your name.",
                             "How do you handle it when several clients want more Google Ads and SEO at the same time?", first="Mark"),
               "li_close": li("Your site shows an Inc 5000 logo, so more client work may be on its way.",
                              "Would it help to hand us part of the Google Ads and SEO side when it lands?", first="Mark")}
with S() as s:
    lead = s.get(mdb.MetroLead, ids["mark"])
    wc = ch.wave_context(s, lead, s.get(mdb.MetroCampaign, CAMP10))
    check([h.kind for h in wc["facts"]] == ["case_study"], f"C2 / G2: Mark's LinkedIn wave: L2 carries the case-study fact; the Inc 5000 logo is not used "
                                                           f"({[h.kind for h in wc['facts']]})")
    r = ch.write_chain(s, lead, s.get(mdb.MetroCampaign, CAMP10), ask=model(MARK_ANSWER))
    s.commit()
    ts = {t.step: t for t in s.query(mdb.MetroTouch).filter_by(lead_id=ids["mark"])}
    v = ch.chain_view(s, s.get(mdb.MetroLead, ids["mark"]))
l1, l2, l3 = (ch._model_text(ts[k]) for k in sorted(ts))
check("I run IT Force" in l1 and not claims.SELF_INTRO_BAD.search(l1), f"G1: L1 says Artem runs IT Force\n{l1}")
check("?" not in l2 and "case stud" in w._li_paras(l2)[-1], f"E1 / G2: L2 ends on the ending, the probing question is gone\n{l2}")
check("Inc 5000" not in l3 and en.CLOSE_OPEN_RX.search(l3) and "?" not in l3, f"C1 / G2: L3 is the close, no Inc 5000 guess\n{l3}")
flags = {f["rule"] for t in v["touches"] for f in t["checks"]} | {f["rule"] for f in v["notes"].get("chain_flags") or []}
check(not flags & {"ending", "question", "probe", "close_fact", "close_question", "close_open", "self_intro", "close_repeat"}, f"Mark's wave: no P10 flag left ({sorted(flags)})")


# ═════════════ Part F: a claim gets its proof; Email 2 proves, it does not pitch again ═════════════
AGATHA = [mail("Noticed GRAIN Group is hiring a Media Buying Analyst.",
               "While you hire, or instead of the hire, we can take the SEO for your food and drink clients on as your behind-the-scenes team, "
               "under your name. We've run SEO for food and drink brands.", "How are you covering that work in the meantime?", first="Agatha"),
          mail("Was looking at your client list: mostly food and beverage brands, like Oatfield and Honeybee Bars.",
               "When your team is full, we can take on the SEO for accounts like those.", "Your clients only ever hear from you, never from us.",
               "Send us one account you're stretched on and we'll scope it.", first="Agatha")]
res = wave(AGATHA, jobs=["hook", "approach"], hooks=[(7,), (8,)], niche="food & beverage", client_niches=["food & beverage"], service="seo")
cr = chain_rules(res)
check({"claim_no_link", "proof_repitch", "offer_repeat"} <= cr and "instead_of_hire" in cr,
      f"F1 / F3 / E5: Agatha's wave: a track record with no case linked, Email 2 pitches again, 'instead of the hire' ({sorted(cr)})")
check(caseid.fits(COFFEE, "food & beverage", "seo")[0] and caseid.pick_case([r for r in ROWS], IDENT, "food & beverage", "seo") is not None,
      "F2: the coffee shop chain (#74, sectors food & beverage) now fits 'SEO for food and drink brands'")
check(not caseid.fits(PUB, "food & beverage", "seo")[0], "F2: the Irish pub (sector restaurants only) still does not fit food and drink BRANDS")
check(caseid.fits(INSURANCE, "finance", "ppc")[0] and INSURANCE.get("english_url", True), "F3b: the car insurance seller (#14) fits Joe's finance clients, on LinkedIn too")
JOE_L2 = li("Saw that Digitopia published a case study for First Harbor.",
            "When an account like that one needs Google Ads and your team is full, we can be your behind-the-scenes Google Ads team, under your name.",
            "We've run Google Ads for financial services firms.", "Who handles Google Ads for your financial services clients today?", first="Joe")
cr = chain_rules(wave([JOE_L2], jobs=["li_hook"], channel="linkedin", niche="finance", client_niches=["finance"], service="ppc"))
check("claim_no_link" in cr, f"F3b: Joe's L2 claims a finance track record with no case linked ({sorted(cr)})")
JOE_L1 = li("Nice to connect. At IT Force we do Google Ads work for agencies, behind the scenes, so I like knowing the people who run them.", first="Joe")
check(all("I like knowing" not in x for x in w.INTRO_AGENCY), "F3b / G1: 'so I like knowing the people who run them' is gone from the intros")
check("bio" in rules(li("You went from lead programmer at a San Diego agency to running an agency.", "Does it ever come up?", first="Joe"), job="li_close",
                     channel="linkedin") or "close_fact" in rules(li("You went from lead programmer at a San Diego agency to running an agency.", first="Joe"),
                                                                  job="li_close", channel="linkedin"), "F3b / C1: Joe's L3 bio fact in the last message is caught")

# ═════════════ Part G: the sender is the CEO ═════════════
check({"self_intro"} <= {f["rule"] for f in msg(li("Glad to be connected. A word on me: I work at IT Force, where we run Google Ads and SEO for agencies.", first="Mark"),
                                                job="intro", channel="linkedin")}, "G1: 'I work at IT Force' in the intro is caught")
for bad_intro in ("I'm with IT Force: agencies bring us in.", "I'm part of IT Force.", "IT Force, where I work, runs Google Ads."):
    check("self_intro" in rules(li(bad_intro)), f"G1: '{bad_intro}' is caught")
for i in range(len(w.INTRO_AGENCY)):
    b = w.build_intro(first="Mark", title="CEO", company="Growth Marketing Pro", families=[], segment="agency", service=None, variant=i)["text"]
    rr = {f["rule"] for f in msg(b, job="intro", channel="linkedin")} | {f["rule"] for f in w.lint_message({"job": "intro", "channel": "linkedin", "body": b})}
    check("I run IT Force" in b and not rr, f"G1: intro {i} says Artem runs IT Force and passes ({sorted(rr)}): {b.splitlines()[-1]}")
b = w.build_intro(first="Mark", title="CEO", company="X", families=[], segment="agency", sender=en.sender_parts("Dana Example, Head of Partnerships"), variant=0)["text"]
check("I'm the Head of Partnerships of IT Force" in b and "I run" not in b, "G1: another role is said as it is (only a CEO / founder / owner 'runs' it)")
check(en.sender_parts(None) == {"full": "Artem Yatsuk", "first": "Artem", "role": "CEO", "runs": True}, "G1: the default sender is 'Artem Yatsuk, CEO'")
with S() as s:
    from metro.db import put_setting                     # noqa: E402
    check(ch.sender_of(s)["full"] == "Artem Yatsuk", "G1: the sender comes from the one Setting (default)")
    put_setting(s, "sender", "Artem Yatsuk, Founder")
    s.commit()
    check(ch.sender_of(s) == {"full": "Artem Yatsuk", "first": "Artem", "role": "Founder", "runs": True}, "G1: the Setting is read")
    put_setting(s, "sender", "Artem Yatsuk, CEO")
    s.commit()
from metro import routes_p2                               # noqa: E402
check(routes_p2.EDITABLE["sender"]("Artem Yatsuk, CEO") and not routes_p2.EDITABLE["sender"]("Artem") and not routes_p2.EDITABLE["sender"](""),
      "G1: Settings accepts '<name>, <role>' and refuses a value with no role")
MARK_L2 = li("I saw Growth Marketing Pro publishes case studies for Bonfire Ventures and KOHA.",
             "When accounts like those fill your team's week, we can be your behind-the-scenes Google Ads and SEO team, under your name.",
             "How do you handle it when several clients want more Google Ads and SEO at the same time?", first="Mark")
MARK_L3 = li("Your site shows an Inc 5000 logo, so more client work may be on its way.",
             "Would it help to hand us part of the Google Ads and SEO side when it lands?", first="Mark")
check({"probe", "question", "ending"} <= rules(MARK_L2, job="li_hook", channel="linkedin"), "G2: Mark's L2 ends on a banned probing question")
check({"close_fact", "close_question"} <= rules(MARK_L3, job="li_close", channel="linkedin", hooks=(6,)), "G2: Mark's L3: a new fact and a guess in the last message")

# ═════════════ Part H: no false framing; generic bios are weak facts ═════════════
HAYLEY = [mail("Read that you've worked more than a decade across paid media, email, CRO and SEO.",
               "If SEO work for your clients ever outgrows your team's week, we can take it on as your behind-the-scenes SEO team, under your name.",
               "How do you handle it when several clients want more SEO at the same time?", first="Hayley"),
          mail("Was reading about how you guide the agency's vision, team and partnerships, and have built processes that help the team do its best work.",
               "When part of those accounts needs more Google Ads and SEO hours than the team has, we can take that part on.",
               "You keep the client relationship and the strategy; we do the hands-on work in the account.",
               "Send us one account you're stretched on and we'll scope it.", first="Hayley"),
          mail("One more thought on Digital Hot Sauce.",
               "When Google Ads and SEO work for your clients runs past what the team can carry, we can take a share of it. Reach out whenever that happens.",
               first="Hayley")]
res = wave(HAYLEY, jobs=["hook", "approach", "value"], hooks=[(5,), (4,), ()], company="Digital Hot Sauce")
cr = chain_rules(res)
r3 = {f["rule"] for f in res["by_step"][3]}
check({"framing", "close_open"} <= r3 and "close_repeat" in cr, f"H1 / H2: Hayley's Email 3 announces a thought, then pitches again in the wave's words ({sorted(r3)})")
check("weak_fact" in {f["rule"] for f in res["by_step"][1]} and "weak_fact" in {f["rule"] for f in res["by_step"][2]},
      "H3 / H4: Hayley's Email 1 and 2 open on generic bios: weak facts")
check(all(not claims.FRAMING.search(x) for x in en.CLOSES + en.CLOSES_CASE), "H1: no close wording announces a thought")
for fr in ("A quick idea", "One more thing", "A quick tip", "Something I noticed"):
    check("framing" in rules(mail(f"{fr} on your clients.", "If an account ever needs a hand, just reply here."), job="value"), f"H1: '{fr}' is caught")
check(ch.CHECKS_VERSION >= 5, "CHECKS_VERSION 5+: every stored chain is checked again by the P10 rules at the next start (P12: 6)")

print("\n" + ("ALL PASS" if not bad else f"{bad} FAILED"))
sys.exit(1 if bad else 0)
