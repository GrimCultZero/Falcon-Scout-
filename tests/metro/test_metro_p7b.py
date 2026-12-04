# -*- coding: utf-8 -*-
"""Metro P7 Part B (METRO_TASK.md, 4 Dec 2026): the pre-campaign spam test (METRO_PLAN Phase 4 item 6).

A SCRATCH database, SYNTHETIC leads, the LOCAL FAKE SMTP server (tests/metro/fake_mailserver.py, 127.0.0.1 only), a fake IMAP
lookup for the check mailbox and a fake DNS lookup: nothing reaches a real address, no network, no model.

Pinned:
  * without a valid pass the campaign never sends: the preflight line is bad (the Send button is disabled), sender.run refuses,
    schedule.create refuses, schedule.tick skips (the run is never called);
  * the test email is a real E1 rendered exactly as it goes (subject, signature, case hyperlink), sent through sender.run to the
    check addresses only (TEST MODE lets them through), logged in the send log as a spam test, counted toward the daily cap;
  * every verdict: Inbox = pass; Promotions = warning until confirmed; Spam = refuse; Not arrived (only after 30 minutes) = refuse;
    an SPF / DKIM / DMARC fail = refuse; not sent at all (daily cap) = refuse;
  * the check mailbox over IMAP: the folder by Message-ID, Authentication-Results read, Gmail's INBOX = "Inbox, check by hand",
    not found after 30 minutes = Not arrived, a hand answer kept;
  * the pass lasts 7 days; a mailbox change (settings or another mailbox) and an E1 shape change need a new test;
  * the free checks: DNS SPF / DMARC with a fake lookup (present / missing / failed, nslookup output parsed), links, attachment,
    image-only body, ALL CAPS subject, the spam-trigger list (one file);
  * a check mailbox never sends and is not a campaign mailbox; the routes; the UI helpers (node) and the wiring.
Run: python tests/metro/test_metro_p7b.py
"""
import email
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import timedelta
from email import policy
from email.message import EmailMessage
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "api"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from sqlalchemy import create_engine           # noqa: E402
from sqlalchemy.orm import Session             # noqa: E402

bad = 0


def check(ok, msg):
    global bad
    if not ok:
        bad += 1
    print(("PASS" if ok else "FAIL") + "  " + msg)


tmp = Path(tempfile.mkdtemp(prefix="metro-p7b-"))
os.environ["METRO_ENV_FILE"] = str(tmp / "scratch.env")
os.environ["METRO_MAIL_LOOPS"] = "0"
eng = create_engine(f"sqlite:///{tmp / 'scratch.db'}", connect_args={"check_same_thread": False})
import db as app_db                             # noqa: E402
app_db.Base.metadata.create_all(eng)

import fake_mailserver as fake                  # noqa: E402
from metro import db as mdb                    # noqa: E402
from metro import writing                      # noqa: E402
from metro.mail import mailboxes, schedule, sender, spamtest  # noqa: E402
from metro.mail import transport as tr          # noqa: E402

mdb.set_engine(eng)
mdb.init_db(eng)
S = lambda: Session(mdb.get_engine())           # noqa: E731
NOW = mdb.utcnow()
ST, CFG = fake.start()
CASE_URL = "https://itforce.ua/en/cases/fridge-ppc/"
GMAIL, OUTLOOK = "oleh.check@gmail.test", "oleh.check@outlook.test"

DNS = {"itforce.test": ["v=spf1 include:_spf.hosting.test ~all"], "_dmarc.itforce.test": ["v=DMARC1; p=none; rua=mailto:d@itforce.test"]}
spamtest.LOOKUP = lambda name: DNS.get(name, [])       # never the network in tests

