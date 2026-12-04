"""P7 Part B: the pre-campaign spam test (METRO_PLAN Phase 4 item 6; METRO_TASK P7 B).

Before a campaign sends from a mailbox, Metro sends ONE real E1 of that campaign to Oleh's check addresses and refuses to send
until it has a pass.

  * The test email is a real E1: one approved chain (Oleh picks it, else the first). It goes through sender.run exactly like a send
    (same subject, text, signature, case hyperlink, the mailbox's From), to each check address (Settings: `spam_check_addresses`;
    one Gmail and one Outlook suggested). TEST MODE lets through only these and the mailbox's test addresses, as before. Each test
    message is a row of the send log and counts toward the mailbox's daily cap, like any send.
  * Where it landed: by hand by default ("Inbox / Promotions / Spam / Not arrived"), or read from a CHECK MAILBOX (a mailbox with
    role "check" in Settings > Mailboxes, IMAP, password typed by Oleh): found by its Message-ID, the folder reported, and the
    Authentication-Results header read (SPF / DKIM / DMARC). Gmail's Promotions tab is not visible over IMAP: a Gmail INBOX result is
    "Inbox, check by hand" and waits for Oleh's Inbox or Promotions.
  * Verdict: every address in the Inbox = PASS. Promotions (or another folder) = WARNING: Oleh may confirm and start. Spam, Not
    arrived after 30 minutes, or any SPF / DKIM / DMARC fail = REFUSE (fail closed), with what to fix.
  * A pass is valid 7 days for one Metro campaign + one mailbox, and only while the mailbox's settings (address, From name, SMTP,
    user, signature) and the campaign's E1 shape (case link or not, link count, per E1) are what they were at the test.
  * Free checks, shown with the verdict (never a refusal on their own): the sending domain's SPF and DMARC records in DNS (nslookup,
    no new package), and on the message itself the link count (more than 2 = warning), an attachment, an image-only body, an ALL
    CAPS subject, the spam-trigger list (spam_words.py). No paid or outside checking service.
  * gate() is what the Send button (sender.preflight and sender.run) and the scheduler (schedule.create and schedule.tick) ask.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import threading
import time
from datetime import datetime, timedelta
from email.message import EmailMessage
from typing import Callable

from sqlalchemy.orm import Session

from ..db import (MetroLead, MetroMailCampaign, MetroSender, MetroSpamTest, MetroTouch, get_engine, get_setting, put_setting,
                  utcnow)
from . import mailboxes, render
from .spam_words import SPAM_WORDS

VALID_DAYS = 7
NOT_ARRIVED_MINUTES = 30
MAX_LINKS = 2
SHAPE_VERSION = 1                       # bump when the way an email is rendered changes: every pass then needs a new test
SETTING = "spam_check_addresses"
FOLDERS = ("inbox", "promotions", "spam", "not_arrived")
FOLDER_TEXT = {"inbox": "Inbox", "promotions": "Promotions", "spam": "Spam", "not_arrived": "Not arrived",
               "inbox_check": "Inbox, check by hand (Gmail's Promotions tab is not visible over IMAP)", "other": "another folder"}
AUTH_FAIL = {"fail", "softfail", "permerror", "hardfail"}
FIX = {
    "spam": "It landed in Spam. Look at the checks below (SPF, DKIM, DMARC, links, trigger words); a new mailbox may need a longer "
            "warm-up. Fix what is flagged, then run the test again.",
    "not_arrived": "It did not arrive in 30 minutes. Check the send log and the mailbox's Sent folder, and ask the hosting whether "
                   "the receiving server refused it. Then run the test again.",
    "spf": "SPF fails: the domain's SPF record does not list the server that sent it. Ask the hosting (Ukraine.com.ua) for the "
           "include to add, publish it, then run the test again.",
    "dkim": "DKIM fails: turn DKIM signing on at the hosting and publish its public key in DNS, then run the test again.",
    "dmarc": "DMARC fails: SPF or DKIM do not match the From domain. Fix those first, then run the test again.",
    "not_sent": "The test email did not go. Fix the reason shown, then run the test again.",
}
_lock = threading.Lock()


class TestError(ValueError):
    """The test cannot start or the answer is not accepted: the text says why."""


# ───────────────────────── settings ─────────────────────────

def check_addresses(s: Session) -> list[str]:
    return [a.strip().lower() for a in (get_setting(s, SETTING, []) or []) if render.valid_address(a)]


def set_check_addresses(s: Session, value) -> list[str]:
    items = value if isinstance(value, list) else re.split(r"[\s,;]+", str(value or ""))
    items = [a.strip() for a in items if a and a.strip()]
    bad = [a for a in items if not render.valid_address(a)]
    if bad:
        raise TestError(f"not an email address: {bad[0]}")
    out = list(dict.fromkeys(a.lower() for a in items))
    put_setting(s, SETTING, out)
    s.commit()
    return out


def check_mailboxes(s: Session) -> list[MetroSender]:
    return [m for m in s.query(MetroSender).filter(MetroSender.kind == "email", MetroSender.role == "check").order_by(MetroSender.id).all()]


def is_gmail(cfg: dict) -> bool:
    host = str(cfg.get("imap_host") or "").lower()
    dom = str(cfg.get("address") or "").lower().rsplit("@", 1)[-1]
    return "gmail" in host or "googlemail" in host or dom in ("gmail.com", "googlemail.com")


# ───────────────────────── what the test is tied to ─────────────────────────

def box_fp(m: MetroSender | None) -> str:
    """The mailbox settings a pass is tied to: a change to any of them needs a new test."""
    if m is None:
        return ""
    c = mailboxes.config(m)
    raw = "\x01".join(str(c.get(k) or "").strip().lower() if k != "signature" else str(c.get(k) or "").strip()
                      for k in ("address", "from_name", "smtp_host", "smtp_port", "smtp_security", "username", "signature"))
    return hashlib.sha256(f"{m.id}\x02{raw}".encode("utf-8")).hexdigest()[:20]


def _steps(lead: MetroLead) -> dict[int, dict]:
    from .sender import _steps as st
    return st(lead)


def e1_of(s: Session, lead: MetroLead) -> MetroTouch | None:
    """The lead's E1: the first email of its current chain (never a reply in the thread)."""
    steps = _steps(lead)
    for t in s.query(MetroTouch).filter(MetroTouch.lead_id == lead.id, MetroTouch.cycle == lead.current_cycle,
                                        MetroTouch.channel == "email").order_by(MetroTouch.step).all():
        if not (steps.get(t.step) or {}).get("reply"):
            return t
    return None


