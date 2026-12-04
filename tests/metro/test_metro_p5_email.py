# -*- coding: utf-8 -*-
"""Metro P5 Part A (METRO_TASK.md, 1 Dec 2026): the Email Wizard on IMAP/SMTP, DevScout's safety model ported.

A SCRATCH database, SYNTHETIC leads, a LOCAL FAKE SMTP + IMAP server (tests/metro/fake_mailserver.py, 127.0.0.1 only): nothing is sent
to a real address, no network, no model. The real smtplib / imaplib code paths run against the fake server.

Pinned (METRO_TASK P5 A6 "Accept when" and every rule of A1-A5, A7):
  * a 4-email chain threads: own Message-ID per email; the reply in the thread carries In-Reply-To = the earlier Message-ID and
    References; "Re: <subject>"; the second thread starts fresh; a copy of each goes to Sent (IMAP APPEND);
  * multipart/alternative: plain text + minimal HTML, the case a hyperlink on natural words (no images, no styling, no tracking);
  * TEST MODE (on by default) blocks a non-test address even when the request asks for it; turning it off needs a confirm;
  * the daily cap and the gap hold (no gap before the first email; the cap counts the rolling 24 hours of the log);
  * a damaged send journal refuses to send (a torn line, a missing journal, a database older than the journal);
  * idempotent per lead + step; stop at the first real error; a broken DATA = unconfirmed, never retried; a crash = unconfirmed;
  * what may be sent: approved (or Send anyway), sendable address (catch-all only after verified), never suppressed, never after a
    company reply, the email wave after LinkedIn only when the LinkedIn wave is over;
  * the inbox sweep: a planted bounce (5.1.1) suppresses the ADDRESS only, an out-of-office is an auto-reply, a reply stops the rest
    for that company and makes a CRM card, an opt-out suppresses the person with no card, a reply to a TEST send stops nothing;
  * schedules: a snapshot, skipped when the chain changed, missed past the catch-up window, done when it ran;
  * the mailbox password goes to .env only, never into the database or a response.
Run: python tests/metro/test_metro_p5_email.py
"""
import email
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta
from email import policy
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


tmp = Path(tempfile.mkdtemp(prefix="metro-p5-mail-"))
os.environ["METRO_ENV_FILE"] = str(tmp / "scratch.env")
os.environ["METRO_MAIL_LOOPS"] = "0"
eng = create_engine(f"sqlite:///{tmp / 'scratch.db'}", connect_args={"check_same_thread": False})
import db as app_db                             # noqa: E402
app_db.Base.metadata.create_all(eng)

import fake_mailserver as fake                  # noqa: E402
from metro import db as mdb                    # noqa: E402
from metro import writing                      # noqa: E402
from metro.mail import journal, mailboxes, render, schedule, sender, sweep, triage  # noqa: E402

mdb.set_engine(eng)
S = lambda: Session(mdb.get_engine())           # noqa: E731
NOW = mdb.utcnow()
ST, CFG = fake.start()
TEST_ADDR = "oleh.test@itforce.test"
CASE_URL = "https://itforce.ua/en/cases/fridge-ppc/"

# ═════════════ render (A7: the case as a hyperlink) ═════════════
case = {"title": "Google Ads for a Household Refrigerator Repair Service", "url": CASE_URL}
body = ("Hi Brad,\n\nSaw that most of NetConnect's clients are home services: movers, HVAC, plumbing, roofing.\n\n"
        "If search ever gets more than your team can carry, we could take it on under your name.\n\n"
        "How do you handle it when several of those clients want more at the same time?\n\nArtem\n\n"
        f"{case['title']}: {CASE_URL}")
plain, html_doc = render.render(body, case, job="approach", signature="Artem Yatsuk\nIT Force")
check("Here's a similar case: Google Ads for a household refrigerator repair service (" + CASE_URL + ")." in plain
      and plain.rstrip().endswith("Artem Yatsuk\nIT Force") and plain.count(CASE_URL) == 1,
      "plain text: the case sentence with the URL in brackets, inside the message; the signature from Settings at the end")
check(f'<a href="{CASE_URL}">Google Ads for a household refrigerator repair service</a>' in html_doc,
      "HTML: the case is a link on natural words")
