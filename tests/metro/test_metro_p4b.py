# -*- coding: utf-8 -*-
"""Metro P4b (METRO_TASK.md, 30 Nov 2026): LinkedIn FIRST for connected leads, the writing rules from Oleh's FIREBELLY review, no
false disclaimers, failed website scans retried. A SCRATCH database, SYNTHETIC companies and people; no network, no model (every
model answer is a stand-in).

Pinned:
  S. the schedule: L1 / L2 / L3 on working days 0 / 4 / 9 (add_working_days), the email wave from L3 + 3 working days and only if
     no reply; dates from a start day (a weekend start moves to Monday); the plan by channel (connected with / without an email,
     one fact = no email wave, invited and not connected unchanged); `allocate`: nothing reused across the two waves;
  L. the lint rules: each banned phrase caught (vague praise, compliment closes, the generic "I've seen that when an agency ...",
     filler openers, false disclaimers, the stock case phrase, two questions, L2 over 90 / L3 over 50 / approach over 120 words),
     a fact of one wave coming back in the other; the FIREBELLY example passes (as L2, and as a hook email after the code's rules);
  C. the intro close: "Just glad to be in touch." (never "No agenda beyond that"); every built intro passes the new rules;
  E. the writer end to end: a connected lead with an email gets intro + L2 + L3 + the email wave on different facts (the ledger),
     the case under L2 and the approach, dates in the panel, the two waves in the prompt with the FIREBELLY shape and the niche's
     WHY line; without an email the LinkedIn wave alone, and when an email comes the emails are added with the LinkedIn messages
     kept (an edited L2 keeps its fact); an old mixed draft is rewritten by the batch click, an approved one keeps its shape and
     the panel says why; the Linked Helper CSV carries L1-L3 in order with their dates;
  D. failed scans: "site did not answer" is not enriched (filters, the row, the Enrich card's count), the fit note ("not scored:
     no website data"), Retry website scan with a browser-like user agent and a longer timeout (mocked fetch), still blocked =
     the browser reading queued (`website` job), the extension's reading stored and scored; the extension's own rules.
Run: python tests/metro/test_metro_p4b.py
"""
import csv
import io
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


tmp = Path(tempfile.mkdtemp(prefix="metro-p4b-"))
os.environ["METRO_ENV_FILE"] = str(tmp / "scratch.env")
eng = create_engine(f"sqlite:///{tmp / 'scratch.db'}", connect_args={"check_same_thread": False})
import db as app_db                             # noqa: E402
app_db.Base.metadata.create_all(eng)

from metro import endings as en  # noqa: E402
from metro import chaincheck as cc             # noqa: E402
from metro import chains as ch                 # noqa: E402
from metro import db as mdb                    # noqa: E402
from metro import exports as ex                # noqa: E402
from metro import gate                         # noqa: E402
from metro import rescan                       # noqa: E402
from metro import results as rs                # noqa: E402
from metro import webscan                      # noqa: E402
from metro import writing as w                 # noqa: E402

mdb.set_engine(eng)
from metro.router import router                # noqa: E402
app = FastAPI()
app.include_router(router)
client = TestClient(app)
S = lambda: Session(mdb.get_engine())           # noqa: E731
DAY = datetime(2026, 11, 30, 12, 0, 0)

# ═════════════ S. the schedule ═════════════
st = w.linkedin_first_steps(email=True)
check([x["job"] for x in st] == ["intro", "li_hook", "li_close", "hook", "approach", "value"], f"LinkedIn first, then the email wave ({[x['job'] for x in st]})")
check([x["wd"] for x in st[:3]] == [0, 4, 9], "L1 / L2 / L3 on working days 0 / 4 / 9 (about two weeks)")
check(st[3]["wd"] == 9 + 3, "the email wave starts 3 working days after L3")
check(all(x["only_if_no_reply"] and x["wave"] == "email" for x in st[3:]) and all(x["wave"] == "linkedin" for x in st[:3]),
      "every email is 'only if no reply'; the waves are named")
check([x["job"] for x in w.linkedin_first_steps(email=False)] == ["intro", "li_hook", "li_close"], "no email: the LinkedIn wave alone")
check([x["job"] for x in w.linkedin_first_steps(email=True)][-3:] == ["hook", "approach", "value"], "P6: the email wave after LinkedIn is 3 emails")
d = w.step_dates(st, "2026-11-30")              # a Monday
check([d[1], d[2], d[3]] == ["2026-11-30", "2026-12-04", "2026-12-11"], f"dates: Mon 30 Nov, Fri 4 Dec, Fri 11 Dec ({[d[1], d[2], d[3]]})")
check(d[4] == w.add_working_days(d[3], 3) == "2026-12-16", f"the first email: L3 + 3 working days = Wed 16 Dec ({d[4]})")
check(w.step_dates(st, "2026-12-05")[1] == "2026-12-07", "a Saturday start moves L1 to Monday")
check(all(date.fromisoformat(x).weekday() < 5 for x in d.values()) if (date := __import__("datetime").date) else False, "every date is a working day")

