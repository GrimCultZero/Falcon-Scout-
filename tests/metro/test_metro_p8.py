# -*- coding: utf-8 -*-
"""Metro P8 (METRO_TASK.md, 8-15 Dec 2026): no repeated case in a chain, no self-narrating lines, no claim without a stored case,
one thread through each message, case wording, the scan of the 56 written chains. A SCRATCH database; the case pages are IT Force's
own public ones (case_seed.py), the people are SYNTHETIC (the messages quoted in the task keep only their wording); no network, no
model (every model answer is a stand-in).

Pinned:
  A. case identity: the two refrigerator pages (one client, fridgefix.us) are ONE case; the writer takes another case or none; the
     same case twice in a chain, or again in a later wave, is "Do not send as is";
  B. every banned phrase is caught (any letter case), a case is introduced once, a clean chain passes;
  C. chains that fail the new checks turn flagged at the next start; "Rewrite flagged" writes only those that are not approved,
     sending or edited by hand;
  D. a sector track record needs a stored case of that sector AND that service; no Google Ads idea in an SEO sentence;
  E. one client industry and one service per message; the case fits both; the gap is only likely and never asserted; the niche comes
     from client facts, never from a menu's word counts;
  F. the English description is the wording; "your X clients" needs a client fact; one niche per wave; the Excluded switch;
  G. the fifteen findings of the 15 Dec scan;
  the Cases list: GET / PATCH / "Read the case pages again".
Run: python tests/metro/test_metro_p8.py
"""
import json
import os
import re
import sys
import tempfile
import time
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


tmp = Path(tempfile.mkdtemp(prefix="metro-p8-"))
os.environ["METRO_ENV_FILE"] = str(tmp / "scratch.env")
eng = create_engine(f"sqlite:///{tmp / 'scratch.db'}", connect_args={"check_same_thread": False})
import db as app_db                             # noqa: E402
app_db.Base.metadata.create_all(eng)

from metro import endings as en  # noqa: E402
from metro import caseid, caselist, cases, claims  # noqa: E402
from metro import chains as ch                 # noqa: E402
from metro import db as mdb                    # noqa: E402
from metro import scoring as sc                # noqa: E402
from metro import writing as w                 # noqa: E402
from metro.case_seed import EXCLUDE, SEED      # noqa: E402


def S():
    return Session(mdb.get_engine())


DAY = datetime(2026, 12, 15, 12, 0, 0)
B = "https://itforce.ua/en/cases/"
PPC = "PPC contextual advertising"
SEOT = "SEO search promotion"

# The stored pages the examples are about, with their real ids, titles and tags (itforce.ua/en/cases, public)
PAGES = [
    (11, "google-ads-optimization-for-a-refrigeration-equipment-repair-website/", "Google Ads Optimization for a Refrigeration Equipment Repair website", "Household services, Industry / Equipment, Local business", PPC, "USA"),
    (30, "google-ads-fridge-repair/", "Google Ads for a Household Refrigerator Repair Service", "Household services, Local business", PPC, "USA"),
    (17, "seo-case-medical-store/", "Search Engine Promotion for an Aesthetic Medicine Online Store", "Cosmetics / Perfumery / Beauty, Online stores, " + SEOT, None, "USA"),
    (18, "comprehensive-marketing-for-a-cosmetics-store/", "Comprehensive marketing for a cosmetics store", "Cosmetics / Perfumery / Beauty, Online stores, " + SEOT, PPC, "USA"),
    (31, "google-ads-for-a-cosmetics-store/", "Google Ads for a cosmetics store", "Cosmetics / Perfumery / Beauty, Online stores", PPC, "Ukraine"),
    (26, "kompleksne-seo-prosuvannya-sajtu-z-prodazhu-trejleriv-dlya-yizhi-v-ssha/", "Comprehensive SEO for a food truck sales website in the USA", "Auto, B2B, Online stores, " + SEOT, None, "USA"),
    (29, "seo-promotion-for-a-company-providing-legal/", "SEO promotion for a company providing legal services for IT", "B2B, Legal services, Online services, " + SEOT, None, "Ukraine"),
    (36, "google-ads-for-a-real-estate-developer-in-ukraine/", "Google Ads for a real estate developer in Ukraine", "Local business, Real estate", PPC, "Ukraine"),
    (64, "seo-promotion-for-an-online-games-boosting-website/", "SEO promotion for an online games boosting website", "Online services, " + SEOT, None, "USA"),
    (72, "search-engine-optimization-for-the-b2b-company-in-europe/", "Search Engine Optimization for the B2B Company in Europe", "Industry / Equipment, Online stores, " + SEOT, None, "Germany"),
    (74, "seo-for-a-coffee-shop-chain-in-australia/", "SEO for a coffee shop chain in Australia", "Coffee accessories / Establishments, " + SEOT, None, "Australia"),
    (76, "google-ads-for-a-balloon-store/", "Google Ads for a balloon store", "Events / Holiday services, Kids’ Products", PPC, "Ukraine"),
    (81, "seo-for-a-website-subject-to-online-service-for-masters-search/", 'SEO for a website subject to "Online service for masters search"', "Household services, Online services, " + SEOT, None, "Ukraine"),
]
with Session(eng) as s:
    mdb.MetroBase.metadata.create_all(eng)
    for cid, slug, title, tags, svc, country in PAGES:      # as stored before P8: a title, tags, a country
        s.add(mdb.MetroCaseLink(id=cid, url=B + slug, title=title, industry_tags=tags, service_tags=svc, country=country))
    s.commit()
mdb.set_engine(eng)
mdb.init_db(eng)                               # the P8 seed fills the pages and excludes the one Oleh named
with S() as s:
    ROWS = caseid.all_rows(s)
C = {r["id"]: r for r in ROWS}
IDENT = caseid.identities(ROWS)
BACKED = caseid.backed(ROWS)