# ═════════════ synthetic campaign: 3 leads with approved waves, E1 of Ann carries the case ═════════════
with S() as s:
    camp = mdb.MetroCampaign(name="Direct P7b", type="direct", status="active", brief_json="{}")
    s.add(camp)
    s.flush()
    s.add(mdb.MetroCaseLink(id=30, url=CASE_URL, title="Google Ads for a Household Refrigerator Repair Service"))
    leads = {}
    for name in ("Ann Alpha", "Bob Beta", "Cat Gamma"):
        first, last = name.split()
        co = mdb.MetroCompany(name=f"{last} Co", name_key=f"{last.lower()} co", domain=f"{last.lower()}.test")
        s.add(co)
        s.flush()
        l = mdb.MetroLead(campaign_id=camp.id, company_id=co.id, full_name=name, first_name=first, last_name=last, company_name=co.name,
                          status="new", source_file="t.csv", created_at=NOW, current_cycle=1, email=f"{first.lower()}@{co.domain}",
                          email_status="domain_ok", email_type="business", account_role="primary")
        s.add(l)
        s.flush()
        steps = writing.email_wave_steps()
        l.chain_json = json.dumps({"plan": {"steps": steps, "shape": "wave"}})
        for st in steps:
            subj = None if st.get("reply") else f"{st['job'].title()} for {co.name}"
            body = f"Hi {first},\n\nThis is the {st['job']} message.\n\nWould that help?\n\nArtem"
            t = mdb.MetroTouch(lead_id=l.id, cycle=1, step=st["step"], channel="email", subject=subj, body=body, day=st.get("day", 0),
                               status="draft", approved_at=NOW)
            if name == "Ann Alpha" and st["step"] == 1:
                t.case_link_id = 30
                t.body = body + "\n\nGoogle Ads for a Household Refrigerator Repair Service: " + CASE_URL
            s.add(t)
        l.chain_approved_at = NOW
        leads[first] = l.id
    m = mailboxes.save(s, None, {**CFG, "test_addresses": ["oleh.test@itforce.test"], "signature": "Artem Yatsuk\nIT Force",
                                 "from_name": "Artem Yatsuk"})
    s.flush()
    MB = m.id
    mc = mdb.MetroMailCampaign(campaign_id=camp.id, name="P7b email", sender_id=MB, lead_ids_json=json.dumps(list(leads.values())), max_per_run=10)
    s.add(mc)
    s.commit()
    CAMP, MC = camp.id, mc.id
mailboxes.set_password(MB, ST.password)
ANN_E1 = None
with S() as s:
    ANN_E1 = s.query(mdb.MetroTouch).filter_by(lead_id=leads["Ann"], step=1).first().id


def gate(now=None):
    with S() as s:
        return spamtest.gate(s, s.get(mdb.MetroMailCampaign, MC), now)


def new_test(touch_id=None, **kw):
    with S() as s:
        st = spamtest.begin(s, MC, touch_id)
        tid = st.id
    return spamtest.carry_out(tid, lookup=lambda n: DNS.get(n, []), sleep=lambda x: None, gap=lambda: 0, **kw)


def landed(tid, to, folder, now=None):
    with S() as s:
        return spamtest.view(spamtest.report(s, tid, to, folder, now))


# ═════════════ no pass = no send (button, run, schedule) ═════════════
g = gate()
check(not g["ok"] and "No spam test yet" in g["reason"], f"no test yet: the gate refuses ({g['reason']})")
with S() as s:
    pf = sender.preflight(s, s.get(mdb.MetroMailCampaign, MC))
line = next((x for x in pf["lines"] if x.get("key") == "spam_test"), None)
check(line and line["level"] == "bad" and not pf["ok"], "the preflight shows the spam test as a bad line, so Send is disabled")
try:
    sender.run(MC, sleep=lambda x: None, gap=lambda: 0)
    check(False, "sender.run refuses a campaign send without a pass")
except sender.Refused as e:
    check("spam test" in str(e), f"sender.run refuses a campaign send without a pass ({e})")
from metro.gate import today as kyiv_today       # noqa: E402
future = writing.add_working_days(kyiv_today(), 1) + "T09:00"     # the next working day (a weekend day has nothing due)
with S() as s:
    try:
        schedule.create(s, MC, future)
        check(False, "a schedule cannot be created without a pass")
    except ValueError as e:
        check("spam test" in str(e), "a schedule cannot be created without a pass")
    e = mdb.MetroMailSchedule(mail_campaign_id=MC, run_at=NOW - timedelta(minutes=1), status="pending", snapshot_json="{}", max_per_run=5)
    s.add(e)
    s.commit()
    E0 = e.id
calls = []
schedule.tick(NOW, run_fn=lambda *a, **k: calls.append(k) or {"sent": 1})
with S() as s:
    e = s.get(mdb.MetroMailSchedule, E0)
    check(e.status == "skipped" and "spam test" in (e.reason or "") and not calls, f"the scheduler never starts without a pass ({e.status}: {e.reason})")

