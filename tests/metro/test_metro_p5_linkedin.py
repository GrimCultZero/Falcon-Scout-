# -*- coding: utf-8 -*-
"""Metro P5 Part B (METRO_TASK.md, 1 Dec 2026): the LinkedIn Wizard's backend. A SCRATCH database, SYNTHETIC leads, no browser, no
network. The extension's side is stood in for by calls to next_batch / report with the engine's real status names (li-sender.js).

Pinned:
  * only CONNECTED leads with approved chains; L1 due at once, L2 / L3 wait for the step before them and their working days;
  * one launch = one step, one confirm; a send without confirm is refused; one open launch per campaign and per account;
  * the FIRST real launch of a campaign sends to ONE lead; later launches are bounded by the account's caps (day / week);
  * a send launch is not handed out outside 9-18 on weekdays (the account's time zone); dry runs and reply checks are;
  * week mode per account: a Linked Helper week = no launch, nothing handed out (queued ones cancelled), no LinkedIn scrape job;
  * SENDING is logged before the keystroke; SENT marks the touch; UNCONFIRMED (or a run that went silent mid-send) is never
    handed out again; the counters come from the send log;
  * the reply check: a LinkedIn reply stops every channel for the company (the email wave too) and makes a CRM card; an opt-out on
    LinkedIn is a hard suppression; an EMAIL reply stops the LinkedIn wave (vice versa);
  * up to 3 messengers (test_metro_phase2.py).
Run: python tests/metro/test_metro_p5_linkedin.py
"""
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

from sqlalchemy import create_engine           # noqa: E402
from sqlalchemy.orm import Session             # noqa: E402

bad = 0


def check(ok, msg):
    global bad
    if not ok:
        bad += 1
    print(("PASS" if ok else "FAIL") + "  " + msg)


tmp = Path(tempfile.mkdtemp(prefix="metro-p5-li-"))
os.environ["METRO_ENV_FILE"] = str(tmp / "scratch.env")
os.environ["METRO_MAIL_LOOPS"] = "0"
eng = create_engine(f"sqlite:///{tmp / 'scratch.db'}", connect_args={"check_same_thread": False})
import db as app_db                             # noqa: E402
app_db.Base.metadata.create_all(eng)

from metro import db as mdb                    # noqa: E402
from metro import gate, liwizard as lw, writing  # noqa: E402
from metro.mail.sweep import record_inbound    # noqa: E402

mdb.set_engine(eng)
S = lambda: Session(mdb.get_engine())           # noqa: E731
NOW = mdb.utcnow()
WED_10 = datetime(2026, 12, 2, 8, 0)            # Wednesday 10:00 Kyiv (UTC+2)
SAT_10 = datetime(2026, 12, 5, 8, 0)
WED_20 = datetime(2026, 12, 2, 18, 0)           # 20:00 Kyiv


def mk_chain(s, lead):
    steps = writing.linkedin_first_steps(email=True, four=False)
    lead.chain_json = json.dumps({"plan": {"steps": steps, "shape": "linkedin_first"}})
    for st in steps:
        s.add(mdb.MetroTouch(lead_id=lead.id, cycle=1, step=st["step"], channel=st["channel"],
                             subject=None if (st.get("reply") or st["channel"] == "linkedin") else f"{st['job']} subject",
                             body=f"Hi {lead.first_name},\n\nThe {st['job']} message.", day=st.get("day", 0), status="draft", approved_at=NOW))
    lead.chain_approved_at = NOW