def e1_choices(s: Session, mc: MetroMailCampaign) -> list[dict]:
    """The approved E1s Oleh can pick for the test (the first one is taken when he does not pick)."""
    from .sender import lead_ids_of
    out = []
    ids = lead_ids_of(mc)
    for lead in s.query(MetroLead).filter(MetroLead.id.in_(ids)).order_by(MetroLead.id).all() if ids else []:
        t = e1_of(s, lead)
        if t is not None and (t.approved_at or t.send_anyway_at) and (t.body or "").strip() and (t.subject or "").strip():
            out.append({"touch_id": t.id, "lead_id": lead.id, "lead": lead.full_name, "company": lead.company_name, "subject": t.subject,
                        "status": t.status})
    return out


def rendered(s: Session, mc: MetroMailCampaign, t: MetroTouch) -> dict:
    """The E1 exactly as sender.run builds it (the From and the To aside): subject, plain text, HTML, the message."""
    from .sender import _case
    lead = s.get(MetroLead, t.lead_id)
    m = s.get(MetroSender, mc.sender_id) if mc.sender_id else None
    cfg = mailboxes.config(m) if m else {}
    job = (_steps(lead).get(t.step) or {}).get("job")
    plain, html_doc = render.render(t.body or "", _case(s, t), job=job, signature=cfg.get("signature"))
    frm = cfg.get("address") or "metro@localhost.test"
    msg = render.build_message(from_addr=frm, from_name=cfg.get("from_name"), to_addr="check@localhost.test", subject=t.subject or "",
                               plain=plain, html_doc=html_doc, message_id="<spamtest@localhost.test>")
    return {"subject": t.subject or "", "plain": plain, "html": html_doc, "msg": msg}


