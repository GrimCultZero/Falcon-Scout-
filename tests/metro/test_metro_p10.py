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

print("\n" + ("ALL PASS" if not bad else f"{bad} FAILED"))
sys.exit(1 if bad else 0)