with S() as s:
    camp = mdb.MetroCampaign(name="Agency LI", type="agency", status="active", brief_json="{}")
    s.add(camp)
    s.flush()
    L = {}
    for name, conn in [("Ann Alpha", "connected"), ("Bob Beta", "connected"), ("Cat Gamma", "connected"), ("Dan Delta", "invited")]:
        co = mdb.MetroCompany(name=f"{name.split()[1]} Co", name_key=name.split()[1].lower(), domain=f"{name.split()[1].lower()}.test")
        s.add(co)
        s.flush()
        l = mdb.MetroLead(campaign_id=camp.id, company_id=co.id, full_name=name, first_name=name.split()[0], company_name=co.name, status="new",
                          source_file="t.csv", created_at=NOW, current_cycle=1, invite_status=conn, account_role="primary",
                          profile_url=f"https://www.linkedin.com/in/{name.split()[0].lower()}/", email=f"{name.split()[0].lower()}@{co.domain}",
                          email_status="domain_ok", email_type="business")
        s.add(l)
        s.flush()
        L[name.split()[0]] = l.id
        mk_chain(s, l)
    artem = gate.register_account(s, account_ref="linkedin.com/in/artem-y", label="Artem Yatsuk")
    gate.update_account(s, artem.id, role="messenger")
    scr = gate.register_account(s, account_ref="linkedin.com/in/scraper-one", label="Scraper One")
    s.commit()
    CAMP, ART, SCR = camp.id, artem.id, scr.id

with S() as s:
    ok = lw.approved_connected(s, CAMP)
    check({l.id for l in ok} == {L["Ann"], L["Bob"], L["Cat"]}, "a LinkedIn campaign takes only CONNECTED leads with approved chains (Dan is invited)")
    lc = mdb.MetroLiCampaign(campaign_id=CAMP, name="LI 1", sender_id=ART, lead_ids_json=json.dumps(list(L.values())))
    s.add(lc)
    s.commit()
    LC = lc.id
    rows = {(r["lead_id"], r["label"]): r for r in lw.campaign_rows(s, lc, "2026-12-02")}
check(rows[(L["Ann"], "L1")]["status"] == "due" and rows[(L["Ann"], "L2")]["status"] == "waiting", "L1 is due at once; L2 waits for L1")
check(rows[(L["Dan"], "L1")]["status"] == "blocked" and "not connected" in rows[(L["Dan"], "L1")]["reason"], "a lead that is not connected is never written to")

# ── launches: confirm, dry run, one open launch ──
with S() as s:
    try:
        lw.launch(s, LC, step_label="L1", mode="send", confirm=False)
        check(False, "a send without confirm is refused")
    except lw.Refused:
        check(True, "a send without confirm is refused")
    b = lw.launch(s, LC, step_label="L1", mode="dry", confirm=False)
    check(len(json.loads(b.items_json)) == 3, "a dry run covers every due L1 (nothing is sent)")
    try:
        lw.launch(s, LC, step_label="L1", mode="send", confirm=True)
        check(False, "one open launch per campaign")
    except lw.Refused:
        check(True, "one open launch per campaign / account at a time")
    nb = lw.next_batch(s, ART, WED_20)
    check(nb["batch"] and nb["batch"]["mode"] == "dry", "a dry run is handed out even outside working hours (it only reads Messages)")
    check(set(nb["batch"]["cfg"]) >= {"msgCapDay", "msgCapWeek", "msgPerHour", "hourStart", "hourEnd", "tz"} and nb["batch"]["cfg"]["msgPerHour"] == 3,
          "the engine gets Metro's caps (20 / 60 / 3 an hour, 9-18)")
    run = {"runId": nb["batch"]["run_id"], "status": "done", "items": [{"id": i["id"], "status": "WOULD_SEND", "detail": "No earlier conversation"} for i in nb["batch"]["items"]]}
    run["items"][1] = {"id": run["items"][1]["id"], "status": "HOLD_THREAD", "detail": "Earlier messages exist (2, last from them)"}
    r = lw.report(s, ART, {"run": run, "counters": {"convos": 3}, "visits": 0})
    check(r["status"] == "done", "the dry run is reported done")
    rows = {(x["lead_id"], x["label"]): x for x in lw.campaign_rows(s, s.get(mdb.MetroLiCampaign, LC), "2026-12-02")}
    held = [x for x in rows.values() if x.get("last_check", "").startswith("HOLD_THREAD")]
    check(held and all(x["status"] == "due" for x in held), "the dry run's word (an earlier conversation) shows on the row; nothing changed")

