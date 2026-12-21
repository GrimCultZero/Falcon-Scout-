# -*- coding: utf-8 -*-
"""Metro P6 Part A (METRO_TASK.md, 2 Dec 2026; Oleh: "make Metro match the story"): every wave is 3 messages, then a 60-90 day rest.
A SCRATCH database, SYNTHETIC companies and people; no network, no model (every model answer is a stand-in).

Pinned:
  W. the shapes: a wave = 3 messages on one channel, working days 0 / 4 / 9 (Kyiv, add_working_days); connected = the LinkedIn wave
     (L1 L2 L3), then the email wave of 3 (E1 E2 E3) from L3 + 3 working days, only if no reply; not connected / invited = the email
     wave of 3 alone, no intro on acceptance; the email sender's due dates follow the working days;
  F. "nothing new = no message": a wave needs 2 usable facts of its own; the LinkedIn wave takes L2 + L3 first, the email wave E1 + E2
     (E3 the agency's second case, a spare fact or a callback); with fewer the lead is NOT written, no model call, the reason says why,
     and a plain old draft is removed; 3 facts for a connected lead with an email = the LinkedIn wave alone, saying why;
  O. old shapes (plan version < 4): a plain draft is "ready" and the batch click rewrites it as waves of 3; an approved one keeps its
     shape and the panel says why; an edited one is kept by the batch click;
  R. the rest: a finished wave = resting (75 days by default, a setting of 60-90, refused outside), nothing is written while it
     rests; rest over = "re-read needed" ("Prepare next wave" re-reads: the site again + hooks, marks the lead); after the re-read
     2+ new facts = "due" (Write chains writes it as the NEXT cycle, the old messages and their facts untouched), fewer = "nothing
     new, skipped" (never padded); a re-read refuses a fact told before (the ledger); at most 3 waves a year;
  U. the routes and the UI words: GET /campaigns/{cid}/waves, POST .../waves/prepare, the Waves box lines, the panel's track line.
Run: python tests/metro/test_metro_p6a.py
"""
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import date, datetime, timedelta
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


tmp = Path(tempfile.mkdtemp(prefix="metro-p6a-"))
os.environ["METRO_ENV_FILE"] = str(tmp / "scratch.env")
eng = create_engine(f"sqlite:///{tmp / 'scratch.db'}", connect_args={"check_same_thread": False})
import db as app_db                             # noqa: E402
app_db.Base.metadata.create_all(eng)

from metro import chains as ch                 # noqa: E402
from metro import db as mdb                    # noqa: E402
from metro import hooks as hk                  # noqa: E402
from metro import waves as wv                  # noqa: E402
from metro import writing as w                 # noqa: E402
from metro.mail import sender as snd           # noqa: E402

mdb.set_engine(eng)
from metro.router import router                # noqa: E402
app = FastAPI()
app.include_router(router)
client = TestClient(app)
S = lambda: Session(mdb.get_engine())           # noqa: E731
NOW = datetime.utcnow()

# ═════════════ W. the shapes ═════════════
li = w.linkedin_first_steps(email=True)
check([x["job"] for x in li] == ["intro", "li_hook", "li_close", "hook", "approach", "value"], f"connected: L1 L2 L3, then E1 E2 E3 ({[x['job'] for x in li]})")
check([x["wd"] for x in li] == [0, 4, 9, 12, 16, 21], "working days 0 / 4 / 9, then the email wave from L3 + 3: 12 / 16 / 21")
check(all(x["only_if_no_reply"] for x in li[3:]) and not any(x.get("only_if_no_reply") for x in li[:3]), "the email wave after LinkedIn goes only if no reply")
em = w.email_wave_steps()
check([(x["job"], x["wd"], x["thread"], x["reply"]) for x in em] == [("hook", 0, "A", False), ("approach", 4, "A", True), ("value", 9, "B", False)],
      "the email wave alone: E1 (new thread) day 0, E2 (reply) day 4, E3 (new thread) day 9")