L = lambda **kw: mdb.MetroLead(status="new", **kw)  # noqa: E731
p = ch.plan(L(invite_status="connected", email="a@b.example", email_status="domain_ok"), 4)
check(p["shape"] == "linkedin_first" and p["email_part"] and not p["four"] and p["case_steps"] == [2, 5], f"connected + email: both waves, the case under L2 and the approach ({p['case_steps']})")
# P10 Part C 2: facts for messages 1-2 only: L2 takes 1, the email wave 2; with 2 facts the LinkedIn wave goes alone
p = ch.plan(L(invite_status="connected", email="a@b.example", email_status="domain_ok"), 2)
check(not p["email_part"] and p["email_blocked"] == "no_fact" and "nothing is reused" in p["waiting"],
      "connected + email but 2 facts: the LinkedIn wave alone (the email wave needs 2 facts of its own)")
p = ch.plan(L(invite_status="connected"), 3)
check(not p["email_part"] and not p.get("email_blocked") and [x["job"] for x in p["steps"]] == ["intro", "li_hook", "li_close"]
      and "email address" in p["waiting"], "connected, no sendable email: the LinkedIn wave alone (it does not wait for an email)")
p = ch.plan(L(invite_status="none", email="a@b.example", email_status="domain_ok"), 3)
check(p["shape"] == "email" and [x["job"] for x in p["steps"]] == ["hook", "approach", "value"], "not connected: P3b's email wave, unchanged")
p = ch.plan(L(invite_status="invited", email="a@b.example", email_status="domain_ok"), 3)
check(p["shape"] == "email" and not p["intro_on_accept"] and all(x["channel"] == "email" for x in p["steps"]), "invited: the email wave now (P6: no intro on acceptance)")


class _H:
    def __init__(self, i, kind):
        self.id, self.kind, self.fact, self.source_field, self.scope = i, kind, f"fact {i}", "website.services", "company"


facts = [_H(i, k) for i, k in enumerate(["service_gap", "clients_niche", "case_study", "services", "partner_badge"], 1)]
a = ch.allocate(facts, w.linkedin_first_steps(email=True))
check(set(a) == {"li_hook", "hook", "approach"} and len({h.id for h in a.values()}) == 3,
      f"allocate (P10): L2, the hook, the approach, each a DIFFERENT fact; L3 is the close ({ {k: v.id for k, v in a.items()} })")
check(a["li_hook"].id == 1, "the best fact goes to the LinkedIn message (the warmer channel goes first)")
a2 = ch.allocate(facts[:2], w.linkedin_first_steps(email=True))
check(set(a2) == {"li_hook", "hook"}, "P10: two facts go L2 first, then the hook")
a3 = ch.allocate(facts, w.linkedin_first_steps(email=True), kept_jobs={"li_hook"})
check("li_hook" not in a3 and "li_close" not in a3 and a3["hook"].id == 1, "a kept (edited) L2 needs no new fact: the email wave takes the next ones")
a4 = ch.allocate(facts, w.linkedin_first_steps(email=True), segment="direct")
check(set(a4) == {"li_hook", "li_close", "hook", "approach"}, "the direct line keeps P6's slots (L3 has its own fact)")

# ═════════════ L. the lint rules (Oleh's FIREBELLY review, METRO_PLAN 22 / 24) ═════════════


def li(body, job="li_hook"):
    return {f["rule"] for f in w.lint_message({"job": job, "channel": "linkedin", "subject": None, "body": body})}


def em(body, job="hook", subject="Google Ads for FIREBELLY clients"):
    return {f["rule"] for f in w.lint_message({"job": job, "channel": "email", "subject": subject, "body": body})}


FB = w.FIREBELLY_EXAMPLE
FBP = "\n\n".join(w.breathe([FB]))           # P4d: one 70-word block is a "paragraph" flag now; code splits it
check(li("Hi Jen,\n\n" + FBP) == set() and "paragraph" in li("Hi Jen,\n\n" + FB), f"the FIREBELLY example passes as L2 once it breathes ({li('Hi Jen,' + chr(10) * 2 + FBP)})")
fb_mail = w.apply_rules([{"step": 1, "job": "hook", "channel": "email", "subject": "google ads for FIREBELLY clients", "body": FB}],
                        first="Jen", company="FIREBELLY", proper={"FIREBELLY"})[0]
check(em(fb_mail["body"], subject=fb_mail["subject"]) == set() and fb_mail["subject"] == "Google Ads for FIREBELLY clients",
      f"...and as a hook email after the code's rules ({em(fb_mail['body'], subject=fb_mail['subject'])})")
check("STATE THE OBSERVED FACT PLAINLY" in w.style_rules_text() and "NetConnect's clients are home services" in w.style_rules_text(),
      "the prompt carries the plain-fact rule and (P4d) Oleh's approved Brad example as the reference shape")
