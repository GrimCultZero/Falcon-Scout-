# -*- coding: utf-8 -*-
"""Metro P6 Part E (METRO_TASK.md): the CRM and the reminders. A SCRATCH database, SYNTHETIC people; no network, no model, no SMTP
(the transport is a recorder).

Pinned:
  * a real reply makes ONE card per company (or moves its Prospect card to Replied); the temperature is suggested, set by Oleh,
    and a later reply never overwrites his temperature, next step or notes; an auto-reply makes no card; an opt-out never gets a
    card and archives the one the company had;
  * Prospect cards: the top 15% of each campaign by fit, only with 2+ usable hooks, never a second card for a company, never a
    suppressed lead; idempotent;
  * the 12-month archive (hidden, never deleted; a new reply brings it back);
  * the card: the conversation (what we sent, what they wrote), next step with a due day, notes; bad values refused;
  * the reminders: the due list, the CRM dot (unseen replies), new replies for the desktop alert, and the daily reminder email to
    Oleh's own address (off by default, no mailbox = off, TEST MODE rules, once a day, after the hour, only when something is due);
  * the UI helpers (pop-up rules copied from DevScout's dueModal.js) and the wiring.
Run: python tests/metro/test_metro_p6e.py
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


tmp = Path(tempfile.mkdtemp(prefix="metro-p6e-"))
os.environ["METRO_ENV_FILE"] = str(tmp / "scratch.env")
eng = create_engine(f"sqlite:///{tmp / 'scratch.db'}", connect_args={"check_same_thread": False})
import db as app_db                             # noqa: E402
app_db.Base.metadata.create_all(eng)

from metro import db as mdb                    # noqa: E402
from metro import crm                          # noqa: E402
from metro.gate import today as kyiv_today     # noqa: E402
from metro.mail import mailboxes               # noqa: E402
from metro.mail import sweep                   # noqa: E402
from metro.mail import transport as tr         # noqa: E402

mdb.set_engine(eng)
mdb.init_db(eng)
from metro.router import router                # noqa: E402
app = FastAPI()
app.include_router(router)
client = TestClient(app)
S = lambda: Session(mdb.get_engine())           # noqa: E731
NOW = datetime.utcnow()
TODAY = kyiv_today()
FACTS = [("Most of their client logos are home services: roofers, plumbers and HVAC companies.", "clients_niche", "website.client_logos"),
         ("They publish a case study for a regional roofing company.", "case_study", "website.case_studies"),
         ("They carry the HubSpot Solutions Partner badge.", "partner_badge", "website.partners")]

with S() as s:
    camp = mdb.MetroCampaign(name="Agency E", type="agency", status="active", brief_json="{}")
    s.add(camp)
    s.flush()
    CID = camp.id
    L = {}
    for i in range(20):                                       # fits 95, 90, ... 0: the top 15% = 3 leads
        co = mdb.MetroCompany(name=f"Co{i}", domain=f"co{i}.example")
        s.add(co)
        s.flush()
        l = mdb.MetroLead(campaign_id=CID, company_id=co.id, full_name=f"Person {i}", first_name=f"P{i}", company_name=f"Co{i}",
                          status="new", fit_score=95 - 5 * i, email=f"p{i}@co{i}.example", invite_status="connected")
        s.add(l)
        s.flush()
        L[i] = l.id
        n = 2 if i in (0, 2, 5) else 1 if i == 1 else 0          # Person 1 (top 3) has only 1 hook
        for fact, kind, path in FACTS[:n]:
            s.add(mdb.MetroHook(company_id=co.id, fact=fact, kind=kind, source_field=path, seen_at=NOW, scope="company", campaign_id=CID,
                                evidence_json=json.dumps([{"id": "E1", "path": path, "value": "x", "at": "2026-12-01"}])))
    # a colleague of Person 0 at the same company
    c0 = s.get(mdb.MetroLead, L[0]).company_id
    col = mdb.MetroLead(campaign_id=CID, company_id=c0, full_name="Colleague Zero", first_name="Cz", company_name="Co0", status="new",
                        fit_score=10, email="cz@co0.example")
    s.add(col)
    s.flush()
    COL = col.id
    s.commit()

# ═════════════ Prospect cards ═════════════
with S() as s:
    camp = s.get(mdb.MetroCampaign, CID)
    ids = crm.prospect_ids(s, camp)
    check(ids == [L[0], L[2]], f"top 15% of 21 scored = 4 leads (Person 0-2 and the colleague? no: fits 95, 90, 85, 80); only those with 2+ hooks ({ids})")
    r = crm.sync(s)
    s.commit()
    check(r["prospects_added"] == 2, "sync makes the 2 Prospect cards")
    check(crm.sync(s)["prospects_added"] == 0, "a second sync makes none (idempotent)")
    cards = s.query(mdb.MetroCrmCard).all()
    check(all(c.stage == "prospect" and c.campaign_id == CID for c in cards), "they are Prospect cards of that campaign")

# two syncs at once (two tabs, a double effect) never race on the same card (found on the copy: UNIQUE lead_id)
import threading                                # noqa: E402
with S() as s:
    s.query(mdb.MetroCrmCard).delete()
    s.commit()
codes = []
ths = [threading.Thread(target=lambda: codes.append(client.post("/metro/crm/sync").status_code)) for _ in range(4)]
[t.start() for t in ths]
[t.join() for t in ths]
with S() as s:
    check(codes == [200] * 4 and s.query(mdb.MetroCrmCard).count() == 2, f"4 syncs at once: all answer, still 2 cards ({codes})")

# ═════════════ a reply ═════════════
with S() as s:
    col = s.get(mdb.MetroLead, COL)
    did = sweep.record_inbound(s, col, channel="email", kind="reply", message_id="<r1@x>", snippet="Interested. Can we do a call on Tuesday?",
                               tag="interested", received_at=NOW)
    s.commit()
    cards = s.query(mdb.MetroCrmCard).filter(mdb.MetroCrmCard.company_id == col.company_id).all()
    check(did.get("crm_card") and len(cards) == 1, "a colleague's reply moves the company's Prospect card (one card per company)")
    c = cards[0]
    check(c.stage == "replied" and c.lead_id == COL and c.temperature_suggested == "hot" and c.temperature is None,
          "it is Replied, the person is the one who replied, hot is SUGGESTED (a call), nothing set by itself")
    CARD = c.id
r = client.patch(f"/metro/crm/cards/{CARD}", json={"accept_suggested": True, "next_step": "Call on Tuesday", "next_due": TODAY, "note": "Asked for a call"})
check(r.status_code == 200 and r.json()["temperature"] == "hot" and r.json()["notes"] == 1, "Oleh accepts the suggestion, sets the next step and a note")
check(client.patch(f"/metro/crm/cards/{CARD}", json={"temperature": "boiling"}).status_code == 400, "a bad temperature is refused")
check(client.patch(f"/metro/crm/cards/{CARD}", json={"next_due": "2026-13-45"}).status_code == 400, "a bad day is refused")
with S() as s:
    col = s.get(mdb.MetroLead, COL)
    sweep.record_inbound(s, col, channel="linkedin", kind="reply", message_id="li-2", snippet="Actually not now.", tag="follow_up_later",   # P11 Part B: a soft no (a "no" makes no card, DevScout 39)
                         received_at=NOW + timedelta(minutes=5))
    s.commit()
    c = s.get(mdb.MetroCrmCard, CARD)
    check(c.temperature == "hot" and c.next_step == "Call on Tuesday" and len(json.loads(c.notes_json)) == 1 and c.temperature_suggested == "cold",
          "a later reply never overwrites Oleh's temperature, next step or notes (only the suggestion moves)")
    sweep.record_inbound(s, col, channel="linkedin", kind="reply", message_id="li-3", snippet="We already work with an agency.", tag="not_interested",
                         received_at=NOW + timedelta(minutes=6))
    s.commit()
    c = s.get(mdb.MetroCrmCard, CARD)
    check(c.no_answer_at is not None and not c.archived and c.temperature == "hot", "P11 Part B: a later no on a card Oleh touched asks Archive / Keep, nothing else moves")
    # an auto-reply: no card
    l5 = s.get(mdb.MetroLead, L[5])
    sweep.record_inbound(s, l5, channel="email", kind="auto_reply", message_id="<a1@x>", snippet="Out of office", received_at=NOW)
    s.commit()
    check(s.query(mdb.MetroCrmCard).filter(mdb.MetroCrmCard.lead_id == L[5]).first() is None, "an auto-reply makes no card")
    # an opt-out: no card; the Prospect card of Person 2 is archived
    l2 = s.get(mdb.MetroLead, L[2])
    did = sweep.record_inbound(s, l2, channel="email", kind="opt_out", message_id="<o1@x>", snippet="Remove me", received_at=NOW)
    s.commit()
    c2 = s.query(mdb.MetroCrmCard).filter(mdb.MetroCrmCard.lead_id == L[2]).first()
    check(did.get("crm_card_archived") and c2.archived and c2.archived_reason == "opted out" and c2.stage == "prospect",
          "an opt-out gets no card and archives the Prospect card (kept, never deleted)")
    l7 = s.get(mdb.MetroLead, L[7])
    sweep.record_inbound(s, l7, channel="email", kind="opt_out", message_id="<o2@x>", snippet="Unsubscribe", received_at=NOW)
    s.commit()
    check(s.query(mdb.MetroCrmCard).filter(mdb.MetroCrmCard.lead_id == L[7]).first() is None, "an opt-out without a card: still no card")
    check(crm.sync(s)["prospects_added"] == 0, "an archived card's company never gets a new Prospect card")

# ═════════════ the 12-month archive ═════════════
with S() as s:
    l9 = s.get(mdb.MetroLead, L[9])
    sweep.record_inbound(s, l9, channel="email", kind="reply", message_id="<old@x>", snippet="Thanks, maybe later", tag="unclear",
                         received_at=NOW - timedelta(days=400))
    s.commit()
    r = crm.sync(s)
    s.commit()
    c9 = s.query(mdb.MetroCrmCard).filter(mdb.MetroCrmCard.lead_id == L[9]).first()
    check(r["archived"] == 1 and c9.archived and c9.archived_reason == "no reply for 12 months", "no reply for 12 months: archived")
    sweep.record_inbound(s, l9, channel="email", kind="reply", message_id="<new@x>", snippet="Hi again, now we are ready", tag="interested",
                         received_at=NOW)
    s.commit()
    c9 = s.get(mdb.MetroCrmCard, c9.id)
    check(not c9.archived and c9.archived_reason is None, "a new reply brings the card back")

# ═════════════ the list, the card, the conversation ═════════════
with S() as s:
    t = mdb.MetroTouch(lead_id=COL, cycle=1, step=1, channel="email", subject="Your roofing clients", body="Hi Cz,\n\nWe noticed ...",
                       status="sent", sent_at=NOW - timedelta(days=2))
    s.add(t)
    s.commit()
lst = client.get("/metro/crm/cards").json()
check(lst["counts"] == {"replied": 2, "prospect": 0, "archived": 1} and [c["person"] for c in lst["cards"]][:1] == ["Colleague Zero"],
      f"the Replied view and the counts ({lst['counts']})")
check(client.get("/metro/crm/cards?view=archived").json()["cards"][0]["archived_reason"] == "opted out", "the Archived view")
d = client.get(f"/metro/crm/cards/{CARD}").json()
conv = d["conversation"]
check([m["who"] for m in conv] == ["us", "them", "them", "them"] and conv[0]["subject"] == "Your roofing clients" and d["line"] == "agency",
      "the card: our email first, then their replies (both channels; P11 Part B: the later no too), the line")
check(d["unseen"] is True, "a reply not opened yet is unseen (the CRM dot)")

# ═════════════ the reminders ═════════════
due = client.get("/metro/crm/due").json()
check(len(due["next_steps"]) == 1 and due["next_steps"][0]["next_step"] == "Call on Tuesday" and due["unseen_replies"] == 2 and due["total"] == 1,
      f"due today: the next step; 2 replies not opened (they light the dot, not the pop-up) ({due['total']})")
client.post(f"/metro/crm/cards/{CARD}/seen")
check(client.get("/metro/crm/due").json()["unseen_replies"] == 1, "opening the card clears its dot")
nr = client.get("/metro/crm/replies/new?after=0").json()
check(nr["last_id"] > 0 and nr["replies"] == [], "the page's first look only learns the newest reply id (no alert for old replies)")
nr2 = client.get(f"/metro/crm/replies/new?after={nr['last_id'] - 3}").json()
check([x["channel"] for x in nr2["replies"]] and all(x.get("person") for x in nr2["replies"]), "newer real replies come back for the alert")

SENT = []


class Recorder:
    def __init__(self, cfg, password):
        self.cfg = cfg

    def send(self, msg, from_addr, to_addr):
        SENT.append({"to": to_addr, "subject": msg["Subject"], "body": msg.get_body(("plain",)).get_content()})
        return "250 OK"


tr.FACTORY = Recorder
with S() as s:
    check(crm.send_reminder(s)["reason"] == "the daily reminder is off", "the daily reminder is OFF by default")
    check(crm.send_reminder(s, force=True)["reason"].startswith("no mailbox yet"), "no mailbox: nothing goes (off until a mailbox exists)")
    m = mailboxes.save(s, None, {"label": "Box", "address": "artem@itforce.test", "smtp_host": "smtp.example", "test_addresses": ["oleh@itforce.test"]})
    s.commit()
v = client.put("/metro/crm/reminder", json={"on": True, "to": "someone@else.test", "hour": 9}).json()
check(v["on"] and v["test_mode"] and v["default_to"] == "oleh@itforce.test", "the reminder settings: on, test mode on, Oleh's test address offered")
with S() as s:
    r = crm.send_reminder(s)
    check(not r["sent"] and "TEST MODE" in r["reason"] and not SENT, "TEST MODE: an address that is not a test address is refused")
client.put("/metro/crm/reminder", json={"to": ""})
kyiv_morning = datetime.strptime(TODAY + " 05:00", "%Y-%m-%d %H:%M")      # 07:00 Kyiv (winter): before the 9:00 hour
kyiv_late = datetime.strptime(TODAY + " 08:30", "%Y-%m-%d %H:%M")         # 10:30 Kyiv
mdb_eng = mdb.get_engine()
check(crm.reminder_tick(kyiv_morning) is None and not SENT, "before the hour Oleh picked: nothing")
weekend = crm.is_weekend(TODAY)
r = crm.reminder_tick(kyiv_late)
if weekend:
    check(r is not None and not SENT, "a weekend with nothing dated on it: no reminder")
else:
    check(r and r["sent"] and len(SENT) == 1 and SENT[0]["to"] == "oleh@itforce.test" and "next step due" in SENT[0]["subject"]
          and "Call on Tuesday" in SENT[0]["body"], f"after the hour: ONE reminder to Oleh's own test address ({r})")
check(crm.reminder_tick(kyiv_late + timedelta(hours=1)) is None and len(SENT) <= 1, "once a day only")
with S() as s:
    lg = s.query(mdb.MetroSendLog).filter(mdb.MetroSendLog.idempotency_key.like("reminder:%")).all()
    check(len(lg) == (0 if weekend else 1) and all(x.lead_id is None and x.test_mode for x in lg), "logged in the send log (no lead, test mode)")
    check(not crm.should_send_reminder({"total": 0}, "2026-12-02", None), "nothing due: no reminder")
    check(not crm.should_send_reminder({"total": 2, "weekend_dated": False}, "2026-12-05", None), "a Saturday without a dated item: no reminder")
    check(crm.should_send_reminder({"total": 2, "weekend_dated": True}, "2026-12-05", None), "a Saturday with a next step dated that day: yes")
r = client.post("/metro/crm/reminder/send-now").json()
check(r["sent"] and SENT[-1]["to"] == "oleh@itforce.test", "Send a test reminder now: goes at once to the test address")


class Broken(Recorder):
    def send(self, msg, from_addr, to_addr):
        raise tr.NotSent("could not log in to the SMTP server (refused)")


tr.FACTORY = Broken
r = client.post("/metro/crm/reminder/send-now").json()
check(not r["sent"] and "failed" in r["reason"] and client.get("/metro/crm/reminder").json()["last_error"], f"a failed send is reported, never raised ({r})")
tr.FACTORY = tr.Transport

# ═════════════ the UI (node + source) ═════════════
js = r"""
import('./frontend/src/metro/lib/crm.js').then((m) => {
  const due = { today: '2026-12-02', total: 3, emails: 2, waves: 1, unseen_replies: 1, next_steps: [], weekend_dated: false }
  const out = {
    chipOwn: m.tempChip({ temperature: 'warm', suggested: 'hot', stage: 'replied' }),
    chipSug: m.tempChip({ suggested: 'hot', stage: 'replied' }),
    chipNone: m.tempChip({ stage: 'prospect', suggested: 'cold' }),
    tabs: m.viewTabs({ replied: 2, prospect: 5, archived: 1 }).map((t) => t.text),
    nextLate: m.nextLine({ next_step: 'Call', next_due: '2026-12-01' }, '2026-12-02'),
    nextToday: m.nextLine({ next_step: 'Call', next_due: '2026-12-02' }, '2026-12-02'),
    show: m.shouldShowDue({ due, today: '2026-12-02', now: 1000, state: {} }),
    dismissed: m.shouldShowDue({ due, today: '2026-12-02', now: 1000, state: m.afterDismissToday({}, '2026-12-02') }),
    nextDay: m.shouldShowDue({ due: { ...due, today: '2026-12-03' }, today: '2026-12-03', now: 1000, state: m.afterDismissToday({}, '2026-12-02') }),
    later: m.shouldShowDue({ due, today: '2026-12-02', now: 1000 + 3600_000, state: m.afterRemindLater({}, 1000) }),
    laterOver: m.shouldShowDue({ due, today: '2026-12-02', now: 1000 + 3 * 3600_000, state: m.afterRemindLater({}, 1000) }),
    saturday: m.shouldShowDue({ due, today: '2026-12-05', now: 1000, state: {} }),
    nothing: m.shouldShowDue({ due: { ...due, total: 0 }, today: '2026-12-02', now: 1000, state: {} }),
    lines: m.dueLines(due).map((l) => [l.key, l.tab]),
    one: m.replyAlert([{ person: 'Ann', company: 'Alpha', channel: 'email' }]),
    many: m.replyAlert([{ person: 'Ann', channel: 'email' }, { person: 'Bob', company: 'Bravo', channel: 'linkedin' }]),
    remOff: m.reminderLine({ mailbox: null }),
    remTest: m.reminderLine({ mailbox: 'Box', on: true, to: 'x@y.test', test_mode: true, test_addresses: ['o@y.test'], hour: 9 }),
    remOn: m.reminderLine({ mailbox: 'Box', on: true, to: '', default_to: 'o@y.test', test_mode: true, test_addresses: ['o@y.test'], hour: 9 }),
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
check(u.get("chipOwn", {}).get("text") == "● Warm" and u.get("chipSug", {}).get("suggested") and u.get("chipNone") is None,
      "temperature chip: Oleh's own wins, else 'suggested' (a symbol and a word, not colour alone); none on a Prospect")
check(u.get("tabs") == ["Replied (2)", "Prospects (5)", "Archived (1)"], "the three views with their counts")
check("overdue since 2026-12-01" in u.get("nextLate", "") and u.get("nextToday", "").endswith("due today"), "the next step line")
check(u.get("show") and not u.get("dismissed") and u.get("nextDay") and not u.get("later") and u.get("laterOver") and not u.get("saturday") and not u.get("nothing"),
      "the due pop-up: dismiss for today (back tomorrow), remind later (2 hours), no weekend without a dated item, nothing due = none")
check(u.get("lines") == [["emails", "email"], ["waves", "leads"], ["replies", "crm"]], "each pop-up line opens its tab")
check(u.get("one", {}).get("title") == "New reply from Ann (Alpha)" and u.get("many", {}).get("title") == "2 new replies",
      "one desktop alert per check, several replies in one")
check("until a mailbox exists" in u.get("remOff", "") and "TEST MODE" in u.get("remTest", "") and "to o@y.test" in u.get("remOn", ""),
      "the reminder line says why it would not go")
read = lambda *p: (ROOT / Path(*p)).read_text(encoding="utf-8")  # noqa: E731
app_, tab, modal = read("frontend/src/metro/MetroApp.jsx"), read("frontend/src/metro/components/CrmTab.jsx"), read("frontend/src/metro/components/DueModal.jsx")
check("<CrmTab" in app_ and "<DueModal" in app_ and "crm-dot" in app_ and "useCrmWatch" in app_, "MetroApp: the CRM tab, the pop-up, the dot")
check("desktopNotify(" in modal and "replies/new" in modal and "/crm/sync" in tab, "the alert polls new replies; the CRM tab syncs on open")
check("crm.reminder_tick()" in read("api/metro/mail/schedule.py"), "the mail loop ticks the daily reminder")
new_ui = tab + modal + read("frontend/src/metro/lib/crm.js")
check(not any(x in new_ui.lower() for x in ("#ff0000", "'red'", "#e53935", "#d32f2f")), "no red in the CRM screens")

print(f"\n{'ALL PASS' if not bad else f'{bad} FAILED'}")
sys.exit(1 if bad else 0)
