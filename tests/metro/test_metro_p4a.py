# -*- coding: utf-8 -*-
"""Metro P4a (METRO_TASK.md, 28 Nov 2026): Hunter as the second email finder, Linked Helper's webhook, Minor fixes 11-14, 16, 19.
A SCRATCH database, SYNTHETIC people and companies, a FAKE Hunter key and a stand-in for Hunter's HTTP API; no network, no model.

Pinned:
  H. hunter.py: the key goes in the X-API-KEY header only (never the URL, never in an answer or an error); a found email, a miss,
     451, 400, 401 (key refused), 429 = wait and try again (Retry-After), 429 four times = stop; /v2/account's credits; no key =
     the button says so and nothing breaks;
  P. the policy (Oleh's #21): shortlisted only, companies with no work email only, ONE person per company (highest fit, the
     decision-maker first at equal fit), the next person on a miss, stop at the first work email, best-fit companies first,
     "up to N credits" = N companies, a miss is not asked again for 30 days;
  S. storing: valid -> verified, accept_all -> catch_all (not sendable, the domain check never makes it domain_ok), invalid ->
     invalid, anything else -> unverified; a work email beats a personal one (kept as a second address); a verified work address
     is never replaced; the suppression list wins;
  I. Oleh's Hunter test file through the ONE import: matched by first + last name and the company's website, a summary in words,
     the same file twice is stopped;
  W. the webhook: the secret (made once, written to the env file, wrong = 404), the mapper (the CSV export's own columns, flat
     JSON, nested camelCase JSON, a form, a list), a match gets the email with its type and source linkedhelper and DISTANCE_1 =
     connected, the same person twice changes nothing, an unknown person is a pending row (never added by itself), add / dismiss,
     the samples file (capped), the Test call, the connection info;
  C. the fixes: 14 chains only with a channel (waiting / ready labels, the LinkedIn-only wave for a connected lead without an email,
     its emails added later with the intro kept, the Write card's counts, a batch never overwrites hand edits), the primary contact
     prefers a lead with a channel and a demoted primary's draft frees its facts, 19 the hooks count (shortlisted WITHOUT hooks),
     11 the campaign cards' data.
Run: python tests/metro/test_metro_p4a.py
"""
import csv
import io
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta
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


tmp = Path(tempfile.mkdtemp(prefix="metro-p4a-"))
os.environ["METRO_ENV_FILE"] = str(tmp / "scratch.env")        # the webhook secret is written HERE, never to the repo's .env
os.environ.pop("METRO_LH_WEBHOOK_SECRET", None)
eng = create_engine(f"sqlite:///{tmp / 'scratch.db'}", connect_args={"check_same_thread": False})
import db as app_db                             # noqa: E402
app_db.Base.metadata.create_all(eng)

from metro import accounts                     # noqa: E402
from metro import chains as ch                 # noqa: E402
from metro import db as mdb                    # noqa: E402
from metro import emailfinder as ef            # noqa: E402
from metro import hunter                       # noqa: E402
from metro import importer                     # noqa: E402
from metro import lhwebhook as wh              # noqa: E402

mdb.set_engine(eng)
importer.AUTO_MX = False
wh.MX_LATER = False
wh.SAMPLES_FILE = tmp / "lh_webhook_samples.local.json"
from metro.router import router                # noqa: E402
app = FastAPI()
app.include_router(router)
client = TestClient(app)
S = lambda: Session(mdb.get_engine())           # noqa: E731
DAY = datetime(2026, 11, 28, 12, 0, 0)
FAKE_KEY = "fake-hunter-key-7Q2xZ9"

# ═════════════ a stand-in for Hunter ═════════════
class FakeHunter:
    """Answers like api.hunter.io. `people` = {(first, last, domain): (email, score, status)}; anything else = a miss."""

    def __init__(self, people=None, credits_left=43):
        self.people = people or {}
        self.calls, self.headers = [], []
        self.credits_left = credits_left
        self.script = []           # [(status, headers, body)] answered first, in order

    def __call__(self, url, headers, timeout):
        self.calls.append(url)
        self.headers.append(dict(headers))
        if self.script:
            st, h, b = self.script.pop(0)
            return st, h, b if isinstance(b, bytes) else json.dumps(b).encode()
        if "/account" in url:
            return 200, {}, json.dumps({"data": {"first_name": "Some", "last_name": "Person", "email": "owner@example.org", "plan_name": "Free",
                                                 "reset_date": "2026-12-28", "requests": {"credits": {"used": 60 - self.credits_left, "available": 60,
                                                                                                      "remaining": self.credits_left}}}}).encode()
        from urllib.parse import parse_qs, urlparse
        q = {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}
        hit = self.people.get((q.get("first_name"), q.get("last_name"), q.get("domain")))
        if hit:
            self.credits_left -= 1
            return 200, {}, json.dumps({"data": {"email": hit[0], "score": hit[1], "verification": {"status": hit[2]}}}).encode()
        return 200, {}, json.dumps({"data": {"email": None, "score": None, "verification": {"status": None}}}).encode()


slept = []
hunter.SLEEP = lambda s_: slept.append(s_)
hunter.KEY_SOURCE = lambda: FAKE_KEY

