# -*- coding: utf-8 -*-
"""Metro P9 (METRO_TASK.md, 16 Dec 2026): what the first real P8 rewrites showed. A SCRATCH database; the case pages are IT Force's
own public ones (case_seed.py); the four chains below are the real ones Oleh quoted (ATAK, NetConnect, AGENCY NEXT, Alpha Efficiency),
word for word EXCEPT the names of their clients, which are replaced by made-up ones. No network, no model (the model answer is a
stand-in).

Pinned, Part B:
  1. a fact is used only with a sentence that ties it to the offer: their own ads, badges, a rating, a profile category never carry or
     open an agency message (and the writer skips them; the panel says why);
  2. no sentence said twice in a wave; the offer (behind the scenes / white-label / under your name) once per wave;
  3. no stutter (same subject, verb and service in two sentences in a row);
  4. one call to action; Email 2 at most 5 paragraphs; the case sentence before the call to action (code moves it there);
  5. "We ran Google Ads for <words>; conversions grew 85%.": a subject, a whole number, "about 15x" above 300%;
  6. a store case never fits a service niche (Brad's Email 3); no message opens on the case;
  7. one raw title on their work page is no client niche (ATAK's "real estate");
  8. the angle says what the scan says (ATAK: Google Ads is likely missing; their own ads do not show they sell it);
  9. on LinkedIn the case link is on its own last line.
Part A (the Rewrite chain button) is pinned in tests/metro/p9-ui.test.js.
Run: python tests/metro/test_metro_p9.py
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


tmp = Path(tempfile.mkdtemp(prefix="metro-p9-"))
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


DAY = datetime(2026, 12, 16, 12, 0, 0)
B = "https://itforce.ua/en/cases/"
PPC = "PPC contextual advertising"
PAGES = [
    (30, "google-ads-fridge-repair/", "Google Ads for a Household Refrigerator Repair Service", "Household services, Local business", PPC, "USA"),
    (40, "performance-max-for-a-construction-equipment-store/", "Performance Max for a construction equipment store", "Construction, B2B, Online stores", PPC, "Ukraine"),
    (41, "google-ads-residential-complex-kyiv/", "Google Ads for a residential complex in Kyiv", "Local business, Real estate", PPC, "Ukraine"),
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
FRIDGE, STORE, HOMES = C[30], C[40], C[41]

# ═════════════ the four real chains (P8, 16 Dec), clients' names made up ═════════════
ATAK = ["""Hi David,

Was reading about ATAK's case studies, mostly HubSpot and Salesforce integration and migration work for clients like Northwind Staffing and Bluebird Mattress.

We've run Google Ads for real estate businesses.

We can take that work on as the behind-the-scenes Google Ads and SEO team for your real estate clients, under your name.

How do you handle it when one of them wants more search work than your team can carry?

Artem""", """Hi David,

Noticed you're running Google ads yourselves, with 9 ads showing.

If a real estate client's Google Ads account needs that same attention, we can take part of it on, white-label.

We work on a European time zone, so what you hand over at the end of your day is back by your morning.

Google Ads for a residential complex developer took conversions up 84.97%.

Send us one account you're stretched on and we'll scope it, or start with a free pilot audit under your brand.

Which part of a real estate Google Ads account takes your team the most time?

Artem""", """Hi David,

ATAK is working toward Anthropic Claude Development Partner status, with the team in certification coursework.

While that has your team's attention, we can carry Google Ads and SEO for your real estate clients, under your name. I'm here whenever it suits.

Artem"""]
BRAD = ["""Hi Brad,

Was looking at NetConnect's case studies: moving companies like Oakline Moving and Lakeside Movers.

We've run Google Ads for home services businesses.

We can take that work on as your behind-the-scenes Google Ads and SEO team, under your name.

How do you handle it when several of those clients want more search work at the same time?

Artem""", """Hi Brad,

Noticed NetConnect carries Google Partner and HubSpot Partner badges.

When a home services client needs more Google Ads and SEO than your team can carry, we can take part of it on as your white-label team.

We already work behind a few agencies.

Hand us one account that needs more than your team has hours for, and we'll scope it.

We ran Google Ads for a refrigerator repair service in Orange County, California; conversions grew 1405%.

Which home services account takes your team the most time right now?

Artem""", """Hi Brad,

We ran Google Ads for an online store for construction equipment; ROAS grew 50%.