check(all(x["day_unit"] == "working" and x["wave"] == "email" for x in em), "in WORKING days (Kyiv), not calendar days")
d = w.step_dates(em, "2026-12-04")                  # a Friday
check([d[1], d[2], d[3]] == ["2026-12-04", "2026-12-10", "2026-12-17"], f"Fri 4 Dec -> Thu 10 Dec -> Thu 17 Dec ({d})")
check(len(w.linkedin_first_steps(email=False)) == 3, "no email: the LinkedIn wave of 3 alone")

L = lambda **kw: mdb.MetroLead(status="new", **kw)  # noqa: E731
mail = dict(email="a@b.example", email_status="domain_ok")
# P10 Part C 2: facts for messages 1-2 only (the agency line): L2 takes 1, the email wave 2; L3 and Email 3 are closes with no fact
p = ch.plan(L(invite_status="connected", **mail), 3)
check(p["email_part"] and not p["too_few"] and len(p["steps"]) == 6 and p["version"] == 4, "connected + email + 3 facts: both waves (version 4)")
p = ch.plan(L(invite_status="connected", **mail), 2)
check(not p["email_part"] and p["email_blocked"] == "no_fact" and "only 1 is left" in p["waiting"] and len(p["steps"]) == 3,
      f"connected + email + 2 facts: the LinkedIn wave alone, saying why ({(p['waiting'] or '')[:70]})")
p = ch.plan(L(invite_status="connected", **mail), 0)
check(p["too_few"] and "nothing new = no message" in p["waiting"], "connected + no fact: too few (nothing new = no message)")
p = ch.plan(L(invite_status="connected", **mail), 0, kept_jobs={"li_hook"})
check(not p["too_few"], "a kept L2 holds its fact: the LinkedIn wave needs no other")
p = ch.plan(L(invite_status="connected", **mail), 2, segment="direct")
check(not p["email_part"] and p["email_blocked"] == "no_fact", "the direct line keeps P6's counts (L2 and L3 each a fact)")
p = ch.plan(L(invite_status="none", **mail), 2)
check(not p["too_few"] and [x["job"] for x in p["steps"]] == ["hook", "approach", "value"], "not connected + 2 facts: the email wave of 3")
check(ch.plan(L(invite_status="none", **mail), 1)["too_few"], "not connected + 1 fact: not written")
p = ch.plan(L(invite_status="invited", **mail), 5)
check(not p["intro_on_accept"] and len(p["steps"]) == 3, "invited: the email wave of 3 alone; an acceptance adds no LinkedIn message to it")


class _H:
    def __init__(self, i, kind):
        self.id, self.kind, self.fact, self.source_field, self.scope = i, kind, f"fact {i}", "website.services", "company"


hs = [_H(i, k) for i, k in enumerate(["service_gap", "clients_niche", "case_study", "services", "partner_badge"], 1)]
a = ch.allocate(hs, w.linkedin_first_steps(email=True))
check([a[j].id for j in ("li_hook", "hook", "approach")] == [1, 2, 3] and "li_close" not in a, "allocate (P10): L2 first (the LinkedIn wave), then E1, E2; L3 none")
a = ch.allocate(hs, w.linkedin_first_steps(email=True), segment="direct")
check([a[j].id for j in ("li_hook", "li_close", "hook", "approach")] == [1, 2, 3, 4], "allocate (direct): L2, L3 first (the LinkedIn wave), then E1, E2")

# the sender's due dates follow the working days
steps = {x["step"]: x for x in w.email_wave_steps()}
T = lambda step, **kw: mdb.MetroTouch(id=step, step=step, channel="email", **kw)  # noqa: E731
e1 = T(1, status="sent", sent_at=datetime(2026, 12, 7, 9, 0))           # Monday
e2, e3 = T(2, status="draft"), T(3, status="draft")
check(snd.due_date(steps, e2, [e1, e2, e3], [], "2026-12-07") == "2026-12-11", "E2 is due 4 working days after E1 (Mon -> Fri)")
e2.status, e2.sent_at = "sent", datetime(2026, 12, 11, 9, 0)
check(snd.due_date(steps, e3, [e1, e2, e3], [], "2026-12-11") == "2026-12-18", "E3 is due 9 working days after E1 (Mon 7 -> Fri 18 Dec)")