# ═════════════ H. the client ═════════════
fh = FakeHunter({("Ann", "Lee", "acme.example"): ("ann@acme.example", 97, "valid")})
r = hunter.find_email("Ann", "Lee", "acme.example", http=fh)
check(r == {"found": True, "email": "ann@acme.example", "score": 97, "status": "valid", "note": None}, f"a found email ({r})")
check(fh.headers[-1].get("X-API-KEY") == FAKE_KEY and FAKE_KEY not in fh.calls[-1], "the key is sent as the X-API-KEY header, never in the URL")
check("email-finder?" in fh.calls[-1] and "first_name=Ann" in fh.calls[-1] and "domain=acme.example" in fh.calls[-1], "Email Finder by first name + last name + domain")
r = hunter.find_email("Bob", "Nobody", "acme.example", http=fh)
check(not r["found"] and r["note"] == "not found", "a miss: no email, no error")
fh.script = [(451, {}, {"errors": [{"details": "removed"}]})]
check(hunter.find_email("X", "Y", "z.example", http=fh)["note"].startswith("excluded"), "451: the person asked Hunter to leave them out (no email, not an error)")
fh.script = [(400, {}, {"errors": [{"id": "wrong_params", "details": "domain is invalid"}]})]
r = hunter.find_email("X", "Y", "z", http=fh)
check(not r["found"] and "400" in r["note"] and "domain is invalid" in r["note"], f"400: Hunter could not use the request ({r['note']})")
fh.script = [(401, {}, {"errors": [{"details": "No user found for the API key supplied"}]})]
try:
    hunter.find_email("X", "Y", "z.example", http=fh)
    check(False, "401 raises")
except hunter.HunterError as e:
    check(e.kind == "key" and FAKE_KEY not in str(e), f"401: the key is refused, and the message never carries the key ({e})")
slept.clear()
fh.script = [(429, {"retry-after": "2"}, {}), (429, {}, {})]
r = hunter.find_email("Ann", "Lee", "acme.example", http=fh)
check(r["found"] and slept[:2] == [2.0, hunter.BACKOFF[1]], f"429: wait (Retry-After first) and try again ({slept})")
fh.script = [(429, {}, {"errors": [{"details": "You have reached your monthly limit"}]})] * 4
try:
    hunter.find_email("Ann", "Lee", "acme.example", http=fh)
    check(False, "429 four times raises")
except hunter.HunterError as e:
    check(e.kind == "limit" and "monthly limit" in str(e), f"429 after three waits: the run stops with Hunter's reason ({e})")
hunter.forget_account()
a = hunter.account(http=FakeHunter(credits_left=43), fresh=True)
check(a["ok"] and a["credits_left"] == 43 and a["credits_available"] == 60 and a["reset_date"] == "2026-12-28", f"/v2/account: credits left this month ({a})")
check("owner@example.org" not in json.dumps(a) and "Some" not in json.dumps(a), "the account's name and email are never kept")
fh2 = FakeHunter()
fh2.script = [(200, {}, {"data": {"requests": {"searches": {"used": 10, "available": 50}}}})]
check(hunter.account(http=fh2, fresh=True)["credits_left"] == 40, "an older account answer (searches only) still gives the credits left")
hunter.KEY_SOURCE = lambda: None
hunter.forget_account()
check(hunter.account()["ok"] is False and "HUNTER_API_KEY" in hunter.account()["error"], "no key: the account says so")
check(hunter.start_run(1)["started"] is False and "HUNTER_API_KEY" in hunter.start_run(1)["reason"], "no key: the run does not start and says why")
hunter.KEY_SOURCE = lambda: FAKE_KEY

# ═════════════ synthetic data ═════════════
with S() as s:
    camp = mdb.MetroCampaign(name="Agency P4a", type="agency", status="active")
    s.add(camp)
    s.flush()

    def company(name, domain):
        c = mdb.MetroCompany(name=name, name_key=name.lower().replace(" ", ""), domain=domain)
        s.add(c)
        s.flush()
        return c

    def lead(name, title, comp, fit=70, persona=70, **kw):
        first, last = name.split()[0], name.split()[-1]
        l = mdb.MetroLead(campaign_id=camp.id, company_id=comp.id if comp else None, full_name=name, first_name=first, last_name=last,
                          title=title, company_name=comp.name if comp else None, status="new", persona_score=persona, persona_verdict="keep",
                          fit_score=fit, profile_url=f"https://www.linkedin.com/in/{name.lower().replace(' ', '-')}", source_file="t.csv",
                          created_at=DAY, **kw)
        s.add(l)
        s.flush()
        return l.id
    A = company("Alpha Ads", "alpha.example")          # founder + manager, no email: founder first
    B = company("Beta Media", "beta.example")          # one lead already has a work email: skipped
    C = company("Gamma Group", "gamma.example")        # only a personal email: asked, the work one wins
    D = company("Delta Digital", None)                 # no website: skipped
    E = company("Echo Agency", "echo.example")         # best fit: first
    F = company("Foxtrot Co", "foxtrot.example")       # not shortlisted (fit 40)
    a_mgr = lead("Mia Manager", "Account Manager", A, fit=72)
    a_ceo = lead("Ann Founder", "Founder & CEO", A, fit=72)
    b_one = lead("Ben Beta", "Owner", B, email="ben@beta.example", email_type="business", email_status="domain_ok")
    b_two = lead("Bea Beta", "Strategist", B)
    c_one = lead("Cal Gamma", "President", C, email="cal.gamma@gmail.com", email_type="personal", email_status="domain_ok")
    d_one = lead("Dee Delta", "CEO", D)
    e_one = lead("Eve Echo", "Managing Partner", E, fit=90)
    f_one = lead("Fay Fox", "Founder", F, fit=40)
    s.commit()
    CID = camp.id
    COS = {"A": A.id, "B": B.id, "C": C.id, "D": D.id, "E": E.id, "F": F.id}