BASE = "Hi Jen,\n\nYour services cover social and paid social, but not search.\n\nWhen a client asks about Google, how do you handle it?"
for phrase, rule in [("You're strong on social and branding.", "praise"), ("Impressive work on Paleonola.", "praise"),
                     ("I love what you're doing.", "praise"), ("Keep up the great work.", "praise"),
                     ("I've seen that when an agency runs social, search follows.", "generic_why"),
                     ("I've noticed that when an agency grows, clients ask for more.", "generic_why"),
                     ("I have noticed that agencies built on social get asked about search.", "generic_why"),
                     ("Came across FIREBELLY last week.", "filler"), ("I came across your site.", "filler"),
                     ("I stumbled upon your work.", "filler"), ("Hope you're well.", "filler"),
                     ("No agenda beyond that.", "disclaimer"), ("We have nothing to sell.", "disclaimer"),
                     ("I'm not selling anything.", "disclaimer"), ("No pitch here.", "disclaimer"), ("No strings attached.", "disclaimer"),
                     ("Here's a similar project of ours.", "case_phrase"), ("Is search on your list? Who runs it?", "questions")]:
    got = li(BASE.replace("but not search.", "but not search. " + phrase))
    check(rule in got, f'"{phrase}" is caught ({rule})')
check("length" in li("Hi Jen,\n\n" + " ".join(["word"] * 92) + "."), "L2 over 90 words is caught")
check("length" in li("Hi Jen,\n\n" + " ".join(["word"] * 52) + ".", job="li_close") and "length" not in li("Hi Jen,\n\nI'll leave it here.", job="li_close"),
      "L3 over 50 words is caught")
long_appr = "Hi Jen,\n\n" + " ".join(["word"] * 121) + ".\n\nArtem"
check("length" in em(long_appr, job="approach", subject=None), "an approach email over 120 words is caught")
check(not any(f["rule"] == "length" for f in cc.check_touch({"job": "li_hook", "channel": "linkedin", "body": "Hi Jen,\n\n" + FB, "hook_ids": []},
                                                            lead_first="Jen", hooks={}, used_elsewhere=set(), segment="agency", allowed_numbers=set())),
      "an L2 of ~70 words is not held to the intro's 300 characters")
check(any(f["rule"] == "banned" for f in cc.check_touch({"job": "hook", "channel": "email", "subject": "A b", "body": "Hi Jen,\n\nNo agenda here.\n\nArtem",
                                                         "hook_ids": []}, lead_first="Jen", hooks={}, used_elsewhere=set(), segment="agency", allowed_numbers=set())),
      "the false disclaimers are banned in chaincheck too (every message, P3's chains included)")
lw = w.lint_wave([
    {"step": 2, "job": "li_hook", "channel": "linkedin", "wave": "linkedin", "body": "Hi Jen,\n\nYour case studies include Paleonola and Envy Apples.\n\nHow do you handle search?"},
    {"step": 4, "job": "hook", "channel": "email", "wave": "email", "subject": "A b", "body": "Hi Jen,\n\nYour clients are mostly food brands like Paleonola.\n\nSo I wanted to ask: who runs Google Ads?\n\nArtem"}],
    names=["Jen", "FIREBELLY"])
check(any(c["rule"] == "fact_reused" for c in lw["chain"]), "a fact of the LinkedIn wave coming back in the email wave is caught")

check(w.humanize("If it fits, a one-line reply here is enough.") == "If it fits, a one-line reply here is enough." and w.humanize("Here is a tip.") == "Here's a tip.",
      "'reply here is enough' stays (the copy's L3 said 'here's enough'); 'Here is a tip' still contracts")
# P6 Part B: the OUR VIEW header is chosen per line ({view_rule}); the agency one is pinned in test_metro_p6b.py, and only the DIRECT
# line gets a WHY block (business owners are told what it costs them; agencies never get the lecture)
check("{view_rule}" in ch.PROMPT and "THE WHY" not in ch.PROMPT, "P4d: the prompt carries OUR VIEW (what we see), not the niche's WHY lecture")

# ═════════════ C. the intro close (METRO_PLAN 24) ═════════════
check(w.INTRO_CLOSES == [], "P8 Part G 9: no closing line on the intro (every one of them read as a template)")
intros = [w.build_intro(first="Jen", title="Founder", company="FIREBELLY Marketing", families=["social media", "branding"], seed=i)["text"] for i in range(12)]
check(all(w.lint_message({"job": "intro", "channel": "linkedin", "body": x}) == [] for x in intros), "every built intro passes the new rules")
check(not any(c in x.lower() for x in intros for c in w.INTRO_CHEESY) and len(set(intros)) >= 5, "P8: no cheesy or date-bound line; 5+ wordings")

# ═════════════ synthetic data ═════════════
SCAN = {"ok": True, "version": 2, "domain": "firebelly.example", "services": ["Social Media", "Paid Social", "Creators", "Retail Media", "Branding"],
        "industries": ["Food & Beverage"], "niches": {"food & beverage": 12}, "case_studies": ["Paleonola"], "title": "FIREBELLY", "h1": "Social first"}