# ═════════════ fixtures ═════════════
SCAN = {"ok": True, "version": 2, "domain": "x.example", "services": ["SEO", "Web Design", "Social Media", "Branding"],
        "industries": ["Home Services"], "niches": {"home services": 9}, "title": "Acme", "h1": "We grow local brands",
        "partners": ["HubSpot Solutions Partner"], "founded_year": 2009}
# P8 Part G 3: client facts only (logos, case studies); the service gap and the industry menu only shape the angle
FACTS = [("They publish a case study for a plumbing company.", "case_study", "website.case_studies"),
         ("Most of their client logos are home services: roofers, plumbers and HVAC companies.", "clients_niche", "website.client_logos"),
         ("They publish a case study for a regional roofing company.", "case_study", "website.case_studies"),
         ("Their team grew to 12 people this year.", "team_size", "linkedhelper.company.size"),     # P9: a badge or an age
         ("Their founder moved the agency's focus to home services this year.", "founder_background", "person.summary")]  # has no bridge
with S() as s:
    camp = mdb.MetroCampaign(name="Agency P6", type="agency", status="active", brief_json="{}")
    s.add(camp)
    s.flush()
    CID = camp.id

    def company(name):
        c = mdb.MetroCompany(name=name, name_key=name.lower(), domain=f"{name.lower()}.example",
                             website_scan_json=json.dumps(dict(SCAN, domain=f"{name.lower()}.example")), website_scan_at=NOW)
        s.add(c)
        s.flush()
        return c

    def lead(name, comp, **kw):
        l = mdb.MetroLead(campaign_id=CID, company_id=comp.id, full_name=name, first_name=name.split()[0], last_name=name.split()[-1],
                          title="Founder", company_name=comp.name, status="new", persona_score=70, persona_verdict="keep", fit_score=70,
                          profile_url=f"https://www.linkedin.com/in/{name.lower().replace(' ', '-')}", source_file="t.csv",
                          email=f"{name.split()[0].lower()}@{comp.domain}", email_status="domain_ok", email_type="business", **kw)
        s.add(l)
        s.flush()
        return l.id

    def hooks(comp, n, start=0):
        for fact, kind, path in FACTS[start:start + n]:
            s.add(mdb.MetroHook(company_id=comp.id, fact=fact, kind=kind, source_field=path, seen_at=NOW, scope="company", campaign_id=CID,
                                evidence_json=json.dumps([{"id": "E1", "path": path, "value": "x", "at": "2026-12-01"}])))
    cos = {n: company(n) for n in ("Alpha", "Bravo", "Charlie", "Delta", "Echo", "Foxtrot")}
    CO = {n: c.id for n, c in cos.items()}
    ann = lead("Ann Alpha", cos["Alpha"], invite_status="connected")      # 5 facts: both waves
    ben = lead("Ben Bravo", cos["Bravo"], invite_status="connected")      # P10: no fact: not written (1 is enough for L2 now)
    cy = lead("Cy Charlie", cos["Charlie"])                               # not connected, 1 fact + an old draft
    dee = lead("Dee Delta", cos["Delta"])                                 # old shape, plain draft
    eve = lead("Eve Echo", cos["Echo"])                                   # old shape, approved
    fay = lead("Fay Foxtrot", cos["Foxtrot"])                             # the rest and the next wave
    hooks(cos["Alpha"], 5)
    hooks(cos["Charlie"], 1, start=1)
    hooks(cos["Delta"], 3)
    hooks(cos["Echo"], 3)
    hooks(cos["Foxtrot"], 3)
    s.commit()