check(not any(x in html_doc.lower() for x in ("<img", "style=", "<style", "pixel", "track", "unsubscribe")), "HTML: no images, styling or tracking")
paras = plain.split("\n\n")
check(paras[-2].endswith("?") and "similar case" in paras[-3], "the question stays the last paragraph before the signature")
own = render.render("Hi Eric,\n\nOne more from our side, since you work with law firms: Google Ads for a household refrigerator repair service.\n\n"
                    "If a client needs more than your team has hours for, I'm here.\n\nArtem\n\n" + f"{case['title']}: {CASE_URL}", case, job="value")
check(own[0].count("refrigerator") == 1 and f'<a href="{CASE_URL}">Google Ads for a household refrigerator repair service</a>' in own[1],
      "when the model names the case itself, that phrase is the link (no second sentence)")
msg = render.build_message(from_addr="a@x.test", from_name="Artem", to_addr="b@y.test", subject="Hi", plain=plain, html_doc=html_doc,
                           message_id="<1@x.test>", in_reply_to="<0@x.test>", references=["<0@x.test>"])
parts = [p.get_content_type() for p in msg.walk()]
check(parts == ["multipart/alternative", "text/plain", "text/html"], f"multipart/alternative: plain first, then html ({parts})")
try:
    render.build_message(from_addr="a@x.test", from_name=None, to_addr="b@y.test\r\nBcc: z@z.test", subject="x", plain="x", html_doc="x", message_id="<2@x>")
    check(False, "a header with a line break is refused")
except ValueError:
    check(True, "a header with a line break is refused (header injection)")
check(render.natural_title("Comprehensive promotion of an Irish pub in Switzerland from scratch") == "Comprehensive promotion of an Irish pub in Switzerland from scratch",
      "natural title keeps nationalities and places")

# ═════════════ triage (five languages) ═════════════
for m, kind in [({"from": "Mail Delivery Subsystem <mailer-daemon@x.test>", "subject": "Undelivered Mail Returned to Sender",
                  "text": "Final-Recipient: rfc822; gone@acme.test\nStatus: 5.1.1"}, "bounce"),
                ({"from": "postmaster@x.test", "subject": "Delayed", "text": "Final-Recipient: rfc822; slow@acme.test\nStatus: 4.4.1"}, "bounce_soft"),
                ({"from": "a@b.test", "subject": "Automatic reply: Hi", "text": "Out of office."}, "auto_reply"),
                ({"from": "a@b.test", "subject": "Re: Hi", "text": "Hi", "headers": {"auto-submitted": "auto-replied"}}, "auto_reply"),
                ({"from": "a@b.test", "subject": "AW: Hi", "text": "Vielen Dank. Ich bin derzeit im Urlaub."}, "auto_reply"),
                ({"from": "a@b.test", "subject": "RE: Hi", "text": "Je suis absent jusqu'au lundi. Réponse automatique."}, "auto_reply"),
                ({"from": "a@b.test", "subject": "Re: Hi", "text": "Please remove me from your list."}, "opt_out"),
                ({"from": "a@b.test", "subject": "Re: Hi", "text": "Kein Interesse, danke."}, "opt_out"),
                ({"from": "a@b.test", "subject": "Re: Hi", "text": "No me interesa, gracias."}, "opt_out"),
                ({"from": "a@b.test", "subject": "Re: Hi", "text": "Not right now, maybe next quarter."}, "reply"),
                ({"from": "a@b.test", "subject": "Re: Hi", "text": "Sounds interesting. Can we talk Thursday at 3?\n\nOn Mon, Artem wrote:\n> please remove"}, "reply")]:
    c = triage.classify(m)
    check(c["kind"] == kind, f"triage: {m['subject']} / {m['text'][:40]!r} -> {c['kind']} ({c['why']})")
check(triage.classify({"from": "a@b.test", "subject": "Re: Hi", "text": "Sounds interesting, let's schedule a call"})["tag"] == "interested",
      "a real reply carries DevScout's triage tag (interested)")