If a home services client ever needs more Google Ads than your team can carry, I'm here.

Artem"""]
KOBY = ["""Hi Koby,

Saw your case studies also span assisted living, a local service business and coaching.

We've run Google Ads for real estate businesses. We ran Google Ads for a residential complex developer (https://itforce.ua/en/cases/google-ads-residential-complex-kyiv/) and conversions grew 84.97%.

We can be your behind-the-scenes Google Ads and SEO team, under your name.

Which part of a real estate client's account takes your team the most time?""", """Hi Koby,

Mortgage clients such as Pinecrest Mortgage and Home Loan Partners fill your case studies.

We can be your behind-the-scenes Google Ads and SEO team, under your name.

Would that fit any of your clients?"""]
BRIAN = ["""Hi Brian,

Alpha Efficiency runs its own Google ads, 65 of them in the Ads Transparency Center.

We can take on Google Ads work for your clients.

We can be your behind-the-scenes Google Ads team, under your name.

How do you handle it today when a client wants more from their Google Ads?""", """Hi Brian,

Your Google Business Profile, listed as a website designer, holds 4.8 from 48 reviews.

We can be your behind-the-scenes Google Ads and SEO team, under your name.

Is extra capacity on either something you'd use?"""]

H = {
    1: {"fact": "They are running Google ads themselves, with 9 ads showing.", "kind": "runs_ads", "paths": ["ads.total"]},
    2: {"fact": "They carry Google Partner, HubSpot Partner and Meta Business Partner badges.", "kind": "partner_badge", "paths": ["website.partners"]},
    3: {"fact": "Their claimed Google Business Profile, listed as a Website designer, holds a 4.8 rating from 48 reviews.", "kind": "reviews", "paths": ["gbp.rating"]},
    4: {"fact": "Their case studies include moving clients such as Oakline Moving and Lakeside Movers.", "kind": "case_study", "paths": ["website.case_studies"]},
    5: {"fact": "They publish real estate case studies including Mitcham Real Estate and Gohlke Homes.", "kind": "case_study", "paths": ["website.case_studies"]},
    6: {"fact": "They are hiring a PPC specialist.", "kind": "hiring", "paths": ["website.careers"]},
}


def ctx_(**kw):
    return {"segment": "agency", "backed": BACKED, "client_niches": [], "hooks": H, "niche": None, "service": None, "sells_both": False, "company": "Acme",
            "proper": {"ATAK", "NetConnect", "Alpha", "Efficiency"}, "sender": "Artem", "ident": IDENT, "earlier": {}, **kw}


def msg(body, *, job="hook", channel="email", hooks=(), case=None, full_body=None, **kw):
    t = {"step": 2, "job": job, "channel": channel, "subject": "", "body": body, "hook_ids": list(hooks), "case": case, "segment": kw.get("segment", "agency")}
    if full_body is not None:
        t["full_body"] = full_body
    return claims.check_message(t, ctx_(**kw))


def rules(body, **kw):
    return {f["rule"] for f in msg(body, **kw)}


def wave(bodies, *, jobs, channel="email", cases_=(), hooks=None, **kw):
    ts = [{"step": i + 1, "job": jobs[i], "channel": channel, "subject": "", "body": b, "hook_ids": list((hooks or [()] * len(bodies))[i]),
           "wave": channel, "segment": "agency", "case": cases_[i] if i < len(cases_) else None,
           "case_id": cases_[i]["id"] if i < len(cases_) and cases_[i] else None} for i, b in enumerate(bodies)]
    return claims.check_chain(ts, ctx_(**kw))


def chain_rules(res):
    return {f["rule"] for f in res["chain"]}


def mail(*paras, first="Sam"):
    return f"Hi {first},\n\n" + "\n\n".join(paras) + "\n\nArtem"


def li(*paras, first="Sam"):
    return f"Hi {first},\n\n" + "\n\n".join(paras)


P9 = {"weak_fact", "stutter", "two_ctas", "long_approach", "case_after_cta", "case_opener", "case_sentence", "case_number", "li_url_inline"}
P9_WAVE = {"repeat_sentence", "offer_repeat"}