with S() as s:
    camp = mdb.MetroCampaign(name="Agency P4b", type="agency", status="active", brief_json="{}")
    s.add(camp)
    s.flush()
    co = mdb.MetroCompany(name="FIREBELLY", name_key="firebelly", domain="firebelly.example", website_scan_json=json.dumps(SCAN), website_scan_at=DAY)
    co2 = mdb.MetroCompany(name="Grainy", name_key="grainy", domain="grainy.example", website_scan_json=json.dumps(dict(SCAN, domain="grainy.example")), website_scan_at=DAY)
    co3 = mdb.MetroCompany(name="Oldshape", name_key="oldshape", domain="oldshape.example", website_scan_json=json.dumps(dict(SCAN, domain="oldshape.example")), website_scan_at=DAY)
    co4 = mdb.MetroCompany(name="Kept Old", name_key="keptold", domain="keptold.example", website_scan_json=json.dumps(dict(SCAN, domain="keptold.example")), website_scan_at=DAY)
    s.add_all([co, co2, co3, co4])
    s.flush()

    def lead(name, company, **kw):
        l = mdb.MetroLead(campaign_id=camp.id, company_id=company.id, full_name=name, first_name=name.split()[0], last_name=name.split()[-1],
                          title="Founder", company_name=company.name, status="new", persona_score=70, persona_verdict="keep", fit_score=70,
                          profile_url=f"https://www.linkedin.com/in/{name.lower().replace(' ', '-')}", source_file="t.csv", created_at=DAY, **kw)
        s.add(l)
        s.flush()
        return l.id
    jen = lead("Jen Fire", co, invite_status="connected", email="jen@firebelly.example", email_status="domain_ok", email_type="business")
    gus = lead("Gus Grain", co2, invite_status="connected")
    olga = lead("Olga Old", co3, invite_status="connected", email="olga@oldshape.example", email_status="domain_ok", email_type="business")
    kim = lead("Kim Kept", co4, invite_status="connected", email="kim@keptold.example", email_status="domain_ok", email_type="business")

    def hooks5(company):
        # P8 Part G 3: five facts a message may recite (client logos, case studies, a badge); their service list and the service gap
        # only shape the angle
        for fact, kind, path in [("They publish a case study for a snack brand.", "case_study", "website.case_studies"),
                                 ("Their client logos are mostly food and beverage brands.", "clients_niche", "website.client_logos"),
                                 ("They publish a case study for Paleonola.", "case_study", "website.case_studies"),
                                 ("They publish a case study for a coffee roaster.", "case_study", "website.case_studies"),
                                 ("Their team grew to 20 people this year.", "team_size", "linkedhelper.company.size")]:   # P9: a badge has no bridge
            s.add(mdb.MetroHook(company_id=company.id, fact=fact, kind=kind, source_field=path, seen_at=DAY, scope="company", campaign_id=camp.id,
                                evidence_json=json.dumps([{"id": "E1", "path": path, "value": "x", "at": "2026-11-28"}])))
    for c_ in (co, co2, co3, co4):
        hooks5(c_)
    for url, title in [("https://itforce.ua/en/cases/drinks-ppc/", "Google Ads for a drinks store"),
                       ("https://itforce.ua/en/cases/coffee-ppc/", "Google Ads for a coffee roaster")]:
        s.add(mdb.MetroCaseLink(url=url, title=title, industry_tags="Alcohol-related topics, Coffee accessories / Establishments",
                                service_tags="PPC contextual advertising", country="Canada"))
    s.commit()
    CAMP, CO1 = camp.id, co.id


def stand_in(calls=None):
    def m(prompt, **kw):
        if calls is not None:
            calls.append(prompt)
        first = re.search(r"THE PERSON: (\w+)", prompt).group(1)
        jobs = re.findall(r'^  (?:L\d \(job "(li_hook|li_close)"|(hook|approach|value|close) \()', prompt, re.M)
        out = []
        for j in [a_ or b_ for a_, b_ in jobs]:
            # P10: message 1 ends on the ending code adds; Email 2 is the proof (fact, case, one ask); the last message is the close
            if j == "li_hook":
                out.append({"job": "li_hook", "subject": None, "body": (
                    f"Hi {first},\n\nYour client logos are mostly food and beverage brands.\n\n"
                    f"When your team is full, we can be your behind-the-scenes Google Ads team for brands like those, under your name.")})
            elif j == "li_close":
                out.append({"job": "li_close", "subject": None, "body": (
                    f"Hi {first},\n\nLast note from me on this. If a food brand account ever needs a hand with Google Ads, just reply here.")})
            elif j == "hook":
                out.append({"job": "hook", "subject": "Google Ads for your food clients", "body": (
                    f"Hi {first},\n\nSaw your case study for Paleonola.\n\n"
                    f"We can take on Google Ads for brand accounts like that one when your team is full, as your behind-the-scenes team, under your name.\n\nArtem")})
            elif j == "approach":
                out.append({"job": "approach", "subject": None, "body": (
                    f"Hi {first},\n\nYour case study for a snack brand shows the kind of account we know.\n\n"
                    f"Happy to scope one client you'd like a hand with, if you send it over.\n\nArtem")})   # P9: one call to action
            elif j == "value":
                out.append({"job": "value", "subject": "Food brands and search", "body": (       # P10: the close, no fact
                    f"Hi {first},\n\nLast note from me. If a food brand account ever needs Google Ads hands, just reply here.\n\nArtem")})
        return json.dumps({"angle_check": {"verdict": "ok", "note": "none"}, "touches": out})
    return m


