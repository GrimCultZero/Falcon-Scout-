# -*- coding: utf-8 -*-
"""Metro P6 Part F (METRO_TASK.md): DevScout's LinkedIn scrapers in the Metro extension. A SCRATCH database, SYNTHETIC people;
no network, no browser, no model.

Pinned:
  * WHO reads: LinkedIn pages go to SCRAPER accounts only; a messenger reads none unless "also reads LinkedIn pages" is on; each
    account keeps its daily cap and its week mode; the monthly tally (Pacific month) counts that account's LinkedIn pages;
  * a WALL pauses that account until it is resumed, a LIMIT until the 1st of the next Pacific month; its leased LinkedIn work goes
    back to the queue; the other accounts go on;
  * WHICH leads: shortlisted with a channel (a sendable email or a connection), or not scored because no website was found; never a
    lead without a channel; per company at most 2 visits (About + Jobs) however many leads it has; never the same page twice in
    30 days;
  * WHAT is kept: the Jobs reading is a dated snapshot; an open PPC / SEO / paid-media role becomes a "hiring" hook with its
    source and date (once); the person's posts are kept only when recent and on-topic, at most 3, and reach the hook writer as
    evidence; the Jobs reading reaches it too;
  * the extension: the new kind, its URL built from the company slug only, the Jobs parser and the posts parser (Node), the
    scrape.js wiring, the manifest, the Senders tab.
Run: python tests/metro/test_metro_p6f.py
"""
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "api"))
os.environ["METRO_MAIL_LOOPS"] = "0"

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


tmp = Path(tempfile.mkdtemp(prefix="metro-p6f-"))
os.environ["METRO_ENV_FILE"] = str(tmp / "scratch.env")
eng = create_engine(f"sqlite:///{tmp / 'scratch.db'}", connect_args={"check_same_thread": False})
import db as app_db                             # noqa: E402
app_db.Base.metadata.create_all(eng)

from metro import db as mdb                    # noqa: E402
from metro import enrich, evidence, gate, liscrape, results   # noqa: E402

mdb.set_engine(eng)
mdb.init_db(eng)
from metro.router import router                # noqa: E402
app = FastAPI()
app.include_router(router)
client = TestClient(app)
S = lambda: Session(mdb.get_engine())           # noqa: E731
NOW = datetime.utcnow()

with S() as s:
    mdb.put_setting(s, "week_mode", "metro")
    mdb.put_setting(s, "shortlist_min_fit", 50)
    camp = mdb.MetroCampaign(name="Agency F", type="agency", status="active", brief_json="{}")
    s.add(camp)
    s.flush()
    CID = camp.id
    # Co0: two shortlisted leads with a channel; Co1: shortlisted, no channel; Co2: not shortlisted (fit 20) with a channel;
    # Co3: no website, not scored, connected
    C, L = {}, {}
    for i, (dom, li) in enumerate([("co0.example", "https://www.linkedin.com/company/co0/"), ("co1.example", "https://www.linkedin.com/company/co1/"),
                                   ("co2.example", "https://www.linkedin.com/company/co2/"), (None, "https://www.linkedin.com/company/co3/")]):
        co = mdb.MetroCompany(name=f"Co{i}", domain=dom, linkedin_url=li)
        s.add(co)
        s.flush()
        C[i] = co.id
    spec = [("a", 0, 80, "a@co0.example", "verified", None), ("b", 0, 70, "b@co0.example", "domain_ok", None),
            ("c", 1, 90, None, None, None), ("d", 1, 85, "d@co1.example", "invalid", None),
            ("e", 2, 20, "e@co2.example", "verified", None), ("f", 3, None, None, None, "connected")]
    for key, ci, fit, email, est, inv in spec:
        l = mdb.MetroLead(campaign_id=CID, company_id=C[ci], first_name=key.upper(), last_name="Test", status="new",
                          fit_score=fit, email=email, email_status=est, invite_status=inv,
                          profile_url=f"https://www.linkedin.com/in/test-{key}/", raw_json="{}")
        s.add(l)
        s.flush()
        L[key] = l.id
    A = gate.register_account(s, account_ref="https://www.linkedin.com/in/msg-account/", label="Messenger").id
    B = gate.register_account(s, account_ref="https://www.linkedin.com/in/scraper-b/", label="Scraper B").id
    D = gate.register_account(s, account_ref="https://www.linkedin.com/in/scraper-d/", label="Scraper D").id
    gate.update_account(s, A, role="messenger")
    gate.update_account(s, B, role="scraper")
    gate.update_account(s, D, role="scraper")
    s.commit()