# ═════════════ check addresses (Settings) ═════════════
with S() as s:
    try:
        spamtest.begin(s, MC)
        check(False, "no check address = the test cannot start")
    except spamtest.TestError as e:
        check("check address" in str(e), "no check address = the test cannot start (says where to add one)")
    try:
        spamtest.set_check_addresses(s, "oleh@gmail.test, not-an-address")
        check(False, "a bad check address is refused")
    except spamtest.TestError:
        check(True, "a bad check address is refused")
    check(spamtest.set_check_addresses(s, f"{GMAIL.upper()}, {OUTLOOK}") == [GMAIL, OUTLOOK], "check addresses are stored lower-case, in order")

# ═════════════ the test email: a real E1, as it goes ═════════════
n0 = len(ST.sent)
v = new_test()
got = ST.sent[n0:]
check(len(got) == 2 and {tuple(x["to"]) for x in got} == {(GMAIL,), (OUTLOOK,)}, f"the test went to the two check addresses only ({[x['to'] for x in got]})")
msg = email.message_from_bytes(got[0]["data"], policy=policy.default)
html = msg.get_body(("html",)).get_content()
plain = msg.get_body(("plain",)).get_content().replace("\r\n", "\n")
check(msg["Subject"] == "Hook for Alpha Co" and "Artem Yatsuk" in msg["From"] and f'href="{CASE_URL}"' in html
      and plain.rstrip().endswith("Artem Yatsuk\nIT Force"),
      "it is Ann's E1 exactly as it goes: subject, From name, the case as a hyperlink, the signature")
check(v["verdict"] == "pending" and all(r["message_id"] for r in v["addresses"]), "after sending: pending, a Message-ID per address")
with S() as s:
    logs = s.query(mdb.MetroSendLog).filter(mdb.MetroSendLog.detail.like("spam_test%")).all()
    check(len(logs) == 2 and all("spam test" in x.detail and x.outcome == "sent" and x.idempotency_key.startswith("emailtest:") for x in logs),
          "each test email is a send-log row marked spam test")
    check(sender.used_24h(s, MB) == 2, "the test counts toward the mailbox's daily cap (2 used)")
    ann_touch = s.get(mdb.MetroTouch, ANN_E1)
    check(ann_touch.status == "draft" and not ann_touch.sent_at, "the real lead's E1 is untouched (still a draft)")
keys = {c["key"]: c for c in v["checks"]}
check(keys["spf"]["level"] == "ok" and keys["dmarc"]["level"] == "ok" and "policy none" in keys["dmarc"]["text"],
      "the free DNS checks ran with the verdict: SPF present, DMARC present (policy none)")
check(keys["links"]["level"] == "ok" and keys["links"]["text"] == "Links: 1", "one link (the case): fine")
g = gate()
check(not g["ok"] and "waits for where it landed" in g["reason"], "pending: still no send")
TID = v["id"]

# ═════════════ verdicts ═════════════
try:
    landed(TID, GMAIL, "not_arrived")
    check(False, "Not arrived is refused before 30 minutes")
except spamtest.TestError as e:
    check("30 minutes" in str(e), f"Not arrived is not taken before 30 minutes ({e})")
landed(TID, GMAIL, "inbox")
v = landed(TID, OUTLOOK, "inbox")
check(v["verdict"] == "pass" and v["valid_until"], "Inbox at both = PASS")
g = gate()
check(g["ok"] and "valid until" in g["reason"], f"the gate opens ({g['reason']})")
with S() as s:
    st = s.get(mdb.MetroSpamTest, TID)
    check(abs((st.valid_until - st.decided_at) - timedelta(days=7)) < timedelta(seconds=2), "the pass is valid 7 days")
    VALID_UNTIL = st.valid_until
check(not gate(VALID_UNTIL + timedelta(minutes=1))["ok"] and "ran out" in gate(VALID_UNTIL + timedelta(minutes=1))["reason"],
      "after 7 days the pass has run out")
check(gate(VALID_UNTIL - timedelta(minutes=1))["ok"], "on day 7 it still holds")
with S() as s:
    pf = sender.preflight(s, s.get(mdb.MetroMailCampaign, MC))
check(next(x for x in pf["lines"] if x.get("key") == "spam_test")["level"] == "ok", "the preflight line is ok with a pass")

# the scheduler with a pass, then past the 7 days
with S() as s:
    e = schedule.create(s, MC, future)
    E1 = e.id
    run_at = e.run_at