# ═════════════ B 1. a fact leads to the offer ═════════════
check("weak_fact" in rules(BRIAN[0], job="li_hook", channel="linkedin"), "Brian's L2 opens on their own ads count: weak_fact")
check("weak_fact" in rules(BRIAN[1], job="li_close", channel="linkedin"), "Brian's L3 opens on a Google profile category and a rating: weak_fact")
check("weak_fact" in rules(BRAD[1], job="approach"), "Brad's Email 2 opens on partner badges: weak_fact")
check("weak_fact" in rules(ATAK[1], job="approach"), "David's Email 2 opens on 'running Google ads yourselves, with 9 ads': weak_fact")
check("weak_fact" in rules(mail("Plain words about them."), hooks=[1]) and "weak_fact" in rules(mail("Plain words."), hooks=[3]),
      "a message whose fact is their own ads or a rating is caught, whatever its words")
check("weak_fact" not in rules(mail("Plain words."), hooks=[1], segment="niche"), "the direct line is not checked for it: there their ads are the observation")
r = msg(mail("Your case studies include moving clients such as Oakline Moving and Lakeside Movers.",
             "When several of them need Google Ads at once, we can take part of it on.", "Who looks after their ads today?"), hooks=[4])
check(not ({f["rule"] for f in r} & P9), f"a client fact with its bridge passes ({[f['text'] for f in r if f['rule'] in P9]})")
for kind in ("runs_ads", "partner_badge", "reviews", "geography", "agency_age", "service_gap"):
    check(bool(ch.no_bridge_reason({"kind": kind, "fact": "x"}, "agency")), f"agency: a {kind} fact has no bridge to the offer: not used")
for kind in ("hiring", "case_study", "clients_niche", "public_voice", "team_size", "founder_background", "services"):
    check(ch.no_bridge_reason({"kind": kind, "fact": "They work with three law firms."}, "agency") is None and kind in ch.AGENCY_BRIDGE,
          f"agency: a {kind} fact is used, with its bridge in the prompt")
check(bool(ch.no_bridge_reason({"kind": "case_study", "fact": "They carry a Google Partner badge."}, "agency"))
      and bool(ch.no_bridge_reason({"kind": "founder_background", "fact": "Brian lists SEO, Google Adwords and SEM among their own skills."}, "agency")),
      "a bridged kind whose words are a weak fact (a badge, a skills list) is not used either")
check(ch.no_bridge_reason({"kind": "runs_ads", "fact": "They run 65 ads."}, "niche") is None, "the direct line keeps their ads, reviews and site facts")
hk_ads = mdb.MetroHook(fact=H[1]["fact"], kind="runs_ads", source_field="ads.total")
check(ch._p8_not_a_fact(hk_ads, "agency") and not ch._p8_not_a_fact(hk_ads, "niche"), "the writer skips their own ads on the agency line only")
from metro.routes_p3 import _no_bridge          # noqa: E402
pv = _no_bridge([{"fact": H[2]["fact"], "kind": "partner_badge", "source_field": "website.partners", "not_usable": None},
                 {"fact": H[4]["fact"], "kind": "case_study", "source_field": "website.case_studies", "not_usable": None}], "agency")
check(pv[0]["not_usable"] and "no bridge" in pv[0]["not_usable"] and pv[1]["not_usable"] is None, f"the panel says why a badge is not used ({pv[0]['not_usable']})")

# ═════════════ B 2. the offer once per wave, no sentence twice ═════════════
res = wave(KOBY, jobs=("li_hook", "li_close"), channel="linkedin", cases_=(HOMES, None))
# P10 Part C 1: L3 is the close, so its offer again is close_repeat (the close restates the wave's offer)
check({"repeat_sentence", "close_repeat"} <= chain_rules(res), f"Koby's L2 and L3 say the same offer sentence ({sorted(chain_rules(res))})")
res = wave(BRIAN, jobs=("li_hook", "li_close"), channel="linkedin")
check({"repeat_sentence", "close_repeat"} <= chain_rules(res), f"Brian's L2 and L3 too ({sorted(chain_rules(res))})")
res = wave(ATAK, jobs=("hook", "approach", "value"), cases_=(None, HOMES, None))
check({"offer_repeat", "close_repeat"} <= chain_rules(res) and "steps 1, 2" in " ".join(f["text"] for f in res["chain"]),
      "David's wave says the offer in all three emails (P10: Emails 1-2 offer_repeat, Email 3 close_repeat)")