# ═════════════ E. the writer end to end ═════════════
calls = []
with S() as s:
    r = ch.write_chain(s, s.get(mdb.MetroLead, jen), s.get(mdb.MetroCampaign, CAMP), ask=stand_in(calls))
    v = ch.chain_view(s, s.get(mdb.MetroLead, jen))
jobs = [t["job"] for t in v["touches"]]
check(r["written"] and len(calls) == 1 and jobs == ["intro", "li_hook", "li_close", "hook", "approach", "value"],
      f"jen (connected, an email, 5 facts): ONE model call; intro, L2, L3, then the email wave ({jobs})")
by = {t["job"]: t for t in v["touches"]}
li_ids = {i for t in v["touches"] if t["channel"] == "linkedin" for i in t["hook_ids"]}
em_ids = {i for t in v["touches"] if t["channel"] == "email" for i in t["hook_ids"]}
check(li_ids and em_ids and not (li_ids & em_ids), f"the ledger: the two waves carry DIFFERENT facts ({li_ids} / {em_ids})")
check(by["li_hook"]["hook_ids"] and not by["li_close"]["hook_ids"] and by["hook"]["hook_ids"] and by["approach"]["hook_ids"] and not by["value"]["hook_ids"],
      "P10: L2, the hook and the approach each hold a fact; L3 and Email 3 (the closes) none")
with S() as s:
    held = s.query(mdb.MetroHook).filter(mdb.MetroHook.company_id == CO1, mdb.MetroHook.used_touch_id.isnot(None)).count()
check(held == 3, f"P10: three facts held (L2, Email 1, Email 2); the closes take none ({held})")
check(by["li_hook"]["case"] and by["approach"]["case"] and by["li_hook"]["case"]["id"] != by["approach"]["case"]["id"]
      and by["li_hook"]["body"].rstrip().endswith(by["li_hook"]["case"]["url"]) and "itforce.ua" not in by["li_hook"]["text"],
      "a direct-fit case goes under L2 (the link only), a second matching case under the approach email")
check([t.get("wd") for t in v["touches"]] == [0, 4, 9, 12, 16, 21] and all(t.get("date") for t in v["touches"]) and v["notes"]["dates_from"],
      "the panel: every message with its working day and its date (if L1 goes today)")
check([t["wave"] for t in v["touches"]] == ["linkedin"] * 3 + ["email"] * 3 and all(t["only_if_no_reply"] for t in v["touches"][3:]),
      "the panel: the two waves, the emails only if no reply")
check(by["li_hook"]["subject"] is None and by["li_hook"]["text"].startswith("Hi Jen,") and not by["li_hook"]["text"].rstrip().endswith("Artem"),
      "L2 is a chat message: the greeting, no subject, no sign-off")
print("   flags:", [(t["step"], [f["text"] for f in t["checks"]]) for t in v["touches"] if t["checks"]], v["notes"].get("chain_flags"))
check(v["notes"]["ok"] and v["status"]["state"] == "written" and "LinkedIn 3 + email 3 if no reply" in v["status"]["label"],
      f"the stand-in waves pass every check; the cell says what goes where ({v['status']['label']})")
pr = calls[0]
check("TWO WAVES" in pr and "DIFFERENT facts" in pr and "ONLY if they do not reply" in pr, "the prompt explains the two waves and the ledger")
check("OUR VIEW above belongs to L2" in pr and "never L2's sentence again" in pr,
      "the email hook must give the reason from another side (the copy's first run repeated L2's SaaS line in the hook email)")
check(w.OUR_VIEW["food & beverage"] not in pr and w.NO_TIP_AGENCY in pr and "where to buy" not in pr,
      "P8 Part G 1: no niche tip for agencies (OUR VIEW is gone from the agency prompt), never the 'where to buy' lecture")
check("Came across" not in pr.split("HUMAN WRITING STYLE")[0], "no 'Came across' lead-in is offered any more")

# without an email: the LinkedIn wave alone; an email later adds the emails and keeps the LinkedIn messages
calls2 = []
with S() as s:
    r = ch.write_chain(s, s.get(mdb.MetroLead, gus), s.get(mdb.MetroCampaign, CAMP), ask=stand_in(calls2))
    v = ch.chain_view(s, s.get(mdb.MetroLead, gus))