schedule.tick(run_at + timedelta(minutes=1), run_fn=lambda *a, **k: calls.append(k) or {"sent": 1})
with S() as s:
    check(calls and s.get(mdb.MetroMailSchedule, E1).status in ("done", "partial"), "with a pass the schedule runs")
    e = mdb.MetroMailSchedule(mail_campaign_id=MC, run_at=VALID_UNTIL + timedelta(hours=1), status="pending",
                              snapshot_json=s.get(mdb.MetroMailSchedule, E1).snapshot_json, max_per_run=5)
    s.add(e)
    s.commit()
    E2 = e.id
n_calls = len(calls)
schedule.tick(VALID_UNTIL + timedelta(hours=1, minutes=1), run_fn=lambda *a, **k: calls.append(k) or {"sent": 1})
with S() as s:
    e = s.get(mdb.MetroMailSchedule, E2)
    check(e.status == "skipped" and "ran out" in e.reason and len(calls) == n_calls, f"past the 7 days the scheduler skips ({e.reason})")

# a mailbox change
with S() as s:
    mailboxes.save(s, MB, {"from_name": "Artem Y."})
    s.commit()
g = gate()
check(not g["ok"] and "changed since the spam test" in g["reason"], "a mailbox settings change (From name) needs a new test")
with S() as s:
    mailboxes.save(s, MB, {"from_name": "Artem Yatsuk", "daily_cap": 20})
    s.commit()
check(gate()["ok"], "back to the tested settings (a daily cap is not part of it): the pass holds")
with S() as s:
    m2 = mailboxes.save(s, None, {**CFG, "address": "artem2@itforce.test"})
    s.commit()
    MB2 = m2.id
    s.get(mdb.MetroMailCampaign, MC).sender_id = MB2
    s.commit()
g = gate()
check(not g["ok"] and "No spam test yet" in g["reason"] and "artem2@" in g["reason"], "another mailbox for the campaign: no pass for it")
with S() as s:
    s.get(mdb.MetroMailCampaign, MC).sender_id = MB
    s.commit()
check(gate()["ok"], "back to the tested mailbox: the pass is there")

# an E1 shape change
with S() as s:
    t = s.query(mdb.MetroTouch).filter_by(lead_id=leads["Bob"], step=1).first()
    old_body = t.body
    t.body = old_body.replace("Would that help?", "Would that help? Our calendar: https://cal.example.test/artem")
    s.commit()
g = gate()
check(not g["ok"] and "changed shape" in g["reason"], "a link added to an E1: the shape changed, a new test is needed")
with S() as s:
    t = s.query(mdb.MetroTouch).filter_by(lead_id=leads["Bob"], step=1).first()
    t.body = old_body.replace("This is the", "Here is the")
    s.commit()
check(gate()["ok"], "a word edit keeps the shape (the pass holds)")

# Promotions = warning, confirm to start
v = new_test(touch_id=ANN_E1)
TID2 = v["id"]
landed(TID2, GMAIL, "promotions")
v = landed(TID2, OUTLOOK, "inbox")
g = gate()
check(v["verdict"] == "warning" and not g["ok"] and "Promotions" in g["reason"], "Promotions = WARNING: no send until confirmed")
with S() as s:
    try:
        spamtest.confirm(s, TID)
        check(False, "only a warning is confirmed")
    except spamtest.TestError:
        check(True, "confirm only applies to a warning")
    st = spamtest.confirm(s, TID2)
    check(st.valid_until and gate()["ok"], "confirmed: sending opens for 7 days")

# Spam = refuse
v = new_test()
TID3 = v["id"]
landed(TID3, GMAIL, "inbox")
v = landed(TID3, OUTLOOK, "spam")
g = gate()
check(v["verdict"] == "refuse" and "landed in Spam" in v["reason"] and "run the test again" in v["reason"] and not g["ok"],
      "Spam = REFUSE with what to fix; the newest test is what counts (the earlier pass does not open the gate)")

# Not arrived after 30 minutes = refuse
v = new_test()
TID4 = v["id"]
later = mdb.utcnow() + timedelta(minutes=31)
landed(TID4, GMAIL, "inbox", later)
v = landed(TID4, OUTLOOK, "not_arrived", later)
check(v["verdict"] == "refuse" and "not arrived" in v["reason"], "Not arrived after 30 minutes = REFUSE")

# not sent at all (daily cap reached) = refuse
with S() as s:
    mailboxes.save(s, MB, {"daily_cap": 1})
    s.commit()
