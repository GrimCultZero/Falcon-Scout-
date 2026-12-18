# -*- coding: utf-8 -*-
"""Metro P11 Part A (METRO_TASK.md, 18 Dec 2026): a reply or a contact done by hand, "Exclude from sending", the person who writes
first after connecting. A SCRATCH database, SYNTHETIC leads (lead 317 is a stand-in with Michael's name), no browser, no network.

Pinned:
  * "They replied" / "I answered by hand": every channel of the company stops at once (drafts and scheduled touches cancelled, leads
    stopped, the Email Wizard and the LinkedIn Wizard both refuse them), a CRM card with the text, "Replied (by hand)" in Leads;
    "Undo" puts back exactly what changed, and is refused once something new was sent to the company after it;
  * "Exclude from sending" needs a reason; the person (every lead row with the same profile / member id / email, any campaign) is
    stopped and on the HARD suppression list; colleagues are not touched; "Include again" undoes exactly that and leaves an entry
    that was already there;
  * the LinkedIn reply check also reads connected / invited people Metro never wrote to; THEY_WROTE is a reply and marks the
    connection; a send or dry run that finds their message (REPLIED) stores it the same way; send items carry our sent steps;
  * the first real case: lead 317 is excluded once at the start, only if it is still Michael Murphy of Next Level SEM.
Run: python tests/metro/test_metro_p11.py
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


tmp = Path(tempfile.mkdtemp(prefix="metro-p11-"))
os.environ["METRO_ENV_FILE"] = str(tmp / "scratch.env")
os.environ["METRO_MAIL_LOOPS"] = "0"
eng = create_engine(f"sqlite:///{tmp / 'scratch.db'}", connect_args={"check_same_thread": False})
import db as app_db                             # noqa: E402
app_db.Base.metadata.create_all(eng)

from metro import db as mdb                    # noqa: E402
from metro import chains, crm, gate, handmark, liwizard as lw, writing  # noqa: E402
from metro.mail import sender as msend         # noqa: E402

mdb.set_engine(eng)
S = lambda: Session(mdb.get_engine())           # noqa: E731
NOW = mdb.utcnow()


def mk_chain(s, lead, status="draft"):
    steps = writing.linkedin_first_steps(email=True)
    lead.chain_json = json.dumps({"plan": {"steps": steps, "shape": "linkedin_first"}})
    for st in steps:
        s.add(mdb.MetroTouch(lead_id=lead.id, cycle=1, step=st["step"], channel=st["channel"],
                             subject=None if (st.get("reply") or st["channel"] == "linkedin") else f"{st['job']} subject",
                             body=f"Hi {lead.first_name},\n\nThe {st['job']} message for this test, long enough to match.", day=st.get("day", 0),
                             status=status, approved_at=NOW))
    lead.chain_approved_at = NOW


def mk_lead(s, camp, name, company, conn="connected", lead_id=None, profile=None, email=True):
    co = s.query(mdb.MetroCompany).filter(mdb.MetroCompany.name == company).first()
    if co is None:
        co = mdb.MetroCompany(name=company, name_key=company.lower(), domain=f"{company.split()[0].lower()}.test")
        s.add(co)
        s.flush()
    first = name.split()[0]
    l = mdb.MetroLead(id=lead_id, campaign_id=camp.id, company_id=co.id, full_name=name, first_name=first, company_name=company, status="new",
                      source_file="t.csv", created_at=NOW, current_cycle=1, invite_status=conn, account_role="primary",
                      profile_url=profile or f"https://www.linkedin.com/in/{first.lower()}-{company.split()[0].lower()}/",
                      profile_key=(profile or f"linkedin.com/in/{first.lower()}-{company.split()[0].lower()}"),
                      email=f"{first.lower()}@{co.domain}" if email else None, email_status="domain_ok" if email else None, email_type="business")
    s.add(l)
    s.flush()
    return l


with S() as s:
    camp = mdb.MetroCampaign(name="Agency 1", type="agency", status="active", brief_json="{}")
    camp2 = mdb.MetroCampaign(name="Agency 2", type="agency", status="active", brief_json="{}")
    s.add_all([camp, camp2])
    s.flush()
    ann = mk_lead(s, camp, "Ann Alpha", "Alpha Co")
    amy = mk_lead(s, camp, "Amy Alpha", "Alpha Co")                          # Ann's colleague
    bob = mk_lead(s, camp, "Bob Beta", "Beta Co")
    bob2 = mk_lead(s, camp2, "Bob Beta", "Beta Co", profile=bob.profile_url)  # the same person in another campaign
    bob2.profile_key = bob.profile_key
    cat = mk_lead(s, camp, "Cat Gamma", "Gamma Co", conn="connected")         # connected, Metro never wrote: she may write first
    dan = mk_lead(s, camp, "Dan Delta", "Delta Co", conn="invited")
    mich = mk_lead(s, camp, "Michael Murphy", "Next Level SEM", conn="none", lead_id=317, email=False)
    for l in (ann, amy, bob, bob2):
        mk_chain(s, l)
    s.commit()
    IDS = {k: v.id for k, v in dict(ann=ann, amy=amy, bob=bob, bob2=bob2, cat=cat, dan=dan, mich=mich).items()}


def touches(s, lid):
    return {t.status for t in s.query(mdb.MetroTouch).filter(mdb.MetroTouch.lead_id == lid).all()}


# ═════════════ 1. "They replied" (by hand) ═════════════
with S() as s:
    ann = s.get(mdb.MetroLead, IDS["ann"])
    try:
        handmark.mark(s, ann, kind="replied", channel="fax")
        check(False, "a channel other than LinkedIn / email is refused")
    except handmark.Refused:
        check(True, "a channel other than LinkedIn / email is refused")
    try:
        handmark.mark(s, ann, kind="replied", channel="email", at=(NOW + timedelta(days=3)).strftime("%Y-%m-%d"))
        check(False, "a date in the future is refused")
    except handmark.Refused:
        check(True, "a date in the future is refused")
    r = handmark.mark(s, ann, kind="replied", channel="linkedin", at="2026-12-17", text="Thanks Artem, send me the case studies.")
    s.commit()
    amy = s.get(mdb.MetroLead, IDS["amy"])
    check(touches(s, IDS["ann"]) == {"cancelled"} and touches(s, IDS["amy"]) == {"cancelled"} and r["stopped"]["touches_cancelled"] == 12,
          "They replied: every draft of the company (Ann's and her colleague Amy's) is cancelled")
    check(ann.stopped_reason == "replied on linkedin (by hand)" and "(a colleague" in (amy.stopped_reason or ""), "both leads are stopped")
    st = chains.chain_status(s, ann)
    check(st["state"] == "replied" and st["label"] == "Replied (by hand)", f"Leads shows 'Replied (by hand)' ({st['label']})")
    check(chains.chain_status(s, amy)["label"] == "Replied (by hand) · a colleague", "the colleague's row says so too")
    card = crm.card_for(s, ann)
    check(card is not None and card.stage == "replied" and card.channel == "linkedin" and "case studies" in card.last_snippet
          and card.last_reply_at.date().isoformat() == "2026-12-17", "a CRM card with the text and the date picked")
    conv = crm.conversation(s, card)
    check(any(c["who"] == "them" and c["by_hand"] for c in conv), "the CRM conversation shows the reply, marked as entered by hand")
    check(msend.company_replied(s, amy) and lw._replied(s, amy), "the Email Wizard and the LinkedIn Wizard both see the company replied")
    v = handmark.view(s, ann)
    check(v["hand"]["kind"] == "replied" and v["hand"]["can_undo"], "the panel shows the mark with Undo")
    check(handmark.view(s, amy)["hand"]["can_undo"], "the colleague's panel shows it too (one company)")

# Undo
with S() as s:
    ann = s.get(mdb.MetroLead, IDS["ann"])
    u = handmark.undo(s, ann)
    s.commit()
    amy = s.get(mdb.MetroLead, IDS["amy"])
    check(touches(s, IDS["ann"]) == {"draft"} and touches(s, IDS["amy"]) == {"draft"} and u["touches_back"] == 12,
          "Undo: every touch back as it was")
    check(ann.stopped_reason is None and amy.stopped_reason is None and crm.card_for(s, ann) is None and u["card"] == "removed",
          "Undo: the leads run again, the card it made is gone")
    check(not msend.company_replied(s, ann) and handmark.view(s, ann)["hand"] is None, "Undo: no reply left")

# Undo is refused once something new was sent to the company
with S() as s:
    ann = s.get(mdb.MetroLead, IDS["ann"])
    handmark.mark(s, ann, kind="answered", channel="email", text="Sent him our two case studies by hand.")
    s.commit()
    r_ = handmark.hand_event(s, ann)
    check(r_.kind == "hand_contact" and msend.company_replied(s, ann) and chains.chain_status(s, ann)["label"] == "Answered by hand",
          "I answered by hand: stops the company too, Leads says 'Answered by hand'")
    conv = crm.conversation(s, crm.card_for(s, ann))
    check(any(c["who"] == "us" and c["kind"] == "hand_contact" and "case studies" in c["text"] for c in conv),
          "the CRM conversation shows our answer as ours")
    t = s.query(mdb.MetroTouch).filter(mdb.MetroTouch.lead_id == IDS["amy"]).first()
    t.status, t.sent_at = "sent", r_.created_at + timedelta(minutes=5)
    s.commit()
    check(not handmark.view(s, ann)["hand"]["can_undo"], "after a new send to the company, Undo is not offered")
    try:
        handmark.undo(s, ann)
        check(False, "Undo after a send is refused")
    except handmark.Refused as e:
        check("sent to the company" in str(e), f"Undo after a send is refused ({e})")

# ═════════════ 2. Exclude from sending ═════════════
with S() as s:
    bob = s.get(mdb.MetroLead, IDS["bob"])
    try:
        handmark.exclude(s, bob, reason="")
        check(False, "a reason is required")
    except handmark.Refused:
        check(True, "a reason is required")
    s.add(mdb.MetroSuppression(kind="email", value=bob.email, scope="address", reason="opt-out (email)", source="metro email opt-out", strength="hard"))
    s.commit()
    r = handmark.exclude(s, bob, reason="asked not to", note="said so on a call")
    s.commit()
    bob2 = s.get(mdb.MetroLead, IDS["bob2"])
    check(set(r["leads"]) == {IDS["bob"], IDS["bob2"]} and bob2.stopped_reason == bob.stopped_reason == "excluded: asked not to (said so on a call)",
          "Exclude: the person is stopped in EVERY campaign (same profile)")
    check(touches(s, IDS["bob"]) == {"cancelled"} and touches(s, IDS["bob2"]) == {"cancelled"}, "their unsent touches are cancelled")
    sup = {(x.kind, x.source) for x in s.query(mdb.MetroSuppression).all()}
    check(("profile_url", handmark.EXCLUDE_SOURCE) in sup and ("email", "metro email opt-out") in sup and ("email", handmark.EXCLUDE_SOURCE) not in sup,
          "the person is on the HARD suppression list; an entry that was already there is left as it is")
    check(chains.chain_status(s, bob)["label"] == "Excluded from sending: asked not to (said so on a call)", "Leads says why")
    rows_ = lw.lead_rows(s, bob, gate.today())
    check(rows_ and all(r_["status"] not in ("due", "waiting") for r_ in rows_),
          f"the LinkedIn Wizard refuses an excluded lead ({rows_[0]['status'] if rows_ else None})")
    try:
        handmark.exclude(s, bob, reason="other")
        check(False, "excluding twice is refused")
    except handmark.Refused:
        check(True, "excluding twice is refused")
    inc = handmark.include(s, bob)
    s.commit()
    bob2 = s.get(mdb.MetroLead, IDS["bob2"])
    sup = {(x.kind, x.source) for x in s.query(mdb.MetroSuppression).all()}
    check(bob.stopped_reason is None and bob2.stopped_reason is None and touches(s, IDS["bob"]) == {"draft"} and inc["touches_back"] == 12,
          "Include again: both rows run again, their touches back")
    check(("profile_url", handmark.EXCLUDE_SOURCE) not in sup and ("email", "metro email opt-out") in sup,
          "Include again removes only the entries Exclude added (the opt-out stays)")
    check(handmark.view(s, bob)["excluded"] is None, "the panel shows Exclude again")

# ═════════════ 3. They write first after connecting (Michael's case) ═════════════
with S() as s:
    artem = gate.register_account(s, account_ref="linkedin.com/in/artem-y", label="Artem Yatsuk")
    gate.update_account(s, artem.id, role="messenger")
    lc = mdb.MetroLiCampaign(campaign_id=IDS and s.get(mdb.MetroLead, IDS["cat"]).campaign_id, name="LI 1", sender_id=artem.id,
                             lead_ids_json=json.dumps([IDS["ann"], IDS["amy"]]))
    s.add(lc)
    s.commit()
    items = lw.reply_check_items(s, lc)
    names = [i["name"] for i in items]
    check("Cat Gamma" in names and "Dan Delta" in names and names.index("Cat Gamma") < names.index("Dan Delta"),
          f"the reply check also reads connected / invited people Metro never wrote to, connected first ({names})")
    check("Ann Alpha" not in names and "Bob Beta" in names, "a stopped lead is never read; an included one is")
    b = lw.reply_check(s, lc.id)
    nb = lw.next_batch(s, artem.id)
    it = next(x for x in nb["batch"]["items"] if x["name"] == "Cat Gamma")
    rep = lw.report(s, artem.id, {"run": {"runId": nb["batch"]["run_id"], "status": "done", "items": [
        {"id": it["id"], "status": "THEY_WROTE", "detail": "They wrote, and you have not messaged them in this thread.",
         "reply": "Thanks for connecting, Cat here - happy to stay in touch.", "replyTime": "Dec 18"}]}})
    cat = s.get(mdb.MetroLead, IDS["cat"])
    check(rep["replies"] == 1 and cat.stopped_reason == "replied by linkedin" and crm.card_for(s, cat) is not None,
          "THEY_WROTE (she wrote first) is a reply: stopped, a CRM card")
    dan = s.get(mdb.MetroLead, IDS["dan"])
    dan.invite_status = "invited"
    s.commit()

# a send / dry run that finds their message (REPLIED) stores it; send items carry our sent steps
with S() as s:
    bob = s.get(mdb.MetroLead, IDS["bob"])
    l1 = s.query(mdb.MetroTouch).filter(mdb.MetroTouch.lead_id == IDS["bob"], mdb.MetroTouch.step == 1).first()
    l1.status, l1.sent_at = "sent", NOW - timedelta(days=5)
    s.commit()
    check(lw.our_steps(s, IDS["bob"]) == [l1.body], "our_steps: the texts of the LinkedIn steps already sent")
    lc2 = mdb.MetroLiCampaign(campaign_id=bob.campaign_id, name="LI 2", sender_id=s.query(mdb.MetroSender).first().id,
                              lead_ids_json=json.dumps([IDS["bob"]]))
    s.add(lc2)
    s.commit()
    rows = [r for r in lw.campaign_rows(s, lc2) if r["status"] == "due"]
    label = rows[0]["label"] if rows else None
    if label:
        b = lw.launch(s, lc2.id, step_label=label, mode="dry", confirm=False)
        nb = lw.next_batch(s, b.sender_id)
        it = nb["batch"]["items"][0]
        check(it.get("ours") == [l1.body] and it.get("metro") is True, f"the {label} item carries our sent L1 and the metro flag")
        rep = lw.report(s, b.sender_id, {"run": {"runId": nb["batch"]["run_id"], "status": "done", "items": [
            {"id": it["id"], "status": "REPLIED", "detail": "They answered after our step", "reply": "Not now, thanks.", "replyTime": "Dec 16"}]}})
        bob = s.get(mdb.MetroLead, IDS["bob"])
        check(rep["replies"] == 1 and (bob.stopped_reason or "").startswith("replied by linkedin") and touches(s, IDS["bob"]) == {"sent", "cancelled"},
              "a dry run that finds their answer (REPLIED) stores it: Bob's company stops")
    else:
        check(False, "a LinkedIn step of Bob's is due for the dry run")

# ═════════════ 4. Lead 317, once at the start ═════════════
with S() as s:
    mdb.put_setting(s, "p11_seed_version", 0)
    s.commit()
r = mdb.p11_seed(mdb.get_engine())
with S() as s:
    m = s.get(mdb.MetroLead, 317)
    ex = handmark.exclusion(m)
    check(r is not None and ex["reason"] == "replied" and ex["note"] == "wrote first after connecting, 18 Dec" and m.invite_status == "connected",
          "lead 317 (Michael Murphy, Next Level SEM): excluded, reason 'replied: wrote first after connecting, 18 Dec', connected")
    check(chains.chain_status(s, m)["label"] == "Excluded from sending: replied (wrote first after connecting, 18 Dec)", "Leads says so")
check(mdb.p11_seed(mdb.get_engine()) is None, "the seed runs once")
with S() as s:
    other = mdb.MetroLead(full_name="Someone Else", company_name="Other", status="new", source_file="t.csv", current_cycle=1)
    check(handmark.apply_michael(s) is None, "a lead 317 that is no longer Michael (or already excluded) is left alone")

# ═════════════ 5. the routes and the panel ═════════════
src = (ROOT / "api" / "metro" / "routes_p11.py").read_text(encoding="utf-8")
check(all(x in src for x in ('"/leads/{lead_id}/hand"', '"/leads/{lead_id}/hand/undo"', '"/leads/{lead_id}/exclude"', '"/leads/{lead_id}/include"')),
      "routes: hand, hand/undo, exclude, include")
check("_p11" in (ROOT / "api" / "metro" / "router.py").read_text(encoding="utf-8") and '"hand": _hand_view(s, l)' in
      (ROOT / "api" / "metro" / "routes_p3.py").read_text(encoding="utf-8"), "mounted; the panel carries the hand view")

print(f"\n{'ALL PASSED' if not bad else f'{bad} FAILED'}")
sys.exit(1 if bad else 0)