# ═════════════ A 1. case identity ═════════════
check(C[11]["client_domain"] == C[30]["client_domain"] == "fridgefix.us" and IDENT[11] == IDENT[30],
      "Brad's two refrigerator pages (household refrigerator repair / refrigeration equipment repair) are ONE case: the same client")
bare = [{"id": 1, "title": C[30]["title"], "industry_tags": [], "service_tags": [PPC]}, {"id": 2, "title": C[11]["title"], "industry_tags": [], "service_tags": [PPC]},
        {"id": 3, "title": "Google Ads for a paintball club", "industry_tags": [], "service_tags": [PPC]}]
bi = caseid.identities(bare)
check(bi[1] == bi[2] and bi[1] != bi[3], "the two titles count as one case even with no client site read; another client is another case")
check(IDENT[18] == IDENT[31], "two cosmetics stores with the same kind of work: the same case to the reader")
check(len({IDENT[i] for i in (26, 29, 36, 64, 72, 74, 76)}) == 7, "different clients stay different cases")
g = caseid.groups(ROWS)
check([x["ids"] for x in g] == [[11, 30], [18, 31]] and "fridgefix.us" in g[0]["why"], f"the duplicate groups say why ({[x['why'] for x in g]})")
t0 = time.time()
many = [{**r, "id": i * 100 + r["id"], "title": f"{r['title']} {i}"} for i in range(8) for r in ROWS]
caseid.identities(many)
check(time.time() - t0 < 5.0, f"the identities of {len(many)} pages take {time.time() - t0:.2f}s (the start checks every chain)")


# ═════════════ A 2-3. the case is picked by code ═════════════
def pick(niche, svc, taken=(), li=False):
    return caseid.pick_case(ROWS, IDENT, niche, svc, taken=set(taken), linkedin=li)


first = pick("home services", "ppc")
check(first["id"] in (11, 30) and pick("home services", "ppc", {IDENT[first["id"]]}) is None,
      "home services: one refrigerator case, and with it taken NONE (never the other refrigerator page)")
check(pick("legal", "seo")["id"] == 29 and pick("legal", "ppc") is None, "law firms: our legal SEO case for SEO, none for Google Ads")
check(pick("home services", "seo") is None, "the excluded case (masters search) is never picked, although it is the only SEO one for home services")
check(pick("saas / tech", "seo") is None, "no case for SaaS: none, never a swap")

# ═════════════ the checks, one message at a time ═════════════
H = {
    1: {"fact": "Their client logos include several law firms, Mithoff Law and Thiessen Law Firm among them.", "kind": "clients_niche", "paths": ["website.client_logos"]},
    2: {"fact": "They publish a 4x ROAS case study for Texas Mattress Makers.", "kind": "case_study", "paths": ["website.case_studies"]},
    3: {"fact": "Their services list both Healthcare Paid Search and Healthcare SEO.", "kind": "services", "paths": ["website.services"]},
    4: {"fact": "No Google ads turned up for the agency itself, zero in total.", "kind": "runs_ads", "paths": ["ads.total"]},
    5: {"fact": "Started as an offshore virtual assistant and became a US citizen.", "kind": "founder_background", "paths": ["person.summary"]},
    6: {"fact": "They work with e-commerce clients, Feltman's Hotdogs among them.", "kind": "clients_niche", "paths": ["website.client_logos"]},
    7: {"fact": "Healthcare is the niche their pages name.", "kind": "clients_niche", "paths": ["website.niches"]},
}


def flags(body, *, job="hook", channel="email", subject="", hooks=(), case=None, seg="agency", **ctx):
    c = {"segment": seg, "backed": BACKED, "client_niches": [], "hooks": H, "niche": None, "service": None, "sells_both": False, "company": "Acme",
         "proper": set(), "sender": "Artem", **ctx}
    t = {"step": 1, "job": job, "channel": channel, "subject": subject, "body": body, "hook_ids": list(hooks), "case": case, "segment": seg}
    return claims.check_message(t, c)


def rules(body, **kw):
    return {f["rule"] for f in flags(body, **kw)}


def mail(*paras, first="Sam"):
    return f"Hi {first},\n\n" + "\n\n".join(paras) + "\n\nArtem"


# ── B. self-narration, fillers, a case introduced once
CRINGE = "Your home services clients made me want to share one more piece of our work: Google Ads optimization for a refrigeration equipment repair website."
r = flags(mail(CRINGE), client_niches=["home services"])
check(any(f["rule"] == "self_narration" and "made me want to" in f["text"] for f in r), "Brad's Email 3 opening is caught, and the card shows the words")
for x in w.SELF_NARRATION:
    check("self_narration" in rules(mail(f"Well, {x.upper()} a word on this.")), f'self-narration is caught in any letter case: "{x}"')
for x in w.VAGUE_FILLERS:
    check("filler" in rules(mail(f"It was marketing for a store, {x}.")), f'a vague filler is caught: "{x}"')
for x in w.HEDGED_RELEVANCE:
    check("hedged" in rules(mail(f"Well, {x} to you.")), f'a hedged relevance line is caught: "{x}"')
cos = C[18]
ZAK3 = mail("Your store clients keep growing, so I thought one more project of ours was worth sending. It was marketing for a cosmetics store, covering the whole picture.",
            "Here's another one of ours: an online cosmetics store.", first="Zak")
r3 = rules(ZAK3, job="value", case=cos, niche="e-commerce", client_niches=["e-commerce"])
check({"self_narration", "filler", "case_twice_msg"} <= r3, f"Zak's Email 3: self-narration, a filler, and the case announced twice ({sorted(r3)})")
# P10 Part C 1 / H 1: Email 3 is the close; a second case is named plainly, close to their clients' work; never "One more thought"
ONCE = mail("Last note from me. We also ran SEO and Google Ads for an online cosmetics store, close to your store work. If one of your stores ever needs more SEO hands, just reply here.", first="Zak")
ro = rules(ONCE, job="value", case=cos, niche="e-commerce", service="seo", client_niches=["e-commerce"])
check(ro == set(), f"the task's example shape passes: one sentence, the words, one fact; P9: after a plain line, never as the opener ({sorted(ro)})")