v = new_test()
check(v["verdict"] == "refuse" and "daily cap" in v["reason"], f"the test counts toward the cap: none went, so REFUSE ({v['reason'][:80]})")
with S() as s:
    mailboxes.save(s, MB, {"daily_cap": 50})
    s.commit()

# ═════════════ the check mailbox over IMAP ═════════════
FOUND = {}


class FakeTransport(tr.Transport):
    def find_message(self, message_id):
        return FOUND.get(self.cfg.get("address"), {"folder": None})


tr.FACTORY = FakeTransport
with S() as s:
    cg = mailboxes.save(s, None, {"address": GMAIL, "imap_host": "imap.gmail.com", "role": "check"})
    co = mailboxes.save(s, None, {"address": OUTLOOK, "imap_host": "outlook.office365.test", "role": "check"})
    s.commit()
    CG, CO = cg.id, co.id
    check([m.id for m in mailboxes.mailboxes(s)] == [MB, MB2], "a check mailbox is not a sending mailbox (left out of the list, never swept)")
    check({m.id for m in spamtest.check_mailboxes(s)} == {CG, CO}, "the check mailboxes")
mailboxes.set_password(CG, "x")
mailboxes.set_password(CO, "y")

v = new_test()
TID5 = v["id"]
FOUND[GMAIL] = {"folder": "INBOX", "flags": "\\HasNoChildren", "auth": "mx.google.test; spf=pass smtp.mailfrom=itforce.test; dkim=pass; dmarc=pass"}
FOUND[OUTLOOK] = {"folder": "INBOX", "flags": "", "auth": "spf=pass; dkim=pass header.d=itforce.test; dmarc=pass action=none"}
with S() as s:
    v = spamtest.view(spamtest.read_mailbox(s, TID5))
rows = {r["to"]: r for r in v["addresses"]}
check(rows[GMAIL]["folder"] == "inbox_check" and "Promotions tab is not visible over IMAP" in rows[GMAIL]["note"],
      "Gmail INBOX over IMAP = Inbox, check by hand (Promotions is not visible)")
check(rows[OUTLOOK]["folder"] == "inbox" and rows[OUTLOOK]["how"] == "imap" and rows[OUTLOOK]["auth"] == {"spf": "pass", "dkim": "pass", "dmarc": "pass"},
      "Outlook INBOX read over IMAP with SPF / DKIM / DMARC pass")
check(v["verdict"] == "pending", "Gmail's answer by hand is still needed: pending")
v = landed(TID5, GMAIL, "inbox")
check(v["verdict"] == "pass", "Oleh's Inbox for Gmail: PASS")
with S() as s:
    v = spamtest.view(spamtest.read_mailbox(s, TID5))
rows = {r["to"]: r for r in v["addresses"]}
check(rows[GMAIL]["folder"] == "inbox" and rows[GMAIL]["how"] == "manual" and rows[GMAIL]["auth"]["dkim"] == "pass" and v["verdict"] == "pass",
      "a second read keeps the hand answer and adds the auth result")

v = new_test()
TID6 = v["id"]
FOUND[GMAIL] = {"folder": "[Gmail]/Spam", "flags": "\\HasNoChildren \\Junk", "auth": "spf=pass; dkim=pass; dmarc=pass"}
FOUND[OUTLOOK] = {"folder": "INBOX", "flags": "", "auth": "spf=softfail smtp.mailfrom=itforce.test; dkim=none; dmarc=fail"}
with S() as s:
    v = spamtest.view(spamtest.read_mailbox(s, TID6))
check(v["verdict"] == "refuse" and "landed in Spam" in v["reason"] and "SPF softfail" in v["reason"] and "DMARC fail" in v["reason"]
      and "DKIM none" not in v["reason"], "IMAP: Junk folder = Spam; SPF softfail and DMARC fail = REFUSE with the fixes")

v = new_test()
TID7 = v["id"]
FOUND.clear()
with S() as s:
    v = spamtest.view(spamtest.read_mailbox(s, TID7))
check(v["verdict"] == "pending" and "not there yet" in (v["addresses"][0]["note"] or ""), "IMAP: not found yet within 30 minutes = still pending")
with S() as s:
    v = spamtest.view(spamtest.read_mailbox(s, TID7, mdb.utcnow() + timedelta(minutes=31)))