# ═════════════ P. the policy ═════════════
with S() as s:
    p = hunter.plan(s, s.get(mdb.MetroCampaign, CID))
names = [c["name"] for c in p["companies"]]
check(names == ["Echo Agency", "Alpha Ads", "Gamma Group"], f"shortlisted companies with no work email, best fit first ({names})")
check(p["companies"][1]["people"][0]["id"] == a_ceo and p["companies"][1]["people"][1]["id"] == a_mgr,
      "one person per company: the decision-maker (Founder & CEO) before the manager at equal fit; the manager is next on a miss")
check(p["max_credits"] == 3 and p["n_people"] == 4, f"up to one credit per company ({p['max_credits']} credits, {p['n_people']} people)")
check(p["skipped"].get("company already has a work email") == 1 and p["skipped"].get("company has no website") == 1,
      f"skipped: a company with a work email, a company with no website ({p['skipped']})")
check(not any(f_one == x["id"] for c in p["companies"] for x in c["people"]), "a lead below the shortlist (fit 40) is never asked")
pl = client.get(f"/metro/campaigns/{CID}/hunter/plan").json()
check(pl["key"] and pl["companies"] == 3 and pl["people"] == 4 and pl["max_credits"] == 3, f"the button's numbers come from the backend ({ {k: pl[k] for k in ('companies', 'people', 'max_credits')} })")

fh = FakeHunter({("Mia", "Manager", "alpha.example"): ("mia@alpha.example", 88, "valid"),
                 ("Cal", "Gamma", "gamma.example"): ("cal@gamma.example", 81, "accept_all"),
                 ("Eve", "Echo", "echo.example"): ("eve@echo.example", 99, "valid")}, credits_left=43)
hunter.forget_account()
r = hunter.start_run(CID, background=False, http=fh, sleep=lambda _s: None)
check(r["started"] and r["companies"] == 3, f"the run starts on the plan ({r})")
asked = [c for c in fh.calls if "email-finder" in c]
check(len(asked) == 4 and "first_name=Ann" in asked[1] and "first_name=Mia" in asked[2],
      f"Alpha: the founder first (miss, free), then the next person; it stops at the first work email ({len(asked)} asks)")
from metro import progress                     # noqa: E402
last = [x for x in progress.snapshot(CID)["runs"] if x["kind"] == "hunter"][0]
check(last["status"] == "done" and last["result"].startswith("Found 3 of 3") and "1 catch-all" in last["result"] and "3 credits used" in last["result"]
      and "40 credits left" in last["result"], f"the result line ({last['result']})")
with S() as s:
    mia, ann, cal, eve = (s.get(mdb.MetroLead, i) for i in (a_mgr, a_ceo, c_one, e_one))
    check(mia.email == "mia@alpha.example" and mia.email_source == "hunter" and mia.email_status == "verified" and mia.email_verified,
          "Hunter valid -> verified, source hunter")
    check(ann.email is None and json.loads(ann.raw_json)["mapped"]["hunter"]["result"] == "not found", "the founder's miss is recorded")
    check(cal.email == "cal@gamma.example" and cal.email_status == "catch_all" and "cal.gamma@gmail.com" in json.loads(cal.raw_json)["mapped"]["other_emails"],
          "accept_all -> catch_all; the work email beats the personal one, which is kept as a second address")
    check(not ef.email_sendable(cal) and ef.email_sendable(mia), "catch_all is NOT sendable until checked; verified is")
    ef.check_emails(s, [cal], mx=lambda d: True)
    check(cal.email_status == "catch_all", "the free domain check never turns a catch-all address into domain_ok")
    check(eve.email_status == "verified", "Echo found")
with S() as s:
    p2 = hunter.plan(s, s.get(mdb.MetroCampaign, CID))
check(p2["n_companies"] == 0, f"after the run nothing is asked twice (every company has a work email now; {p2['skipped']})")
# 30 days: a miss is not asked again, the next person is
with S() as s:
    G = mdb.MetroCompany(name="Golf Partners", name_key="golfpartners", domain="golf.example")
    s.add(G)
    s.flush()
    g1 = mdb.MetroLead(campaign_id=CID, company_id=G.id, full_name="Gus Golf", first_name="Gus", last_name="Golf", title="CEO", status="new",
                       persona_score=70, persona_verdict="keep", fit_score=80)
    g2 = mdb.MetroLead(campaign_id=CID, company_id=G.id, full_name="Gia Golf", first_name="Gia", last_name="Golf", title="Designer", status="new",
                       persona_score=70, persona_verdict="keep", fit_score=80)
    s.add_all([g1, g2])
    s.flush()
    hunter.record_miss(g1, "not found")
    s.commit()
    p3 = hunter.plan(s, s.get(mdb.MetroCampaign, CID))
    G1, G2 = g1.id, g2.id
golf = next(c for c in p3["companies"] if c["name"] == "Golf Partners")
check([x["id"] for x in golf["people"]] == [G2], "a person Hunter found nothing for is not asked again for 30 days; the next one is")
with S() as s:
    gl = s.get(mdb.MetroLead, G1)
    raw = json.loads(gl.raw_json)
    raw["mapped"]["hunter"]["at"] = (mdb.utcnow() - timedelta(days=31)).strftime("%Y-%m-%dT%H:%M:%S")
    gl.raw_json = json.dumps(raw)
    s.commit()
    check(hunter.recently_missed(gl) is False, "after 30 days the miss may be asked again")