# ── D. no claim without a stored case; no mixed service ideas
SAAS = "We've run SEO for saas / tech businesses too. In SaaS accounts, plenty of the budget can go to searches that never turn into a demo. Cutting those is much of the job."
r = flags(mail(SAAS), service="seo")
check(any(f["rule"] == "unbacked" for f in r), "the SaaS sentence: no stored case for saas / tech + SEO (D 1)")
check(any(f["rule"] == "service_mix" for f in r), "the SaaS sentence: budget is a Google Ads idea in an SEO sentence (D 2)")
check("unbacked" not in rules(mail("We've run SEO for B2B companies."), service="seo") and ("b2b", "seo") in BACKED, "a backed claim passes: SEO for B2B")
check("service_mix" in rules(mail("We run Google Ads for stores. Rankings and backlinks take most of the time."), service="ppc"), "an SEO idea in a Google Ads message is caught")
ERIC = "We've run SEO for legal businesses. On the ads side, clicks are expensive. Most of our effort goes into keeping spend on the case types a firm actually takes."
re_ = rules(mail(H[1]["fact"].replace("Their", "Your"), ERIC), hooks=[1], niche="legal", client_niches=["legal"])
check({"unbacked", "two_services"} <= re_, f"Eric's email: no legal Google Ads case (D 1) and two services (E 6) ({sorted(re_)})")
re_ = rules(mail("Noticed your client logos include several law firms.", "We've run SEO for legal businesses.", en.ending(0, service="seo")),
            hooks=[1], niche="legal", service="seo", client_niches=["legal"])
check(re_ == set(), f"Eric's SEO-only version passes ({sorted(re_)})")

# ── E. one thread
RYAN1 = mail("Noticed your client logos include several law firms, Mithoff Law and Thiessen Law Firm among them.", "We've run SEO for saas / tech businesses too.",
             "If you've got SaaS or tech clients, we can take that work on under your name.", first="Ryan")
rr = rules(RYAN1, hooks=[1], niche="legal", client_niches=["legal"], service="seo")
check({"two_industries", "dangling_too", "unbacked"} <= rr, f"Ryan's Email 1 fails: opens on law firms, then talks about SaaS; 'too' refers to nothing ({sorted(rr)})")
rr = rules(mail("Noticed your client logos include several law firms, Mithoff Law and Thiessen Law Firm among them.", "We've run SEO for law firms.",
                "If one of those firms needs SEO, we can take that work on under your name.", en.ending(0, service="seo"), first="Ryan"),
           hooks=[1], niche="legal", client_niches=["legal"], service="seo")
check(rr == set(), f"the same email written around law firms passes ({sorted(rr)})")
check("no_shared_trait" in rules(mail("Your 4x ROAS for Texas Mattress Makers is a strong result.", "We ran SEO for an online game boosting service; growth since we started +181%."), hooks=[2], case=C[64],
                          niche="e-commerce", client_niches=["e-commerce"]), "Ryan's Email 2: a gaming SEO case under a paid search fact about a retailer does not fit")
check("two_services" in rules(mail("When that kind of paid search work stacks up next to your SEO, we can carry part of it.")), "a bridge sentence that drags in the other service is caught")
ZAK1 = ["You work with e-commerce clients like Feltman's Hotdogs.", "We've run SEO for online stores. We can add SEO for your clients under your name.",
        "In store ad accounts, we find most of the work sits in the product feed and Shopping.", en.ending(0, service="seo")]   # P10: message 1 ends on the ending
kw = dict(hooks=[6], niche="e-commerce", service="seo", client_niches=["e-commerce"], gap=True)
z = rules(mail(*ZAK1), **kw)
check("two_services" in z, f"Zak's Email 1: the Google Ads tip in an SEO email fails E 6 ({sorted(z)})")
z = rules(mail(ZAK1[0], ZAK1[1], ZAK1[3]), **kw)
check(z == set(), f"without that sentence it passes: the gap is offered and asked, never asserted ({sorted(z)})")
for x in ["You don't offer SEO.", "Since you don't do SEO, we can help."]:
    check("gap_assert" in rules(mail("You work with online stores.", x), niche="e-commerce"), f'an asserted gap is caught: "{x}"')
check("push" in rules(mail("You work with online stores.", "You could add SEO for them."), sells_both=True, niche="e-commerce")
      and "push" not in rules(mail("You work with online stores.", "We can add SEO for your clients."), sells_both=False, niche="e-commerce"),
      "a service is pushed only on an agency that does not sell it")
ecd = {"ok": True, "services": ["Email Marketing", "Paid Search", "Paid Ads", "Direct Mail"], "pages_read": ["home", "service"], "marketing_terms": ["seo", "ppc"]}
gap = claims.likely_gap(ecd)
check(bool(gap) and gap["service"] == "seo" and "likely" in gap["evidence"].lower(), f"ECD: SEO is LIKELY missing, with the evidence ({gap})")
check(not claims.likely_gap({**ecd, "services": ecd["services"] + ["SEO"]}), "both services sold: no gap")
baal = {"client_logos": ["Mithoff Law", "Thiessen Law Firm", "Texas Mattress Makers"], "case_studies": ["Local SEO for a law firm"], "niches": {"saas / tech": 60, "legal": 3}}
cn = claims.client_niches({}, baal)
check(list(cn)[:1] == ["legal"] and "saas / tech" not in cn, f"the niche comes from logos and case studies, never from 60 menu words (Ryan) ({cn})")
check(not claims.client_niches({7: H[7]}, {"niches": {"medical": 30}}), "a menu-only agency has no client niche")