# ═════════════ synthetic campaign, leads, chains ═════════════
def mk_chain(s, lead, *, linkedin=False, four=True, approve=True):
    steps = writing.linkedin_first_steps(email=True) if linkedin else writing.email_wave_steps()     # P6: waves of 3
    lead.chain_json = json.dumps({"plan": {"steps": steps, "shape": "linkedin_first" if linkedin else "wave"}})
    for st in steps:
        subj = None if (st.get("reply") or st["channel"] == "linkedin") else f"{st['job'].title()} for {lead.company_name}"
        t = mdb.MetroTouch(lead_id=lead.id, cycle=1, step=st["step"], channel=st["channel"], subject=subj,
                           body=f"Hi {lead.first_name},\n\nThis is the {st['job']} message.\n\nWould that help?\n\nArtem", day=st.get("day", 0),
                           status="draft", approved_at=NOW if approve else None, case_link_id=None)
        s.add(t)
    if approve:
        lead.chain_approved_at = NOW


with S() as s:
    camp = mdb.MetroCampaign(name="Agency P5", type="agency", status="active", brief_json="{}")
    s.add(camp)
    s.flush()
    leads = {}
    for i, (name, kw) in enumerate([("Ann Alpha", {}), ("Bob Beta", {}), ("Cat Gamma", {}), ("Dan Delta", {"email_status": "catch_all"}),
                                    ("Eve Epsilon", {}), ("Fay Phi", {"invite_status": "connected"}), ("Gus Gamma2", {})]):
        cname = "Gamma Co" if name.startswith(("Cat", "Gus")) else f"{name.split()[1]} Co"
        co = s.query(mdb.MetroCompany).filter_by(name=cname).first()
        if co is None:
            co = mdb.MetroCompany(name=cname, name_key=cname.lower(), domain=f"{cname.split()[0].lower()}.test")
            s.add(co)
            s.flush()
        l = mdb.MetroLead(campaign_id=camp.id, company_id=co.id, full_name=name, first_name=name.split()[0], last_name=name.split()[1],
                          company_name=cname, status="new", source_file="t.csv", created_at=NOW, current_cycle=1,
                          email=f"{name.split()[0].lower()}@{co.domain}", email_status=kw.pop("email_status", "domain_ok"), email_type="business",
                          account_role="primary", **kw)
        s.add(l)
        s.flush()
        leads[name.split()[0]] = l.id
        mk_chain(s, l, linkedin=name.startswith("Fay"))
    s.add(mdb.MetroCaseLink(id=30, url=CASE_URL, title=case["title"], industry_tags="Household services, Local business", service_tags="PPC contextual advertising"))
    s.flush()
    ann_hook = s.query(mdb.MetroTouch).filter_by(lead_id=leads["Ann"], step=2).first()
    ann_hook.case_link_id = 30
    ann_hook.body = ann_hook.body + f"\n\n{case['title']}: {CASE_URL}"
    s.commit()
    CAMP, ANN_HOOK = camp.id, ann_hook.id

# ═════════════ the mailbox: password to .env only ═════════════
with S() as s:
    m = mailboxes.save(s, None, {**CFG, "label": "Artem (test)", "test_addresses": [TEST_ADDR, "ann@alpha.test"], "signature": "Artem Yatsuk\nIT Force",
                                 "from_name": "Artem Yatsuk"})
    s.commit()
    MB = m.id
    mailboxes.set_password(MB, ST.password)
    row = s.get(mdb.MetroSender, MB)
    check(ST.password not in (row.config_json or "") and "password" not in json.loads(row.config_json), "the password is not in the database")
    v = mailboxes.view(row, "2026-12-01")
    check(v["has_password"] and ST.password not in json.dumps(v), "the mailbox view says has_password and never carries it")
env_text = (tmp / "scratch.env").read_text(encoding="utf-8")
check(f"METRO_MAILBOX_{MB}_PASSWORD=" in env_text and ST.password in env_text, "the password is in the (scratch) .env")
check(mailboxes.cap_today({"warmup_started": "2026-12-01"}, "2026-12-05")["cap"] == mailboxes.WARMUP_CAP
      and mailboxes.cap_today({"warmup_started": "2026-11-01"}, "2026-12-05")["cap"] == mailboxes.STEADY_CAP
      and mailboxes.cap_today({"daily_cap": 3}, "2026-12-05")["cap"] == 3, "daily cap: warm-up 8 for two weeks, then 25; the setting wins")
from metro.mail import transport as tr          # noqa: E402
tc = tr.Transport(CFG, ST.password).test_connection()
check(tc.get("smtp") == "ok" and tc.get("imap") == "ok" and tc.get("sent_folder") == "INBOX.Sent", f"Test connection: SMTP + IMAP login, no send ({tc})")
check(not ST.sent, "Test connection sent nothing")