def stand_in(calls=None):
    def m(prompt, **kw):
        if calls is not None:
            calls.append(prompt)
        first = re.search(r"THE PERSON: (\w+)", prompt).group(1)
        jobs = re.findall(r'^  (?:L[23] \(job "(li_hook|li_close)"|(hook|approach|value|close) \()', prompt, re.M)
        out = []
        for x, y in jobs:
            j = x or y
            if j == "li_hook":
                body = f"Hi {first},\n\nMost of your clients are home services.\n\nWe could take Google Ads on under your name.\n\nHow do you handle busy weeks?"
            elif j == "li_close":
                body = f"Hi {first},\n\nI'll leave it here. If search ever piles up, I'm around."
            elif j == "hook":
                body = f"Hi {first},\n\nSaw your roofing case study.\n\nWe could run Google Ads next to it, under your name.\n\nWhat do roofers ask you for most?\n\nArtem"
            elif j == "approach":
                body = (f"Hi {first},\n\nYour plumbing case study shows the kind of account we know.\n\nWe never "      # P9: the offer said once (Email 1)
                        f"talk to your client. Happy to scope one account you're stretched on, if you send it over.\n\nArtem")
            else:
                body = f"Hi {first},\n\nYou know when a client is ready for search.\n\nIf one is, I'm here.\n\nArtem"
            out.append({"job": j, "subject": ("Google Ads for your roofing clients" if j in ("hook", "value") else None), "body": body})
        return json.dumps({"angle_check": {"verdict": "ok", "note": "none"}, "touches": out})
    return m


def must_not_ask(*a, **k):
    raise AssertionError("must not ask the model")


# ═════════════ F. nothing new = no message ═════════════
calls = []
with S() as s:
    r = ch.write_chain(s, s.get(mdb.MetroLead, ann), s.get(mdb.MetroCampaign, CID), ask=stand_in(calls))
    v = ch.chain_view(s, s.get(mdb.MetroLead, ann))
jobs = [t["job"] for t in v["touches"]]
check(r["written"] and len(calls) == 1 and jobs == ["intro", "li_hook", "li_close", "hook", "approach", "value"], f"ann (connected, 5 facts): both waves of 3 ({jobs})")
check([t["wd"] for t in v["touches"]] == [0, 4, 9, 12, 16, 21] and v["notes"]["plan"]["version"] == 4, "the panel: working days 0 / 4 / 9 / 12 / 16 / 21")
by = {t["job"]: t for t in v["touches"]}
check(all(by[j]["hook_ids"] for j in ("li_hook", "hook", "approach")) and not by["li_close"]["hook_ids"] and not by["value"]["hook_ids"],
      "P10: L2, E1 and E2 each hold a fact of their own; the closes (L3, E3) none")
ids = [i for t in v["touches"] for i in t["hook_ids"]]
check(len(ids) == len(set(ids)), "no fact twice across the two waves (the ledger)")
pr = calls[0]
check("value4" not in pr and "close (email" not in pr and "pointer" not in pr.lower().split("the messages")[1][:600],
      "the prompt asks for L2, L3, E1, E2, E3 only (no 4th email, no pointer)")
check(v["notes"]["ok"], f"the wave passes every check ({[(t['job'], [f['text'] for f in t['checks']]) for t in v['touches'] if t['checks']]} {v['notes'].get('chain_flags')})")

with S() as s:
    r = ch.write_chain(s, s.get(mdb.MetroLead, ben), s.get(mdb.MetroCampaign, CID), ask=must_not_ask)
    st = ch.chain_status(s, s.get(mdb.MetroLead, ben))
check(not r["written"] and r["too_few"] and "nothing new = no message" in r["reason"],
      f"ben (connected, no fact): not written, no model call, the reason says why ({r['reason'][:90]})")