# ── the first real launch = ONE message; hours; week mode ──
with S() as s:
    b = lw.launch(s, LC, step_label="L1", mode="send", confirm=True)
    items = json.loads(b.items_json)
    check(len(items) == 1 and "first launch" in (json.loads(b.report_json or "{}").get("note") or ""), "the first real launch of a campaign sends to ONE lead")
    check(lw.next_batch(s, ART, SAT_10)["batch"] is None and "outside" in lw.next_batch(s, ART, SAT_10)["reason"], "a send is not handed out on a Saturday")
    check(lw.next_batch(s, ART, WED_20)["batch"] is None, "nor at 20:00 Kyiv on a weekday")
    check(lw.next_batch(s, SCR, WED_10)["batch"] is None, "another account never gets this account's launch")
    lw.set_account(s, ART, week_mode="linked_helper")
    check(s.get(mdb.MetroLiBatch, b.id).status == "cancelled", "switching the account to a Linked Helper week cancels its queued launch")
    try:
        lw.launch(s, LC, step_label="L1", mode="send", confirm=True)
        check(False, "no launch in a Linked Helper week")
    except lw.Refused as e:
        check("Linked Helper week" in str(e), "no launch from an account in its Linked Helper week")
    s.add(mdb.MetroScrapeJob(kind="linkedin_profile", target="https://www.linkedin.com/in/x/", status="queued"))
    s.commit()
    nj = gate.next_job(s, ART, ["linkedin_profile"], now=WED_10)
    check(nj["job"] is None and "Linked Helper week" in nj["reason"], "and no LinkedIn scrape job for that account (the global switch says Metro week)")
    lw.set_account(s, ART, week_mode="metro")
    b = lw.launch(s, LC, step_label="L1", mode="send", confirm=True)
    nb = lw.next_batch(s, ART, WED_10)
    check(nb["batch"] and nb["batch"]["mode"] == "send" and len(nb["batch"]["items"]) == 1 and nb["batch"]["items"][0]["account"] == "Artem Yatsuk",
          "on a weekday at 10:00 the one message is handed out, with the account name the engine checks against the signed-in one")
    it = nb["batch"]["items"][0]
    tid = int(it["id"])
    lw.report(s, ART, {"run": {"runId": nb["batch"]["run_id"], "status": "running", "items": [{"id": it["id"], "status": "SENDING"}]}})
    t = s.get(mdb.MetroTouch, tid)
    lg = s.query(mdb.MetroSendLog).filter_by(idempotency_key=lw.li_key(t)).first()
    check(t.status == "sending" and lg is not None and lg.outcome == "pending", "SENDING is logged (pending) before the first keystroke")
    lw.report(s, ART, {"run": {"runId": nb["batch"]["run_id"], "status": "done", "items": [{"id": it["id"], "status": "SENT", "detail": "sent"}]}})
    s.refresh(t)
    s.refresh(lg)
    check(t.status == "sent" and t.sent_at and lg.outcome == "sent", "SENT marks the touch and the log")
    c = lw.counters(s, s.get(mdb.MetroSender, ART), mdb.utcnow())
    check(c["msgs_today"] == 1 and c["msgs_week"] == 1, "the counters come from the send log")
    FIRST = t.lead_id