# ── which leads ──
with S() as s:
    lead = lambda k: s.get(mdb.MetroLead, L[k])                       # noqa: E731
    co = lambda i: s.get(mdb.MetroCompany, C[i])                      # noqa: E731
    check(liscrape.eligible(lead("a"), co(0), 50)[0] and liscrape.eligible(lead("b"), co(0), 50)[0],
          "shortlisted leads with a sendable email (verified, domain_ok) may be read")
    check(liscrape.eligible(lead("c"), co(1), 50) == (False, "no channel yet (no sendable email, not connected)")
          and not liscrape.eligible(lead("d"), co(1), 50)[0], "a shortlisted lead with no email or an invalid one is not read")
    check(liscrape.eligible(lead("e"), co(2), 50) == (False, "not shortlisted"), "a lead under the shortlist line is not read, channel or not")
    check(liscrape.eligible(lead("f"), co(3), 50)[0], "not scored because no website was found, but connected: read (the company page can name the site)")
    r = enrich.queue_deep(s, s.get(mdb.MetroCampaign, CID))
    q = r["queued"]
    check(q["linkedin_company"] == 2 and q["linkedin_jobs"] == 2,
          f"About + Jobs once per eligible company (Co0 and Co3), never per lead: {q}")
    check(q["linkedin_profile"] == 3, f"the profile of each eligible lead (a, b, f): {q}")
    co0_jobs = s.query(mdb.MetroScrapeJob).filter(mdb.MetroScrapeJob.company_id == C[0], mdb.MetroScrapeJob.kind.in_(("linkedin_company", "linkedin_jobs"))).count()
    check(co0_jobs <= liscrape.VISITS_PER_COMPANY, "at most 2 company visits for a company with two eligible leads")
    check(s.query(mdb.MetroScrapeJob).filter(mdb.MetroScrapeJob.company_id.in_((C[1], C[2])), mdb.MetroScrapeJob.kind.in_(gate.LINKEDIN_KINDS)).count() == 0,
          "nothing queued on LinkedIn for a company whose leads have no channel or are not shortlisted")
    check(sum(r["no_linkedin"].values()) >= 2, f"the skipped reasons are returned: {r['no_linkedin']}")
    r2 = enrich.queue_deep(s, s.get(mdb.MetroCampaign, CID))
    check(sum(r2["queued"][k] for k in ("linkedin_company", "linkedin_jobs", "linkedin_profile")) == 0, "queueing again adds nothing (already waiting)")

# ── who reads ──
with S() as s:
    r = gate.next_job(s, A, now=NOW)
    check(r["job"] is None and "messenger" in r["reason"], f"a messenger gets no LinkedIn page: {r.get('reason')}")
    li_only = gate.next_job(s, A, ["linkedin_company", "linkedin_jobs", "linkedin_profile"], now=NOW)
    check(li_only["job"] is None, "not even when it asks for LinkedIn kinds only")
    r = gate.next_job(s, B, now=NOW)
    check(r["job"] is not None and r["job"]["kind"] in gate.LINKEDIN_KINDS, "a scraper account gets a LinkedIn page")
    JOB_B = r["job"]
    check(liscrape.month_visits(s, B, NOW) == 1 and liscrape.month_visits(s, A, NOW) == 0, "the monthly tally counts the visit for that account only")
    d = gate.sender_dict(s, s.get(mdb.MetroSender, B))
    check(d["scrapes"] is True and d["month_visits"] == 1 and d["month"] == liscrape.pacific_month(NOW) and d["paused"] is None,
          "the account row carries the tally, the Pacific month and the pause")
    # a messenger switched on reads
    resp = client.patch(f"/metro/accounts/{A}", json={"scrapes": True})
    check(resp.status_code == 200 and resp.json()["scrapes"] is True and resp.json()["scrapes_set"] is True, "PATCH scrapes=true lets the messenger read")
    r = gate.next_job(s, A, now=NOW + timedelta(hours=1))
    s.expire_all()
    check(r["job"] is not None and r["job"]["kind"] in gate.LINKEDIN_KINDS, "a messenger with \"also reads LinkedIn pages\" on gets a page")
    JOB_A = r["job"]
    client.patch(f"/metro/accounts/{A}", json={"scrapes": False})
    s.expire_all()
    check(liscrape.scrape_block(s.get(mdb.MetroSender, A)) is not None, "switching it off blocks it again")
    # week mode per account still applies
    mdb.put_setting(s, "week_mode", "linked_helper")
    s.commit()
    r = gate.next_job(s, D, ["linkedin_jobs", "linkedin_company", "linkedin_profile"], now=NOW + timedelta(hours=2))
    check(r["job"] is None and "Linked Helper" in r["reason"], "a Linked Helper week stops the scrapers too")
    mdb.put_setting(s, "week_mode", "metro")
    s.commit()