check(st["state"] == "ready", "its cell still says ready to write (it has a channel); the run line counts it as not written")
with S() as s:                                   # an old plain draft of a lead with too few facts is removed (it cannot go as it is)
    s.add(mdb.MetroTouch(lead_id=cy, cycle=1, step=1, channel="email", subject="Old", body="Hi Cy,\n\nOld.\n\nArtem", status="draft"))
    l = s.get(mdb.MetroLead, cy)
    l.chain_written_at, l.chain_json = NOW, json.dumps({"plan": {"version": 3, "steps": [{"step": 1, "job": "hook", "channel": "email"}]}})
    s.commit()
    r = ch.write_chain(s, l, s.get(mdb.MetroCampaign, CID), ask=must_not_ask)
    left = s.query(mdb.MetroTouch).filter_by(lead_id=cy).count()
check(not r["written"] and left == 0 and "old draft (1 message) was removed" in r["reason"], f"cy (1 fact): the old plain draft is removed ({r['reason'][-60:]})")

# ═════════════ O. old shapes ═════════════
OLD = {"version": 3, "track": "email_first", "shape": "email", "email_part": True, "steps": [
    {"step": n, "job": j, "channel": "email", "day": dd} for n, (j, dd) in enumerate([("hook", 0), ("approach", 5), ("value4", 14), ("close", 21)], 1)]}
with S() as s:
    for lid in (dee, eve):
        l = s.get(mdb.MetroLead, lid)
        l.chain_json, l.chain_written_at, l.chain_track = json.dumps({"plan": OLD}), NOW, "email_first"
        for n in range(1, 5):
            s.add(mdb.MetroTouch(lead_id=lid, cycle=1, step=n, channel="email", subject="Old" if n in (1, 3) else None,
                                 body=f"Hi,\n\nOld {n}.\n\nArtem", status="draft"))
    s.commit()
    ch.approve(s, s.get(mdb.MetroLead, eve), send_anyway=True)
    sd = ch.chain_status(s, s.get(mdb.MetroLead, dee))
    ve = ch.chain_view(s, s.get(mdb.MetroLead, eve))
check(sd["state"] == "ready" and "old shape" in sd["label"], f"a plain old draft is 'ready': Write chains rewrites it ({sd['label']})")
check(ve["status"]["state"] == "approved" and "keeps that shape because it is approved" in (ve["notes"].get("shape_note") or ""),
      "an approved old chain keeps its shape and the panel says why")
res = ch.start_chains_run(CID, [dee, eve], ask=stand_in(), background=False, batch=True)
with S() as s:
    vd = ch.chain_view(s, s.get(mdb.MetroLead, dee))
    ve = ch.chain_view(s, s.get(mdb.MetroLead, eve))
check([t["job"] for t in vd["touches"]] == ["hook", "approach", "value"] and vd["notes"]["plan"]["version"] == 4,
      "the batch click rewrote the old 4-email draft as the email wave of 3")
check(len(ve["touches"]) == 4 and ve["status"]["state"] == "approved", "the approved old chain is untouched")
with S() as s:                                   # an edited old chain is kept by the batch click (the panel's Rewrite rewrites it)
    l = s.get(mdb.MetroLead, eve)
    ch.unapprove(s, l)
    t1 = s.query(mdb.MetroTouch).filter_by(lead_id=eve, step=1).first()
    t1.edited_at = mdb.utcnow()
    s.commit()
    r = ch.write_chain(s, s.get(mdb.MetroLead, eve), s.get(mdb.MetroCampaign, CID), ask=must_not_ask, protect_edits=True)
check(not r["written"] and r.get("kept_edits") and "old shape" in r["reason"], "an edited old chain is kept by the batch click and says so")

# ═════════════ R. the rest ═════════════
check(wv.rest_days(S()) == 75, "the rest is 75 days by default")
check(client.put("/metro/settings", json={"values": {"rest_days": 59}}).status_code == 400
      and client.put("/metro/settings", json={"values": {"rest_days": 91}}).status_code == 400, "the rest is a setting of 60-90 (59 and 91 refused)")