fh0 = FakeHunter(credits_left=0)
hunter.forget_account()
r0 = hunter.start_run(CID, background=False, http=fh0, sleep=lambda _s: None)
check(not r0["started"] and "no Hunter credits left" in r0["reason"] and not any("email-finder" in c for c in fh0.calls),
      f"no credits left: nothing is asked ({r0['reason']})")

# ═════════════ S. storing ═════════════
with S() as s:
    H = mdb.MetroCompany(name="Hotel Ads", name_key="hotelads", domain="hotel.example")
    s.add(H)
    s.flush()
    mk = lambda **kw: mdb.MetroLead(campaign_id=CID, company_id=H.id, full_name="Hal Hotel", first_name="Hal", last_name="Hotel", status="new", **kw)  # noqa: E731
    x = mk()
    s.add(x)
    s.flush()
    check(hunter.store_found(s, x, "hal@hotel.example", "invalid") == "stored" and x.email_status == "invalid",
          "Hunter's own invalid is stored as invalid (never sendable)")
    y = mk()
    s.add(y)
    s.flush()
    check(hunter.store_found(s, y, "hal@hotel.example", "webmail") == "stored" and y.email_status == "unverified", "any other word -> unverified")
    z = mk(email="hal@hotel.example", email_type="business", email_status="verified", email_verified=True)
    s.add(z)
    s.flush()
    check(hunter.store_found(s, z, "h.hotel@hotel.example", "valid") == "kept_verified" and z.email == "hal@hotel.example",
          "a verified work address is never replaced")
    w = mk(email="hal@hotel.example", email_type="business", email_status="domain_ok")
    s.add(w)
    s.flush()
    check(hunter.store_found(s, w, "h.hotel@hotel.example", "accept_all") == "kept_existing", "an unconfirmed Hunter guess never replaces a work address we hold")
    check(hunter.store_found(s, w, "h.hotel@hotel.example", "valid") == "replaced_unverified" and w.email == "h.hotel@hotel.example",
          "Hunter's VERIFIED address replaces an unconfirmed work address (the old one kept as a second address)")
    s.add(mdb.MetroSuppression(kind="email", value="stop@hotel.example", scope="address", reason="opt-out", strength="hard"))
    v = mk()
    s.add(v)
    s.flush()
    check(hunter.store_found(s, v, "stop@hotel.example", "valid") == "refused_suppressed" and v.email is None, "the suppression list wins")
    u = mk(email="hal.private@gmail.com", email_type="personal", email_status="verified", email_verified=True)
    s.add(u)
    s.flush()
    check(hunter.store_found(s, u, "hal@hotel.example", "valid") == "replaced_personal" and u.email_type == "business",
          "a work email beats a personal one, even a verified personal one (F4)")
    s.rollback()

# ═════════════ I. the Hunter test file through the one import ═════════════
with S() as s:
    J = mdb.MetroCompany(name="Juliet Studio", name_key="julietstudio", domain="juliet.example")
    K = mdb.MetroCompany(name="Kilo Works", name_key="kiloworks", domain="kilo.example")
    s.add_all([J, K])
    s.flush()
    j1 = mdb.MetroLead(campaign_id=CID, company_id=J.id, full_name="Jo Juliet", first_name="Jo", last_name="Juliet", status="new", fit_score=60,
                       persona_verdict="keep", email="jo.juliet@outlook.com", email_type="personal", email_status="domain_ok")
    k1 = mdb.MetroLead(campaign_id=CID, company_id=K.id, full_name="Kim Kilo", first_name="Kim", last_name="Kilo", status="new", fit_score=60, persona_verdict="keep")
    k2 = mdb.MetroLead(campaign_id=CID, company_id=K.id, full_name="Ken Kilo", first_name="Ken", last_name="Kilo", status="new", fit_score=60, persona_verdict="keep")
    s.add_all([j1, k1, k2])
    s.commit()
    J1, K1, K2 = j1.id, k1.id, k2.id
buf = io.StringIO()
wr = csv.writer(buf, lineterminator="\n")
wr.writerow(["First", "Last", "Company", "Website", "Email we had", "Hunter email", "Score", "Verification"])
wr.writerow(["Jo", "Juliet", "Juliet Studio", "juliet.example", "jo.juliet@outlook.com", "jo@juliet.example", "71", "accept_all"])
wr.writerow(["Kim", "Kilo", "Kilo Works", "kilo.example", "", "kim@kilo.example", "95", "valid"])
wr.writerow(["Ken", "Kilo", "Kilo Works", "kilo.example", "", "", "", ""])
wr.writerow(["Nora", "Nobody", "Nowhere Inc", "nowhere.example", "", "nora@nowhere.example", "90", "valid"])
raw = buf.getvalue().encode("utf-8")
check(importer.kind_of(["First", "Last", "Company", "Website", "Email we had", "Hunter email", "Score", "Verification"]) == "hunter-results",
      "the one import recognises Hunter's results file")
res = client.post(f"/metro/campaigns/{CID}/import-file", files={"file": ("Hunter test results.csv", raw, "text/csv")}).json()
summ = " ".join([res["summary"]["headline"], *res["summary"]["lines"]])
check(res["wrote"] and res["kind"] == "hunter-results", f"imported ({res.get('kind')})")
check("4 Hunter rows read, 3 matched" in summ and "2 work emails stored" in summ and "1 verified" in summ and "1 catch-all" in summ, f"the summary in words ({summ[:260]})")
check("1 personal address replaced by a work one" in summ and "1 matched people Hunter found nothing for" in summ and "Nora Nobody" in summ,
      "it says what replaced what, who was not found and which row matched no lead")