with S() as s:
    mc = mdb.MetroMailCampaign(campaign_id=CAMP, name="P5 email", sender_id=MB, lead_ids_json=json.dumps(list(leads.values())), max_per_run=10)
    s.add(mc)
    s.commit()
    MC = mc.id
    # P7 Part B: no campaign send without a spam-test pass. These P5 tests are about the send itself, so a pass is written here
    # the way spamtest.decide() leaves one (tests/metro/test_metro_p7b.py pins the spam test).
    from metro.mail import spamtest
    s.add(mdb.MetroSpamTest(campaign_id=CAMP, mail_campaign_id=MC, sender_id=MB, shape=spamtest.shape(s, mc),
                            box=spamtest.box_fp(s.get(mdb.MetroSender, MB)), verdict="pass", sent_to_json="[]",
                            decided_at=mdb.utcnow(), valid_until=mdb.utcnow() + timedelta(days=7)))
    s.commit()

gaps = []
fake_sleep = lambda x: gaps.append(x)           # noqa: E731


def run(**kw):
    kw.setdefault("sleep", fake_sleep)
    kw.setdefault("gap", lambda: 75)
    return sender.run(MC, **kw)


def rows():
    with S() as s:
        return {(r["lead_id"], r["step"]): r for r in sender.campaign_rows(s, s.get(mdb.MetroMailCampaign, MC))}


# ═════════════ what may be sent ═════════════
r = rows()
check(r[(leads["Ann"], 1)]["status"] == "due" and r[(leads["Ann"], 2)]["status"] == "waiting", "step 1 is due now; step 2 waits for step 1")
check(r[(leads["Dan"], 1)]["status"] == "blocked" and "catch-all" in r[(leads["Dan"], 1)]["reason"], "a catch-all address is blocked until marked verified")
fay = [k for k in r if k[0] == leads["Fay"]]
fay_e = sorted(k for k in fay if r[k]["only_if_no_reply"])
check(fay_e and "LinkedIn wave" in r[fay_e[0]]["reason"] and all(r[k]["status"] == "waiting" for k in fay_e),
      "a connected lead's email wave waits until the LinkedIn wave is over")
with S() as s:
    t = s.query(mdb.MetroTouch).filter_by(lead_id=leads["Eve"], step=1).first()
    t.approved_at = None
    s.commit()
check(rows()[(leads["Eve"], 1)]["reason"].startswith("not approved"), "an unapproved email is blocked")
with S() as s:
    t = s.query(mdb.MetroTouch).filter_by(lead_id=leads["Eve"], step=1).first()
    t.send_anyway_at = NOW
    s.commit()
check(rows()[(leads["Eve"], 1)]["status"] == "due", "Send anyway (with its date) makes it sendable")
with S() as s:
    from metro.suppression import add_entries
    add_entries(s, [{"kind": "domain", "value": "epsilon.test", "reason": "IT Force client"}], source="test", strength="hard")
check("suppressed" in rows()[(leads["Eve"], 1)]["reason"], "a suppressed company domain is never written to")

# ═════════════ TEST MODE (on by default) ═════════════
with S() as s:
    check(sender.test_mode(s) is True, "TEST MODE is ON by default")
res = run()
by = {(x["lead_id"], x["step"]): x for x in res["results"]}
check(by[(leads["Bob"], 1)]["status"] == "skipped" and "TEST MODE" in by[(leads["Bob"], 1)]["reason"],
      "test mode blocks a real address in a Send run")
check(by[(leads["Ann"], 1)]["status"] == "sent" and res["sent"] == 1, f"only the test-listed address got its email ({res['line']})")
try:
    sender.run(MC, touch_ids=[1], test_to="bob@beta.test", sleep=fake_sleep, gap=lambda: 1)
    check(False, "a test send to a non-test address is refused")
except sender.Refused:
    check(True, "a test send to a non-test address is refused (even if the page asks for it)")

# ═════════════ a 3-email wave threads (test send to Oleh's own address; P6: every wave is 3 messages) ═════════════
ST.sent.clear()
ST.appended.clear()
with S() as s:
    ids = [t.id for t in s.query(mdb.MetroTouch).filter_by(lead_id=leads["Cat"], channel="email").order_by(mdb.MetroTouch.step).all()]