URL = re.compile(r"https?://[^\s()<>\"']+", re.I)
HREF = re.compile(r"""href\s*=\s*["']([^"']+)["']""", re.I)


def links(plain: str, html_doc: str) -> list[str]:
    found = [u.rstrip(".,;:!?") for u in URL.findall(plain or "")] + HREF.findall(html_doc or "")
    return list(dict.fromkeys(u.rstrip("/").lower() for u in found))


def shape(s: Session, mc: MetroMailCampaign) -> str:
    """The campaign's E1 shape: per E1 (any status), whether it carries a case link and how many links it has, plus the render
    version. Editing the words keeps it; adding a link, a case or a signature URL changes it (the test then no longer stands for
    what goes out)."""
    from .sender import lead_ids_of
    ids = lead_ids_of(mc)
    kinds = set()
    for lead in s.query(MetroLead).filter(MetroLead.id.in_(ids)).all() if ids else []:
        t = e1_of(s, lead)
        if t is None:
            continue
        r = rendered(s, mc, t)
        kinds.add((bool(t.case_link_id), len(links(r["plain"], r["html"]))))
    raw = json.dumps([SHAPE_VERSION, sorted(kinds)])
    return hashlib.sha256(raw.encode()).hexdigest()[:20]


# ───────────────────────── the free checks ─────────────────────────

def nslookup_txt(name: str) -> list[str] | None:
    """TXT records of a name through the system's nslookup (Windows and Linux). [] = none; None = the lookup itself failed."""
    try:
        p = subprocess.run(["nslookup", "-type=TXT", name], capture_output=True, text=True, timeout=10, encoding="utf-8", errors="replace")
    except (OSError, subprocess.TimeoutExpired):
        return None
    return parse_nslookup(p.stdout or "", p.stderr or "")


def parse_nslookup(out: str, err: str = "") -> list[str] | None:
    chunks = re.split(r"text\s*=\s*", out)
    if len(chunks) > 1:
        recs = []
        for ch in chunks[1:]:
            parts = re.findall(r'"((?:[^"\\]|\\.)*)"', ch.split("\n\n")[0])
            if parts:
                recs.append("".join(parts))
        return recs
    both = (out + "\n" + err).lower()
    if any(x in both for x in ("can't find", "non-existent", "nxdomain", "no answer", "can not find", "no text record")):
        return []
    if "server:" in both and "address" in both:
        return []
    return None


LOOKUP: Callable[[str], list[str] | None] = nslookup_txt        # tests replace it (no network)


def dns_checks(domain: str, lookup: Callable[[str], list[str] | None] | None = None) -> list[dict]:
    look = lookup or LOOKUP
    out = []
    domain = (domain or "").strip().lower()
    if not domain:
        return [{"key": "dns", "level": "warn", "text": "No sending domain (the mailbox has no address)."}]
    spf = look(domain)
    if spf is None:
        out.append({"key": "spf", "level": "warn", "text": f"SPF: the DNS lookup of {domain} failed (look it up by hand)."})
    else:
        recs = [r for r in spf if r.strip().lower().startswith("v=spf1")]
        out.append({"key": "spf", "level": "ok" if len(recs) == 1 else "warn",
                    "text": (f"SPF record of {domain}: present ({recs[0][:90]})" if len(recs) == 1 else
                             f"SPF record of {domain}: {len(recs)} records (there must be exactly one)" if recs else
                             f"SPF record of {domain}: missing. Ask the hosting for the record to publish.")})
    dm = look(f"_dmarc.{domain}")
    if dm is None:
        out.append({"key": "dmarc", "level": "warn", "text": f"DMARC: the DNS lookup of _dmarc.{domain} failed (look it up by hand)."})
    else:
        recs = [r for r in dm if r.strip().lower().startswith("v=dmarc1")]
        pol = re.search(r"\bp\s*=\s*(\w+)", recs[0], re.I).group(1).lower() if recs and re.search(r"\bp\s*=\s*(\w+)", recs[0], re.I) else None
        out.append({"key": "dmarc", "level": "ok" if recs else "warn",
                    "text": (f"DMARC record of {domain}: present (policy {pol or 'not set'})" if recs else
                             f"DMARC record of {domain}: missing. Publish one at _dmarc.{domain} (start with p=none).")})
    return out