# ── later launches: bounded by the caps; unconfirmed never again ──
with S() as s:
    lw.set_account(s, ART, caps={"msg_day": 2})
    b = lw.launch(s, LC, step_label="L1", mode="send", confirm=True)
    items = json.loads(b.items_json)
    check(len(items) == 1, f"after the first message the launch is bounded by the day cap (2 a day, 1 used: {len(items)} item)")
    nb = lw.next_batch(s, ART, WED_10)
    it = nb["batch"]["items"][0]
    lw.report(s, ART, {"run": {"runId": nb["batch"]["run_id"], "status": "running", "items": [{"id": it["id"], "status": "SENDING"}]}})
    lw.report(s, ART, {"run": {"runId": nb["batch"]["run_id"], "status": "done", "items": [{"id": it["id"], "status": "UNCONFIRMED", "detail": "The browser stopped"}]}})
    UNC = int(it["id"])
    check(s.get(mdb.MetroTouch, UNC).status == "unconfirmed", "UNCONFIRMED is stored on the touch")
    try:
        lw.launch(s, LC, step_label="L1", mode="send", confirm=True)
        check(False, "the cap stops the next launch")
    except lw.Refused as e:
        check("no message left" in str(e), "the day cap (2) is used: the next launch is refused")
    lw.set_account(s, ART, caps={"msg_day": 20})
    rows = {r["touch_id"]: r for r in lw.campaign_rows(s, s.get(mdb.MetroLiCampaign, LC))}
    check(rows[UNC]["status"] == "unconfirmed" and "never retried" in rows[UNC]["reason"], "an unconfirmed message is never handed out again")
    check(lw.caps_of(s.get(mdb.MetroSender, ART))["msg_day"] == 20 and lw.set_account(s, ART, caps={"msg_day": 999}) and lw.caps_of(s.get(mdb.MetroSender, ART))["msg_day"] == 25,
          "no setting passes DevScout's hard maximum (25 a day)")
    lw.set_account(s, ART, caps={"msg_day": 20})

# a run that went silent mid-send is closed and its SENDING item becomes UNCONFIRMED
with S() as s:
    b = lw.launch(s, LC, step_label="L1", mode="send", confirm=True)
    nb = lw.next_batch(s, ART, WED_10)
    it = nb["batch"]["items"][0]
    lw.report(s, ART, {"run": {"runId": nb["batch"]["run_id"], "status": "running", "items": [{"id": it["id"], "status": "SENDING"}]}})
    lw.close_stale(s, mdb.utcnow() + timedelta(hours=lw.STALE_HOURS + 1))
    check(s.get(mdb.MetroTouch, int(it["id"])).status == "unconfirmed" and s.get(mdb.MetroLiBatch, b.id).status == "stopped",
          "a launch that stopped reporting mid-send: closed, the message UNCONFIRMED")