check(v["verdict"] == "refuse" and "not arrived" in v["reason"], "IMAP: not found after 30 minutes = Not arrived = REFUSE")
FOUND[OUTLOOK] = {"folder": "Newsletters", "flags": ""}
FOUND[GMAIL] = {"folder": "INBOX", "flags": ""}
v = new_test()
landed(v["id"], GMAIL, "inbox")
with S() as s:
    v = spamtest.view(spamtest.read_mailbox(s, v["id"]))
check(v["verdict"] == "warning" and "Promotions" in v["reason"], "IMAP: a newsletter / promotions folder = WARNING")
tr.FACTORY = tr.Transport

# ═════════════ the free checks ═════════════
win = ("Server:  UnKnown\nAddress:  192.168.1.1\n\nNon-authoritative answer:\nitforce.test\ttext =\n\n\t\"v=spf1 include:_spf.a.test \"\n"
       "\t\"include:_spf.b.test ~all\"\nitforce.test\ttext =\n\n\t\"google-site-verification=abc\"\n")
check(spamtest.parse_nslookup(win) == ["v=spf1 include:_spf.a.test include:_spf.b.test ~all", "google-site-verification=abc"],
      "nslookup output (Windows) parsed: split strings joined, one record each")
check(spamtest.parse_nslookup("Server:  UnKnown\nAddress:  192.168.1.1\n\n", "*** UnKnown can't find _dmarc.x.test: Non-existent domain") == [],
      "nslookup: no such record = []")
check(spamtest.parse_nslookup("", "") is None, "nslookup: no answer at all = the lookup failed (None)")
d = {c["key"]: c for c in spamtest.dns_checks("bare.test", lambda n: [])}
check(d["spf"]["level"] == "warn" and "missing" in d["spf"]["text"] and d["dmarc"]["level"] == "warn" and "missing" in d["dmarc"]["text"],
      "DNS: SPF and DMARC missing = warnings with what to publish")
d = {c["key"]: c for c in spamtest.dns_checks("down.test", lambda n: None)}
check("lookup" in d["spf"]["text"] and "failed" in d["dmarc"]["text"], "DNS: a failed lookup is said (look it up by hand), never a guess")
d = {c["key"]: c for c in spamtest.dns_checks("two.test", lambda n: ["v=spf1 a ~all", "v=spf1 mx ~all"] if n == "two.test" else ["v=DMARC1; p=reject"])}
check(d["spf"]["level"] == "warn" and "exactly one" in d["spf"]["text"] and "policy reject" in d["dmarc"]["text"],
      "DNS: two SPF records = warning; the DMARC policy is shown")

c = {x["key"]: x for x in spamtest.message_checks("FREE AUDIT NOW", "Hi,\n\nClick here, guaranteed results. a.test http://a.test/1 http://b.test http://c.test\n\n100% free",
                                                  '<p><a href="http://a.test/1">x</a></p>')}
check(c["links"]["level"] == "warn" and c["links"]["text"].startswith("Links: 3"), "more than 2 links = warning")
check(c["caps"]["level"] == "warn", "an ALL CAPS subject = warning")
check(c["words"]["level"] == "warn" and '"click here"' in c["words"]["text"] and '"guaranteed"' in c["words"]["text"] and '"100% free"' in c["words"]["text"],
      "spam-trigger words found (phrases, on word boundaries)")
c = {x["key"]: x for x in spamtest.message_checks("A free mini-audit for Alpha", "Hi,\n\nA free mini-audit of your ads?\n\nArtem", "<p>Hi</p>")}
check(all(x["level"] == "ok" for x in c.values()), "a plain E1 offering a free mini-audit raises nothing (a bare \"free\" is not on the list)")
mm = EmailMessage()
mm.set_content("hi")
mm.add_attachment(b"%PDF", maintype="application", subtype="pdf", filename="deck.pdf")
c = {x["key"]: x for x in spamtest.message_checks("Hi", "hi", "<p>hi</p>", mm)}
check(c["attachment"]["level"] == "warn", "an attachment = warning")
c = {x["key"]: x for x in spamtest.message_checks("Hi", "x", '<p><img src="cid:banner"></p>')}
check(c["image_only"]["level"] == "warn", "an image-only body = warning")
check(Path(ROOT / "api/metro/mail/spam_words.py").exists() and "SPAM_WORDS" in (ROOT / "api/metro/mail/spam_words.py").read_text(encoding="utf-8"),
      "the spam-trigger list lives in one file (api/metro/mail/spam_words.py)")