# ── the results ──
JOBS_RESULT = {"openings": 4, "jobs": [{"title": "PPC Specialist", "url": "https://www.linkedin.com/jobs/view/111/"},
                                       {"title": "Senior SEO Manager", "url": "https://www.linkedin.com/jobs/view/222/"},
                                       {"title": "Office Manager", "url": None}, {"title": "Account Executive", "url": None}]}
with S() as s:
    # make B's job a jobs-page one (whatever it got first), so the test is deterministic
    jobs_job = s.query(mdb.MetroScrapeJob).filter(mdb.MetroScrapeJob.kind == "linkedin_jobs", mdb.MetroScrapeJob.company_id == C[0]).first()
    if jobs_job.status != "leased":
        jobs_job.status, jobs_job.sender_id, jobs_job.lease_until = "leased", B, NOW + timedelta(minutes=10)
        s.commit()
    out = results.complete_job(s, jobs_job.id, jobs_job.sender_id, result=JOBS_RESULT, now=NOW)
    co0 = s.get(mdb.MetroCompany, C[0])
    snap = json.loads(co0.linkedin_jobs_json or "{}")
    check(out["status"] == "done" and snap.get("ok") and snap.get("openings") == 4 and snap.get("fetched_at", "").startswith(NOW.strftime("%Y-%m-%d"))
          and co0.linkedin_jobs_at is not None, "the Jobs reading is stored as a dated snapshot with its source")
    hooks = s.query(mdb.MetroHook).filter(mdb.MetroHook.company_id == C[0], mdb.MetroHook.kind == "hiring").all()
    check(len(hooks) == 2 and all("LinkedIn jobs page" in h.fact for h in hooks), f"the PPC and SEO openings are hiring hooks (not the office manager): {[h.fact for h in hooks]}")
    check(all(h.source_field.startswith("linkedin_company.jobs.jobs[") and h.seen_at and h.campaign_id == CID for h in hooks)
          and json.loads(hooks[0].evidence_json)[0]["at"] == NOW.strftime("%Y-%m-%d"), "each hook carries its source path and its date")
    check(any("hiring hook" in n for n in out.get("notes", [])), "the result says a hook was added")
    check(liscrape.hiring_hooks(s, co0, snap, CID, NOW) == 0, "the same opening read again adds no second hook")
    ev = evidence.company_evidence(co0, [s.get(mdb.MetroLead, L["a"])], "agency")
    paths = [e["path"] for e in ev]
    check(any(p.startswith("linkedin_company.jobs.jobs[") for p in paths), "the Jobs reading reaches the hook writer as evidence")
    from metro import hooks as hk
    check(any(p.startswith(n) for n in hk.KIND_NEEDS.get("hiring", ()) for p in paths), "the evidence path satisfies the hiring hook's needs")
    from metro import chains
    check(chains.KIND_RANK[0] == "hiring", "hiring is the first agency hook")