check(r["written"] and [t["job"] for t in v["touches"]] == ["intro", "li_hook", "li_close"] and len(calls2) == 1,
      "gus (connected, no email): the LinkedIn wave alone, L2 and L3 written by the model")
check("waits for an email" in v["status"]["label"] or "LinkedIn 3" in v["status"]["label"], f"the cell ({v['status']['label']})")
with S() as s:
    l2 = next(t for t in s.query(mdb.MetroTouch).filter_by(lead_id=gus).all() if t.step == 2)
    ch.edit_touch(s, l2, body="Hi Gus,\n\nYour services cover social and creators, but not search. For food brands that is where a social campaign turns into a sale. "
                              "We can be your behind-the-scenes Google Ads and SEO team, under your name.\n\nHow do you handle Google for clients today?")
    l2_hooks = set(json.loads(l2.hook_ids_json))
    g = s.get(mdb.MetroLead, gus)
    g.email, g.email_status, g.email_type = "gus@grainy.example", "domain_ok", "business"
    s.commit()
    st_ = ch.chain_status(s, g)
check(st_["state"] == "ready" and "LinkedIn messages are kept" in st_["label"], f"an email arrives: 'ready to write the emails' ({st_['label']})")
with S() as s:
    r = ch.write_chain(s, s.get(mdb.MetroLead, gus), s.get(mdb.MetroCampaign, CAMP), ask=stand_in(), protect_edits=True)
    v = ch.chain_view(s, s.get(mdb.MetroLead, gus))
l2v = next(t for t in v["touches"] if t["job"] == "li_hook")
em2 = {i for t in v["touches"] if t["channel"] == "email" for i in t["hook_ids"]}
check(r["written"] and l2v["edited"] and "Hi Gus,\n\nYour services cover social and creators" in l2v["text"] and set(l2v["hook_ids"]) == l2_hooks,
      "the edited L2 is kept, with its fact")
check([t["job"] for t in v["touches"]][3:] == ["hook", "approach", "value"] and em2 and not (em2 & l2_hooks), "the email wave is added on other facts")

# an old mixed (P3b) draft is rewritten by the batch click; an approved one keeps its shape and the panel says why
OLD_PLAN = {"version": 2, "track": "linkedin_first", "email_part": True, "steps": [
    {"step": 1, "job": "intro", "channel": "linkedin", "day": 0}, {"step": 2, "job": "hook", "channel": "email", "day": 0, "thread": "A"},
    {"step": 3, "job": "pointer", "channel": "linkedin", "day": 2}]}
with S() as s:
    for lid in (olga, kim):
        l = s.get(mdb.MetroLead, lid)
        l.chain_json, l.chain_written_at, l.chain_track = json.dumps({"plan": OLD_PLAN}), DAY, "linkedin_first"
        s.add(mdb.MetroTouch(lead_id=lid, cycle=1, step=1, channel="linkedin", body="Hi, glad to be in your network.\n\nNo agenda beyond that, just glad to be in touch.", status="draft"))
        s.add(mdb.MetroTouch(lead_id=lid, cycle=1, step=2, channel="email", subject="Old", body="Hi,\n\nOld.\n\nArtem", status="draft"))
        s.add(mdb.MetroTouch(lead_id=lid, cycle=1, step=3, channel="linkedin", body="Hi, I emailed you.", status="draft"))
    s.commit()
    ch.approve(s, s.get(mdb.MetroLead, kim), send_anyway=True)
    vo = ch.chain_view(s, s.get(mdb.MetroLead, olga))
check("old shape" in (vo["notes"].get("shape_note") or "") and "rewrites it" in vo["notes"]["shape_note"], "a plain old draft: the panel says Write chains rewrites it")
res = ch.start_chains_run(CAMP, [olga, kim], ask=stand_in(), background=False, batch=True)
with S() as s:
    vo = ch.chain_view(s, s.get(mdb.MetroLead, olga))
    vk = ch.chain_view(s, s.get(mdb.MetroLead, kim))
check([t["job"] for t in vo["touches"]][:3] == ["intro", "li_hook", "li_close"] and (vo["notes"]["plan"]["version"] == 4)
      and not any("agenda" in t["body"].lower() for t in vo["touches"]), "the batch click rewrites the old mixed draft LinkedIn first (and the old intro close is gone)")
check(vk["notes"]["plan"]["version"] == 2 and len(vk["touches"]) == 3 and "it is approved" in (vk["notes"].get("shape_note") or ""),
      f"an approved old chain keeps its shape and the panel says why ({vk['notes'].get('shape_note')})")

# the Linked Helper CSV: L1-L3 in order with their dates
with S() as s:
    ch.approve(s, s.get(mdb.MetroLead, jen), send_anyway=True)
    text, info = ex.linkedhelper_csv(s, CAMP, [jen])