with S() as s:
    jj, kk, ken = s.get(mdb.MetroLead, J1), s.get(mdb.MetroLead, K1), s.get(mdb.MetroLead, K2)
    check(jj.email == "jo@juliet.example" and jj.email_status == "catch_all" and jj.email_source == "hunter", "accept_all from the file -> catch_all, source hunter")
    check(kk.email == "kim@kilo.example" and kk.email_status == "verified", "valid from the file -> verified")
    check(ken.email is None and json.loads(ken.raw_json)["mapped"]["hunter"]["result"] == "not found", "a row with no Hunter email is a recorded miss")
again = client.post(f"/metro/campaigns/{CID}/import-file", files={"file": ("Hunter test results.csv", raw, "text/csv")}).json()
check(again["stopped"] and again["stop_kind"] == "same_file", "the same file twice is stopped before writing")

# ═════════════ W. the webhook ═════════════
check(wh.secret(create=False) is None, "no secret before the first use")
info = client.get("/metro/lh-connection").json()
sec = wh.secret(create=False)
envtxt = Path(os.environ["METRO_ENV_FILE"]).read_text(encoding="utf-8")
check(sec and len(sec) >= 24 and f"METRO_LH_WEBHOOK_SECRET={sec}" in envtxt, "the secret is made on first use and written to the env file")
check(info["url"] == f"http://127.0.0.1:8000/metro/lh-webhook/{sec}", f"Settings shows the full URL to paste (127.0.0.1, not localhost) ({info['url'][:45]}...)")
check(wh.secret() == sec, "the secret stays the same")
check(client.post("/metro/lh-webhook/wrong-secret", json={"member_id": "1"}).status_code == 404, "a wrong secret is a plain 404")
URL = f"/metro/lh-webhook/{sec}"
# the CSV export's own columns, as one flat JSON object
HEAD = ["member_id", "profile_url", "first_name", "last_name", "email", "email_type", "summary", "industry", "location_name",
        "headline", "current_company", "current_company_position", "organization_1", "organization_url_1", "organization_title_1",
        "organization_website_1", "organization_domain_1", "member_distance", "connected_at_iso", "invited_date_iso", "badges_open_link"]
with S() as s:
    L1 = mdb.MetroLead(campaign_id=CID, company_id=COS["E"], full_name="Lia Lima", first_name="Lia", last_name="Lima", status="new", member_id="111222333",
                       profile_url="https://www.linkedin.com/in/lia-lima", profile_key="linkedin.com/in/lia-lima", invite_status="invited",
                       persona_verdict="keep", fit_score=55, company_name="Echo Agency")
    s.add(L1)
    s.commit()
    LID = L1.id
person = {h: "" for h in HEAD}
person.update(member_id="111222333", profile_url="https://www.linkedin.com/in/lia-lima/", first_name="Lia", last_name="Lima", email="lia@echo.example",
              email_type="BUSINESS", current_company="Echo Agency", organization_1="Echo Agency", organization_domain_1="echo.example",
              member_distance="DISTANCE_1", connected_at_iso="2026-11-28T10:00:00.000Z", badges_open_link="true")
r1 = client.post(URL, json=person).json()
check(r1["ok"] and r1["matched"] == 1 and r1["changed"] == 1, f"a known person is matched like the CSV import (member id) ({r1.get('line')})")
with S() as s:
    l1 = s.get(mdb.MetroLead, LID)
    check(l1.email == "lia@echo.example" and l1.email_type == "business" and l1.email_source == "linkedhelper", "the email arrives with its type and source linkedhelper")
    check(l1.invite_status == "connected" and l1.connected_at is not None, "DISTANCE_1 / connected_at = connected (this is how acceptances arrive)")
    check(l1.open_profile is True, "the export's badges come with it (same code as the CSV import)")
    snap = (l1.email, l1.invite_status, l1.raw_json, l1.updated_at)
r2 = client.post(URL, json=person).json()
with S() as s:
    l1 = s.get(mdb.MetroLead, LID)
    check(r2["matched"] == 1 and r2["changed"] == 0 and (l1.email, l1.invite_status, l1.raw_json) == snap[:3], "the same person twice changes nothing")
# nested camelCase JSON, emails as a list, positions as a list
nested = {"profile": {"firstName": "Max", "lastName": "Mike", "publicId": "max-mike", "memberId": 999888777, "headline": "Founder at Mike Media",
                      "emails": [{"email": "max@gmail.com", "type": "personal"}], "distance": 1,
                      "positions": [{"companyName": "Mike Media", "title": "Founder", "companyUrl": "https://www.linkedin.com/company/mike-media/",
                                     "website": "https://mikemedia.example"}]}}
row = wh.flatten(nested)
cols = __import__("metro.csvimport", fromlist=["x"]).detect_cols(list(row))
n = __import__("metro.csvimport", fromlist=["x"]).normalize_row(row, cols)
check(n["member_id"] == "999888777" and n["profile_key"] == "linkedin.com/in/max-mike" and n["email"] == "max@gmail.com" and n["email_type"] == "personal",
      f"nested camelCase JSON is read by the CSV import's own code ({ {k: n[k] for k in ('member_id', 'profile_key', 'email', 'email_type')} })")
