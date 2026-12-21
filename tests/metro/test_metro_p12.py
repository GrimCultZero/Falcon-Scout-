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
Run: python tests/metro/test_metro_p12.py
"""
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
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
        raise aiclient.limit_error(MSG, NOW)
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
    check(params.get("resume_at", "").startswith("2026-12-21T23:11"), f"it resumes a minute after the reset ({params.get('resume_at')})")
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

check(rq.auto_resume_due(NOW) == [], "before the reset nothing starts")
check(rq.mark_interrupted(mdb.get_engine()) == 0 and S().get(rq.MetroRun, QID).status == "paused", "a restart keeps the pause (only running rows become interrupted)")

# after the reset: the run goes on with C and D (the fake model now finds nothing)
asks["n"] = 10
orig = en.start_run
en.start_run = lambda cid, lids=None, **kw: orig(cid, lids, fetch=fetch, ask=ask_limit_on_second, background=False, sleep=lambda _x: None, web=True,
                                               **{k: v for k, v in kw.items() if k in ("company_ids", "use_ai")})
res = rq.auto_resume_due(NOW + timedelta(hours=4))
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
    raise aiclient.limit_error(MSG, NOW)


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

print()
print("ALL PASSED" if bad == 0 else f"{bad} FAILED")
sys.exit(1 if bad else 0)