res = wave(BRAD, jobs=("hook", "approach", "value"), cases_=(None, FRIDGE, STORE))
check("offer_repeat" in chain_rules(res), "Brad's wave says it in Email 1 and Email 2")
check(claims.same_sentence("We can be your behind-the-scenes Google Ads and SEO team, under your name.",
                           "We can be your behind-the-scenes Google Ads team, under your name.")
      and not claims.same_sentence("We can help with that.", "We can help with that."),
      "near-identical sentences of 6+ words are the same; a short one is not counted")
OK_WAVE = [mail("Your case studies include moving clients such as Oakline Moving and Lakeside Movers.",
                "When several of them need Google Ads at once, we can be your behind-the-scenes team, under your name.",
                "How do you handle it today?", first="Brad"),
           mail("You're hiring a PPC specialist.",                    # P10 Part F 3: Email 2 is the proof, never the offer again
                f"{caseid.case_sentence(FRIDGE, 'ppc')}", "Send us one account you're stretched on and we'll scope it.", first="Brad"),
           mail("Last note from me on this. If a moving account ever needs a hand with Google Ads, just reply here.", first="Brad")]
res = wave(OK_WAVE, jobs=("hook", "approach", "value"), cases_=(None, FRIDGE, None), hooks=[(4,), (6,), ()], niche="home services",
           client_niches=["home services"], service="ppc")
p9_hits = [f["text"] for f in res["chain"] if f["rule"] in P9_WAVE] + [f["text"] for v in res["by_step"].values() for f in v if f["rule"] in P9]
check(not p9_hits, f"a wave with the offer once, then other words, passes every P9 check ({p9_hits})")

# ═════════════ B 3. no stutter ═════════════
check("stutter" in rules(KOBY[0], job="li_hook", channel="linkedin"), "Koby's L2: 'We've run Google Ads for ... We ran Google Ads for ...' is a stutter")
check("stutter" in rules(BRIAN[0], job="li_hook", channel="linkedin"), "Brian's L2: 'We can take on Google Ads ... We can be your ... Google Ads team' is a stutter")
check(claims.subject_verb("We've run Google Ads for X.") == ("we", "run") == claims.subject_verb("We ran Google Ads for Y."), "the subject and verb are read through 've / ran")
check("stutter" not in rules(mail("We ran Google Ads for a plumber.", "Your clients only ever see your name.")), "a different subject is no stutter")
check("stutter" not in rules(mail("We ran Google Ads for a plumber.", "We ran SEO for a dentist.")), "the same verb on another service is no stutter")

# ═════════════ B 4. one call to action, 5 paragraphs, the case before the call ═════════════
r = rules(ATAK[1], job="approach", case=HOMES)
check({"two_ctas", "long_approach"} <= r, f"David's Email 2: an ask, a second offer and a question; 6 paragraphs ({sorted(r)})")
r = rules(BRAD[1], job="approach", case=FRIDGE)
check({"two_ctas", "case_after_cta", "long_approach"} <= r, f"Brad's Email 2: the case comes after the ask ({sorted(r)})")
check(claims.is_cta("Send us one account you're stretched on and we'll scope it.") and claims.is_cta("Which account takes the most time?")
      and claims.is_cta("Or start with a free pilot audit.") and not claims.is_cta("We never talk to your client."), "what a call to action is")
check("two_ctas" not in rules(mail("You're hiring.", "Send us one account and we'll scope it.")), "one ask passes")
placed = claims.place_case(BRAD[1], "email", caseid.case_sentence(FRIDGE, "ppc"), caseid.wording(FRIDGE), first="Brad")
ps = w.split_email(placed, "Artem")
ci = next(i for i, p in enumerate(ps) if caseid.wording(FRIDGE) in p)
ai = next(i for i, p in enumerate(ps) if p.startswith("Hand us"))
check(ci == ai - 1 and "about 15x" in ps[ci] and "1405" not in placed, f"code moves the case sentence before the ask and words its result (Brad)\n{placed}")
placed = claims.place_case(ATAK[1], "email", caseid.case_sentence(HOMES, "ppc"), caseid.wording(HOMES), first="David")
check("We ran Google Ads for a residential complex developer; conversions grew 85%." in placed and "84.97" not in placed and "took conversions up" not in placed,
      f"code replaces the model's case sentence with THE sentence (David)\n{placed}")
check(claims.place_case(mail("You're hiring.", "Send us one account and we'll scope it."), "email", caseid.case_sentence(FRIDGE), caseid.wording(FRIDGE), first="Sam").count(caseid.wording(FRIDGE)) == 1,
      "a message that left the case out gets it, once, before the call to action")