check(n["invite_status"] == "connected" and row.get("organization_1") == "Mike Media" and row.get("organization_website_1") == "https://mikemedia.example",
      "distance 1 = connected; the positions list becomes organization_1 ...")
rn = client.post(URL, json=nested).json()
check(rn["pending"] == 1 and rn["matched"] == 0, "an unknown person is a PENDING row, never added to a campaign by itself")
client.post(URL, json=nested)
with S() as s:
    rows_ = s.query(mdb.MetroLhPending).all()
    check(len(rows_) == 1 and rows_[0].calls == 2 and rows_[0].full_name == "Max Mike", "the same unknown person twice is still one row (2 calls)")
    check(s.query(mdb.MetroLead).filter(mdb.MetroLead.member_id == "999888777").count() == 0, "...and no lead was created")
# a form body and a list
rf = client.post(URL, content="first_name=Ola&last_name=Oscar&member_id=444555666&email=ola%40oscar.example",
                 headers={"Content-Type": "application/x-www-form-urlencoded"}).json()
check(rf["pending"] == 1, "a form body is read too")
rl = client.post(URL, json=[{"member_id": "111222333"}, {"member_id": "123123123", "first_name": "Pat", "last_name": "Papa"}]).json()
check(rl["persons"] == 2 and rl["matched"] == 1 and rl["pending"] == 1, "a list of persons: each is matched or pending")
pend = client.get("/metro/lh-pending").json()
check(pend["total"] == 3 and {p["full_name"] for p in pend["pending"]} >= {"Max Mike", "Pat Papa"}, f"the Import card's list ({pend['total']} people)")
mx = next(p for p in pend["pending"] if p["full_name"] == "Max Mike")
pt = next(p for p in pend["pending"] if p["full_name"] == "Pat Papa")
ad = client.post("/metro/lh-pending/add", json={"ids": [mx["id"]], "campaign_id": CID}).json()
check(ad["added"] == 1 and ad["summary"]["headline"], f"Oleh's click adds a pending person through the CSV import ({ad['summary']['headline']})")
with S() as s:
    nl = s.query(mdb.MetroLead).filter(mdb.MetroLead.member_id == "999888777").one()
    check(nl.campaign_id == CID and nl.invite_status == "connected" and nl.email == "max@gmail.com", "...with its Linked Helper state and email")
check(client.post("/metro/lh-pending/dismiss", json={"ids": [pt["id"]]}).json()["dismissed"] == 1 and client.get("/metro/lh-pending").json()["total"] == 1,
      "dismiss takes a person off the list")
samples = json.loads(wh.SAMPLES_FILE.read_text(encoding="utf-8"))
check(len(samples) >= 5 and samples[0]["body"]["member_id"] == "111222333", "the first raw bodies are kept in the samples file (git-ignored)")
wh.MAX_SAMPLES = len(samples)
client.post(URL, json={"member_id": "1"})
check(len(json.loads(wh.SAMPLES_FILE.read_text(encoding="utf-8"))) == len(samples), "the samples file stops at MAX_SAMPLES")
gi = (ROOT / ".gitignore").read_text(encoding="utf-8")
check("lh_webhook_samples.local.json" in gi or "*.local.json" in gi, ".gitignore keeps the samples file out of git")
tests_before = client.get("/metro/lh-connection").json()
wh.POST = lambda url, body: (lambda rr: (rr.status_code, rr.text))(client.post(url.replace(wh.self_base(), ""), content=body, headers={"Content-Type": "application/json"}))
t = client.post("/metro/lh-connection/test").json()
check(t["ok"] and t["info"]["test_at"] and t["info"]["calls_total"] == tests_before["calls_total"],
      "Settings > Test posts a fake person to our own URL; it is counted as a test, nothing is stored")
check(client.get("/metro/lh-connection").json()["calls_today"] >= 7, "calls today are counted")
with S() as s:
    check(s.query(mdb.MetroLhPending).filter(mdb.MetroLhPending.full_name.like("Test%")).count() == 0, "...and the test person is not a pending row")

# ═════════════ C. fix 14: chains only with a channel ═════════════
with S() as s:
    M = mdb.MetroCompany(name="Mike Agency", name_key="mikeagency", domain="mike.example",
                         website_scan_json=json.dumps({"ok": True, "version": 2, "services": ["Local SEO", "Web Design", "Branding"]}), website_scan_at=DAY)
    s.add(M)
    s.flush()
    def L(name, **kw):
        l = mdb.MetroLead(campaign_id=CID, company_id=M.id, full_name=name, first_name=name.split()[0], last_name=name.split()[-1], title="Founder",
                          company_name="Mike Agency", status="new", persona_score=70, persona_verdict="keep", fit_score=70, **kw)
        s.add(l)
        s.flush()
        return l
    nob = L("Nob Nochannel")
    s.commit()
    NOB, MID = nob.id, M.id