def message_checks(subject: str, plain: str, html_doc: str, msg: EmailMessage | None = None) -> list[dict]:
    out = []
    ls = links(plain, html_doc)
    out.append({"key": "links", "level": "warn" if len(ls) > MAX_LINKS else "ok",
                "text": f"Links: {len(ls)}" + (f" (more than {MAX_LINKS}: filters read many links as a newsletter)" if len(ls) > MAX_LINKS else "")})
    atts = list(msg.iter_attachments()) if msg is not None else []
    out.append({"key": "attachment", "level": "warn" if atts else "ok",
                "text": f"Attachments: {len(atts)} (a first email should carry none)" if atts else "Attachments: none"})
    text_only = re.sub(r"<[^>]+>", " ", html_doc or "")
    words_html = re.findall(r"\w{2,}", re.sub(r"&\w+;", " ", text_only))
    image_only = (bool(re.search(r"<img\b", html_doc or "", re.I)) and len(words_html) < 5) or not (plain or "").strip()
    out.append({"key": "image_only", "level": "warn" if image_only else "ok",
                "text": "The body is image-only or empty" if image_only else "The body is text"})
    letters = re.findall(r"[A-Za-zА-Яа-яІіЇїЄєҐґ]", subject or "")
    caps = len(letters) >= 4 and all(c.isupper() for c in letters)
    out.append({"key": "caps", "level": "warn" if caps else "ok", "text": "The subject is ALL CAPS" if caps else "The subject is not all caps"})
    hay = f"{subject}\n{plain}".lower()
    hits = [w for w in SPAM_WORDS if _has(hay, w)]
    out.append({"key": "words", "level": "warn" if hits else "ok",
                "text": ("Spam-trigger words: " + ", ".join(f'"{w}"' for w in hits)) if hits else "No spam-trigger words (spam_words.py)"})
    return out


def _has(hay: str, w: str) -> bool:
    """A phrase on word boundaries; one that starts or ends with a sign ("$$$", "!!!", "100% free") as plain text."""
    if re.match(r"\w", w) and re.search(r"\w$", w):
        return re.search(r"(?<!\w)" + re.escape(w) + r"(?!\w)", hay) is not None
    return w in hay


def parse_auth(header: str | None) -> dict:
    """SPF / DKIM / DMARC out of Authentication-Results. A method with any pass is a pass (several DKIM signatures); else the
    first value. Missing = None."""
    out = {}
    for meth in ("spf", "dkim", "dmarc"):
        vals = [v.lower() for v in re.findall(rf"\b{meth}\s*=\s*([A-Za-z]+)", header or "", re.I)]
        out[meth] = "pass" if "pass" in vals else (vals[0] if vals else None)
    return out


# ───────────────────────── the test ─────────────────────────

def _j(text, default):
    try:
        return json.loads(text) if text else default
    except ValueError:
        return default


def latest(s: Session, campaign_id: int, sender_id: int) -> MetroSpamTest | None:
    return (s.query(MetroSpamTest).filter(MetroSpamTest.campaign_id == campaign_id, MetroSpamTest.sender_id == sender_id)
            .order_by(MetroSpamTest.id.desc()).first())