mixed = li("Your clinics are the core of your client list.", f"We ran Google Ads for {caseid.wording(HOMES)}, and we can be your behind-the-scenes team, under your name.",
           "How do you handle it?", first="Koby")
mp = claims.place_case(mixed, "linkedin", caseid.case_sentence(HOMES, "ppc"), caseid.wording(HOMES), first="Koby")
check("We can be your behind-the-scenes team, under your name." in mp and mp.count(caseid.wording(HOMES)) == 1,
      f"a model sentence that names the case AND states the offer keeps the offer as its own sentence\n{mp}")
check(claims._case_leftover(f"We ran Google Ads for {caseid.wording(STORE)}; ROAS grew 50%.", caseid.wording(STORE).lower()) == [],
      "a result clause goes with the case")
bare = {"id": 99, "title": "Google Ads for a dental clinic", "industry_tags": [], "service_tags": [PPC], "results": []}
check(caseid.case_sentence(bare, "ppc") == "We ran Google Ads for a dental clinic.", f"a page with no description yet: no 'Google Ads for Google Ads for' ({caseid.case_sentence(bare, 'ppc')})")
opener = claims.place_case(BRAD[2], "email", caseid.case_sentence(STORE), caseid.wording(STORE), first="Brad")
check(w.split_email(opener, "Artem")[0].startswith("We ran"), "code never moves a case to the top; one that opens there stays (and is flagged)")

# ═════════════ B 5. the case result in plain words ═════════════
check(caseid.result_phrase(HOMES) == "conversions grew 85%" and caseid.result_phrase(FRIDGE) == "conversions grew about 15x"
      and caseid.result_phrase(STORE) == "ROAS grew 50%", f"85%, about 15x, 50% ({caseid.result_phrase(HOMES)}, {caseid.result_phrase(FRIDGE)}, {caseid.result_phrase(STORE)})")
check(caseid.case_sentence(HOMES, "ppc") == "We ran Google Ads for a residential complex developer; conversions grew 85%.",
      f"THE case sentence ({caseid.case_sentence(HOMES, 'ppc')})")
check({"85", "15"} <= caseid.case_numbers(HOMES) | caseid.case_numbers(FRIDGE), "the rounded numbers are allowed numbers")
r = rules(ATAK[1], job="approach", case=HOMES)
check({"case_sentence", "case_number"} <= r, f"David's Email 2: 'Google Ads for ... took conversions up 84.97%' has no subject and two decimals ({sorted(r)})")
check("case_number" in rules(BRAD[1], job="approach", case=FRIDGE), "Brad's Email 2: 1405% is caught (above 300%: about 15x)")
check(not ({"case_sentence", "case_number"} & rules(mail("You're hiring.", caseid.case_sentence(HOMES, "ppc"), "Send us one account and we'll scope it."), case=HOMES,
                                                      niche="real estate", service="ppc")), "THE sentence passes")

# ═════════════ B 6. no store case for a service niche, no opening on a case ═════════════
ok, why = caseid.fits(STORE, "home services", "ppc")
check(not ok and "sells goods" in why, f"the construction equipment STORE does not fit home services ({why})")
check(caseid.fits(FRIDGE, "home services", "ppc")[0] and not caseid.is_store(FRIDGE) and caseid.is_store(STORE), "the refrigerator repair service fits; it is a service, not a store")
r = rules(BRAD[2], job="value", case=STORE, niche="home services", client_niches=["home services"], service="ppc")
check({"case_fit", "case_opener"} <= r, f"Brad's Email 3: the store case does not fit, and the email opens on it ({sorted(r)})")
check(caseid.pick_case(ROWS, IDENT, "home services", "ppc", taken={IDENT[30]}) is None, "with the refrigerator case taken, home services gets NO case (never the store)")

# ═════════════ B 7. no niche from one raw title ═════════════
ATAK_SCAN = {"ok": True, "case_studies": ["HubSpot Enterprise Data Migration PURE Property Management", "Salesforce CPQ for a staffing firm",
                                          "HubSpot onboarding for a mattress brand", "Alasco SEO and AI visibility"], "client_logos": []}