check(spamtest.parse_auth("a; spf=fail; dkim=fail header.d=x; dkim=pass header.d=y; dmarc=pass") == {"spf": "fail", "dkim": "pass", "dmarc": "pass"},
      "Authentication-Results: any DKIM pass is a pass; SPF fail kept")
check(spamtest.classify_folder("Junk Email") == "spam" and spamtest.classify_folder("INBOX") == "inbox"
      and spamtest.classify_folder("Archive") == "other", "folders: Junk Email = spam, INBOX = inbox, others = another folder")

# ═════════════ TEST MODE and the check addresses ═════════════
with S() as s:
    check(sender.test_mode(s), "TEST MODE is on")
    check(set(sender.test_targets(s, mailboxes.config(s.get(mdb.MetroSender, MB)))) == {"oleh.test@itforce.test", GMAIL, OUTLOOK},
          "TEST MODE reaches only the mailbox's test addresses and the check addresses")
try:
    sender.run(MC, touch_ids=[ANN_E1], test_to="bob@beta.test", sleep=lambda x: None, gap=lambda: 0)
    check(False, "a test send to another address is refused")
except sender.Refused:
    check(True, "a test send to an address that is neither test nor check is refused")
with S() as s:
    try:
        mailboxes.save(s, CG, {"role": "boss"})
        check(False, "an unknown role is refused")
    except ValueError:
        check(True, "an unknown mailbox role is refused")

# ═════════════ routes ═════════════
from fastapi import FastAPI                     # noqa: E402
from fastapi.testclient import TestClient       # noqa: E402
from metro.router import router                 # noqa: E402
app = FastAPI()
app.include_router(router)
cl = TestClient(app)
r = cl.get("/metro/mail/spam-check-addresses").json()
check(r["addresses"] == [GMAIL, OUTLOOK] and len(r["check_mailboxes"]) == 2 and any(x["gmail"] for x in r["check_mailboxes"])
      and all("password" not in k or k == "has_password" for x in r["check_mailboxes"] for k in x), "GET check addresses (no password in it)")
check(cl.put("/metro/mail/spam-check-addresses", json={"addresses": "nope"}).status_code == 400, "PUT a bad address = 400")
st = cl.get(f"/metro/mail/campaigns/{MC}/spam-test").json()
check(not st["gate"]["ok"] and st["test"]["verdict"] == "warning" and len(st["e1s"]) == 3 and st["readable"] == [GMAIL, OUTLOOK],
      "GET the campaign's spam test: gate, newest test, the 3 approved E1s, the readable check addresses")
check(cl.post(f"/metro/mail/campaigns/{MC}/spam-test", json={}).status_code == 400, "starting the test needs a confirm")
r = cl.post(f"/metro/mail/campaigns/{MC}/spam-test", json={"confirm": True, "touch_id": ANN_E1})
check(r.status_code == 200 and r.json()["verdict"] == "sending", "POST starts it (sending, in the background)")
RT = r.json()["id"]
for _ in range(100):
    if cl.get(f"/metro/mail/campaigns/{MC}/spam-test").json()["test"]["verdict"] != "sending":
        break
    time.sleep(0.1)
st = cl.get(f"/metro/mail/campaigns/{MC}/spam-test").json()["test"]
check(st["id"] == RT and st["verdict"] == "pending", f"the background send finished: pending ({st['verdict']})")
check(cl.post(f"/metro/mail/spam-tests/{RT}/landed", json={"address": GMAIL, "folder": "lost"}).status_code == 400, "an unknown folder = 400")
check(cl.post(f"/metro/mail/spam-tests/{RT}/confirm").status_code == 400, "confirm a pending test = 400")
cl.post(f"/metro/mail/spam-tests/{RT}/landed", json={"address": GMAIL, "folder": "inbox"})
r = cl.post(f"/metro/mail/spam-tests/{RT}/landed", json={"address": OUTLOOK, "folder": "inbox"}).json()
check(r["verdict"] == "pass" and cl.get(f"/metro/mail/campaigns/{MC}").json()["preflight"]["ok"] in (True, False)
      and next(x for x in cl.get(f"/metro/mail/campaigns/{MC}").json()["preflight"]["lines"] if x.get("key") == "spam_test")["level"] == "ok",
      "landed by route: PASS; the campaign's preflight line turns ok")