gaps.clear()
res = run(touch_ids=ids, test_to=TEST_ADDR, max_per_run=4)
check(res["sent"] == 3 and len(ST.sent) == 3 and all(x["to"] == [TEST_ADDR] for x in ST.sent), f"test send: all 3 emails to the test address ({res['line']})")
msgs = [email.message_from_bytes(x["data"], policy=policy.default) for x in ST.sent]
mid = [mm["Message-ID"] for mm in msgs]
check(len(set(mid)) == 3 and all(x and x.endswith("@itforce.test>") for x in mid), "own Message-ID per email (the mailbox's domain)")
check(msgs[0]["In-Reply-To"] is None and msgs[1]["In-Reply-To"] == mid[0] and mid[0] in msgs[1]["References"],
      "the approach replies in the hook's thread: In-Reply-To and References = the hook's Message-ID")
check(msgs[1]["Subject"] == "Re: " + msgs[0]["Subject"], f"the reply's subject is 'Re: <the first subject>' ({msgs[1]['Subject']})")
check(msgs[2]["In-Reply-To"] is None and msgs[2]["Subject"] != msgs[0]["Subject"], "E3 (the short close) starts a second thread")
check(len(ST.appended) == 3 and all(a["folder"] == "INBOX.Sent" for a in ST.appended), "a copy of each went to Sent (IMAP APPEND)")
check([g for g in gaps] == [1.0] * len([g for g in gaps]) and len(gaps) > 0, "test sends still wait between emails")
with S() as s:
    real = s.query(mdb.MetroTouch).filter_by(lead_id=leads["Cat"], channel="email").all()
    check(all(t.status == "draft" and not t.message_id for t in real), "a test send leaves the real chain untouched")

# ═════════════ TEST MODE off (confirmed), real sends to the fake server: cap, gap, idempotency ═════════════
with S() as s:
    mdb.put_setting(s, "email_test_mode", False)
    USED = sender.used_24h(s, MB)                 # the test sends count too: they are real emails from this mailbox
    mailboxes.save(s, MB, {"daily_cap": USED + 2})
    s.commit()
ST.sent.clear()
gaps.clear()
res = run()
sent_now = [x for x in res["results"] if x["status"] == "sent"]
check(len(sent_now) == 2 and res["cap_reached"], f"the daily cap holds: {USED + 2} in 24 hours, {USED} used (test sends too), 2 more went ({res['line']})")
check(sum(1 for x in res["results"] if "daily cap" in (x.get("reason") or "")) >= 1, "the rest is skipped with 'daily cap reached'")
check(sum(gaps) == 75 and len(gaps) == 75, f"one gap of 75 s between the two emails, none before the first ({len(gaps)} x 1 s)")
with S() as s:
    check(sender.used_24h(s, MB) == USED + 2, "the cap is counted from the send log itself")
    mailboxes.save(s, MB, {"daily_cap": 50})
    s.commit()
res2 = run()
again = [x for x in res2["results"] if x["status"] == "sent"]
check(not any(x["lead_id"] in {y["lead_id"] for y in sent_now} and x["step"] == 1 for x in again), "idempotent: a sent step is never sent again")
check(all(x["lead_id"] != leads["Gus"] for x in again) or all(x["lead_id"] != leads["Cat"] for x in again),
      "never two emails to one company (Gamma Co) on one day")

# ═════════════ stop at the first error; unconfirmed; crash ═════════════
with S() as s:
    for t in s.query(mdb.MetroTouch).filter(mdb.MetroTouch.channel == "email", mdb.MetroTouch.status == "sent").all():
        t.sent_at = t.sent_at - timedelta(days=10)
    for lg in s.query(mdb.MetroSendLog).all():
        lg.attempted_at = lg.attempted_at - timedelta(days=10)
    s.commit()
due_now = [k for k, v in rows().items() if v["status"] == "due"]
ST.refuse_rcpt = {"gus@gamma.test"} if any(k[0] == leads["Gus"] for k in due_now) else set()
first_due = sorted(due_now)[0]
with S() as s:
    victim = s.get(mdb.MetroLead, first_due[0]).email