check("dangling_too" not in rules(mail("Noticed you work with plumbers and roofers, as well as dental clinics.")) and "dangling_too" in rules(mail("We've run SEO for dental clinics as well.")),
      "'as well as' is a list, not a dangling 'too' (seen on Brad's Email 1 in the browser check)")

# ── F. the case wording, their clients, one niche per wave
EM3 = mail("Your SEO clients in tech might make this one relevant: we've also done SEO for an online service where people search for masters.", first="Ryan")
rr = rules(EM3, job="value", case=C[81], niche="legal", client_niches=["legal"])
check({"case_wording", "their_clients", "hedged", "excluded_case"} <= rr, f"Ryan's Email 3: the wording, 'your ... clients in tech', the hedge, the excluded case ({sorted(rr)})")
check("their_clients" not in rules(mail("Your law firm clients ask about SEO."), client_niches=["legal"], niche="legal"), "'your law firm clients' with law-firm logos stored passes")


def wave(*bodies, cases_=(), earlier=None, jobs=("hook", "approach", "value"), channel="email", hooks=((), (), ()), **ctx):
    ts = [{"step": i + 1, "job": jobs[i], "channel": channel, "subject": "", "body": b, "hook_ids": list(hooks[i]), "wave": "email", "segment": "agency",
           "case": cases_[i] if i < len(cases_) else None, "case_id": cases_[i]["id"] if i < len(cases_) and cases_[i] else None} for i, b in enumerate(bodies)]
    c = {"segment": "agency", "backed": BACKED, "client_niches": [], "hooks": H, "niche": None, "service": None, "sells_both": False, "company": "Acme",
         "proper": set(), "sender": "Artem", "ident": IDENT, "earlier": earlier or {}, **ctx}
    return claims.check_chain(ts, c)


res = wave(RYAN1, mail("Your 4x ROAS for a mattress store is a strong result."), EM3, niche="legal", client_niches=["legal"])
check(any(f["rule"] == "wave_niches" for f in res["chain"]), f"Ryan's wave fails: one client niche per wave ({[f['text'] for f in res['chain']]})")

# ── A 4 + a clean chain
fr = f"We ran Google Ads for {C[30]['description']}; conversions grew 1405%."
res = wave(mail("Your client logos include several plumbers."), mail("One of your case studies is for a plumber.", fr), mail(fr), cases_=(None, C[30], C[11]), niche="home services",
           client_niches=["home services"], service="ppc")
check(any(f["rule"] == "case_repeat" and "steps 2, 3" in f["text"] for f in res["chain"]), f"Brad's chain: the same case twice = Do not send as is ({[f['text'] for f in res['chain']]})")
res = wave(mail("One of your case studies is for a plumber.", fr), jobs=("approach",), hooks=((),), cases_=(C[30],), earlier={IDENT[11]: [(1, 2)]}, niche="home services",
           client_niches=["home services"], service="ppc")
check(any(f["rule"] == "case_repeat" for f in res["chain"]), f"the cross-wave ledger: the other refrigerator page was linked in wave 1 ({[f['text'] for f in res['chain']]})")
res = wave(mail("Noticed your client logos include several law firms.", "If one of those firms needs SEO, we can take that work on under your name.", en.ending(0, service="seo")),
           mail("Thiessen Law Firm is on your client page.", f"We ran SEO for {C[29]['description']}; organic traffic grew 138%.", "Your clients only ever see your name.", "Would one firm be a good place to start?"),
           mail("Last note from me on this. If one of those firms ever needs more SEO hands, just reply here."), cases_=(None, C[29], None), hooks=((1,), (), ()), niche="legal", client_niches=["legal"], service="seo")
check(res["chain"] == [] and all(not v for v in res["by_step"].values()), f"a clean chain passes every P8 check ({res})")

# ── G. the scan of 15 Dec
tz = "We're in the European time zone, so work is back by your morning."
ba = "We already work behind a few agencies."
res = wave(mail(tz), mail(tz, "We can start with a free pilot audit."), mail(ba, "Or a free pilot audit."))
check(len([f for f in res["chain"] if f["rule"] == "once_per_wave"]) >= 2, f"G 1: the time zone line and the pilot audit once per wave ({[f['text'] for f in res['chain']]})")
check("delivery_many" in rules(mail(tz, ba)) and "delivery_many" not in rules(mail(ba)), "G 1: one delivery detail per message; 'behind a few agencies' stays allowed")
hints = {w.delivery_hint(i) for i in range(60)}
check(len(hints) >= 4 and sum("few agencies" in h for h in hints) == 1, f"G 1: {len(hints)} delivery lines rotate, 'behind a few agencies' is one of them")
for x in ["Once the weather turns, calls jump.", "Most of the work sits in the product feed.", "Cheap leads rarely turn into listings."]:
    check("template" in rules(mail(x)), f'G 1: a niche tip line is caught: "{x}"')
for x in ["Home services is the niche you name most.", "Medical comes up more than any other client field.", "SaaS and tech come up more than any other client niche on your website."]:
    check("counting" in rules(mail(x)), f'G 2: Metro\'s own counting is caught: "{x}"')
check("counting" not in rules(mail("Which client asks about ads most often?")) and "counting" not in rules(mail("You work with a lot of law firms."), client_niches=["legal"], niche="legal"),
      "G 2: an ordinary question and the plain line pass")
check("echo" in rules(mail("Your services already cover both Healthcare Paid Search and Healthcare SEO.")) and "echo" in rules(mail("Plain words."), hooks=[3]), "G 3: their own list read back is no opener")
check("absence" in rules(mail("Saw that no Google ads turned up for The Profound Agency itself, zero in total."), hooks=[4])
      and "absence" in rules(mail("Digital ShortCutz isn't running any Google ads for itself.")), "G 4: a missing thing is never stated")