check(cl.patch(f"/metro/mail/campaigns/{MC}", json={"sender_id": CG}).status_code == 400, "a check mailbox cannot be a campaign's mailbox")
mb_list = [m["id"] for m in cl.get("/metro/mail/mailboxes").json()["mailboxes"]]
state = {m["id"]: m["role"] for m in cl.get("/metro/mail/state").json()["mailboxes"]}
check(CG not in mb_list and state.get(CG) == "check" and state.get(MB) == "messenger",
      "the campaign's mailbox list leaves check mailboxes out; Settings lists them with their role")
r = cl.post("/metro/mail/mailboxes", json={"address": "third@check.test", "role": "check"}).json()
check(r["role"] == "check", "a check mailbox is added from Settings (role check)")

# ═════════════ the UI (node) and the wiring ═════════════
js = r"""
import { spamBadge, authLine, landedChoices, spamConfirmText, SPAM_FOLDERS } from './frontend/src/metro/lib/p7.js'
const out = {}
out.none = spamBadge(null, { ok: false })
out.ok = spamBadge({ verdict: 'pass', valid_until: '2026-12-11T10:00:00' }, { ok: true })
out.expired = spamBadge({ verdict: 'pass', valid_until: '2026-12-11T10:00:00' }, { ok: false })
out.warn = spamBadge({ verdict: 'warning' }, { ok: false })
out.refuse = spamBadge({ verdict: 'refuse' }, { ok: false })
out.auth = authLine({ spf: 'pass', dkim: null, dmarc: 'fail' })
out.early = landedChoices({ message_id: '<a@b>', not_arrived_ok: false, folder: 'inbox' })
out.late = landedChoices({ message_id: '<a@b>', not_arrived_ok: true })
out.unsent = landedChoices({ error: 'cap' })
out.text = spamConfirmText({ lead: 'Ann Alpha', subject: 'Hook' }, ['a@gmail.test', 'b@outlook.test'])
out.folders = SPAM_FOLDERS.map((f) => f.label)
console.log(JSON.stringify(out))
"""
res = subprocess.run(["node", "--input-type=module", "-e", js], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
if res.returncode:
    check(False, "node: " + res.stderr[-600:])
else:
    o = json.loads(res.stdout)
    check(o["none"]["tone"] == "bad" and "locked" in o["none"]["label"], "UI: no test = sending locked")
    check(o["ok"]["tone"] == "ok" and "2026-12-11" in o["ok"]["label"], "UI: a valid pass shows its end date")
    check(o["expired"]["tone"] == "bad" and "again" in o["expired"]["label"], "UI: a pass that no longer holds says run it again")
    check(o["warn"]["tone"] == "warn" and "confirm" in o["warn"]["label"] and o["refuse"]["tone"] == "bad", "UI: warning and refusal worded")
    check(o["auth"] == "SPF pass · DKIM not reported · DMARC fail", "UI: the auth line")
    na = {c["folder"]: c for c in o["early"]}
    check(na["not_arrived"]["disabled"] and "30 minutes" in na["not_arrived"]["title"] and na["inbox"]["current"] and not na["spam"]["disabled"],
          "UI: Not arrived waits 30 minutes; the current answer is marked")
    check(not {c["folder"]: c for c in o["late"]}["not_arrived"]["disabled"] and all(c["disabled"] for c in o["unsent"]),
          "UI: Not arrived opens after 30 minutes; nothing to answer for an address it did not go to")
    check("Ann Alpha" in o["text"] and "a@gmail.test and b@outlook.test" in o["text"] and "daily cap" in o["text"], "UI: the confirm says what goes where")
    check(o["folders"] == ["Inbox", "Promotions", "Spam", "Not arrived"], "UI: the four answers")
ew = (ROOT / "frontend/src/metro/components/EmailWizard.jsx").read_text(encoding="utf-8")
check(all(x in ew for x in ('data-testid="spam-test"', "<SpamTest id={id}", 'data-testid="spam-check-settings"', '"check">Check mailbox',
                            "spam-landed-", "spam-confirm", "spam-read")), "wiring: the spam test panel in the campaign, check addresses and role in Settings")
design = (ROOT / "DESIGN.md").read_text(encoding="utf-8")
check("How P7 built it, Part B" in design, "DESIGN.md has the Part B section")

print()
print("ALL PASSED" if not bad else f"{bad} FAILED")
sys.exit(1 if bad else 0)