with S() as s:
    # posts: keep recent, on-topic, at most 3
    posts = [{"text": "We just wrapped a Google Ads campaign for a dental client: 40% more leads.", "ago": "2w"},
             {"text": "Happy birthday to my lovely mum!", "ago": "3d"},
             {"text": "Our agency is hiring a paid media specialist.", "ago": "5mo"},
             {"text": "Three things I learned about client retention this quarter.", "ago": "1mo"},
             {"text": "Proud of the team: a new website launch for a roofing business.", "ago": "6d"},
             {"text": "Another growth marketing note for our clients.", "ago": "1w"},
             {"text": "Undated marketing post about our agency.", "ago": None}]
    kept = liscrape.keep_posts(posts)
    # P7 Part A item 4: on-topic posts are all stored (older and undated ones too), only the last 90 days are USED (at most 3)
    check([p["ago"] for p in kept] == ["2w", "5mo", "1mo", "6d", "1w", ""], f"posts stored: on-topic, page order, older ones kept: {[p['ago'] for p in kept]}")
    check([p["ago"] for p in liscrape.usable_posts(kept)] == ["2w", "1mo", "6d"], "posts used: the last 90 days, dated, at most 3")
    check(liscrape.post_age_days("5mo") == 150 and liscrape.post_age_days("1yr") == 365 and liscrape.post_age_days("3h") == 0
          and liscrape.post_age_days("Edited") is None, "LinkedIn's time stamps in days")
    prof_job = s.query(mdb.MetroScrapeJob).filter(mdb.MetroScrapeJob.kind == "linkedin_profile", mdb.MetroScrapeJob.lead_id == L["a"]).first()
    prof_job.status, prof_job.sender_id, prof_job.lease_until = "leased", D, NOW + timedelta(minutes=10)
    s.commit()
    results.complete_job(s, prof_job.id, D, result={"headline": "Founder at Co0", "recent_activity": posts}, now=NOW)
    la = s.get(mdb.MetroLead, L["a"])
    prof = json.loads(la.raw_json)["linkedin_profile"]
    check(len(prof.get("recent_activity", [])) == 6 and prof.get("fetched_at"), "the profile snapshot keeps the on-topic posts, dated by the reading (P7: older ones too)")
    pe = evidence.person_evidence(la)
    check(any(e["path"].startswith("linkedin_profile.recent_activity") for e in pe), "the posts reach the hook writer as person evidence")
    # no post worth keeping: the key is dropped
    prof_job2 = s.query(mdb.MetroScrapeJob).filter(mdb.MetroScrapeJob.kind == "linkedin_profile", mdb.MetroScrapeJob.lead_id == L["b"]).first()
    prof_job2.status, prof_job2.sender_id, prof_job2.lease_until = "leased", D, NOW + timedelta(minutes=10)
    s.commit()
    results.complete_job(s, prof_job2.id, D, result={"headline": "CMO", "recent_activity": [{"text": "Happy holidays everyone, enjoy the break", "ago": "1w"}]}, now=NOW)
    check("recent_activity" not in json.loads(s.get(mdb.MetroLead, L["b"]).raw_json)["linkedin_profile"], "no on-topic post: nothing kept")

# ── never the same page twice in 30 days ──
with S() as s:
    url = "https://www.linkedin.com/company/co0/"
    check(liscrape.visited_recently(s, "linkedin_company", url) or liscrape.visited_recently(s, "linkedin_jobs", url)
          or liscrape.visited_recently(s, "linkedin_profile", "https://www.linkedin.com/in/test-a/"), "a handed-out page is in the visit log")
    s.add(mdb.MetroVisitLog(sender_id=B, kind="linkedin_jobs", target="https://www.linkedin.com/company/fresh/", day="2026-11-20", week_mode="metro", at=NOW - timedelta(days=12)))
    s.add(mdb.MetroVisitLog(sender_id=B, kind="linkedin_jobs", target="https://www.linkedin.com/company/old/", day="2026-10-01", week_mode="metro", at=NOW - timedelta(days=31)))
    s.commit()
    check(gate.enqueue(s, "linkedin_jobs", "https://www.linkedin.com/company/fresh/") is None, "a page visited 12 days ago is not queued again")
    check(gate.enqueue(s, "linkedin_jobs", "https://www.linkedin.com/company/old/") is not None, "a page visited 31 days ago may be read again")
    check(gate.enqueue(s, "ahrefs", "fresh.example") is not None, "the 30-day rule is for LinkedIn pages only")
    s.rollback()