# ── reply check: a LinkedIn reply stops every channel for the company, and vice versa ──
with S() as s:
    b = lw.reply_check(s, LC)
    nb = lw.next_batch(s, ART, WED_20)
    names = {i["name"] for i in nb["batch"]["items"]}
    check(nb["batch"]["mode"] == "replies" and names, f"the reply check goes by name through Messages ({sorted(names)})")
    first_item = next(i for i in nb["batch"]["items"] if i["id"] == f"r{FIRST}")
    r = lw.report(s, ART, {"run": {"runId": nb["batch"]["run_id"], "status": "done", "items": [
        {"id": first_item["id"], "status": "REPLIED", "detail": "1 message(s) from them", "reply": "Thanks, sounds interesting. Can we schedule a call next week?", "replyTime": "Dec 2"}]}})
    check(r["replies"] == 1, "a LinkedIn reply is recorded")
    lead = s.get(mdb.MetroLead, FIRST)
    emails = s.query(mdb.MetroTouch).filter_by(lead_id=FIRST, channel="email").all()
    check(lead.stopped_reason == "replied by linkedin" and all(t.status == "cancelled" for t in emails), "a LinkedIn reply stops the email wave for that company")
    card = s.query(mdb.MetroCrmCard).filter_by(lead_id=FIRST).first()
    check(card and card.channel == "linkedin" and card.temperature_suggested == "hot", "and makes a CRM card (hot: they ask for a call)")
    r2 = lw.report(s, ART, {"run": {"runId": nb["batch"]["run_id"], "status": "done", "items": [
        {"id": first_item["id"], "status": "REPLIED", "reply": "Thanks, sounds interesting. Can we schedule a call next week?", "replyTime": "Dec 2"}]}})
    check(s.query(mdb.MetroReply).filter_by(lead_id=FIRST, channel="linkedin").count() == 1, "the same reply reported twice is stored once")
    other = s.get(mdb.MetroLead, L["Cat"])
    record_inbound(s, other, channel="email", kind="reply", message_id="<x@y>", snippet="Yes, let's talk")
    s.commit()
    rows = [x for x in lw.campaign_rows(s, s.get(mdb.MetroLiCampaign, LC)) if x["lead_id"] == other.id]
    check(rows and all(x["status"] != "due" for x in rows) and all("stopped" in x["reason"] or x["status"] in ("sent", "unconfirmed") for x in rows),
          "an EMAIL reply stops the LinkedIn wave for that company")
    bob = s.get(mdb.MetroLead, L["Bob"])
    record_inbound(s, bob, channel="linkedin", kind="opt_out", message_id="li:opt", snippet="Please remove me")
    s.commit()
    from metro.suppression import is_suppressed
    check(any(h["kind"] == "profile_url" for h in is_suppressed(s, profile_url=bob.profile_url)) and s.query(mdb.MetroCrmCard).filter_by(lead_id=bob.id).first() is None,
          "a LinkedIn opt-out: the person is hard-suppressed, no CRM card")

# ── a Sales Navigator link is not enough: the public /in/ URL from Linked Helper's row (found on the copy, 1 Dec) ──
sn = mdb.MetroLead(full_name="Jason S.", profile_url="https://www.linkedin.com/sales/people/ACwAAA,NAME_SEARCH/",
                   raw_json=json.dumps({"row": {"public_id": "jfromtheroc", "public_id_2": "jason-s-a38b3245"}}))
check(lw.public_profile_url(sn) == "https://www.linkedin.com/in/jfromtheroc/", "the public URL is built from Linked Helper's public_id")
none = mdb.MetroLead(full_name="No Public", profile_url="https://www.linkedin.com/sales/people/ACwBBB/", raw_json="{}")
check(lw.public_profile_url(none) is None, "no public id: no URL (the row says why; the engine is never handed a Sales Navigator link)")
with S() as s:
    d = s.get(mdb.MetroLead, L["Dan"])
    d.invite_status, d.profile_url, d.raw_json = "connected", "https://www.linkedin.com/sales/people/ACwCCC/", "{}"
    s.commit()
    rr = [x for x in lw.campaign_rows(s, s.get(mdb.MetroLiCampaign, LC)) if x["lead_id"] == d.id]
check(rr and "no public profile URL" in rr[0]["reason"], "a connected lead without a public profile URL is skipped with the reason")

# ── routes ──
from fastapi import FastAPI                     # noqa: E402
from fastapi.testclient import TestClient       # noqa: E402
from metro.router import router                 # noqa: E402
app = FastAPI()
app.include_router(router)
c = TestClient(app)
j = c.get("/metro/li/campaigns").json()
check(j["campaigns"] and j["accounts"] and any(a["role"] == "messenger" and "msgs_today" in a for a in j["accounts"]), "the wizard's campaigns and the budget per account")
check(c.post(f"/metro/li/campaigns/{LC}/launch", json={"step": "L2", "mode": "send"}).json()["started"] is False, "the launch route refuses a send without confirm")
check(c.patch(f"/metro/li/accounts/{ART}", json={"week_mode": "sideways"}).status_code == 400, "a week mode is metro or linked_helper")

print(f"\n{'ALL PASSED' if not bad else f'{bad} FAILED'}")
sys.exit(1 if bad else 0)
