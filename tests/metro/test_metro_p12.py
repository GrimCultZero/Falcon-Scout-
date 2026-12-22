# -*- coding: utf-8 -*-
"""Metro P12 (METRO_TASK.md, 21 Dec 2026), Part A: the Enrich station. A SCRATCH database, SYNTHETIC companies, fake fetches and a
fake model; no network, no model call.

Pinned (Part A):
  * the subscription's usage limit is told apart ("You've hit your 5-hour limit · resets 1:10am (Europe/Kyiv)") and its reset time read;
  * an enrich run that reaches it PAUSES: the company it was on is not done (nor marked tried), the queue row is `paused` with the
    reset time, the strip line says "resumes by itself at 01:10 Kyiv · N left", it is listed once; before the reset nothing starts,
    after it the run goes on with the companies that are left; Resume (one click) works at once; a pause survives a restart;
  * hooks and chains runs pause the same way;
  * "Enrich all (N)": the enrich-next route takes more than 500 and gives a time estimate (measured from finished runs when any);
  * ONE "Fix missing websites (N)": no website (tried) + sites that did not answer; the finder runs for the first, a site it finds is
    read at once; a failed site is read again (browser user agent); the plain line; the run pauses at the limit too.
Pinned (Part B): a hiring fact is used only when the role is Google Ads or SEO work and that is the wave's service; its message is
  about the role's service; the check flags a hiring fact that offers the other service ("hiring_service").
Pinned (Part E): 8+ hand-made offer lines, asks, subjects, capacity words and closes, rotated across the CAMPAIGN (12 chains: no
  wording more than twice), openers that sometimes start straight on the fact; Email 2's bridge to its case; the widened weak facts;
  the non-sequiturs; a far case in Email 2; a company name is not a service word; an ask is an offer, never a command.
Run: python tests/metro/test_metro_p12.py
"""
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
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


tmp = Path(tempfile.mkdtemp(prefix="metro-p12-"))
os.environ["METRO_ENV_FILE"] = str(tmp / "scratch.env")
os.environ["METRO_MAIL_LOOPS"] = "0"
eng = create_engine(f"sqlite:///{tmp / 'scratch.db'}", connect_args={"check_same_thread": False})
import db as app_db                             # noqa: E402
app_db.Base.metadata.create_all(eng)

from metro import aiclient                     # noqa: E402
from metro import db as mdb                    # noqa: E402
from metro import enrich as en                 # noqa: E402
from metro import rescan                       # noqa: E402
from metro import runqueue as rq               # noqa: E402

mdb.set_engine(eng)
from metro.router import router                # noqa: E402
app = FastAPI()
app.include_router(router)
client = TestClient(app)
S = lambda: Session(mdb.get_engine())           # noqa: E731
rq._Watcher.tick = 3600.0                       # the background watcher never fires during the test; auto_resume_due is called directly

# ═════════════ A 2: the usage limit is read ═════════════
MSG = "/claude answered 502: {\"detail\":\"CLI bridge error: {\\\"error\\\":\\\"You've hit your 5-hour limit · resets 1:10am (Europe/Kyiv)\\\"}\"}"
NOW = datetime(2026, 12, 21, 20, 0, tzinfo=timezone.utc)          # 22:00 Kyiv
check(aiclient.is_limit(MSG) and aiclient.is_limit("Claude AI usage limit reached|1766361000"), "the limit messages are told apart")
check(not aiclient.is_limit("/claude not reachable: ConnectError") and not aiclient.is_limit("the answer is not JSON"), "other failures are not the limit")
at = aiclient.limit_resets_at(MSG, NOW)
check(at == datetime(2026, 12, 21, 23, 10, tzinfo=timezone.utc), f"'resets 1:10am (Europe/Kyiv)' at 22:00 Kyiv = 01:10 Kyiv tomorrow ({at})")
at = aiclient.limit_resets_at("You've hit your session limit · resets 11pm", NOW)
check(at == datetime(2026, 12, 21, 21, 0, tzinfo=timezone.utc), f"'resets 11pm' (no zone = Kyiv) later today ({at})")
at = aiclient.limit_resets_at("You've hit your weekly limit · resets Dec 24, 3pm (Europe/Kyiv)", NOW)
check(at == datetime(2026, 12, 24, 13, 0, tzinfo=timezone.utc), f"a dated reset ({at})")
check(aiclient.limit_resets_at("Claude AI usage limit reached|1766361000", NOW) == datetime.fromtimestamp(1766361000, tz=timezone.utc), "the epoch form")
check(aiclient.limit_resets_at("You've hit your limit", NOW) is None, "no reset time: None (the pause uses a fallback)")