check("personal" in rules(mail("You started as an offshore virtual assistant and became a US citizen.")) and "personal" in rules(mail("Plain words."), hooks=[5]), "G 5: personal life facts are caught")
check("role_both" in rules(mail("We can be your Google Ads and SEO team."), service="seo"), "G 8: 'Google Ads and SEO' only when the angle is both")
for seg_, n in (("agency", w.INTRO_AGENCY), ("niche", w.INTRO_DIRECT)):
    seen, fails = set(), []
    for i in range(40):
        for svc in ("ppc", "seo", "both"):
            x = w.build_intro(first="Koby", title="Founder", company="Acme Digital", families=["SEO"], seed=i, segment=seg_, service=svc)["text"]
            seen.add(x.split("\n\n", 1)[1])
            t = {"step": 1, "job": "intro", "channel": "linkedin", "subject": None, "body": x, "company": "Acme Digital", "segment": seg_}
            f = flags(x, job="intro", channel="linkedin", seg=seg_, company="Acme Digital") + list(w.lint_message(t))
            if f or not x.startswith("Hi Koby,"):
                fails.append((x, f))
    check(len(n) >= 5 and len(seen) >= 5 and not fails, f"G 9: {seg_}: {len(seen)} L1 wordings rotate, all pass the voice checks and start with 'Hi Koby,' {fails[:1]}")
check("greeting" in rules("Koby, glad to be in touch.", job="intro", channel="linkedin")
      and "intro_company" in rules("Hi Koby,\n\nI see you're running Acme, so Acme's SEO work is close to ours.", job="intro", channel="linkedin"), "G 9: no 'Hi', or the company twice, is caught")
for x in ["Who knows where our paths cross next.", "Good luck with the rest of the year."]:
    check("cheesy" in rules("Hi Koby,\n\n" + x, job="intro", channel="linkedin"), f'G 9: caught: "{x}"')
for x in ["If it helps, send me the word 'capacity'.", "It's December, so I'll keep this short."]:
    check("gimmick" in rules(f"Hi Sam,\n\n{x}", job="li_close", channel="linkedin"), f'G 10: caught: "{x}"')
check("hedged_claim" in rules(mail("We've run Google Ads or SEO for legal businesses.")), "G 11: 'Google Ads or SEO' is a hedged claim")


def sub(x, **k):
    return rules(mail("Plain words."), subject=x, job="approach", **k)


check("subject" in sub("More real estate work from US") and "subject_case" in sub("Your Hotel clients"), "G 12: 'from US' and Title Case subjects are caught")
check("subject_brand" in sub("Search for jetfuel's food brands", company="Jetfuel") and not sub("SEO for Jetfuel's food brands", company="Jetfuel"), "G 12: the brand as they write it; a clean subject passes")
check("ukraine" in rules(mail("We ran Google Ads for a residential complex in the Kyiv suburbs.")), "G 13: no place in Ukraine in the copy")
check("ukrain" not in C[36]["description"].lower() and pick("real estate", "ppc")["id"] == 36, "G 13: a Ukraine-only case is named without its place")
us = {**C[36], "id": 900, "url": B + "us-developer/", "country": "USA"}
check(caseid.pick_case(ROWS + [us], {**IDENT, 900: "c900"}, "real estate", "ppc")["id"] == 900, "G 13: a US case of the same niche goes first")
check(not cases.english_url(C[26]["url"]) and cases.english_url(C[30]["url"])
      and "case_url" in rules("Hi Sam,\n\nWe ran SEO for a food truck builder in California.", job="li_hook", channel="linkedin", case=C[26], niche="b2b"), "G 14: a transliterated address is caught on LinkedIn")
check(not caseid.fits(C[26], "e-commerce", "seo")[0] and not caseid.fits(C[76], "entertainment", "ppc")[0] and not caseid.fits(C[29], "saas / tech", "seo")[0]
      and caseid.fits(C[74], "food & beverage", "seo")[0] and caseid.fits(C[29], "legal", "seo")[0],
      "G 15: the misfits of the scan (food truck, balloons, legal for SaaS) never fit; P10 Part F 2: the coffee chain (#74, its sectors name food & beverage) now fits food brands")
sel = {"ok": True, "title": "Link Building Services", "services": ["White Label Link Building Service", "Outreach"] + [f"s{i}" for i in range(8)], "geo_phrases": ["Trusted by 500+ agencies & 1,000+ businesses"]}
check("500+ agencies" in (claims.white_label_vendor(sel) or ""), "G 6: Selfcraft (trusted by 500+ agencies) is a vendor TO agencies")
check(claims.white_label_vendor({"ok": True, "title": "White Label SEO for agencies"}) and not claims.white_label_vendor({"ok": True, "title": "SEO agency in Austin", "services": ["SEO", "PPC", "White label SEO", "Web"]})
      and not claims.white_label_vendor({"ok": True, "h1": "Trusted by 300+ government agencies"}), "G 6: a white-label headline is one; one white-label service or government clients are not")

# ═════════════ the writer end to end (no model) ═════════════
SCAN = {"ok": True, "version": 2, "services": ["SEO", "Paid search", "Web Design"], "pages_read": ["home", "services"], "industries": ["SaaS & Startups"], "niches": {"saas / tech": 60}, "title": "Acme"}
HOME = [("They publish a case study for a plumbing company.", "case_study", "website.case_studies"),
        ("Their client logos include three roofers and two HVAC companies.", "clients_niche", "website.client_logos"),
        ("They hired a paid media lead in October.", "hiring", "website.careers")]
LAW = [("Their client logos include several law firms, Harbor Law among them.", "clients_niche", "website.client_logos"),
       ("They published an SEO case study for a family law firm.", "case_study", "website.case_studies")]