check(client.put("/metro/settings", json={"values": {"rest_days": 60}}).status_code == 200 and wv.rest_days(S()) == 60, "60 is accepted")
client.put("/metro/settings", json={"values": {"rest_days": 75}})

with S() as s:
    r = ch.write_chain(s, s.get(mdb.MetroLead, fay), s.get(mdb.MetroCampaign, CID), ask=stand_in())
    l = s.get(mdb.MetroLead, fay)
    check(r["written"] and wv.cycle_state(s, l)["state"] == "in_wave", "fay: the email wave of 3 is written; in a wave until every message is out")
    ts = s.query(mdb.MetroTouch).filter_by(lead_id=fay).order_by(mdb.MetroTouch.step).all()
    used_before = {h.id for h in s.query(mdb.MetroHook).filter(mdb.MetroHook.company_id == CO["Foxtrot"], mdb.MetroHook.used_touch_id.isnot(None)).all()}
    ch.approve(s, l, send_anyway=True)
    sent_day = NOW - timedelta(days=10)
    for k, t in enumerate(ts):
        t.status, t.sent_at = "sent", sent_day - timedelta(days=9 - 4 * k if k < 2 else 0)
    s.commit()
    stt = wv.cycle_state(s, l)
    check(stt["state"] == "resting" and stt["rest_until"] == (date.fromisoformat(stt["ended"]) + timedelta(days=75)).isoformat(),
          f"every message out: resting for 75 days from the last one ({stt['label']})")
    check(ch.chain_status(s, l)["state"] == "resting" and "resting until" in ch.chain_status(s, l)["label"], "the Chain cell says 'resting until ...'")
    r = ch.write_chain(s, l, s.get(mdb.MetroCampaign, CID), ask=must_not_ask)
    check(not r["written"] and r.get("resting"), "a resting lead gets nothing: Write chains skips it, no model call")
    # the rest is over (the last message 80 days ago)
    for t in ts:
        t.sent_at = t.sent_at - timedelta(days=70)
    s.commit()
    stt = wv.cycle_state(s, l)
    check(stt["state"] == "reread_needed" and "Prepare next wave" in stt["label"], f"rest over: a re-read is needed first ({stt['label']})")
    r = ch.write_chain(s, l, s.get(mdb.MetroCampaign, CID), ask=must_not_ask)
    check(not r["written"] and r.get("resting"), "rest over but not re-read: still nothing written (never automatic)")

# the Waves box (GET) and Prepare next wave (re-read only)
wj = client.get(f"/metro/campaigns/{CID}/waves").json()
check(wj["counts"]["reread_needed"] == 1 and wj["reread_needed"][0]["id"] == fay and wj["rest_days"] == 75,
      f"GET /waves: 1 lead needs a re-read ({wj['counts']})")
fetched = []


def fake_fetch(url):
    fetched.append(url)
    return 503, url, ""


def reread_model(new_facts):
    def m(prompt, **kw):
        e = dict((mm.group(2), mm.group(1)) for mm in re.finditer(r"(E\d+) \| ([\w.\[\]-]+) = ", prompt))
        ev = list(e.values()) or ["E1"]
        told = "ALREADY TOLD THEM" in prompt
        hooks_ = [{"fact": f, "evidence": [ev[k % len(ev)]], "kind": "case_study"} for k, f in enumerate(new_facts)]
        return json.dumps({"company_hooks": hooks_, "people": {}, "angle": None, "case_tag": None, "_told": told})
    return m


told_seen = []
with S() as s:
    old_fact = s.get(mdb.MetroHook, sorted(used_before)[0]).fact
first_try = reread_model([old_fact, "They published a new case study for an HVAC company."])
r = hk.start_hooks_run(CID, [fay], ask=lambda p, **k: (told_seen.append("ALREADY TOLD THEM" in p and old_fact in p), first_try(p))[1],
                       background=False, fetch=fake_fetch, sleep=lambda *_: None, reread=True)