# ── a wall or a limit pauses that account ──
with S() as s:
    leased = s.query(mdb.MetroScrapeJob).filter(mdb.MetroScrapeJob.status == "leased", mdb.MetroScrapeJob.sender_id == A).first()
    if leased is None:
        leased = s.query(mdb.MetroScrapeJob).filter(mdb.MetroScrapeJob.status == "queued", mdb.MetroScrapeJob.kind.in_(gate.LINKEDIN_KINDS)).first()
        leased.status, leased.sender_id, leased.lease_until = "leased", A, NOW + timedelta(minutes=10)
    other = s.query(mdb.MetroScrapeJob).filter(mdb.MetroScrapeJob.status == "queued", mdb.MetroScrapeJob.kind.in_(gate.LINKEDIN_KINDS)).first()
    other.status, other.sender_id, other.lease_until = "leased", A, NOW + timedelta(minutes=10)
    s.commit()
    out = results.complete_job(s, leased.id, A, error="LinkedIn showed a sign-in wall", now=NOW)
    sA = s.get(mdb.MetroSender, A)
    p = liscrape.paused(sA)
    check(out["status"] == "failed" and p and p["until"] is None and "wall" in p["reason"], "a sign-in wall pauses the account until it is resumed")
    check("paused" in s.get(mdb.MetroScrapeJob, leased.id).error, "the failed job says the account was paused")
    check(s.get(mdb.MetroScrapeJob, other.id).status == "queued", "its other leased LinkedIn job goes back to the queue")
    check(liscrape.paused(s.get(mdb.MetroSender, B)) is None, "the other accounts go on")
    client.patch(f"/metro/accounts/{A}", json={"scrapes": True})
    s.expire_all()
    r = gate.next_job(s, A, ["linkedin_company", "linkedin_jobs", "linkedin_profile"], now=NOW + timedelta(hours=3))
    check(r["job"] is None and r["reason"].startswith("paused"), f"a paused account gets no LinkedIn page: {r.get('reason')}")
    resp = client.patch(f"/metro/accounts/{A}", json={"resume": True})
    check(resp.status_code == 200 and resp.json()["paused"] is None, "Resume (PATCH resume=true) lifts the pause")
    # the limit: until the 1st of the next Pacific month
    sB = s.get(mdb.MetroSender, B)
    s.expire_all()
    p = liscrape.pause_on_wall(s, s.get(mdb.MetroSender, B), "LinkedIn commercial use limit reached", NOW)
    s.commit()
    nxt = liscrape.next_pacific_month_start(NOW)
    check(p and p["until"] == nxt.isoformat() and nxt > NOW and nxt.day in (1, 2), "the commercial use limit pauses until the next Pacific month")
    check(liscrape.paused(s.get(mdb.MetroSender, B), nxt + timedelta(minutes=1)) is None, "and the pause is over on its own after that")
    check(liscrape.pause_on_wall(s, s.get(mdb.MetroSender, D), "jobs page did not load", NOW) is None, "an ordinary failure pauses nothing")
    dec = liscrape.next_pacific_month_start(datetime(2026, 12, 20, 12, 0))
    check(dec == datetime(2027, 1, 1, 8, 0), f"December rolls into January (Pacific midnight = 08:00 UTC): {dec}")

# ── the extension (Node) ──
EXT = ROOT / "metro-linkedin"
js = r"""
const P = require(process.argv[1]); const L = require(process.argv[2]);
const page = 'Co0 has 3 job openings\nPPC Specialist\nCo0\nAustin, TX\n2 days ago\nSenior SEO Manager\nCo0\nRemote\n1 week ago\nSee all jobs\nPrivacy & Terms';
const j = P.parseCompanyJobs(page, [{href: 'https://www.linkedin.com/jobs/view/123/?trk=x', text: 'PPC Specialist\nCo0'}, {href: 'https://evil.example/x', text: 'Fake Role Title'}]);
const none = P.parseCompanyJobs('Co0\nThere are no jobs right now', []);
const posts = P.parsePosts([{text: 'We just launched a new Google Ads offer for dental clients', meta: 'Ann • 2w • Edited'}, {text: 'short', meta: '1d'}]);
const fallback = P.parsePosts([], ['Activity', '3d •', 'A long enough post about our marketing agency and its clients.', '12 comments']);
console.log(JSON.stringify({j, none, posts, fallback,
  kinds: [L.JOB_KINDS.includes('linkedin_jobs'), L.LINKEDIN_KINDS.includes('linkedin_jobs')],
  url: L.urlFor('linkedin_jobs', 'https://www.linkedin.com/company/co-0/about/'), bad: L.urlFor('linkedin_jobs', 'https://evil.example/company/x/'),
  person: L.urlFor('linkedin_jobs', 'https://www.linkedin.com/in/someone/'),
  lh: L.refuse({kind: 'linkedin_jobs', target: 'linkedin.com/company/co0'}, {week_mode: 'linked_helper'})}))
"""
o = subprocess.run(["node", "-e", js, str(EXT / "parsers.js"), str(EXT / "limits.js")], capture_output=True, text=True, encoding="utf-8")
try:
    J = json.loads(o.stdout)