def lead(s, camp, name, hooks, scan=None):
    cn = name.split()[-1] + "co"
    c = mdb.MetroCompany(name=cn, name_key=cn.lower(), domain=f"{cn.lower()}.example", website_scan_json=json.dumps({**SCAN, **(scan or {})}), website_scan_at=DAY)
    s.add(c)
    s.flush()
    x = mdb.MetroLead(campaign_id=camp, company_id=c.id, full_name=name, first_name=name.split()[0], last_name=name.split()[-1], title="Founder", company_name=cn, status="new",
                      persona_score=70, persona_verdict="keep", fit_score=70, source_file="t.csv", created_at=DAY, email=f"x@{c.domain}", email_status="domain_ok", email_type="business")
    s.add(x)
    for fact, kind, path in hooks:
        s.add(mdb.MetroHook(company_id=c.id, fact=fact, kind=kind, source_field=path, seen_at=DAY, scope="company", campaign_id=camp,
                            evidence_json=json.dumps([{"id": "E1", "path": path, "value": "x", "at": "2026-12-01"}])))
    s.flush()
    return x.id


with S() as s:
    camp = mdb.MetroCampaign(name="P8 agency", type="agency", status="active", brief_json="{}")
    s.add(camp)
    s.flush()
    AG = camp.id
    brad, ryan = lead(s, AG, "Brad Fridge", HOME), lead(s, AG, "Ryan Spots", LAW)
    vend = lead(s, AG, "Val Vendor", LAW, scan={"geo_phrases": ["Trusted by 500+ agencies"]})
    gapl = lead(s, AG, "Zoe Gap", [LAW[0], ("They published a case study for a family law firm.", "case_study", "website.case_studies")], scan={"services": ["Paid search", "Email marketing", "Direct mail"], "marketing_terms": ["seo"]})
    s.commit()


def model(text_for, prompts=None):
    def m(prompt, **kw):
        if prompts is not None:
            prompts.append(prompt)
        jobs = re.findall(r"^  (hook|approach|value) \(", prompt, re.M)
        return json.dumps({"angle_check": {"verdict": "ok"}, "touches": [{"job": j, "subject": "Google Ads for your clients" if j != "approach" else None, "body": text_for[j]} for j in jobs]})
    return m


prompts = []
with S() as s:
    ctx = ch.wave_context(s, s.get(mdb.MetroLead, brad), s.get(mdb.MetroCampaign, AG))
    linked = [c["id"] for c in ctx["case_for"].values() if c]
    check(ctx["wave_niche"] == "home services" and len(linked) == 1 and linked[0] in (11, 30), f"Brad: ONE refrigerator case in the wave, never both pages ({linked})")
    link_id = linked[0]
HOME_MAILS = {"hook": mail("Noticed your client logos include three roofers and two HVAC companies.", "We can take that Google Ads work on under your name.",
                           "Who looks after ads for them today?", first="Brad"),   # P10: code drops the question and puts the ending
              "approach": mail("The plumbing company in your case studies is the kind of account we'd work on.", f"We ran Google Ads for {C[link_id]['description']}.",
                               "Happy to scope one client account, if you send it over.", first="Brad"),   # P9: one call to action (P12: an offer)
              "value": mail("You hired a paid media lead in October.", "If one of your accounts ever needs more hours than the team has, I'm happy to look at it with you.", first="Brad")}
with S() as s:
    r = ch.write_chain(s, s.get(mdb.MetroLead, brad), s.get(mdb.MetroCampaign, AG), ask=model(HOME_MAILS, prompts))
    s.commit()
    v = ch.chain_view(s, s.get(mdb.MetroLead, brad))
check(C[link_id]["description"] in prompts[0], "the prompt carries the stored English wording of the case")
print("   flags:", [(t["step"], [f["text"] for f in t["checks"]]) for t in v["touches"] if t["checks"]], v["notes"].get("chain_flags"))
check(r["written"] and r["ok"] and v["status"]["state"] == "written", f"Brad's new chain passes every check ({v['status']['label']})")
with S() as s:
    ctx = ch.wave_context(s, s.get(mdb.MetroLead, ryan), s.get(mdb.MetroCampaign, AG))
    check(ctx["wave_niche"] == "legal", f"Ryan: 60 menu words of SaaS lose to the law-firm logos ({ctx['wave_niche']})")
    r = ch.write_chain(s, s.get(mdb.MetroLead, vend), s.get(mdb.MetroCampaign, AG), ask=model(HOME_MAILS))
    check(not r["written"] and "white-label vendor" in r["reason"] and ch.chain_status(s, s.get(mdb.MetroLead, vend))["state"] == "not_fit", f"the vendor gets no chain ({r['reason']})")
    sc.score_lead(s, s.get(mdb.MetroLead, vend), "agency")
    check(s.get(mdb.MetroLead, vend).fit_score == 0 and "white-label vendor" in s.get(mdb.MetroLead, vend).score_notes_json, "G 6: the fit score of a vendor is 0, with the reason")
    s.rollback()
    gh = ch.ensure_gap_hook(s, s.get(mdb.MetroLead, gapl))
    ch.ensure_gap_hook(s, s.get(mdb.MetroLead, gapl))
    s.flush()
    c = ch.wave_context(s, s.get(mdb.MetroLead, gapl), s.get(mdb.MetroCampaign, AG))
    check(gh.kind == "service_gap" and s.query(mdb.MetroHook).filter_by(company_id=gh.company_id, kind="service_gap").count() == 1 and c["angle"]["service_key"] == "seo",
          "a likely gap is stored once as a service_gap hook and drives the angle (SEO)")
    check(gh.id not in {h.id for h in c["facts"]}, "and it is never a fact a message recites")
    s.add(mdb.MetroHook(company_id=gh.company_id, fact="They published an SEO case study.", kind="case_study", source_field="website.case_studies", seen_at=DAY, scope="company", campaign_id=AG))
    s.flush()
    c = ch.wave_context(s, s.get(mdb.MetroLead, gapl), s.get(mdb.MetroCampaign, AG))
    check(c["angle"]["service_key"] == "both", "their own SEO case study beats the likely gap: the angle is extra capacity")
    s.rollback()