check(fetched and fetched[0].startswith("https://foxtrot.example"), "Prepare next wave reads the site again first (forced, not only after a scanner upgrade)")
check(told_seen and told_seen[0], "the re-read prompt lists the facts already told (never write them again)")
with S() as s:
    l = s.get(mdb.MetroLead, fay)
    stt = wv.cycle_state(s, l)
    facts_now = [h.fact for h in s.query(mdb.MetroHook).filter(mdb.MetroHook.company_id == CO["Foxtrot"]).all()]
check(facts_now.count(old_fact) == 1, "the ledger refuses a told fact written again (the re-read cannot reuse it)")
check(stt["state"] == "nothing_new" and "nothing new, skipped" in stt["label"] and stt["new_facts"] == 1,
      f"1 new fact after the re-read: 'nothing new, skipped', never padded ({stt['label']})")
with S() as s:
    r = ch.write_chain(s, s.get(mdb.MetroLead, fay), s.get(mdb.MetroCampaign, CID), ask=must_not_ask)
check(not r["written"] and r.get("resting"), "nothing new: Write chains writes nothing")

hk.start_hooks_run(CID, [fay], ask=reread_model(["They published a new case study for an HVAC company.",
                                                  "They published a new case study for a plumbing contractor in Ohio."]),
                   background=False, fetch=fake_fetch, sleep=lambda *_: None, reread=True)
with S() as s:
    l = s.get(mdb.MetroLead, fay)
    stt = wv.cycle_state(s, l)
check(stt["state"] == "due" and stt["new_facts"] == 2 and "due for wave 2" in stt["label"], f"2 new facts: due for a new wave ({stt['label']})")
wj = client.get(f"/metro/campaigns/{CID}/waves").json()
check(wj["counts"]["due"] == 1 and wj["due"][0]["id"] == fay, "GET /waves lists it under 'Waves due'")
calls = []
with S() as s:
    l = s.get(mdb.MetroLead, fay)
    r = ch.write_chain(s, l, s.get(mdb.MetroCampaign, CID), ask=stand_in(calls))
    old = s.query(mdb.MetroTouch).filter_by(lead_id=fay, cycle=1).all()
    new = s.query(mdb.MetroTouch).filter_by(lead_id=fay, cycle=2).order_by(mdb.MetroTouch.step).all()
    still = {h.id for h in s.query(mdb.MetroHook).filter(mdb.MetroHook.id.in_(list(used_before))).all() if h.used_touch_id in {t.id for t in old}}
    new_ids = {i for t in new for i in json.loads(t.hook_ids_json or "[]")}
    check(r["written"] and l.current_cycle == 2 and len(new) == 3 and all(t.status == "sent" for t in old) and len(old) == 3,
          "Write chains writes the NEXT cycle (wave 2, 3 messages); the first wave's messages stay as they were")
    check(still == used_before and not (new_ids & used_before), "the first wave's facts stay held by its messages; the new wave uses new facts only")
    check(ch.chain_status(s, l)["state"] in ("written", "issues"), "the new wave is a draft to review like any other")

# the yearly limit: 3 waves started within 365 days
with S() as s:
    l = s.get(mdb.MetroLead, fay)
    for t in new:
        tt = s.get(mdb.MetroTouch, t.id)
        tt.status, tt.sent_at = "sent", NOW - timedelta(days=200)
    s.add(mdb.MetroTouch(lead_id=fay, cycle=0, step=1, channel="email", body="x", status="sent", sent_at=NOW - timedelta(days=300)))
    s.commit()
    wv.mark_reread(l, 2)
    s.commit()
    stt = wv.cycle_state(s, l)
check(stt["state"] == "year_limit" and "3 waves in a year" in stt["label"], f"3 waves started within a year: the yearly limit ({stt['label']})")
check(wv.MAX_WAVES_A_YEAR == 3, "at most 3 waves a year")