def begin(s: Session, mc_id: int, touch_id: int | None = None, now: datetime | None = None) -> MetroSpamTest:
    """Check it can go and write the test row (verdict "sending"). The sends themselves are carry_out()."""
    from .sender import Job
    mc = s.get(MetroMailCampaign, mc_id)
    if mc is None:
        raise LookupError("no such email campaign")
    m = s.get(MetroSender, mc.sender_id) if mc.sender_id else None
    if m is None or m.kind != "email":
        raise TestError("choose the campaign's mailbox first")
    if not check_addresses(s):
        raise TestError("no check address yet: add one Gmail and one Outlook address of yours in Settings > Mailboxes (spam test)")
    if Job.state.get("running") or Job.lock.locked():
        raise TestError("a send is going: wait for it (or Stop it), then run the test")
    choices = e1_choices(s, mc)
    if not choices:
        raise TestError("no approved E1 in this campaign to test with (approve a chain first)")
    pick = next((c for c in choices if c["touch_id"] == touch_id), None) if touch_id else choices[0]
    if pick is None:
        raise TestError("that email is not an approved E1 of this campaign")
    t = s.get(MetroTouch, pick["touch_id"])
    old = latest(s, mc.campaign_id, m.id)
    if old is not None and old.verdict == "sending" and (now or utcnow()) - (old.created_at or utcnow()) < timedelta(minutes=10):
        raise TestError("a spam test is being sent right now")
    st = MetroSpamTest(campaign_id=mc.campaign_id, mail_campaign_id=mc.id, sender_id=m.id, lead_id=t.lead_id, touch_id=t.id,
                       subject=t.subject, shape=shape(s, mc), box=box_fp(m), verdict="sending", created_at=now or utcnow())
    s.add(st)
    s.commit()
    return st


def carry_out(test_id: int, *, lookup=None, sleep=time.sleep, gap=None, now: datetime | None = None) -> dict:
    """The free checks, then the E1 to each check address through sender.run (send log, cap, TEST MODE). Verdict "pending" when
    at least one went; else "refuse" with the reasons."""
    from . import sender
    with _lock:
        with Session(get_engine()) as s:
            st = s.get(MetroSpamTest, test_id)
            mc = s.get(MetroMailCampaign, st.mail_campaign_id)
            m = s.get(MetroSender, st.sender_id)
            t = s.get(MetroTouch, st.touch_id)
            cfg = mailboxes.config(m)
            r = rendered(s, mc, t)
            checks = message_checks(r["subject"], r["plain"], r["html"], r["msg"])
            checks += dns_checks(str(cfg.get("address") or "").rsplit("@", 1)[-1], lookup)
            st.checks_json = json.dumps(checks, ensure_ascii=False)
            s.commit()
            addrs = check_addresses(s)
            mc_id, tid = mc.id, t.id
        sent = []
        for to in addrs:
            entry = {"to": to}
            try:
                res = sender.run(mc_id, touch_ids=[tid], test_to=to, max_per_run=1, source="spam_test", sleep=sleep, gap=gap)
                row = next((x for x in res["results"]), None)
                if row and row.get("status") == "sent":
                    entry.update(message_id=row["message_id"], sent_at=(now or utcnow()).isoformat())
                else:
                    entry["error"] = (row or {}).get("reason") or res.get("error") or "not sent"
            except sender.Refused as e:
                entry["error"] = str(e)
            sent.append(entry)
        with Session(get_engine()) as s:
            st = s.get(MetroSpamTest, test_id)
            st.sent_to_json = json.dumps(sent, ensure_ascii=False)
            st.verdict = "pending"
            decide(st, now)
            s.commit()
            return view(st, now)


def start(mc_id: int, touch_id: int | None = None) -> dict:
    """The button: the row at once, the checks and the sends in the background."""
    with Session(get_engine()) as s:
        st = begin(s, mc_id, touch_id)
        tid = st.id
        out = view(st)
    threading.Thread(target=lambda: _bg(tid), name="metro-spam-test", daemon=True).start()
    return out