ST.refuse_rcpt = {victim}
ST.sent.clear()
res = run()
check(res["error"] and res["results"][-1]["status"] == "failed" and not ST.sent, f"stop at the first real error, the rest untouched ({res['error'][:80]})")
check(rows()[first_due]["status"] == "due" and "failed before" in rows()[first_due]["reason"], "a refused send (before the server took it) may go next run")
ST.refuse_rcpt = set()
ST.break_in_data = True
res = run()
ST.break_in_data = False
check(res["results"][-1]["status"] == "unconfirmed" and res["error"], "a connection broken during DATA = UNCONFIRMED, the run stops")
check(rows()[first_due]["status"] == "unconfirmed", "an unconfirmed send is never retried")
res = run()
check(all(not (x["lead_id"] == first_due[0] and x["step"] == first_due[1] and x["status"] == "sent") for x in res["results"]),
      "the next run does not send the unconfirmed one again")
with S() as s:
    s.add(mdb.MetroSendLog(idempotency_key="email:999:1:1", lead_id=None, channel="email", outcome="pending"))
    s.commit()
    journal.append({"ev": "attempt", "key": "email:999:1:1"})
    n = sender.recover_crashed(s)
    check(n == 1 and s.query(mdb.MetroSendLog).filter_by(idempotency_key="email:999:1:1").first().outcome == "unconfirmed",
          "an attempt a crash left 'pending' becomes UNCONFIRMED at the next start")

# ═════════════ a damaged send journal refuses ═════════════
jp = journal.path_for(eng)
good = jp.read_bytes()
with S() as s:
    check(journal.health(s)["ok"], f"the journal matches the send log ({journal.health(s)})")
jp.write_bytes(good + b'{"ev": "attempt", "key": "email:1:1:9", "at": "x"')
try:
    run()
    check(False, "a torn journal line refuses")
except sender.Refused as e:
    check("damaged" in str(e) and "incomplete" in str(e) or "not a journal line" in str(e), f"a torn journal line refuses: {str(e)[:90]}")
jp.write_bytes(good.replace(b'"ev": "attempt"', b'"ev": "attempX"', 1))
with S() as s:
    check(not journal.health(s)["ok"], "an edited journal line refuses (checksum)")
jp.unlink()
with S() as s:
    h = journal.health(s)
    check(not h["ok"] and h["state"] == "missing", "a missing journal while the send log holds attempts refuses")
jp.write_bytes(good)
with S() as s:
    lg = s.query(mdb.MetroSendLog).filter(mdb.MetroSendLog.outcome == "sent").first()
    keep = (lg.idempotency_key, lg.lead_id, lg.touch_id, lg.message_id, lg.sender_id)
    s.delete(lg)
    s.commit()
    h = journal.health(s)
    check(not h["ok"] and "older copy" in h["reason"], "a database older than the journal (restored copy) refuses")
    s.add(mdb.MetroSendLog(idempotency_key=keep[0], lead_id=keep[1], touch_id=keep[2], message_id=keep[3], sender_id=keep[4], channel="email", outcome="sent"))
    s.commit()
    check(journal.health(s)["ok"], "repaired: sending is allowed again")

# ═════════════ the inbox sweep ═════════════
N_IN = [0]


def mail_bytes(frm, subject, text, **headers):
    mm = email.message.EmailMessage()
    mm["From"], mm["To"], mm["Subject"] = frm, ST.user, subject
    N_IN[0] += 1
    mm["Message-ID"] = f"<in{N_IN[0]}@ext.test>"
    for k, v in headers.items():
        mm[k.replace("_", "-")] = v
    mm.set_content(text)
    return mm.as_bytes()


with S() as s:
    sent = {t.lead_id: t for t in s.query(mdb.MetroTouch).filter(mdb.MetroTouch.channel == "email", mdb.MetroTouch.status == "sent").all()}
    who = {lid: s.get(mdb.MetroLead, lid) for lid in sent}
    ann_t, bob_t = sent.get(leads["Ann"]), sent.get(leads["Bob"])
    cat_l, gus_l = s.get(mdb.MetroLead, leads["Cat"]), s.get(mdb.MetroLead, leads["Gus"])
    test_log = s.query(mdb.MetroSendLog).filter(mdb.MetroSendLog.idempotency_key.like("emailtest:%")).first()