# the runs below pause and resume against the real clock (P13: a fixed 21 Dec reset failed from 22 Dec on): a reset 3 hours from now
RUN_NOW = datetime.now(timezone.utc).replace(second=0, microsecond=0)
_k = (RUN_NOW + timedelta(hours=3)).astimezone(ZoneInfo("Europe/Kyiv"))
RUN_MSG = MSG.replace("1:10am", f"{_k.hour % 12 or 12}:{_k.minute:02d}{'am' if _k.hour < 12 else 'pm'}")
RUN_RESET = aiclient.limit_resets_at(RUN_MSG, RUN_NOW)
check(RUN_RESET == RUN_NOW + timedelta(hours=3), f"the runs' reset is 3 hours from now ({RUN_RESET})")

# ═════════════ the campaign ═════════════
PAGE = "<html><head><title>{name}</title></head><body><h1>{name}</h1><p>Google Ads and SEO agency. Services: PPC, SEO.</p></body></html>"


def make_fetch(sites: dict, fail: set | None = None):
    calls = []

    def fetch(url):
        calls.append(url)
        host = url.split("://", 1)[-1].split("/", 1)[0].removeprefix("www.")
        if fail and host in fail:
            return 0, url, ""
        if host in sites:
            return 200, url, PAGE.format(name=sites[host])
        return 404, url, ""
    fetch.calls = calls
    return fetch


with S() as s:
    camp = mdb.MetroCampaign(name="Agency P12", type="agency", status="active", brief_json="{}")
    s.add(camp)
    s.flush()
    CAMP = camp.id
    comps = []
    for i, (name, dom) in enumerate([("Alpha Pixel Agency", "alphapixel.test"), ("Bravo Nopage Agency", None),
                                     ("Charlie Nopage Agency", None), ("Delta Nopage Agency", None)]):
        c = mdb.MetroCompany(name=name, name_key=name.lower(), domain=dom, domain_source="csv" if dom else None)
        s.add(c)
        s.flush()
        comps.append(c.id)
        s.add(mdb.MetroLead(campaign_id=CAMP, company_id=c.id, full_name=f"Person {i}", first_name=f"P{i}", company_name=name,
                            status="new", persona_score=90 - i, persona_verdict="keep", title="Founder"))
    s.commit()
A, B, C, D = comps

asks = {"n": 0}


def ask_limit_on_second(prompt, **kw):
    """The AI domain lookup: the 2nd call hits the usage limit, the others find nothing."""
    asks["n"] += 1
    if asks["n"] == 2:
        raise aiclient.limit_error(RUN_MSG, RUN_NOW)
    return json.dumps({"domain": None, "reason": "nothing found"})