def _bg(tid: int) -> None:
    try:
        carry_out(tid)
    except Exception as e:                                   # noqa: BLE001 - recorded, never silent
        with Session(get_engine()) as s:
            st = s.get(MetroSpamTest, tid)
            if st is not None:
                st.verdict, st.reason = "refuse", f"The test could not run: {type(e).__name__}: {e}. {FIX['not_sent']}"
                s.commit()


def _sent(st: MetroSpamTest) -> list[dict]:
    return [x for x in _j(st.sent_to_json, []) if x.get("message_id")]


def _age_min(entry: dict, now: datetime) -> float:
    try:
        return (now - datetime.fromisoformat(entry["sent_at"])).total_seconds() / 60
    except (KeyError, ValueError, TypeError):
        return 0.0


def report(s: Session, test_id: int, address: str, folder: str, now: datetime | None = None) -> MetroSpamTest:
    """Oleh's word on where it landed in one check inbox."""
    now = now or utcnow()
    st = s.get(MetroSpamTest, test_id)
    if st is None:
        raise LookupError("no such spam test")
    if folder not in FOLDERS:
        raise TestError(f"where it landed is one of: {', '.join(FOLDER_TEXT[f] for f in FOLDERS)}")
    entry = next((x for x in _sent(st) if x["to"] == str(address or "").strip().lower()), None)
    if entry is None:
        raise TestError("the test did not go to that address")
    if folder == "not_arrived" and _age_min(entry, now) < NOT_ARRIVED_MINUTES:
        left = int(NOT_ARRIVED_MINUTES - _age_min(entry, now)) + 1
        raise TestError(f"give it {NOT_ARRIVED_MINUTES} minutes ({left} left) and look in every folder, Spam too")
    res = _j(st.results_json, {})
    prev = res.get(entry["to"]) or {}
    res[entry["to"]] = {**prev, "folder": folder, "how": "manual", "at": now.isoformat()}
    st.results_json = json.dumps(res, ensure_ascii=False)
    if st.verdict in ("warning", "pass") and folder != prev.get("folder"):
        st.confirmed_at = None
    decide(st, now)
    s.commit()
    return st


def classify_folder(name: str, flags: str = "") -> str:
    n, f = (name or "").lower(), (flags or "").lower()
    if n == "inbox":
        return "inbox"
    if "\\junk" in f or re.search(r"spam|junk|bulk|спам", n):
        return "spam"
    if re.search(r"promo|newsletter|social|updates|forums", n):
        return "promotions"
    return "other"