check("real estate" not in claims.client_niches({}, ATAK_SCAN), f"ATAK: one 'Property Management' title is no real estate niche ({claims.client_niches({}, ATAK_SCAN)})")
two = {**ATAK_SCAN, "client_logos": ["Harbor Realty", "Lakeside Apartments"]}      # P13 Part C 1: two NAMED clients
check("real estate" in claims.client_niches({}, two), "two named clients in real estate are one")
check("real estate" in claims.client_niches({5: H[5]}, ATAK_SCAN), "a client fact that names it is one")
check("home services" in claims.client_niches({4: H[4]}, {}), "NetConnect: 'moving clients' is home services")

# ═════════════ B 8. the angle and the scan say the same ═════════════
SVCS = ["SEO", "AEO", "Web Design", "Web Development", "Branding", "HubSpot Onboarding", "Content Marketing", "RevOps"]
SCAN8 = {"ok": True, "services": SVCS, "pages_read": ["home", "services"], "marketing_terms": ["ppc", "google_ads", "seo"], "case_studies": ATAK_SCAN["case_studies"]}
comp = mdb.MetroCompany(name="ATAK Interactive", website_scan_json=json.dumps(SCAN8))
lead = mdb.MetroLead(company_name="ATAK Interactive", first_name="David")
own_ads = mdb.MetroHook(id=1, fact=H[1]["fact"], kind="runs_ads", source_field="ads.total")
terms = mdb.MetroHook(id=2, fact="Their marketing terms include google_ads, ppc and seo.", kind="services", source_field="website.marketing_terms")
a = ch.angle_of(comp, lead, [], "agency", all_hooks=[own_ads, terms])
check(a["service"] == "Google Ads" and "likely missing" in a["text"] and "already sells" not in a["text"] and a["niche"] is None,
      f"ATAK: the scan says no Google Ads service page; the angle says Google Ads is likely missing, no niche ({a['text']})")
check("runs ads for itself" in a["text"], "the angle says why their own ads do not count")
sells = mdb.MetroHook(id=3, fact="They sell Google Ads management to B2B clients.", kind="services", source_field="website.services")
a = ch.angle_of(comp, lead, [], "agency", all_hooks=[own_ads, terms, sells])
check(a["service_key"] == "both", "a services hook read from their service pages that names Google Ads still beats the likely gap")

# ═════════════ B 9. the LinkedIn link on its own last line ═════════════
check("li_url_inline" in rules(KOBY[0], job="li_hook", channel="linkedin", case=HOMES, full_body=KOBY[0]), "Koby's L2: the raw URL in brackets mid-sentence is caught")
body = li("Your case studies include real estate agents.", caseid.case_sentence(HOMES, "ppc"), "Which client takes the most time?", first="Koby")
full = ch._with_case(body, "linkedin", HOMES)
check(full.splitlines()[-1] == HOMES["url"] and full.count(HOMES["url"]) == 1, f"the writer puts the address on its own last line\n{full}")
check("li_url_inline" not in rules(body, job="li_hook", channel="linkedin", case=HOMES, full_body=full), "and that passes")
check(ch._with_case(KOBY[0], "linkedin", HOMES).count("https://") == 1 and "(https://" not in ch._with_case(KOBY[0], "linkedin", HOMES),
      "an old inline address is taken out when the link line is put in")
t = mdb.MetroTouch(body=full, case_link_id=41, channel="linkedin")
check(ch._model_text(t) == body.rstrip(), "the checks read the message without the link line")

# ═════════════ the writer end to end (stand-in model) ═════════════
SCAN = {"ok": True, "version": 2, "services": ["SEO", "Paid search", "Web Design"], "pages_read": ["home", "services"], "industries": [], "title": "Movers Co"}
HOOKS = [("Their case studies include moving clients such as Oakline Moving and Lakeside Movers.", "case_study", "website.case_studies"),
         ("They are hiring a PPC specialist.", "hiring", "website.careers"),
         ("They carry Google Partner and HubSpot Partner badges.", "partner_badge", "website.partners"),
         ("They are running Google ads themselves, with 12 ads showing.", "runs_ads", "ads.total"),
         ("Their client logos include three HVAC companies and two plumbers.", "clients_niche", "website.client_logos")]