fetch = make_fetch({"alphapixel.test": "Alpha Pixel Agency"})
r = en.start_run(CAMP, None, fetch=fetch, ask=ask_limit_on_second, background=False, sleep=lambda _x: None, web=True)
check(r["started"], "the enrich run starts")
with S() as s:
    run = s.query(rq.MetroRun).filter(rq.MetroRun.kind == "enrich").order_by(rq.MetroRun.id.desc()).first()
    params = json.loads(run.params_json)
    done = json.loads(run.done_json)
    check(run.status == "paused", f"the run is paused, not done ({run.status})")
    check(done == [str(A), str(B)], f"the companies before the limit are done; the one it was on is not ({done})")
    check(params.get("resume_at", "").startswith((RUN_RESET + timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M")), f"it resumes a minute after the reset ({params.get('resume_at')})")
    check(s.get(mdb.MetroCompany, C).enrich_tried_at is None, "the company it was on is not marked tried (no 'not found' stored)")
    QID = run.id
lst = rq.interrupted(CAMP)
row = [x for x in lst if x["queue_id"] == QID]
check(len(row) == 1 and row[0]["paused"] and row[0]["can_resume"] and row[0]["left"] == 2, "the strip lists it once, with Resume and 2 left")
check("resumes by itself at" in row[0]["result"] and "2 left" in row[0]["result"] and "Kyiv" in row[0]["result"],
      f"the line says when it resumes and what is left ({row[0]['result']})")
snap = client.get("/metro/progress", params={"campaign_id": CAMP}).json()
mine = [x for x in snap["runs"] if x.get("queue_id") == QID]
check(len(mine) == 1 and mine[0]["status"] == "interrupted", f"/progress shows the paused run once, as the queue row ({len(mine)})")

check(rq.auto_resume_due(RUN_NOW) == [], "before the reset nothing starts")
check(rq.mark_interrupted(mdb.get_engine()) == 0 and S().get(rq.MetroRun, QID).status == "paused", "a restart keeps the pause (only running rows become interrupted)")

# after the reset: the run goes on with C and D (the fake model now finds nothing)
asks["n"] = 10
orig = en.start_run
en.start_run = lambda cid, lids=None, **kw: orig(cid, lids, fetch=fetch, ask=ask_limit_on_second, background=False, sleep=lambda _x: None, web=True,
                                               **{k: v for k, v in kw.items() if k in ("company_ids", "use_ai")})
res = rq.auto_resume_due(RUN_NOW + timedelta(hours=4))
en.start_run = orig
check(len(res) == 1 and res[0].get("started"), f"after the reset it resumes by itself ({res})")
with S() as s:
    check(s.get(rq.MetroRun, QID).status == "resumed", "the paused row becomes 'resumed'")
    newest = s.query(rq.MetroRun).filter(rq.MetroRun.kind == "enrich").order_by(rq.MetroRun.id.desc()).first()
    check(json.loads(newest.items_json) == [C, D] and newest.status == "done", f"the new run took only the 2 left and finished ({newest.items_json}, {newest.status})")
    check(s.get(mdb.MetroCompany, C).enrich_tried_at is not None, "and now C is tried")

# one click: Resume at once, before the reset
asks["n"] = 1
with S() as s:
    for cid in (C, D):
        s.get(mdb.MetroCompany, cid).enrich_tried_at = None
    s.commit()
en.start_run(CAMP, None, fetch=fetch, ask=ask_limit_on_second, background=False, sleep=lambda _x: None, web=True, company_ids=[C, D])
with S() as s:
    q2 = s.query(rq.MetroRun).filter(rq.MetroRun.kind == "enrich").order_by(rq.MetroRun.id.desc()).first()
    check(q2.status == "paused" and json.loads(q2.done_json) == [], "the limit on the first company: paused with nothing done")
asks["n"] = 10
en.start_run = lambda cid, lids=None, **kw: orig(cid, lids, fetch=fetch, ask=ask_limit_on_second, background=False, sleep=lambda _x: None, web=True,
                                               **{k: v for k, v in kw.items() if k in ("company_ids", "use_ai")})
r = client.post(f"/metro/runs/{q2.id}/resume").json()
en.start_run = orig
check(r.get("started") and S().get(rq.MetroRun, q2.id).status == "resumed", "Resume (one click) starts it at once")

# no readable reset time: a fallback, never in the past
with S() as s:
    qx = rq.begin("enrich", CAMP, [C], label="x")
iso = rq.pause(qx, None, "You've hit your limit", now=NOW)
check(iso and datetime.fromisoformat(iso) >= NOW + timedelta(minutes=30), f"no reset time: tried again in 30+ minutes ({iso})")
rq.dismiss(qx)

# hooks and chains runs pause the same way
src_c, src_h = (ROOT / "api" / "metro" / "chains.py").read_text(encoding="utf-8"), (ROOT / "api" / "metro" / "hooks.py").read_text(encoding="utf-8")
check("except aiclient.AILimitError as e:" in src_c and "runqueue.pause(qid, e.resets_at" in src_c, "the chains run pauses at the limit")
check("except aiclient.AILimitError as e:" in src_h and "runqueue.pause(qid, e.resets_at" in src_h, "the hooks run pauses at the limit")
dom_src = (ROOT / "api" / "metro" / "domainfinder.py").read_text(encoding="utf-8")
check("except aiclient.AILimitError:" in dom_src, "the domain finder lets the limit through (never stored as 'not found')")


# ═════════════ A 1: Enrich all (N): more than 500, and a time estimate ═════════════
e = client.get(f"/metro/campaigns/{CAMP}/enrich-next", params={"ns": "20,50", "take": 2000}).json()
check("estimate" in e and e["estimate"]["seconds"] >= 0, f"enrich-next gives an estimate ({e.get('estimate')})")
check(client.get(f"/metro/campaigns/{CAMP}/enrich-next", params={"take": 2000}).status_code == 200, "take may be above 500 (Enrich all)")
with S() as s:                                   # a finished run of 5 companies in 100 s: 20 s a company
    t0 = mdb.utcnow() - timedelta(minutes=10)
    s.add(rq.MetroRun(kind="enrich", campaign_id=CAMP, items_json="[1,2,3,4,5]", done_json='["1","2","3","4","5"]', status="done",
                      started_at=t0, finished_at=t0 + timedelta(seconds=100)))
    s.commit()
    est = en.estimate(s, 10, 2)
    check(est["measured"] and est["per_company"] == 20.0 and est["seconds"] == 240 and est["per_company"] >= 5, f"measured from the finished runs ({est})")
    s.query(rq.MetroRun).filter(rq.MetroRun.kind == "enrich").update({"status": "dismissed"})
    s.commit()
    est = en.estimate(s, 10, 2)
    check(not est["measured"] and est["seconds"] == int(10 * en.EST_WITH_DOMAIN + 2 * en.EST_WITHOUT_DOMAIN), f"no finished run: the fixed pace ({est})")

# ═════════════ A 3: ONE Fix missing websites ═════════════
with S() as s:
    # A: a site that did not answer; B, C, D: no website, tried
    a = s.get(mdb.MetroCompany, A)
    a.website_scan_json, a.website_scan_at = json.dumps({"ok": False, "error": "the site did not answer"}), mdb.utcnow()
    for cid in (B, C, D):
        s.get(mdb.MetroCompany, cid).enrich_tried_at = mdb.utcnow()
    s.commit()
    m = rescan.missing_summary(s, CAMP)
check(m["no_website"] == 3 and m["did_not_answer"] == 1 and m["companies"] == 4, f"3 with no website, 1 did not answer ({m})")
check(rescan.missing_line(m) == "3 companies have no website, 1 site did not answer", f"the plain line ({rescan.missing_line(m)})")
check(rescan.missing_line({"no_website": 122, "did_not_answer": 45, "browser_queued": 44})
      == "122 companies have no website, 45 sites did not answer (44 waiting for the browser)", "the task's own example")
api = client.get(f"/metro/campaigns/{CAMP}/missing-sites").json()
check(api["companies"] == 4 and api["line"].startswith("3 companies"), "the route the Enrich card reads")

# the finder finds Bravo's site (it answers the name check) but then the site stops answering: read again, still blocked =
# the browser reading; Charlie: found and read; Delta: still nothing. Alpha's old site answers now.
sites = {"alphapixel.test": "Alpha Pixel Agency", "bravonopage.test": "Bravo Nopage Agency", "charlienopage.test": "Charlie Nopage Agency"}
seen_host: dict = {}


def fix_fetch(url):
    host = url.split("://", 1)[-1].split("/", 1)[0].removeprefix("www.")
    seen_host[host] = seen_host.get(host, 0) + 1
    if host == "bravonopage.test" and seen_host[host] > 1:
        return 0, url, ""
    if host in sites:
        return 200, url, PAGE.format(name=sites[host])
    return 404, url, ""


def fix_ask(prompt, **kw):
    if "Bravo" in prompt:
        return json.dumps({"domain": "bravonopage.test", "evidence": "x"})
    if "Charlie" in prompt:
        return json.dumps({"domain": "charlienopage.test", "evidence": "x"})
    return json.dumps({"domain": None, "reason": "nothing found"})


r = rescan.start_fix_run(CAMP, None, fetch=fix_fetch, ask=fix_ask, background=False, sleep=lambda _x: None, web=True)
check(r["started"] and r["total"] == 4, f"Fix missing websites takes the 4 ({r})")
with S() as s:
    check(rescan.scan_failed(s.get(mdb.MetroCompany, A)) is False and json.loads(s.get(mdb.MetroCompany, A).website_scan_json)["ok"], "Alpha's site is read now")
    b = s.get(mdb.MetroCompany, B)
    check(b.domain == "bravonopage.test" and rescan.scan_failed(b), "Bravo: the finder found its site; it still does not answer")
    jobs = s.query(mdb.MetroScrapeJob).filter(mdb.MetroScrapeJob.kind == "website", mdb.MetroScrapeJob.company_id == B).count()
    check(jobs == 1, "so the browser reading is queued for the site the finder just found")
    c = s.get(mdb.MetroCompany, C)
    check(c.domain == "charlienopage.test" and json.loads(c.website_scan_json or "{}").get("ok"), "Charlie: found and read at once")
    check(s.get(mdb.MetroCompany, D).domain is None, "Delta: still no website")
    m2 = rescan.missing_summary(s, CAMP)
check(m2["no_website"] == 1 and m2["did_not_answer"] == 1 and m2["browser_queued"] == 1, f"what is left ({m2})")
check(rescan.missing_line(m2) == "1 company has no website, 1 site did not answer (1 waiting for the browser)", rescan.missing_line(m2))
with S() as s:
    fx = s.query(rq.MetroRun).filter(rq.MetroRun.kind == "fixsites").order_by(rq.MetroRun.id.desc()).first()
    check(fx.status == "done" and len(json.loads(fx.done_json)) == 4, "the fix run keeps its queue (resumable) and finished")


def fix_ask_limit(prompt, **kw):
    raise aiclient.limit_error(RUN_MSG, RUN_NOW)


r = rescan.start_fix_run(CAMP, None, fetch=fix_fetch, ask=fix_ask_limit, background=False, sleep=lambda _x: None, web=True)
with S() as s:
    fx = s.query(rq.MetroRun).filter(rq.MetroRun.kind == "fixsites").order_by(rq.MetroRun.id.desc()).first()
    check(fx.status == "paused", f"the fix run pauses at the limit too ({fx.status})")
    rq.dismiss(fx.id)
check(client.post(f"/metro/campaigns/{CAMP}/fix-sites", json={"lead_ids": []}).json()["started"] is False, "nothing ticked that needs it: not started, with a reason")

# ═════════════ Part B: a hiring fact offers that role's service ═════════════
from metro import chains as chm                # noqa: E402
from metro import claims as clm                # noqa: E402
check(clm.hiring_service("They are hiring a Media Buying Analyst (paid media)") == {"ppc"}, "a media buying / paid media role = Google Ads")
check(clm.hiring_service("Careers page lists an open SEO Specialist role") == {"seo"}, "an SEO role = SEO")
check(clm.hiring_service("Hiring a Paid Search Strategist") == {"ppc"} and clm.hiring_service("Open role: PPC / SEO Manager") == {"ppc", "seo"}, "paid search; a role naming both")
check(clm.hiring_service("Hiring a Social Media Manager") == set() and clm.hiring_service("Hiring a Digital Marketing Manager") == set(), "a role we do not offer = none")
H = lambda kind, fact: mdb.MetroHook(kind=kind, fact=fact, source_field="website.careers.ppc_seo_roles")   # noqa: E731
mb = H("hiring", "They are hiring a Media Buying Analyst (paid media)")
check(not chm.hiring_fits(mb, "seo"), "Agatha's case: an SEO wave does not use the paid media hiring fact")
check(chm.hiring_fits(mb, "ppc") and chm.hiring_fits(mb, "both"), "a Google Ads wave or a capacity wave may use it")
check(not chm.hiring_fits(H("hiring", "Hiring a Social Media Manager"), "both"), "a social media hire is never used")
check(chm.hiring_fits(H("clients_niche", "Their clients are restaurants"), "seo"), "other facts are not touched")
check(chm.msg_service(mb, {"service_key": "both"}) == "ppc", "in a capacity wave the hiring fact's message is about Google Ads (the role)")
check(chm.msg_service(H("hiring", "Open role: PPC / SEO Manager"), {"service_key": "both"}) is None, "a role naming both: capacity on both")
hd = {"kind": "hiring", "fact": mb.fact, "paths": ["website.careers.ppc_seo_roles"]}
msg = {"step": 1, "job": "hook", "channel": "email", "body": "Hi Agatha,\n\nI see you're hiring a Media Buying Analyst.\n\nWhile you hire, "
       "we can take on part of the SEO work as your behind-the-scenes team.\n\nArtem", "hook_ids": [7], "segment": "agency"}
fl = [f["rule"] for f in clm.check_message(msg, {"hooks": {7: hd}, "segment": "agency", "sender": "Artem"})]
check("hiring_service" in fl, f"the check catches a paid media hire that offers SEO ({fl})")
msg["body"] = msg["body"].replace("SEO work", "Google Ads work")
fl = [f["rule"] for f in clm.check_message(msg, {"hooks": {7: hd}, "segment": "agency", "sender": "Artem"})]
check("hiring_service" not in fl, f"the same hire offering Google Ads passes ({fl})")


# ═════════════ Part E: the planning chat's scan of run 23 (48 chains, 147 messages) ═════════════
from metro import caseid as cid                # noqa: E402
from metro import endings as end               # noqa: E402
from metro import writing as wr                # noqa: E402

AG = {"segment": "agency", "sender": "Artem"}


def rules_of(body, job="approach", channel="email", first="Gil", **kw):
    t = {"step": 2, "job": job, "channel": channel, "body": f"Hi {first},\n\n{body}\n\nArtem" if channel == "email" else f"Hi {first},\n\n{body}",
         "hook_ids": kw.pop("hook_ids", []), "segment": "agency", "case": kw.pop("case", None), "service": kw.pop("service", None)}
    ctx = dict(AG, **kw)
    return {f["rule"] for f in clm.check_message(t, ctx)}


# E 1: 8+ hand-made wordings of each kind, rotated across the CAMPAIGN (least used first)
check(len(wr.OFFER_LINES) >= 8 and len(wr.OFFER_HINTS) >= 8 and len(wr.SUBJECTS_HOOK) >= 8 and len(wr.SUBJECTS_CLOSE) >= 8
      and len(wr.CAPACITY) >= 8 and len(end.CLOSES) >= 8 and len(end.CLOSES_CASE) >= 8,
      "E1: 8+ hand-made offer lines, asks, subjects (both), capacity words and closes")
bts = sum("behind-the-scenes" in x or "behind the scenes" in x for x in wr.OFFER_LINES)
yn = sum("under your name" in x for x in wr.OFFER_LINES)
check(bts <= 2 and yn <= 2, f"E1: 'behind-the-scenes' ({bts}) and 'under your name' ({yn}) are in at most 2 of the offer lines")
check(sum("behind the scenes" in x or "behind-the-scenes" in x for x in wr.INTRO_AGENCY) <= 2, "E1: at most 2 intros say 'behind the scenes'")
check(sum("when your team is full" in x for x in wr.CAPACITY) == 1, "E1: 'when your team is full' is one capacity wording of ten")
opens = [x.split(".")[0].lower() for x in end.CLOSES]
check(len(set(opens)) == len(opens) and sum(bool(__import__("re").search(r"last note|one from me|closing the loop|that's my last", o)) for o in opens) <= 2,
      f"E1: every close opens in its own words; 'last note / one from me / closing the loop' in at most 2 of {len(opens)}")
check(all(end.CLOSE_OPEN_RX.search(end.close(i, service="seo", niche="dental", company="Acme")) for i in range(len(end.CLOSES)))
      and all(end.CLOSE_OPEN_RX.search(end.close(i, service="seo", niche="dental", company="Acme", case_words="a dental clinic"))
              for i in range(len(end.CLOSES_CASE))), "E1: every close still says plainly it is the last message (the check knows each)")
subj = {wr.subject_text(wr.SUBJECTS_HOOK, i, service="seo", niche_words="dental", company="Acme").lower() for i in range(len(wr.SUBJECTS_HOOK))}
check(len(subj) == len(wr.SUBJECTS_HOOK) and not any(x.startswith("google ads and seo for") for x in subj),
      f"E1: the hook subjects are all different and none is 'Google Ads and SEO for <X> clients' ({sorted(subj)[:3]})")
check(wr.subject_text(wr.SUBJECTS_HOOK, 0, service="ppc", niche_words="law firm", company="Acme") == "Google Ads help for your law firm clients"
      and wr.subject_text(wr.SUBJECTS_HOOK, 0, service=None, niche_words=None, company="Acme") == "Google Ads and SEO help for your clients",
      "E1: a subject names the one service and the client niche (or 'your clients')")
check(0 in wr.agency_openers("case_study") and wr.OPENERS[0] == "", "E1: 'open straight on the fact' is an opener for every kind")
# the rotation itself: a campaign of 12 chains, each picking the least-used wordings of the others
with Session(eng) as s:
    camp = mdb.MetroCampaign(name="Agencies E1", type="agency")
    s.add(camp)
    s.flush()
    picks = []
    for i in range(12):
        ld = mdb.MetroLead(campaign_id=camp.id, full_name=f"Lead {i}", first_name=f"L{i}", company_name=f"Co {i}")
        s.add(ld)
        s.flush()
        fh = {"hook": H("case_study", "A case study for a dental clinic"), "approach": H("clients_niche", "Their clients are dentists")}
        v = chm.choose_variants(s, ld, "agency", {"steps": []}, ld.id, fact_for=fh)
        ld.chain_json = json.dumps({"variants": v})
        s.flush()
        picks.append(v)
    s.rollback()
from collections import Counter                # noqa: E402
for key in ("offer", "ask", "subject_hook", "subject_close", "capacity", "close_li", "close_email"):
    c = Counter(v[key] for v in picks)
    check(max(c.values()) <= 2, f"E1: over 12 chains no {key} wording is used more than twice (about 1 of 6) {dict(c)}")
c = Counter(wr.OPENERS[v[k]] for v in picks for k in ("leadin_hook", "leadin_approach"))
check(c[""] >= 4 and max(n for o, n in c.items() if o) <= 6 and c["Read that"] == 0,
      f"E1: openers vary across the campaign, some straight on the fact, never 'Read that' {dict(c)}")
check(all(v["leadin_hook"] == 0 or v["leadin_approach"] == 0 or wr.OPENERS[v["leadin_hook"]].split()[0] != wr.OPENERS[v["leadin_approach"]].split()[0]
          for v in picks), "E1: never the same opener word twice in one wave")
check(chm.bridge_text(H("clients_niche", "x"), "seo", 1) == "the clients you work for: help on SEO for clients like those, on the months the work piles up",
      "E1: the bridge carries the campaign's capacity wording")

# E 2: Email 2 ties the fact to the case
DENT = {"id": 901, "title": "Dental clinic SEO", "description": "a dental clinic in Toronto", "sectors": ["dental"], "services": ["seo"],
        "industry_tags": ["dental"], "results": [], "url": "https://itforce.example/case/dental"}
words = cid.wording(DENT)
cs = cid.case_sentence(DENT, "seo")
loose = rules_of(f"Read that you share AI strategies in a weekly newsletter.\n\n{cs}\n\nHappy to scope one account you're stretched on, if you send it over.",
                 case=DENT, niche="dental", client_niches=["dental"], service="seo")
check("case_bridge" in loose and "weak_fact" in loose, f"E2/E3: Bernie's shape (newsletter, then a case) is caught ({sorted(loose)})")
tied = rules_of(f"Saw that First Foundation is a dental group you work with.\n\nFirst Foundation is close to work we've done in dental care. {cs}\n\n"
                "Happy to scope one account you're stretched on, if you send it over.", case=DENT, niche="dental", client_niches=["dental"], service="seo")
check("case_bridge" not in tied, f"E2: one bridge sentence ties the fact to the case ({sorted(tied)})")
same = rules_of(f"Saw you've done SEO for a family dental practice.\n\n{cs}\n\nHappy to scope one account you're stretched on, if you send it over.",
                case=DENT, niche="dental", client_niches=["dental"], service="seo")
check("case_bridge" not in same, f"E2: a fact in the case's own niche ties by itself (Oleh's Eric shape) ({sorted(same)})")

# E 3: weak facts
for f_, why in (("your expertise spans business strategy, branding, web design, SEO and paid online marketing", "service list"),
                ("You lead a media-agnostic approach to client campaigns", "generic method"),
                ("A certified LinkedIn and social media marketer with over 10 years", "generic bio"),
                ("You share AI strategies in a weekly newsletter", "no tie"),
                ("Named among the Top 10 PPC agencies of 2022", "award over 24 months"),
                ("Listed in the Most Inspiring Women Leaders of 2021", "award over 24 months"),
                ("Offers branding, web design, social media marketing and SEO", "a plain list of services")):
    check(clm.weak_reason(f_) and clm.is_weak_fact({"kind": "founder_background", "fact": f_})
          and chm.no_bridge_reason({"kind": "founder_background", "fact": f_}, "agency"), f"E3: weak ({why}): {f_}")
from datetime import date                      # noqa: E402
check(clm.stale_honour("Named a Top 10 agency of 2025", date(2026, 12, 21)) is None
      and clm.stale_honour("Named a Top 10 agency of 2024", date(2026, 12, 21)), "E3: an honour of 2025 is fresh, 2024 is stale (24 months)")
for f_ in ("Their client logos include Midtown Dental and Elite Smiles", "They are hiring a PPC Specialist",
           "Their case study shows SEO for a regional HVAC company", "They launched a new site for Bayside Orthodontics in 2026"):
    check(not clm.weak_reason(f_), f"E3: a real fact still passes: {f_}")
check("weak_fact" in rules_of("Your expertise spans business strategy, branding, web design, SEO and paid online marketing.", job="hook"),
      "E3: a message that opens on a service list is flagged")

# E 4: non-sequitur bridges
for bad_ in ("You know that work well, so we can take on part of it.", "You know how beauty brands sell, so we can take that work on.",
             "You know your clients' work from the inside.", "More work tends to follow that.", "That usually means more work for your team."):
    check("non_sequitur" in rules_of(bad_, job="hook"), f"E4: caught: {bad_}")
check("non_sequitur" not in rules_of("Saw that your client logos include dental practices.", job="hook"), "E4: a plain fact passes")
_br = [__import__("re").sub(r"\(never[^)]*\)", "", v) for v in chm.AGENCY_BRIDGE.values()]
check(all("you know" not in v and "more work coming" not in v and "from the inside" not in v for v in _br),
      "E4: no bridge given to the model says 'you know', 'more work coming' or 'from the inside'")

# E 5: case fit for Email 2
TRUCK = {"id": 902, "title": "Food truck builder", "description": "a food truck builder in California", "sectors": [],
         "industry_tags": ["Manufacturing", "Automotive"], "services": ["ppc"], "results": [], "url": "https://itforce.example/case/truck"}
PUB = {"id": 903, "title": "Irish pub", "description": "an Irish pub in Switzerland", "sectors": ["restaurants / hospitality"], "services": ["ppc"],
       "industry_tags": [], "results": [], "url": "https://itforce.example/case/pub"}
check(not cid.fits(PUB, "travel", "ppc", strict=True)[0], "E5: an Irish pub is too far as proof for a hotel / travel agency")
secs = cid.case_sectors(TRUCK)
for n in ("automotive", "manufacturing"):
    if secs[:1] != [n]:
        check(not cid.fits(TRUCK, n, "ppc", strict=True)[0], f"E5: the food truck builder (main sector {secs[:1]}) is too far for {n} in Email 2")
check(cid.fits(DENT, "dental", "seo", strict=True)[0], "E5: a case whose main sector is their clients' niche fits")
check(cid.pick_case([PUB], {903: "pub"}, "travel", "ppc", strict=True) is None, "E5: no case is better than a far one (pick_case)")
far = rules_of(f"Saw that you run Google Ads for boutique hotels.\n\nClients like those are where we've done this. {cid.case_sentence(PUB, 'ppc')}\n\n"
               "Happy to scope one account you're stretched on, if you send it over.", case=PUB, niche="travel", client_niches=["travel"], service="ppc")
check("no_shared_trait" in far, f"E5: a far case in Email 2 is flagged (P13: no shared trait with a client it names) ({sorted(far)})")

# E 6: a company's name is never a service word
r6 = rules_of("Saw that PPC Ninja runs SEO for dental practices.\n\nWe can take on SEO for practices like those, while your own people stay on "
              "the bigger accounts.", job="hook", company="PPC Ninja", niche="dental", client_niches=["dental"])
check("two_services" not in r6, f"E6: 'PPC Ninja' (their name) does not make a second service ({sorted(r6)})")
r6b = rules_of("Saw that your team runs PPC for dental practices.\n\nWe can take on SEO for practices like those.", job="hook",
               company="Acme", niche="dental", client_niches=["dental"])
check("two_services" in r6b, f"E6: two real services are still caught ({sorted(r6b)})")
check(clm.without_names("Saw that Big SEO Group works with PPC Ninja.", {"company": "PPC Ninja", "proper": {"Big SEO Group", "PPC"}})
      .count("SEO") == 0 and "PPC" not in clm.without_names("x PPC Ninja's work", {"company": "PPC Ninja"}), "E6: their name and a client's name are left out")

# E 7: an ask is an offer, never a command
check("command_ask" in rules_of("Saw that you serve dental practices.\n\nStart with a free pilot audit on one of your accounts."),
      "E7: Gil's 'Start with a free pilot audit on one of your accounts.' is caught")
check("command_ask" in rules_of("Saw that you serve dental practices.\n\nSend us one account you're stretched on and we'll scope it."),
      "E7: 'Send us one account ...' is caught")
check(not any(clm.COMMAND_ASK.search(x) for x in wr.OFFER_HINTS) and all(clm.is_cta(x[0].upper() + x[1:] + ".") for x in wr.OFFER_HINTS),
      "E7: every ask given to the model is an offer, and the check still sees it as the one call to action")
ok7 = rules_of("Saw that you serve dental practices.\n\nHappy to start with a free pilot audit on one account.")
check("command_ask" not in ok7, f"E7: 'happy to start with a free pilot audit on one account' passes ({sorted(ok7)})")
check(chm.CHECKS_VERSION >= 6, "the checks version is 6+ (P13: 7), so every stored chain is checked again at the next start")

# the real-model trial's fixes (21 Dec, on a copy)
check(not any(clm.offer_shapes(x[0].upper() + x[1:] + ".") for x in wr.OFFER_HINTS),
      "trial: no ask reads as a second offer ('happy to show how we'd run ...' did, offer_repeat on Kyle's wave)")
check(all(v["capacity_email"] != v["capacity"] and v["offer_email"] != v["offer"] for v in picks),
      "trial: the LinkedIn and the email wave state the offer and the capacity in different words (Gil's two waves repeated them)")
src = (ROOT / "api" / "metro" / "chains.py").read_text(encoding="utf-8")
check('linkedin=st["channel"] == "linkedin", strict=True' in src, "trial: the close's second case is picked strictly too (Onur's Irish pub, Kyle's food truck builder)")
check("bridge=(ctx.get(\"bridge_for\")" in src, "trial: Email 2 carries the bridge sentence (P13: code writes it, true of both clients)")
print()
print("ALL PASSED" if bad == 0 else f"{bad} FAILED")
sys.exit(1 if bad else 0)