ST.inbox += [
    mail_bytes("Mail Delivery Subsystem <mailer-daemon@fake.test>", "Undelivered Mail Returned to Sender",
               f"Final-Recipient: rfc822; {who[leads['Ann']].email}\nAction: failed\nStatus: 5.1.1\nDiagnostic-Code: smtp; 550 5.1.1 user unknown\n\nMessage-ID: {ann_t.message_id}"),
    mail_bytes(f"Bob <{who[leads['Bob']].email}>", "Automatic reply: " + (bob_t.subject or "x"), "I am out of the office until Monday.",
               In_Reply_To=bob_t.message_id),
    mail_bytes(f"Gus <{gus_l.email}>", "Re: hello", "Sounds interesting, can we schedule a call next week?\n\nOn Tue, Artem wrote:\n> hi"),
    mail_bytes(f"Oleh <{TEST_ADDR}>", "Re: test", "Testing a reply to my own test email", In_Reply_To=test_log.message_id),
    mail_bytes("Someone <stranger@else.test>", "Hello", "Unrelated mail."),
]
with S() as s:
    out = sweep.sweep_mailbox(s, s.get(mdb.MetroSender, MB))
check(out["bounce"] == 1 and out["auto_reply"] == 1 and out["reply"] == 1 and out["test"] == 1 and out["not_ours"] == 1,
      f"sweep: one bounce, one auto-reply, one reply, one test reply ignored, one not ours ({out})")
with S() as s:
    ann = s.get(mdb.MetroLead, leads["Ann"])
    from metro.suppression import is_suppressed
    hits = is_suppressed(s, email=ann.email)
    check(ann.email_status == "invalid" and any(h["kind"] == "email" for h in hits) and not is_suppressed(s, domain="alpha.test", company="Alpha Co"),
          "a hard bounce suppresses the ADDRESS only, never the company")
    check(ann.stopped_reason is None, "a bounce does not stop the company")
    bob = s.get(mdb.MetroLead, leads["Bob"])
    check(bob.stopped_reason is None and s.query(mdb.MetroReply).filter_by(lead_id=bob.id, kind="auto_reply").count() == 1,
          "an out-of-office is an auto-reply: recorded, nothing stopped")
    cat, gus = s.get(mdb.MetroLead, leads["Cat"]), s.get(mdb.MetroLead, leads["Gus"])
    check(gus.stopped_reason and cat.stopped_reason and "colleague" in cat.stopped_reason, "a reply stops every lead of that company (Gamma Co)")
    left = s.query(mdb.MetroTouch).filter(mdb.MetroTouch.lead_id.in_([cat.id, gus.id]), mdb.MetroTouch.status.in_(("draft", "scheduled"))).count()
    check(left == 0, "every unsent touch of that company is cancelled")
    card = s.query(mdb.MetroCrmCard).filter_by(lead_id=gus.id).first()
    check(card is not None and card.stage == "replied" and card.temperature_suggested == "hot" and card.triage_tag == "interested",
          "the reply creates a CRM card (Replied, temperature suggested hot: they ask for a call)")
    check(s.query(mdb.MetroReply).filter_by(channel="email").count() == 3, "each inbound handled once (three recorded)")
check(all(v["status"] != "due" for k, v in rows().items() if k[0] in (leads["Cat"], leads["Gus"])), "nothing more is due for the company that replied")
with S() as s:
    again = sweep.sweep_mailbox(s, s.get(mdb.MetroSender, MB))
check(again["messages"] == 0 or (again["reply"] == 0 and again["bounce"] == 0), f"the next sweep starts after the last UID ({again})")
ST.inbox.append(mail_bytes(f"Fay <{who[leads['Bob']].email}>", "Re: x", "Please remove me from your mailing list.", In_Reply_To=bob_t.message_id))
with S() as s:
    out = sweep.sweep_mailbox(s, s.get(mdb.MetroSender, MB))
    bob = s.get(mdb.MetroLead, leads["Bob"])
    check(out["opt_out"] == 1 and bob.stopped_reason and s.query(mdb.MetroCrmCard).filter_by(lead_id=bob.id).first() is None
          and any(h["strength"] == "hard" for h in is_suppressed(s, email=bob.email)), "an opt-out: hard suppression of the person, stops the company, no CRM card")

# ═════════════ the LinkedIn wave, then the email wave (only if no reply) ═════════════
with S() as s:
    fay = s.get(mdb.MetroLead, leads["Fay"])
    for t in s.query(mdb.MetroTouch).filter_by(lead_id=fay.id, channel="linkedin").all():
        t.status, t.sent_at = "sent", datetime(2026, 11, 2, 9, 0)
    s.commit()