def read_mailbox(s: Session, test_id: int, now: datetime | None = None) -> MetroSpamTest:
    """Look the test up in each check mailbox over IMAP (by Message-ID): the folder and Authentication-Results. A hand answer is
    kept (the auth result is added to it). Not found after 30 minutes = Not arrived."""
    from . import transport as tr
    now = now or utcnow()
    st = s.get(MetroSpamTest, test_id)
    if st is None:
        raise LookupError("no such spam test")
    boxes = {mailboxes.config(m).get("address", "").lower(): m for m in check_mailboxes(s)}
    res = _j(st.results_json, {})
    for entry in _sent(st):
        to = entry["to"]
        prev = res.get(to) or {}
        m = boxes.get(to)
        if m is None:
            res[to] = {**prev, "note": "no check mailbox for this address: tell Metro by hand"}
            continue
        pw = mailboxes.password(m.id)
        if not pw:
            res[to] = {**prev, "note": "the check mailbox has no password yet (Settings > Mailboxes)"}
            continue
        cfg = mailboxes.config(m)
        try:
            found = tr.FACTORY(cfg, pw).find_message(entry["message_id"])
        except (tr.MailError, OSError) as e:
            res[to] = {**prev, "note": f"could not read the check mailbox: {e}"}
            continue
        if not found.get("folder"):
            if _age_min(entry, now) >= NOT_ARRIVED_MINUTES:
                res[to] = {**prev, "folder": prev.get("folder") if prev.get("how") == "manual" else "not_arrived", "how": prev.get("how") or "imap",
                           "note": f"not found in any folder after {NOT_ARRIVED_MINUTES} minutes", "at": now.isoformat()}
            else:
                res[to] = {**prev, "note": f"not there yet ({int(_age_min(entry, now))} min): read again in a few minutes"}
            continue
        kind = classify_folder(found["folder"], found.get("flags", ""))
        if kind == "inbox" and is_gmail(cfg):
            kind = "inbox_check"
        auth = parse_auth(found.get("auth"))
        if prev.get("how") == "manual":
            res[to] = {**prev, "auth": auth, "imap_folder": found["folder"], "at_imap": now.isoformat()}
        else:
            res[to] = {"folder": kind, "how": "imap", "imap_folder": found["folder"], "auth": auth, "at": now.isoformat(),
                       "note": FOLDER_TEXT["inbox_check"] if kind == "inbox_check" else
                       (f"found in {found['folder']}" if kind == "other" else "")}
    st.results_json = json.dumps(res, ensure_ascii=False)
    decide(st, now)
    s.commit()
    return st


def confirm(s: Session, test_id: int, now: datetime | None = None) -> MetroSpamTest:
    """Promotions (a warning): Oleh confirms and may start."""
    now = now or utcnow()
    st = s.get(MetroSpamTest, test_id)
    if st is None:
        raise LookupError("no such spam test")
    if st.verdict != "warning":
        raise TestError("only a warning (Promotions) is confirmed; a refusal needs a fix and a new test")
    st.confirmed_at = now
    decide(st, now)
    s.commit()
    return st


def decide(st: MetroSpamTest, now: datetime | None = None) -> str:
    """The verdict from where each test email landed and its SPF / DKIM / DMARC."""
    now = now or utcnow()
    if st.verdict == "sending":
        return st.verdict
    all_to = _j(st.sent_to_json, [])
    sent = [x for x in all_to if x.get("message_id")]
    res = _j(st.results_json, {})
    bad, waiting, warn = [], [], []
    if not sent:
        errs = "; ".join(f"{x['to']}: {x.get('error')}" for x in all_to) or "no check address"
        bad.append(f"Not sent ({errs}). {FIX['not_sent']}")
    for x in sent:
        r = res.get(x["to"]) or {}
        f = r.get("folder")
        for meth, val in (r.get("auth") or {}).items():
            if val in AUTH_FAIL:
                bad.append(f"{x['to']}: {meth.upper()} {val}. {FIX[meth]}")
        if f == "spam":
            bad.append(f"{x['to']}: landed in Spam. {FIX['spam']}")
        elif f == "not_arrived":
            bad.append(f"{x['to']}: not arrived. {FIX['not_arrived']}")
        elif f in (None, "inbox_check"):
            waiting.append(x["to"])
        elif f in ("promotions", "other"):
            warn.append(f"{x['to']}: {FOLDER_TEXT[f]}{' (' + r['imap_folder'] + ')' if f == 'other' and r.get('imap_folder') else ''}")
    was = st.verdict
    if bad:
        st.verdict, st.reason, st.valid_until = "refuse", " ".join(bad), None
    elif waiting:
        st.verdict, st.reason, st.valid_until = "pending", "Waiting for where it landed: " + ", ".join(waiting), None
    elif warn:
        st.verdict, st.reason = "warning", ("Not the Inbox: " + "; ".join(warn) + ". " + (
            f"Confirmed by you on {st.confirmed_at.strftime('%Y-%m-%d %H:%M')} UTC: sending is open." if st.confirmed_at else
            "It may still be read; confirm to start, or change the email and test again."))
        st.valid_until = (st.confirmed_at + timedelta(days=VALID_DAYS)) if st.confirmed_at else None
    else:
        st.verdict, st.reason = "pass", "Every test email landed in the Inbox."
        if was != "pass" or st.valid_until is None:
            st.valid_until = now + timedelta(days=VALID_DAYS)
    if st.verdict != was or st.decided_at is None:
        st.decided_at = now
    return st.verdict