rows = list(csv.DictReader(io.StringIO(text.lstrip("﻿"))))
check(len(rows) == 1 and rows[0]["metro_message_1"].startswith("Hi Jen,") and "IT Force" in rows[0]["metro_message_1"]
      and "Your client logos" in rows[0]["metro_message_2"] and en.CLOSE_OPEN_RX.search(rows[0]["metro_message_3"]), "the Linked Helper CSV: L1, L2, L3 in order")
check([rows[0][f"metro_day_{i}"] for i in (1, 2, 3)] == ["0", "4", "9"] and rows[0]["metro_date_1"] < rows[0]["metro_date_2"] < rows[0]["metro_date_3"]
      and all(date.fromisoformat(rows[0][f"metro_date_{i}"]).weekday() < 5 for i in (1, 2, 3)), "...with their working days and dates")
check("drinks-ppc" in rows[0]["metro_message_2"] or "coffee-ppc" in rows[0]["metro_message_2"], "L2 carries its case link (added by code)")

# ═════════════ D. failed website scans (METRO_PLAN 23) ═════════════
FAIL = {"ok": False, "domain": "digitopia.example", "error": "the site did not answer", "errors": ["home: no answer"], "scanned_at": "2026-11-25T10:00:00Z"}
with S() as s:
    cd = mdb.MetroCompany(name="Digitopia", name_key="digitopia", domain="digitopia.example", website_scan_json=json.dumps(FAIL),
                          website_scan_at=DAY, enrich_tried_at=DAY)
    ce = mdb.MetroCompany(name="Nosite Co", name_key="nositeco", domain=None, enrich_tried_at=DAY)
    s.add_all([cd, ce])
    s.flush()
    joe = mdb.MetroLead(campaign_id=CAMP, company_id=cd.id, full_name="Joe Free", first_name="Joe", last_name="Free", title="Founder",
                        company_name="Digitopia", status="new", persona_score=70, persona_verdict="keep", invite_status="connected",
                        email="joe@digitopia.example", email_status="domain_ok", email_type="business", source_file="t.csv", created_at=DAY)
    ned = mdb.MetroLead(campaign_id=CAMP, company_id=ce.id, full_name="Ned No", first_name="Ned", last_name="No", title="Founder",
                        company_name="Nosite Co", status="new", persona_score=70, source_file="t.csv", created_at=DAY)
    s.add_all([joe, ned])
    s.commit()
    JOE, NED, CD = joe.id, ned.id, cd.id
check(json.dumps(FAIL).startswith(rescan.FAILED_PREFIX), "a stored failure starts with the prefix the SQL filter looks for")
sm = client.get(f"/metro/campaigns/{CAMP}/scan-failed").json()
check(sm["companies"] == 1 and sm["leads"] == 1 and sm["list"][0]["domain"] == "digitopia.example", f"the Enrich card's count: 1 site did not answer ({sm['companies']})")
ids_yes = client.get(f"/metro/leads/ids?campaign_id={CAMP}&enriched=yes").json()["ids"]
ids_failed = client.get(f"/metro/leads/ids?campaign_id={CAMP}&enriched=failed").json()["ids"]
check(JOE not in ids_yes and ids_failed == [JOE], "a failed scan is NOT enriched; the 'site did not answer' filter finds it")
rows_ = {x["id"]: x for x in client.get(f"/metro/leads?campaign_id={CAMP}&limit=100").json()["leads"]}
check(rows_[JOE]["site_failed"] and rows_[JOE]["fit_note"] == "not scored: the site did not answer", f"the row: 'site did not answer', no fit 0 ({rows_[JOE]['fit_note']})")
check(rows_[NED]["fit_note"] == "not scored: no website data" and rows_[NED]["fit_score"] is None, "fit coverage 0: 'not scored: no website data', never fit 0 or blank")
check(rows_[jen]["fit_note"] is None and not rows_[jen]["site_failed"], "a scored lead has no note")

# Retry: a browser-like user agent and a longer timeout (mocked fetch)
seen = {}
orig = webscan.http_fetcher


def fake_fetcher(timeout=12.0, allow_private=False, user_agent=None):
    seen.update(timeout=timeout, ua=user_agent)

    def f(url):
        return (403, url, "") if seen.get("block") else (200, url, "<html><head><title>Digitopia</title></head><body><h1>Digitopia</h1>"
                                                                  "<a href='/services/seo'>SEO</a><a href='/services/social'>Social media</a>"
                                                                  "<a href='/services/branding'>Branding</a><p>" + "We help brands grow. " * 30 + "</p></body></html>")
    return f