with S() as s:                                  # the next wave never links the first one's case again
    x = s.get(mdb.MetroLead, brad)
    x.current_cycle = 2
    s.flush()
    c = ch.wave_context(s, x, s.get(mdb.MetroCampaign, AG))
    check(not [y for y in c["case_for"].values() if y], "wave 2: the refrigerator case (either page) is not linked again")
    s.rollback()

# ═════════════ C 2. an old chain turns flagged at the next start; Rewrite flagged ═════════════
from fastapi import FastAPI                     # noqa: E402
from fastapi.testclient import TestClient       # noqa: E402
from metro.router import router                 # noqa: E402
app = FastAPI()
app.include_router(router)
api = TestClient(app)


def old_chain(s, lid, *, case_ids=(30, 11), body3=CRINGE):
    x = s.get(mdb.MetroLead, lid)
    ch.clear_chain(s, x)
    steps = [{"step": i, "job": j, "channel": "email", "day": d, "wave": "email", "reply": j == "approach"} for i, j, d in ((1, "hook", 0), (2, "approach", 4), (3, "value", 9))]
    x.chain_json = json.dumps({"plan": {"version": ch.WAVE_VERSION, "shape": "email", "track": "email_first", "steps": steps}})
    x.chain_written_at = DAY
    for st, b, c in zip(steps, [HOME_MAILS["hook"], HOME_MAILS["approach"], mail(body3)], (None, *case_ids)):
        s.add(mdb.MetroTouch(lead_id=lid, cycle=1, step=st["step"], channel="email", subject=None if st["reply"] else "Google Ads for your clients", day=st["day"], status="draft", hook_ids_json="[]",
                             body=b + (f"\n\n{C[c]['title']}: {C[c]['url']}" if c else ""), model_body=b, case_link_id=c, checks_json="[]", checks_passed=True))
    s.commit()


def bodies(lid):
    with S() as s:
        return [t.body for t in s.query(mdb.MetroTouch).filter_by(lead_id=lid).order_by(mdb.MetroTouch.step).all()]


with S() as s:
    old_chain(s, brad)
    check(ch.chain_status(s, s.get(mdb.MetroLead, brad))["state"] == "written", "Brad's old chain stood as 'ready to review'")
    mdb.put_setting(s, "chain_checks_version", 2)
    s.commit()
before = bodies(brad)
mdb.p4c_recheck_chains(eng)
pan = api.get(f"/metro/leads/{brad}/panel").json()["chain"]
check(pan["status"]["state"] == "issues" and any("steps 2, 3" in f["text"] for f in pan["notes"]["chain_flags"])
      and any("made me want to" in f["text"] for t in pan["touches"] for f in t["checks"]), "after the next start it is 'Do not send as is', with both reasons on the cards")
check(before == bodies(brad), "the start changes no text")
sm = api.get(f"/metro/campaigns/{AG}/chains/summary").json()
check(sm["flagged_rewrite"] == 1 and sm["not_fit"] == 1, f"the summary counts it for 'Rewrite flagged', and the vendor apart ({sm['flagged_rewrite']}, {sm['not_fit']})")


def approve(t, x):
    t.approved_at = DAY
    x.chain_approved_at = DAY


def edit(t, x):
    t.edited_at = DAY


def sending(t, x):
    t.status = "scheduled"


for what, change in (("edited by hand", edit), ("approved", approve), ("sending", sending)):
    with S() as s:
        x = s.get(mdb.MetroLead, brad)
        change(s.query(mdb.MetroTouch).filter_by(lead_id=brad).first(), x)
        s.flush()
        check(not ch.rewritable(s, x), f"Rewrite flagged never takes a chain that is {what}")
        s.rollback()
real_ask, seen_calls = ch.aiclient.ask, []
ch.aiclient.ask = lambda p, **kw: (seen_calls.append(p), model(HOME_MAILS)(p))[1]
r = api.post(f"/metro/campaigns/{AG}/chains/rewrite-flagged").json()
for _ in range(400):
    if not ch.ChainsRun.state.get("running"):
        break
    time.sleep(0.05)
check(r["started"] and r["total"] == 1 and len(seen_calls) == 1, f"Rewrite flagged writes only the flagged chain ({r}, {len(seen_calls)} calls)")
pan = api.get(f"/metro/leads/{brad}/panel").json()["chain"]
check(pan["status"]["state"] == "written" and len([t for t in pan["touches"] if t["case"]]) == 1, f"it is ready to review again, with one case ({pan['status']['label']})")
check(api.post(f"/metro/campaigns/{AG}/chains/rewrite-flagged").json()["started"] is False and api.get(f"/metro/campaigns/{AG}/chains/summary").json()["flagged_rewrite"] == 0, "nothing flagged left: nothing starts")
with S() as s:                                  # a vendor whose chain was written before the rule
    old_chain(s, vend, case_ids=(29, None), body3="If SEO comes up, I'm here.")
    res = ch.recheck(s, s.get(mdb.MetroLead, vend), s.get(mdb.MetroCampaign, AG))
    s.commit()
    check(any(f["rule"] == "vendor" for f in res["flags"]), "a vendor's old chain is flagged with the reason")
ch.aiclient.ask = real_ask