def gate(s: Session, mc: MetroMailCampaign, now: datetime | None = None) -> dict:
    """{"ok", "reason", "test"}: may this email campaign send (not a test send) from its mailbox now?"""
    now = now or utcnow()
    m = s.get(MetroSender, mc.sender_id) if mc.sender_id else None
    if m is None:
        return {"ok": False, "reason": "no mailbox chosen", "test": None}
    st = latest(s, mc.campaign_id, m.id)
    v = view(st, now) if st is not None else None
    addr = mailboxes.config(m).get("address")
    if st is None:
        return {"ok": False, "reason": f"No spam test yet for this campaign from {addr}: run the spam test first.", "test": None}
    if st.verdict == "sending":
        return {"ok": False, "reason": "The spam test is being sent.", "test": v}
    if st.verdict == "pending":
        return {"ok": False, "reason": "The spam test waits for where it landed (Inbox / Promotions / Spam / Not arrived).", "test": v}
    if st.verdict == "refuse":
        return {"ok": False, "reason": f"The spam test failed: {st.reason}", "test": v}
    if st.verdict == "warning" and not st.confirmed_at:
        return {"ok": False, "reason": "The spam test landed in Promotions: confirm to start, or change the email and test again.", "test": v}
    if st.valid_until is None or now > st.valid_until:
        return {"ok": False, "reason": f"The spam test pass ran out on {(st.valid_until or now).strftime('%Y-%m-%d')} "
                                       f"(valid {VALID_DAYS} days): run it again.", "test": v}
    if st.box != box_fp(m):
        return {"ok": False, "reason": f"The mailbox {addr} changed since the spam test (address, From name, SMTP, user or signature): "
                                       "run it again.", "test": v}
    if st.shape != shape(s, mc):
        return {"ok": False, "reason": "The campaign's E1 changed shape since the spam test (a link or a case added or removed): run it "
                                       "again.", "test": v}
    return {"ok": True, "reason": f"Spam test {'passed' if st.verdict == 'pass' else 'confirmed (Promotions)'}, valid until "
                                  f"{st.valid_until.strftime('%Y-%m-%d %H:%M')} UTC.", "test": v}


def view(st: MetroSpamTest | None, now: datetime | None = None) -> dict | None:
    if st is None:
        return None
    now = now or utcnow()
    res = _j(st.results_json, {})
    rows = []
    for x in _j(st.sent_to_json, []):
        r = res.get(x["to"]) or {}
        rows.append({"to": x["to"], "message_id": x.get("message_id"), "error": x.get("error"), "sent_at": x.get("sent_at"),
                     "folder": r.get("folder"), "folder_text": FOLDER_TEXT.get(r.get("folder") or "", ""), "how": r.get("how"),
                     "auth": r.get("auth"), "note": r.get("note"), "imap_folder": r.get("imap_folder"),
                     "not_arrived_ok": bool(x.get("message_id")) and _age_min(x, now) >= NOT_ARRIVED_MINUTES})
    return {"id": st.id, "campaign_id": st.campaign_id, "mail_campaign_id": st.mail_campaign_id, "sender_id": st.sender_id,
            "lead_id": st.lead_id, "touch_id": st.touch_id, "subject": st.subject, "verdict": st.verdict, "reason": st.reason,
            "addresses": rows, "checks": _j(st.checks_json, []),
            "confirmed_at": st.confirmed_at.isoformat() if st.confirmed_at else None,
            "valid_until": st.valid_until.isoformat() if st.valid_until else None,
            "created_at": st.created_at.isoformat() if st.created_at else None}