# a reply stops everything: no rest, no next wave
with S() as s:
    l = s.get(mdb.MetroLead, fay)
    l.stopped_reason = "replied by email"
    s.commit()
    check(wv.cycle_state(s, l)["state"] == "stopped" and ch.chain_status(s, l)["state"] == "stopped", "a reply stops everything (never a next wave)")

# the ledger helper
check(hk.same_fact("Their clients are mostly dental practices.", "Most of their clients are dental practices"), "same fact in other words = the same fact")
check(not hk.same_fact("They sell SEO.", "They publish a case study for a dental clinic with SEO results."), "a different fact is not refused")

# Prepare with nothing to re-read
r = client.post(f"/metro/campaigns/{CID}/waves/prepare").json()
check(r["started"] is False and "rest is over" in r["reason"], "Prepare next wave with no lead to re-read says so")

# ═════════════ U. the UI words (node) ═════════════
js = r"""
import('./frontend/src/metro/lib/p6.js').then(async (m) => {
  const cv = await import('./frontend/src/metro/lib/chainView.js')
  const out = {
    lines: m.wavesLines({ counts: { due: 2, reread_needed: 3, resting: 4, nothing_new: 1, year_limit: 0 }, next_rest_end: '2027-02-15', rest_days: 75 }).map((x) => x.text),
    prep: m.prepareLabel({ counts: { reread_needed: 3 } }), prep0: m.prepareLabel({ counts: {} }),
    empty: m.wavesEmptyText({ rest_days: 75, max_a_year: 3 }),
    track1: cv.trackText('linkedin_first', { plan: { version: 4, shape: 'linkedin_first', email_part: true } }),
    track2: cv.trackText('email_first', { plan: { version: 4, shape: 'email' } }),
    groups: cv.waveGroups([{ wave: 'email', step: 1 }]).map((g) => g.heading),
    states: cv.chainStatesLine({ due: 2, resting: 3 }),
  }
  console.log(JSON.stringify(out))
})
"""
res = subprocess.run(["node", "--input-type=module", "-e", js], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
try:
    u = json.loads(res.stdout.strip().splitlines()[-1])
except Exception:
    u = {}
    print(res.stderr[:600])
check(u.get("lines") == ["Waves due: 2", "Rest over: 3 leads need a re-read", "Resting: 4 (the first rest ends Mon 15 Feb)", "Nothing new, skipped: 1"],
      f"the Waves box lines ({u.get('lines')})")
check(u.get("prep") == {"label": "Prepare next wave (3 leads)", "disabled": False} and u.get("prep0", {}).get("disabled"), "Prepare next wave (N leads), off at 0")
check("rests 75 days" in (u.get("empty") or "") and "at most 3 a year" in (u.get("empty") or ""), "the empty box explains the rest")
check(u.get("track1") == "LinkedIn wave of 3, then the email wave of 3 only if no reply" and u.get("track2") == "Email wave of 3 (not connected on LinkedIn)",
      "the panel's track line names the waves of 3")
check(u.get("groups") == ["Email wave"], "an email wave alone is headed 'Email wave' (not 'only if no reply on LinkedIn')")
check(u.get("states") == "2 due for a new wave, 3 resting after their wave", "the Write card's states line counts due and resting leads")
src = (ROOT / "frontend/src/metro/components/LeadsTab.jsx").read_text(encoding="utf-8")
check("<WavesBox" in src and "Every wave is 3 messages" in src, "the Chains station carries the Waves box; the Write chains tooltip says every wave is 3 messages")
box = (ROOT / "frontend/src/metro/components/WavesBox.jsx").read_text(encoding="utf-8")
check("/waves/prepare" in box and "It only re-reads" in box, "Prepare next wave only re-reads (its tooltip says so)")

print(f"\n{'ALL PASS' if not bad else f'{bad} FAILED'}")
sys.exit(1 if bad else 0)