with S() as s:
    camp = mdb.MetroCampaign(name="P9 agency", type="agency", status="active", brief_json="{}")
    s.add(camp)
    s.flush()
    c = mdb.MetroCompany(name="Movers Co", name_key="movers co", domain="movers.example", website_scan_json=json.dumps(SCAN), website_scan_at=DAY)
    s.add(c)
    s.flush()
    x = mdb.MetroLead(campaign_id=camp.id, company_id=c.id, full_name="Bram Test", first_name="Bram", last_name="Test", title="Founder", company_name="Movers Co",
                      status="new", persona_score=70, persona_verdict="keep", fit_score=70, source_file="t.csv", created_at=DAY, email="b@movers.example",
                      email_status="domain_ok", email_type="business")
    s.add(x)
    for fact, kind, path in HOOKS:
        s.add(mdb.MetroHook(company_id=c.id, fact=fact, kind=kind, source_field=path, seen_at=DAY, scope="company", campaign_id=camp.id,
                            evidence_json=json.dumps([{"id": "E1", "path": path, "value": "x", "at": "2026-12-01"}])))
    s.commit()
    LID, CAMP = x.id, camp.id

with S() as s:
    wc = ch.wave_context(s, s.get(mdb.MetroLead, LID), s.get(mdb.MetroCampaign, CAMP))
    used = {h.kind for h in wc["facts"]}
    check(not used & {"partner_badge", "runs_ads"}, f"the writer's facts skip the badge and their own ads ({sorted(used)})")
    linked = {st: cc["id"] for st, cc in wc["case_for"].items() if cc}
    check(set(linked.values()) <= {30}, f"the wave links the refrigerator case, never the construction store ({linked})")
prompts = []


def model(text_for):
    def m(prompt, **kw):
        prompts.append(prompt)
        jobs = re.findall(r"^  (hook|approach|value) \(", prompt, re.M)
        return json.dumps({"angle_check": {"verdict": "ok"}, "touches": [{"job": j, "subject": "Google Ads for your clients" if j != "approach" else None,
                                                                          "body": text_for[j]} for j in jobs]})
    return m


ANSWER = {"hook": mail("Your case studies include moving clients such as Oakline Moving and Lakeside Movers.",
                       "When several of them need Google Ads at once, we can be your behind-the-scenes team, under your name.", "How do you handle it today?", first="Bram"),
          "approach": mail("You're hiring a PPC specialist.",
                           "Send us one account you're stretched on and we'll scope it.",
                           f"Google Ads for {caseid.wording(FRIDGE)} took conversions up 1405%.", first="Bram"),
          "value": mail("One more thought on your HVAC clients.", "If one of them ever needs more Google Ads than your team can carry, I'm here.", first="Bram")}
with S() as s:
    r = ch.write_chain(s, s.get(mdb.MetroLead, LID), s.get(mdb.MetroCampaign, CAMP), ask=model(ANSWER))
    s.commit()
    v = ch.chain_view(s, s.get(mdb.MetroLead, LID))
    ts = {t.step: t for t in s.query(mdb.MetroTouch).filter_by(lead_id=LID)}
P = prompts[0] if prompts else ""
check("BRIDGE to the offer" in P and "We ran Google Ads for a refrigerator repair service in Orange County, California; conversions grew about 15x." in P,
      "the prompt carries each fact's bridge and THE case sentence word for word")
check("Google Partner" not in P and "12 ads" not in P, "the badge and their own ads are not in the prompt as facts")
appr = next((t for t in ts.values() if t.case_link_id), None)
if appr is not None:
    paras = w.split_email(ch._model_text(appr), "Artem")
    ci = next((i for i, p in enumerate(paras) if caseid.wording(FRIDGE) in p), -1)
    ai = next((i for i, p in enumerate(paras) if p.startswith("Send us")), -1)
    check(0 <= ci < ai and "about 15x" in paras[ci] and "1405" not in appr.body, f"the stored Email 2 has THE case sentence, before the ask\n{appr.body}")
else:
    check(False, "the approach carries the case")
flags = [(t["step"], f["rule"], f["text"]) for t in v["touches"] for f in t["checks"] if f["rule"] in P9]
flags += [(0, f["rule"], f["text"]) for f in v["notes"].get("chain_flags") or [] if f.get("rule") in P9_WAVE]
check(r["written"] and not flags, f"the written chain passes every P9 check ({flags})")
print("   all flags:", [(t["step"], [f["text"] for f in t["checks"]]) for t in v["touches"] if t["checks"]], v["notes"].get("chain_flags"))

check(ch.CHECKS_VERSION >= 4, "CHECKS_VERSION 4+: every stored chain is checked again by the P9 rules at the next start (P10: 5)")

print("\n" + ("ALL PASS" if not bad else f"{bad} FAILED"))
sys.exit(1 if bad else 0)