calls = []
model = lambda prompt, **kw: calls.append(prompt) or json.dumps({"touches": []})  # noqa: E731
with S() as s:
    l_ = s.get(mdb.MetroLead, NOB)
    r = ch.write_chain(s, l_, s.get(mdb.MetroCampaign, CID), ask=model)
    check(not r["written"] and r["waiting"] and r["reason"] == "waiting for an email" and not calls, "no channel: not written, no model call, 'waiting for an email'")
    check(ch.chain_status(s, l_)["state"] == "waiting", "the Chain cell says waiting")
    l_.invite_status = "invited"
    check(ch.waiting_reason(l_) == "waiting for acceptance (or an email)", "invited: 'waiting for acceptance'")
    l_.email, l_.email_status, l_.email_type = "nob@mike.example", "catch_all", "business"
    check("catch-all" in ch.waiting_reason(l_), "a catch-all address is not a channel; the reason says to check it")
    l_.email_status, l_.invite_status = None, "connected"
    l_.email = None
    s.commit()
    st_ = ch.chain_status(s, l_)                 # P13 Part E: a channel, but no facts read: the row says what is missing
    check(st_["state"] == "too_few" and "Write hooks first" in st_["label"], f"connected = a channel: no longer waiting ({st_['label']})")
    r = ch.write_chain(s, l_, s.get(mdb.MetroCampaign, CID), ask=model)
    ts = s.query(mdb.MetroTouch).filter_by(lead_id=NOB).all()
    # P6 rule 5 (nothing new = no message): P4a's intro-only draft is gone; with no fact the lead is not written and says why
    # P10 Part C 2: facts for messages 1-2 only, so the LinkedIn wave needs 1 (L2; L3 is the close with no fact)
    check(not r["written"] and r.get("too_few") and not calls and len(ts) == 0 and "1 usable fact" in r["reason"],
          f"connected, no fact: not written, no model call, the reason says why ({r['reason'][:80]})")
with S() as s:
    # P8 Part G 3: the facts a message recites are client facts (logos, case studies), never their service list or menu
    hk_ = [mdb.MetroHook(company_id=MID, fact="Their client logos are mostly dental practices.", kind="clients_niche", source_field="website.client_logos",
                         seen_at=DAY, scope="company", campaign_id=CID),
           mdb.MetroHook(company_id=MID, fact="They publish a case study for a family dentist.", kind="case_study",
                         source_field="website.case_studies", seen_at=DAY, scope="company", campaign_id=CID),
           mdb.MetroHook(company_id=MID, fact="They publish a case study for an orthodontist.", kind="case_study",
                         source_field="website.case_studies", seen_at=DAY, scope="company", campaign_id=CID),
           mdb.MetroHook(company_id=MID, fact="They are hiring a PPC Specialist.", kind="hiring",    # P9: a badge has no bridge
                         source_field="website.careers.ppc_seo_roles", seen_at=DAY, scope="company", campaign_id=CID)]
    s.add_all(hk_)
    s.commit()


def wave(prompt, **kw):
    import re as _re
    calls.append(prompt)
    first = _re.search(r"THE PERSON: (\w+)", prompt).group(1)
    jobs = _re.findall(r"^  (?:L[23] \(job \"(li_hook|li_close)\"|(hook|approach|value|close) \()", prompt, _re.M)
    out = []
    for a, b in jobs:
        j = a or b
        if j.startswith("li_"):
            out.append({"job": j, "subject": None, "body": f"Hi {first},\n\nYour clients are mostly dental practices.\n\nWe could take search on under your name."})
            continue
        out.append({"job": j, "subject": "Google Ads for Mike Agency clients" if j in ("hook", "value") else None,
                    "body": f"Hi {first},\n\nNoticed your clients are mostly dental practices. We can be your behind-the-scenes Google Ads and SEO team, under your name.\n\nJust curious, how do you handle paid search today?\n\nArtem"})
    return json.dumps({"angle_check": {"verdict": "ok"}, "touches": out})


with S() as s:
    l_ = s.get(mdb.MetroLead, NOB)
    r = ch.write_chain(s, l_, s.get(mdb.MetroCampaign, CID), ask=wave)
    ts = s.query(mdb.MetroTouch).filter_by(lead_id=NOB).order_by(mdb.MetroTouch.step).all()
    check(r["written"] and len(calls) == 1 and [t.channel for t in ts] == ["linkedin"] * 3,
          "connected without an email, 4 facts: the LinkedIn wave of 3 (one model call), no email wave yet")
    check("thanks for connecting" not in ts[0].body.lower(), "the built intro (DevScout's blank-invite rule)")
    L2_ID = ts[1].id
    ts[1].body = ts[1].body + " Edited by Oleh."
    ts[1].edited_at = mdb.utcnow()
    l_.email, l_.email_status, l_.email_type = "nob@mike.example", "verified", "business"
    s.commit()
    st = ch.chain_status(s, l_)
    check(st["state"] == "ready" and "emails" in st["label"], f"an email arrives: 'ready to write the emails' ({st['label']})")
    view = ch.chain_view(s, l_)
    check(view["notes"]["plan"]["waiting"] is None, "the panel's waiting line is today's, not the one stored at writing time")
with S() as s:
    l_ = s.get(mdb.MetroLead, NOB)
    calls.clear()
    r = ch.write_chain(s, l_, s.get(mdb.MetroCampaign, CID), ask=wave)
    ts = s.query(mdb.MetroTouch).filter_by(lead_id=NOB).order_by(mdb.MetroTouch.step).all()
    l2 = [t for t in ts if t.channel == "linkedin" and t.step == 2]
    check(r["written"] and len(calls) == 1 and [t.channel for t in ts].count("email") == 3, "the next Write chains click adds the email wave of 3 (one model call)")
    check(len(l2) == 1 and l2[0].id == L2_ID and l2[0].body.endswith("Edited by Oleh."), "the wave keeps its LinkedIn part (the edited L2, untouched)")
    check(json.loads(l_.chain_json)["plan"]["email_part"] is True, "the plan now has its email part")
    em = next(t for t in ts if t.channel == "email")
    em.body, em.edited_at = em.body + " Oleh's edit.", mdb.utcnow()
    s.commit()
    r = ch.write_chain(s, l_, s.get(mdb.MetroCampaign, CID), ask=wave, protect_edits=True)
    check(not r["written"] and r.get("kept_edits"), "a batch click never rewrites emails Oleh edited (the panel's Rewrite does)")