# ═════════════ "Change case" keeps the rules ═════════════
opts = api.get(f"/metro/leads/{brad}/cases").json()
ids = [c["id"] for c in opts["matching"] + opts["others"]]
check(81 not in ids and opts["matching"] and all(c["used"] for c in opts["matching"] if c["id"] in (11, 30)), "the picker never offers the excluded case, and says which case is linked already")
r = api.post(f"/metro/leads/{brad}/chain/case", json={"case_id": 81})
check(r.status_code == 409 and "excluded" in r.json()["detail"], "an excluded case cannot be picked by hand")
with S() as s:
    old_chain(s, ryan, case_ids=(30, 29), body3="If SEO comes up, I'm here.")
r = api.post(f"/metro/leads/{ryan}/chain/case", json={"case_id": 29})
check(r.status_code == 409 and "step 3" in r.json()["detail"], f"a case another step links cannot be picked again ({r.status_code} {r.json().get('detail')})")
r = api.post(f"/metro/leads/{ryan}/chain/case", json={"case_id": 72})
check(r.status_code == 200 and [t["case"]["id"] for t in r.json()["chain"]["touches"] if t["case"]] == [72, 29], f"another case goes under the approach email only ({r.status_code})")

# ═════════════ F 1 / F 6. the Cases list ═════════════
v = api.get("/metro/cases").json()
by = {c["id"]: c for c in v["cases"]}
check(v["counts"]["excluded"] == 1 and by[81]["excluded"] and by[81]["excluded_reason"], f"the masters-search case is excluded with the reason ({by[81]['excluded_reason']})")
check("masters" not in by[81]["description"] and by[81]["translated_title"] and not by[30]["translated_title"], f"its description says what it is ({by[81]['description']}); a title that reads as a translation is marked")
check(by[30]["same_as"] == [11] and by[11]["same_as"] == [30], "the list shows the pages that are the same case")
check(by[72]["chains"] == 1 and by[26]["english_url"] is False, "the list shows how many chains link a case, and the transliterated addresses")
r = api.patch("/metro/cases/72", json={"excluded": True})
check(r.status_code == 409, "an exclusion needs a reason")
r = api.patch("/metro/cases/72", json={"excluded": True, "reason": "old design"}).json()
check(r["case"]["excluded"] and r["chains"] == 1 and r["flagged"] == 1, f"excluding a case flags the unsent, unapproved chain that links it ({r['chains']}, {r['flagged']})")
pan = api.get(f"/metro/leads/{ryan}/panel").json()["chain"]
check(any(f["rule"] == "excluded_case" for t in pan["touches"] for f in t["checks"]), "the card says the case is excluded")
for bad_, why in (("", "empty"), ("see https://x.example", "an address"), ("магазин", "Cyrillic"), ("a " * 80, "too long")):
    check(api.patch("/metro/cases/30", json={"description": bad_}).status_code == 409, f"a description that is {why}: refused")
r = api.patch("/metro/cases/30", json={"description": " a fridge repair   company in California. "}).json()
check(r["case"]["description"] == "a fridge repair company in California" and r["case"]["description_source"] == "edited", "an edited description is stored as Oleh's")
check(api.patch("/metro/cases/999", json={"excluded": False}).status_code == 404, "no such case: 404")

# "Read the case pages again": new cases come in; an exclusion and an edited description stay
LIST = "".join(f'<div class="case__item" case-id="1"><a href="{u}" class="case__item-link">{t}</a><div><a href="#" class="case__item-category">{c}</a>'
               f'<a href="#" class="case__item-category">SEO</a></div></div>'
               for u, t, c in [(C[81]["url"], "Online service for masters search, again", "Household services"), (C[30]["url"], C[30]["title"], "Household services"),
                               (B + "seo-for-a-flower-shop-in-canada/", "SEO for a Flower Shop in Canada", "Flowers / Gifts")])


def fetch(url):
    return (200, url, LIST) if url == cases.INDEX_URL else (503, url, "") if "coffee-shop-chain" in url else (200, url, "<html></html>")


r = caselist.start_read_run(fetch=fetch, background=False, sleep=lambda _s: None)
with S() as s:
    x81, x30 = s.get(mdb.MetroCaseLink, 81), s.get(mdb.MetroCaseLink, 30)
    new = s.query(mdb.MetroCaseLink).filter_by(url=B + "seo-for-a-flower-shop-in-canada/").first()
    check(r["started"] and x81.excluded_at is not None, "a page read never brings an excluded case back")
    check(x30.description == "a fridge repair company in California", "an edited description stays")
    check(new is not None and new.description == "a flower shop in Canada" and new.description_source == "from the title", f"a new case gets a first wording from its title, marked to check ({new.description if new else None})")
    check(s.query(mdb.MetroCaseLink).count() == len(PAGES) + 1, "nothing is deleted")
check(cases.description_from_title("Google Ads for the Online Store of Tires in Kharkiv") == "an online store of tires" and cases.description_from_title("SEO promotion for an online games boosting website") is None,
      f"the first wording: lower case, no place in Ukraine, never from a translated title ({cases.description_from_title('Google Ads for the Online Store of Tires in Kharkiv')!r})")
r = api.patch("/metro/cases/81", json={"excluded": False}).json()
mdb.p8_cases_seed(eng)
with S() as s:
    check(not r["case"]["excluded"] and s.get(mdb.MetroCaseLink, 81).excluded_at is None, "Oleh can include it again, and the next start does not exclude it a second time")

# ═════════════ the data ═════════════
check(len(SEED) == 90 and len(EXCLUDE) == 1 and all(re.match(r"an? ", d["description"]) and not re.search(r"[Ѐ-ӿ]", d["description"]) for d in SEED.values()),
      "all 90 stored pages have a short English description that fits inside a sentence")
check(not [d["description"] for d in SEED.values() if claims.UKRAINE.search(d["description"])], "no description names a place in Ukraine")

print("\n" + ("ALL PASS" if not bad else f"{bad} FAILED"))
sys.exit(1 if bad else 0)