fr = [v for k, v in rows().items() if k[0] == leads["Fay"] and v["only_if_no_reply"]]
check(fr and fr[0]["status"] == "due" and fr[0]["due"] == writing.add_working_days("2026-11-02", 3),
      f"after the LinkedIn wave the first email is due L3 + 3 working days ({fr[0]['due'] if fr else None})")

# ═════════════ schedules ═════════════
with S() as s:
    future = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%dT09:00")
    e1 = schedule.create(s, MC, future, max_per_run=5)
    e2 = schedule.create(s, MC, future, max_per_run=5)
    check(json.loads(e1.snapshot_json), "a schedule keeps a snapshot of what is due")
    try:
        schedule.create(s, MC, "2020-01-01T09:00")
        check(False, "a time in the past is refused")
    except ValueError:
        check(True, "a time in the past is refused")
    tid = int(next(iter(json.loads(e1.snapshot_json))))
    t = s.get(mdb.MetroTouch, tid)
    t.body = t.body + "\n\nP.S. edited after scheduling"
    s.commit()
    E1, E2, RUN_AT = e1.id, e2.id, e1.run_at
calls = []
did = schedule.tick(RUN_AT + timedelta(minutes=1), run_fn=lambda *a, **k: calls.append(k) or {"sent": 1})
with S() as s:
    check(s.get(mdb.MetroMailSchedule, E1).status == "skipped" and "changed" in s.get(mdb.MetroMailSchedule, E1).reason and not calls,
          "a schedule whose chain changed is SKIPPED (nothing sent)")
    s.get(mdb.MetroMailSchedule, E2).snapshot_json = json.dumps(schedule.snapshot(s, s.get(mdb.MetroMailCampaign, MC), RUN_AT))
    s.commit()
schedule.tick(RUN_AT + timedelta(minutes=1), run_fn=lambda *a, **k: calls.append(k) or {"sent": 1})
with S() as s:
    e2 = s.get(mdb.MetroMailSchedule, E2)
    check(calls and calls[0]["source"] == "scheduled" and e2.status in ("done", "partial"), f"an unchanged schedule runs at its time ({e2.status})")
    e3 = schedule.create(s, MC, future)
    E3 = e3.id
schedule.tick(RUN_AT + timedelta(hours=5), run_fn=lambda *a, **k: {"sent": 0})
with S() as s:
    check(s.get(mdb.MetroMailSchedule, E3).status == "missed", "a schedule the app was down for (past the 2-hour catch-up) is MISSED, never sent late")

# ═════════════ routes: test mode confirm, no password in a response ═════════════
from fastapi import FastAPI                     # noqa: E402
from fastapi.testclient import TestClient       # noqa: E402
from metro.router import router                 # noqa: E402
app = FastAPI()
app.include_router(router)
c = TestClient(app)
check(c.post("/metro/mail/test-mode", json={"on": False}).status_code == 400, "turning TEST MODE off without a confirm is refused")
check(c.post("/metro/mail/test-mode", json={"on": True}).json()["test_mode"] is True, "turning it on needs no confirm")
mb = c.get("/metro/mail/mailboxes").json()
check(ST.password not in json.dumps(mb) and mb["mailboxes"][0]["has_password"], "GET mailboxes never returns the password")
r = c.post(f"/metro/mail/mailboxes/{MB}/password", json={"password": "n3w pass"})
check(r.status_code == 200 and "n3w" not in r.text, "setting the password does not echo it")
check(c.post(f"/metro/mail/campaigns/{MC}/send", json={}).status_code == 400, "Send without a confirm does nothing")
ws = c.get(f"/metro/mail/campaigns/{MC}").json()
check(ws["preflight"]["lines"] and any("TEST MODE is ON" in x["text"] for x in ws["preflight"]["lines"]) and ws["rows"], "the workspace: rows and the pre-flight")
pv = c.get(f"/metro/mail/preview/{ANN_HOOK}").json()
check(any(sg.get("link") and sg.get("href") == CASE_URL for sg in pv["segments"]), "Preview: the case shows as a link (anchor) in the review segments")
check(c.get("/metro/crm/cards").json()["cards"], "the CRM tab lists the replied card")

print(f"\n{'ALL PASSED' if not bad else f'{bad} FAILED'}")
sys.exit(1 if bad else 0)