# the Write card's counts
summ = client.get(f"/metro/campaigns/{CID}/chains/summary").json()
check("with_channel" in summ and "waiting" in summ and summ["with_channel"] >= 1 and summ["waiting"] >= 1,
      f"the Write card counts chains with a channel and waiting ones ({summ['with_channel']} with a channel, {summ['waiting']} waiting)")
# the primary contact prefers a lead with a channel; a demoted primary's plain draft frees its facts
with S() as s:
    N = mdb.MetroCompany(name="November Co", name_key="novemberco", domain="november.example")
    s.add(N)
    s.flush()
    boss = mdb.MetroLead(campaign_id=CID, company_id=N.id, full_name="Nina Boss", first_name="Nina", last_name="Boss", title="CEO", status="new",
                         persona_score=90, persona_verdict="keep", fit_score=70, account_role="primary")
    aide = mdb.MetroLead(campaign_id=CID, company_id=N.id, full_name="Noel Aide", first_name="Noel", last_name="Aide", title="Marketing Lead", status="new",
                         persona_score=60, persona_verdict="keep", fit_score=70, account_role="held")
    s.add_all([boss, aide])
    s.flush()
    hook = mdb.MetroHook(company_id=N.id, fact="Their clients are mostly law firms.", kind="clients_niche", source_field="website.niches", seen_at=DAY,
                         scope="company", campaign_id=CID)
    s.add(hook)
    s.flush()
    t_ = mdb.MetroTouch(lead_id=boss.id, cycle=1, step=1, channel="email", body="draft", status="draft", hook_ids_json=json.dumps([hook.id]))
    s.add(t_)
    s.flush()
    hook.used_touch_id = t_.id
    boss.chain_written_at = DAY
    aide.email, aide.email_status, aide.email_type = "noel@november.example", "verified", "business"
    s.commit()
    accounts.assign(s, [boss])
    s.commit()
    b_, a_ = s.get(mdb.MetroLead, boss.id), s.get(mdb.MetroLead, aide.id)
    check(a_.account_role == "primary" and b_.account_role == "held", "a lead with a channel is the company's primary before a better persona without one")
    check(s.query(mdb.MetroTouch).filter_by(lead_id=b_.id).count() == 0 and s.get(mdb.MetroHook, hook.id).used_touch_id is None,
          "the demoted primary's plain draft is removed and its fact is free again")
    # committed = sticky
    t2 = mdb.MetroTouch(lead_id=a_.id, cycle=1, step=1, channel="email", body="x", status="draft", hook_ids_json="[]", approved_at=DAY)
    s.add(t2)
    a_.chain_approved_at = DAY
    b_.email, b_.email_status, b_.email_type = "nina@november.example", "verified", "business"
    s.commit()
    accounts.assign(s, [b_])
    s.commit()
    check(s.get(mdb.MetroLead, a_.id).account_role == "primary", "a primary whose chain is approved keeps its place")

# ═════════════ C. fix 19: the hooks count ═════════════
sc_ = client.get(f"/metro/leads/scope?campaign_id={CID}").json()
check("shortlisted_no_hooks" in sc_ and sc_["shortlisted_no_hooks"] < sc_["shortlisted"],
      f"Write hooks counts only the shortlisted leads WITHOUT hooks ({sc_['shortlisted_no_hooks']} of {sc_['shortlisted']})")
with S() as s:
    ids = [l.id for l in s.query(mdb.MetroLead).filter(mdb.MetroLead.company_id == COS["E"]).all()]
    for i in ids:
        s.add(mdb.MetroHook(company_id=COS["E"], fact="x", kind="services", source_field="website.services", seen_at=DAY, scope="company", campaign_id=CID))
    s.commit()
rh = client.post(f"/metro/campaigns/{CID}/hooks", json={"lead_ids": ids, "shortlist_only": True, "missing_only": True}).json()
check(rh["started"] is False and "all shortlisted leads have hooks" in rh["reason"], f"nothing to write when all of them have hooks ({rh['reason']})")

# ═════════════ C. fix 11: the campaign cards ═════════════
cl = client.get("/metro/campaigns").json()["campaigns"]
c0 = next(c for c in cl if c["id"] == CID)
check(c0["stage"]["shortlisted"] >= 5 and "chains" in c0["stage"] and c0["last_activity"], f"a card has its stage summary and last activity ({c0['stage']})")

# ═════════════ the key never leaves ═════════════
everything = json.dumps([pl, client.get(f"/metro/campaigns/{CID}/hunter/plan").json(), [x for x in progress.snapshot()["runs"]]])
check(FAKE_KEY not in everything, "the Hunter key is in no answer and no progress line")
src = (ROOT / "api" / "metro" / "hunter.py").read_text(encoding="utf-8")
check("print(" not in src and "logging" not in src, "hunter.py prints and logs nothing")

print(f"\n{'all passed' if not bad else str(bad) + ' FAILED'}")
sys.exit(1 if bad else 0)