webscan.http_fetcher = fake_fetcher
try:
    seen["block"] = True
    r = rescan.start_retry_run(CAMP, background=False, sleep=lambda _x: None)
    with S() as s:
        jobs_ = s.query(mdb.MetroScrapeJob).filter_by(kind="website").all()
        still = rescan.scan_failed(s.get(mdb.MetroCompany, CD))
    check(r["started"] and seen["ua"] == webscan.BROWSER_USER_AGENT and seen["timeout"] >= 30, f"the retry reads like a browser, with a longer timeout ({seen})")
    check(len(jobs_) == 1 and jobs_[0].target == "digitopia.example" and still, "still blocked: the browser reading is queued (job kind website); still 'did not answer'")
    r2 = rescan.start_retry_run(CAMP, background=False, sleep=lambda _x: None)
    with S() as s:
        check(s.query(mdb.MetroScrapeJob).filter_by(kind="website").count() == 1, "a second retry never queues the same site twice")
    seen["block"] = False
    r3 = rescan.start_retry_run(CAMP, background=False, sleep=lambda _x: None)
finally:
    webscan.http_fetcher = orig
with S() as s:
    c_ = s.get(mdb.MetroCompany, CD)
    j_ = s.get(mdb.MetroLead, JOE)
    ok_now = json.loads(c_.website_scan_json).get("ok")
check(ok_now and j_.fit_score is not None, f"the site answers now: the scan is stored and the fit score is worked out at once (fit {j_.fit_score})")
check(client.get(f"/metro/campaigns/{CAMP}/scan-failed").json()["companies"] == 0, "and it no longer counts as 'did not answer'")

# the browser reading (the extension's `website` job)
with S() as s:
    c_ = s.get(mdb.MetroCompany, CD)
    c_.website_scan_json = json.dumps(FAIL)
    s.commit()
    sender = gate.register_account(s, account_ref="linkedin.com/in/artem-test", label="Artem")
    s.commit()
    SID = sender.id
    nxt = gate.next_job(s, SID, ["website"])
check(nxt["job"] and nxt["job"]["kind"] == "website", f"the extension gets the website job (even in a Linked Helper week: {gate.week_mode(Session(mdb.get_engine()))})")
html = ("<html><head><title>Digitopia agency</title></head><body><h1>Digitopia</h1><a href='/services/seo'>SEO</a>"
        "<a href='/services/web-design'>Web design</a><a href='/services/social'>Social</a><p>" + "Food and beverage brands. " * 20 + "</p></body></html>")
with S() as s:
    out = rs.complete_job(s, nxt["job"]["id"], SID, result={"html": html, "final_url": "https://digitopia.example/", "title": "Digitopia"})
    c_ = s.get(mdb.MetroCompany, CD)
    snap = json.loads(c_.website_scan_json)
check(out["status"] == "done" and snap["ok"] and snap["source"] == "browser" and "home" in snap["pages_read"],
      f"the browser's HTML is analysed by the same scanner and stored ({out})")
with S() as s:
    c_ = s.get(mdb.MetroCompany, CD)
    good = c_.website_scan_json
    j2 = gate.enqueue(s, "website", "digitopia.example", company_id=CD)
    s.commit()
    nxt = gate.next_job(s, SID, ["website"], now=datetime(2030, 1, 1))
    rs.complete_job(s, nxt["job"]["id"], SID, error="the site did not render any text in the browser either")
    check(s.get(mdb.MetroCompany, CD).website_scan_json == good, "a failed browser reading never replaces a good scan")

# the extension's own rules (Node)
js = ("const L=require(process.argv[1]);console.log(JSON.stringify([L.JOB_KINDS.includes('website'),L.urlFor('website','www.Percepture.com'),"
      "L.urlFor('website','linkedin.com'),L.urlFor('website','http://x.com/a'),L.refuse({kind:'website',target:'magnero.com'},{week_mode:'linkedhelper'}),"
      "L.LINKEDIN_KINDS.includes('website')]))")
try:
    o = json.loads(subprocess.run(["node", "-e", js, str(ROOT / "metro-linkedin" / "limits.js")], capture_output=True, text=True, timeout=30).stdout)
    check(o == [True, "https://percepture.com/", None, None, None, False],
          f"the extension: a `website` job opens https://<domain>/ only, never LinkedIn, and runs in a Linked Helper week ({o})")
except Exception as e:                           # pragma: no cover
    check(False, f"node could not run the extension check ({e})")
man = json.loads((ROOT / "metro-linkedin" / "manifest.json").read_text(encoding="utf-8"))
check(man["version"] in ("0.2.0", "0.3.0", "0.4.0", "0.5.0", "0.5.1") and "https://*/*" in man.get("optional_host_permissions", []) and "https://*/*" not in man["host_permissions"],
      "the extension's manifest: version 0.2.0 (0.3.0 since P5); reading company sites is an OPTIONAL permission (never granted at install)")
bg = (ROOT / "metro-linkedin" / "background.js").read_text(encoding="utf-8")
pop = (ROOT / "metro-linkedin" / "popup.js").read_text(encoding="utf-8")
check("chrome.permissions.contains" in bg and "k !== 'website'" in bg and "chrome.permissions.request" in pop,
      "without the person's OK in the popup, the extension never asks for a website job")

print(f"\n{'all passed' if not bad else str(bad) + ' FAILED'}")
sys.exit(1 if bad else 0)