except ValueError:
    J = {}
    print(o.stderr[:800])
jt = [x["title"] for x in (J.get("j") or {}).get("jobs", [])]
check(jt == ["PPC Specialist", "Senior SEO Manager"] and J["j"]["openings"] == 3, f"Jobs parser: titles only, no header / time / footer lines: {jt}")
check(J["j"]["jobs"][0]["url"] == "https://www.linkedin.com/jobs/view/123/" and J["j"]["jobs"][1]["url"] is None,
      "a title's URL comes from its /jobs/view/ link, query stripped; a link elsewhere is ignored")
check(J["none"] == {"jobs": [], "openings": 0}, "a page with no jobs reads as 0 openings")
check(J["posts"] == [{"text": "We just launched a new Google Ads offer for dental clients", "ago": "2w"}], f"posts parser: text + LinkedIn's time stamp: {J.get('posts')}")
check(len(J["fallback"]) == 1 and J["fallback"][0]["ago"] == "3d", "posts parser falls back to the section's lines")
check(J["kinds"] == [True, True], "linkedin_jobs is a job kind and a LinkedIn kind (week mode and the cap apply)")
check(J["url"] == "https://www.linkedin.com/company/co-0/jobs/" and J["bad"] is None and J["person"] is None,
      "the Jobs URL is built from the company slug only; anything else is refused")
check(J["lh"] == "Linked Helper week", "the extension refuses it in a Linked Helper week too")

scrape = (EXT / "scrape.js").read_text(encoding="utf-8")
check("async function jobs()" in scrape and "if (kind === 'linkedin_jobs') return await jobs()" in scrape and "parseCompanyJobs(text(), anchors)" in scrape,
      "scrape.js reads the Jobs page through the parser")
check("recent_activity = posts" in scrape and "parsePosts(cards" in scrape, "scrape.js reads the posts from the profile's Activity section (no extra visit)")
jobs_fn = scrape.split("async function jobs()")[1].split("async function ads()")[0]
check("walled()" in jobs_fn and "limited()" in jobs_fn and ".click(" not in jobs_fn, "the Jobs reader checks the wall and the limit, and clicks nothing")
check("sign-in wall" in scrape and liscrape.WALL.search("LinkedIn showed a sign-in wall") and liscrape.LIMIT.search("LinkedIn commercial use limit reached"),
      "the extension's wall and limit errors are the ones the backend pauses on")
man = json.loads((EXT / "manifest.json").read_text(encoding="utf-8"))
check(man["version"] in ("0.4.0", "0.5.0", "0.5.1") and "Jobs" in man["description"], "manifest 0.4.0 says it reads Jobs pages and posts")
check("https://*/*" not in man["host_permissions"], "no new standing host permission")

# ── the UI ──
st = (ROOT / "frontend/src/metro/components/SendersTab.jsx").read_text(encoding="utf-8")
check("<ScrapeLine" in st and "Also reads LinkedIn pages" in st and "{ scrapes: e.target.checked }" in st, "Senders: a messenger's \"also reads LinkedIn pages\" switch")
check("month_visits" in st and "Pacific" in st, "Senders: the monthly tally (Pacific month)")
check("{ resume: true }" in st and "METRO.error" in st and "#e" not in st.lower().split("scrapeline")[1][:50], "Senders: the pause in orange with a Resume button")
ep = (ROOT / "frontend/src/metro/components/EnrichPanel.jsx").read_text(encoding="utf-8")
check("have a channel" in ep and "30 days" in ep, "the deep-readings button says who is read and the 30-day rule")

print(f"\n{'ALL PASS' if not bad else f'{bad} FAILED'}")
sys.exit(1 if bad else 0)
