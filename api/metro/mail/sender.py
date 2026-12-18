"""The Email Wizard's sender: what may be sent (a plan with a reason for every row) and the send run. DevScout's safety model
(baba-leada gmail-sender.js, docs/gmail-sender.md) ported to Python and to Metro's data:

  * TEST MODE, ON by default and owned by the server (setting `email_test_mode`): only the mailbox's test addresses are reachable,
    checked again for EVERY message right before it goes, whatever the page sent. Turning it off is a separate confirmed call.
  * Per-run limit (`email_max_per_run`, default 10, at most 50) and a daily cap per mailbox (mailboxes.cap_today: the warm-up default
    or the mailbox's setting), counted over the rolling 24 hours from the send log itself, never from a separate counter.
  * A random 60-180 s gap between two emails (never before the first), Stop checked every second of it.
  * Stop at the first real error (the rows after it are left, never retried by this run). A message the server may or may not have
    taken is UNCONFIRMED and never retried; so is an attempt a crash left half done.
  * The send log fails CLOSED: journal.health() must be ok; the attempt is written to the journal (fsync) and to metro_send_log
    (unique key per lead + cycle + step) BEFORE the SMTP call. Idempotent: a row whose key is in the log is never sent again.
  * Plain text plus a minimal HTML part (render.py); own Message-ID; a reply in the thread carries In-Reply-To / References from
    the stored Message-IDs; a copy goes to Sent by IMAP APPEND (a failed copy is noted, it does not stop the run).
  * Never two emails to one company on one calendar day; never an email to a person less than 2 days after the last one.
What may be sent at all (METRO_TASK P5 A2): an APPROVED message (or one with "Send anyway" and its date), to a sendable address
(verified or domain_ok; a catch-all only after Oleh marked it verified), never a suppressed address or company, never a company with
a reply. An email wave marked "only if no reply" (P4b, connected leads) waits until the LinkedIn wave is over with no reply.
"""
from __future__ import annotations

import hashlib
import json
import random
import threading
import time
from datetime import date, datetime, timedelta
from typing import Callable

from sqlalchemy.orm import Session

from .. import progress
from ..db import (MetroCaseLink, MetroCompany, MetroLead, MetroMailCampaign, MetroReply, MetroSendLog, MetroSender, MetroTouch,
                  get_engine, get_setting, utcnow)
from ..emailfinder import email_sendable
from ..gate import today as kyiv_today
from ..suppression import is_suppressed
from ..holidays import lead_is_canadian
from ..writing import add_working_days
from . import bounces, journal, mailboxes, render
from . import transport as tr

MIN_DAYS_BETWEEN = 2            # DevScout (26 Nov, Task 50 item 8): never less than 2 calendar days after the last email to a person
HARD_MAX_PER_RUN = 50
TEST_GAP = (10, 30)             # a test send to Oleh's own address: shorter gaps (still a gap)
REASON_TEXT = {
    "sent": "sent", "unconfirmed": "unconfirmed: the server may have taken it; never retried (check Sent by hand)",
    "failed_before": "the last attempt failed before the server took it; it goes again with the next send",
    "cancelled": "cancelled (a reply or an opt-out stopped the company)", "not_approved": "not approved (Approve, or Send anyway)",
    "held": "held (a colleague is the company's contact)", "no_text": "no subject or text",
    "li_wave": "waiting: the LinkedIn wave is not over (this email goes only if LinkedIn got no reply)",
}


class Refused(Exception):
    """The run cannot start (log damaged, no password, a run already going ...): nothing was sent."""


def _notes(lead: MetroLead) -> dict:
    try:
        return json.loads(lead.chain_json) if lead.chain_json else {}
    except ValueError:
        return {}


def _steps(lead: MetroLead) -> dict[int, dict]:
    return {int(x["step"]): x for x in (_notes(lead).get("plan") or {}).get("steps", []) if "step" in x}


def _day(dt: datetime | None) -> str | None:
    return kyiv_today(dt) if dt else None


def _case(s: Session, t: MetroTouch) -> dict | None:
    if not t.case_link_id:
        return None
    c = s.get(MetroCaseLink, t.case_link_id)
    return {"id": c.id, "title": c.title, "url": c.url} if c else None


def send_key(t: MetroTouch) -> str:
    return f"email:{t.lead_id}:{t.cycle}:{t.step}"


def fingerprint(lead: MetroLead, t: MetroTouch) -> str:
    """What a schedule must find unchanged at its time: address, subject, text, case, approval."""
    raw = "\x01".join(str(x or "") for x in (lead.email, t.subject, t.body, t.case_link_id, t.approved_at, t.send_anyway_at, t.status))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]


def lead_ids_of(mc: MetroMailCampaign) -> list[int]:
    try:
        return [int(x) for x in json.loads(mc.lead_ids_json or "[]")]
    except (ValueError, TypeError):
        return []


# ───────────────────────── the plan ─────────────────────────

def company_replied(s: Session, lead: MetroLead) -> bool:
    ids = [lead.id] if not lead.company_id else [x for (x,) in s.query(MetroLead.id).filter(MetroLead.company_id == lead.company_id).all()]
    return s.query(MetroReply.id).filter(MetroReply.lead_id.in_(ids), MetroReply.kind.in_(("reply", "opt_out", "hand_contact"))).first() is not None


def suppression_reason(s: Session, lead: MetroLead, company: MetroCompany | None) -> str | None:
    hits = [h for h in is_suppressed(s, email=lead.email, member_id=lead.member_id, profile_url=lead.profile_url,
                                     domain=(company.domain if company else None), company=(company.name if company else lead.company_name))
            if (h.get("strength") or "hard") == "hard"]
    if not hits and lead.email and company and company.domain and bounces.domain_of(lead.email) != (company.domain or "").lower():
        hits = [h for h in is_suppressed(s, email=lead.email) if (h.get("strength") or "hard") == "hard"]
    return f"suppressed ({hits[0]['kind']}: {hits[0].get('reason') or 'never contact'})" if hits else None


def address_reason(lead: MetroLead) -> str | None:
    if not lead.email:
        return "no email address"
    if not render.valid_address(lead.email):
        return "the address is not valid"
    if email_sendable(lead):
        return None
    st = lead.email_status or "unverified"
    return {"catch_all": "catch-all address: mark it verified first (\"I verified it\")", "invalid": "the address is invalid (bounced or refused)",
            "unverified": "the address is not checked yet (domain check or verified)"}.get(st, f"address status {st}")


def lead_rows(s: Session, lead: MetroLead, today: str, log: dict[str, MetroSendLog]) -> list[dict]:
    """Every email touch of the lead's current cycle with its status and reason. Pure reading."""
    steps = _steps(lead)
    company = s.get(MetroCompany, lead.company_id) if lead.company_id else None
    ca = lead_is_canadian(lead, company)        # P10 Part B 1: Canada Day too
    touches = s.query(MetroTouch).filter(MetroTouch.lead_id == lead.id, MetroTouch.cycle == lead.current_cycle).order_by(MetroTouch.step).all()
    emails = [t for t in touches if t.channel == "email"]
    lis = [t for t in touches if t.channel == "linkedin"]
    lead_block = (f"stopped: {lead.stopped_reason}" if lead.stopped_reason else
                  f"not usable ({lead.status})" if lead.status != "new" else
                  REASON_TEXT["held"] if lead.account_role == "held" else
                  "the company replied (every channel stops)" if company_replied(s, lead) else
                  suppression_reason(s, lead, company) or address_reason(lead))
    sent_at = {t.step: t.sent_at for t in emails if t.status == "sent" and t.sent_at}
    last_sent = max(sent_at.values()) if sent_at else None
    roots: dict[str, MetroTouch] = {}
    out, prev_unsent = [], None
    for t in emails:
        st = steps.get(t.step) or {}
        thread = st.get("thread") or ("A" if not st.get("reply") else "A")
        if not st.get("reply") or thread not in roots:
            roots.setdefault(thread, t)
        root = roots.get(thread)
        subject = render.reply_subject(root.subject) if (st.get("reply") and root is not None and root is not t) else (t.subject or "")
        row = {"touch_id": t.id, "lead_id": lead.id, "step": t.step, "job": st.get("job"), "thread": thread, "reply": bool(st.get("reply")),
               "subject": subject, "to": lead.email, "only_if_no_reply": bool(st.get("only_if_no_reply")), "due": None,
               "status": "blocked", "reason": "", "sent_at": t.sent_at.isoformat() if t.sent_at else None, "message_id": t.message_id}
        lg = log.get(send_key(t))
        if t.status == "sent" or (lg is not None and lg.outcome == "sent"):
            row.update(status="sent", reason=REASON_TEXT["sent"])
        elif t.status == "unconfirmed" or (lg is not None and lg.outcome in ("unconfirmed", "pending")):
            row.update(status="unconfirmed", reason=REASON_TEXT["unconfirmed"])
        elif t.status == "cancelled":
            row.update(status="blocked", reason=REASON_TEXT["cancelled"])
        elif lead_block:
            row.update(status="blocked", reason=lead_block)
        elif not (t.approved_at or t.send_anyway_at):
            row.update(status="blocked", reason=REASON_TEXT["not_approved"])
        elif not (t.body or "").strip() or not subject.strip():
            row.update(status="blocked", reason=REASON_TEXT["no_text"])
        elif prev_unsent is not None:
            row.update(status="waiting", reason=f"waiting for step {prev_unsent} to go first")
        else:
            due = due_date(steps, t, emails, lis, today, ca)
            if due is None:
                row.update(status="waiting", reason=REASON_TEXT["li_wave"])
            else:
                if last_sent is not None:
                    due = max(due, (date.fromisoformat(_day(last_sent)) + timedelta(days=MIN_DAYS_BETWEEN)).isoformat())
                    due = add_working_days(due, 0, ca)
                row["due"] = due
                if due > today:
                    row.update(status="not_due", reason=f"due {due}")
                else:
                    row.update(status="due", reason=("due now" if not (lg is not None and lg.outcome == "failed") else REASON_TEXT["failed_before"]))
        if row["status"] != "sent" and prev_unsent is None:
            prev_unsent = t.step
        out.append(row)
    return out


def due_date(steps: dict[int, dict], t: MetroTouch, emails: list[MetroTouch], lis: list[MetroTouch], today: str,
             canada: bool = False) -> str | None:
    """The Kyiv day this email is due (working days; a weekend or a US holiday moves to the next working day; Canada Day too for a
    Canadian lead), or None while the LinkedIn wave is not over."""
    st = steps.get(t.step) or {}
    sent = [e for e in emails if e.status == "sent" and e.sent_at]
    first = emails[0] if emails else t
    if st.get("only_if_no_reply"):
        live_li = [x for x in lis if x.status != "cancelled"]
        if any(x.status != "sent" or not x.sent_at for x in live_li):
            return None
        end = max((x.sent_at for x in live_li), default=None)
        li_wd = max([int((steps.get(x.step) or {}).get("wd") or 0) for x in live_li] or [0])
        anchor = _day(end) if end else today
        return add_working_days(anchor, max(0, int(st.get("wd") or 0) - li_wd), canada)
    if t.id == first.id or not sent:
        return add_working_days(today, 0, canada) if t.id == first.id else None
    f_st = steps.get(first.step) or {}
    if first.sent_at is None:
        return None
    gap = int(st.get("day") or 0) - int(f_st.get("day") or 0)
    if st.get("day_unit") == "working":
        return add_working_days(_day(first.sent_at), max(0, gap), canada)
    return add_working_days((date.fromisoformat(_day(first.sent_at)) + timedelta(days=max(0, gap))).isoformat(), 0, canada)


def campaign_rows(s: Session, mc: MetroMailCampaign, today: str | None = None) -> list[dict]:
    today = today or kyiv_today()
    ids = lead_ids_of(mc)
    keys = [f"email:{lid}:" for lid in ids]
    log = {}
    if ids:
        for r in s.query(MetroSendLog).filter(MetroSendLog.channel == "email", MetroSendLog.lead_id.in_(ids)).all():
            log[r.idempotency_key] = r
    out = []
    for lead in s.query(MetroLead).filter(MetroLead.id.in_(ids)).order_by(MetroLead.id).all() if ids else []:
        for r in lead_rows(s, lead, today, log):
            r.update(lead=lead.full_name, company=lead.company_name)
            out.append(r)
    del keys
    return out


def used_24h(s: Session, sender_id: int, now: datetime | None = None) -> int:
    since = (now or utcnow()) - timedelta(hours=24)
    return s.query(MetroSendLog).filter(MetroSendLog.sender_id == sender_id, MetroSendLog.channel == "email",
                                        MetroSendLog.outcome.in_(("sent", "unconfirmed", "pending")),
                                        MetroSendLog.attempted_at >= since).count()


def test_targets(s: Session, cfg: dict) -> list[str]:
    """Who a test send and TEST MODE may reach: the mailbox's test addresses and (P7 Part B) Oleh's spam-test check addresses."""
    from .spamtest import check_addresses
    return list(dict.fromkeys(mailboxes.test_addresses(cfg) + check_addresses(s)))


def test_mode(s: Session) -> bool:
    v = get_setting(s, "email_test_mode", True)
    return v is not False                     # anything but an explicit False (a damaged value too) means TEST MODE ON


def preflight(s: Session, mc: MetroMailCampaign, rows: list[dict] | None = None) -> dict:
    """What Oleh sees before he sends: test mode, cap left, replies found, sendable addresses, the journal."""
    rows = rows if rows is not None else campaign_rows(s, mc)
    m = s.get(MetroSender, mc.sender_id) if mc.sender_id else None
    lines = []
    tm = test_mode(s)
    j = journal.health(s)
    if not j["ok"]:
        lines.append({"level": "bad", "text": j["reason"]})
    if m is None:
        lines.append({"level": "bad", "text": "No mailbox chosen for this campaign (Settings > Mailboxes, then pick it here)."})
        cap = {"cap": 0}
        left = 0
    else:
        cfg = mailboxes.config(m)
        cap = mailboxes.cap_today(cfg, kyiv_today())
        left = max(0, cap["cap"] - used_24h(s, m.id))
        if not mailboxes.password(m.id):
            lines.append({"level": "bad", "text": f"Mailbox {cfg.get('address')} has no password yet (Settings > Mailboxes)."})
        if not m.active:
            lines.append({"level": "bad", "text": f"Mailbox {cfg.get('address')} is switched off."})
        if tm:
            ta = mailboxes.test_addresses(cfg)
            lines.append({"level": "warn" if ta else "bad", "text": (f"TEST MODE is ON: only {', '.join(ta)} can receive email." if ta else
                                                                     "TEST MODE is ON and the mailbox has no test address: nothing can be sent.")})
        else:
            lines.append({"level": "warn", "text": "TEST MODE is OFF: emails go to the real people."})
        from .spamtest import gate
        g = gate(s, mc)
        lines.append({"level": "ok" if g["ok"] else "bad", "text": g["reason"], "key": "spam_test"})
        lines.append({"level": "ok" if left else "warn", "text": f"Daily cap {cap['cap']} ({cap['source']}"
                      + (f", warm-up day {cap['warmup_day']} of {mailboxes.WARMUP_DAYS}" if cap["source"] == "warm-up" else "")
                      + f"): {left} left in the last 24 hours."})
    due = [r for r in rows if r["status"] == "due"]
    lines.append({"level": "ok", "text": f"{len(due)} due now, {sum(1 for r in rows if r['status'] == 'not_due')} later, "
                                         f"{sum(1 for r in rows if r['status'] == 'sent')} sent."})
    replied = sum(1 for r in rows if "replied" in (r["reason"] or "") or "stopped" in (r["reason"] or ""))
    if replied:
        lines.append({"level": "ok", "text": f"{replied} rows stopped by a reply or an opt-out (never sent)."})
    no_addr = len({r["lead_id"] for r in rows if r["status"] == "blocked" and ("address" in r["reason"] or "catch-all" in r["reason"])})
    if no_addr:
        lines.append({"level": "warn", "text": f"{no_addr} leads without a sendable address (skipped)."})
    br = bounces.bounce_rate(s, mc)                           # P11 Part B (DevScout 35c, 35d)
    if br["over"]:
        lines.append({"level": "warn" if br["overridden"] else "bad", "key": "bounce_rate",
                      "text": br["text"] + (f' "{bounces.OVERRIDE_LABEL}" was pressed; a new bounce stops it again.' if br["overridden"] else "")})
    lines.extend(bounces.quality(s, rows))
    unc = sum(1 for r in rows if r["status"] == "unconfirmed")
    if unc:
        lines.append({"level": "warn", "text": f"{unc} unconfirmed sends: check the mailbox's Sent folder by hand; they are never retried."})
    return {"lines": lines, "ok": not any(x["level"] == "bad" for x in lines), "test_mode": tm, "cap": cap.get("cap", 0), "cap_left": left,
            "due": len(due), "bounce_rate": br}


# ───────────────────────── the send run (one at a time, in the background) ─────────────────────────

class Job:
    lock = threading.Lock()
    state: dict = {"running": False}
    stop_flag = threading.Event()


def job_state() -> dict:
    return dict(Job.state)


def stop() -> bool:
    if not Job.state.get("running"):
        return False
    Job.stop_flag.set()
    return True


def recover_crashed(s: Session) -> int:
    """An attempt still "pending" when no run is going died with the process: it is UNCONFIRMED, never retried."""
    n = 0
    for r in s.query(MetroSendLog).filter(MetroSendLog.channel == "email", MetroSendLog.outcome == "pending").all():
        r.outcome, r.detail, r.finished_at = "unconfirmed", (r.detail or "") + " | the run stopped mid-send (crash or restart): unconfirmed", utcnow()
        t = s.get(MetroTouch, r.touch_id) if r.touch_id else None
        if t is not None and t.status != "sent" and not r.idempotency_key.startswith("emailtest:"):
            t.status = "unconfirmed"
        n += 1
    s.commit()
    return n


def _thread_refs(s: Session, lead: MetroLead, row: dict, test_to: str | None) -> tuple[str | None, list[str]]:
    """In-Reply-To / References for a reply in the thread: the stored Message-IDs of the earlier emails of the same thread."""
    if not row["reply"]:
        return None, []
    steps = _steps(lead)
    same = sorted(st for st, x in steps.items() if (x.get("thread") or "A") == row["thread"] and x.get("channel") == "email" and st < row["step"])
    ids = []
    for st in same:
        t = s.query(MetroTouch).filter(MetroTouch.lead_id == lead.id, MetroTouch.cycle == lead.current_cycle, MetroTouch.step == st,
                                       MetroTouch.channel == "email").first()
        if t is None:
            continue
        if test_to:
            lg = (s.query(MetroSendLog).filter(MetroSendLog.idempotency_key.like(f"emailtest:{lead.id}:{lead.current_cycle}:{st}:{test_to}%"),
                                               MetroSendLog.outcome == "sent").order_by(MetroSendLog.id.desc()).first())
            mid = lg.message_id if lg else None
        else:
            mid = t.message_id
        if mid:
            ids.append(mid)
    return (ids[-1] if ids else None), ids


def _same_company_today(s: Session, lead: MetroLead, today: str) -> bool:
    if not lead.company_id:
        return False
    ids = [x for (x,) in s.query(MetroLead.id).filter(MetroLead.company_id == lead.company_id).all()]
    for r in s.query(MetroSendLog).filter(MetroSendLog.channel == "email", MetroSendLog.lead_id.in_(ids),
                                          MetroSendLog.outcome.in_(("sent", "unconfirmed", "pending"))).all():
        if not r.idempotency_key.startswith("emailtest:") and _day(r.attempted_at) == today:
            return True
    return False


def run(mc_id: int, *, touch_ids: list[int] | None = None, test_to: str | None = None, max_per_run: int | None = None,
        source: str = "manual", sleep: Callable[[float], None] = time.sleep, gap: Callable[[], float] | None = None,
        on_progress: Callable[[dict], None] | None = None) -> dict:
    """One send run, synchronous (start_run puts it in a thread). Returns {"sent", "results", "stopped", "error", "cap_reached"}."""
    eng = get_engine()
    if not Job.lock.acquire(blocking=False):
        raise Refused("a send is already going (Stop it first)")
    Job.stop_flag.clear()
    results: list[dict] = []
    made, cap_reached, error, stopped = 0, False, "", False
    try:
        with Session(eng) as s:
            mc = s.get(MetroMailCampaign, mc_id)
            if mc is None:
                raise Refused("no such email campaign")
            recover_crashed(s)
            h = journal.health(s, eng)
            if not h["ok"]:
                raise Refused(h["reason"])
            m = s.get(MetroSender, mc.sender_id) if mc.sender_id else None
            if m is None or m.kind != "email":
                raise Refused("no mailbox chosen for this campaign")
            if m.role == "check":
                raise Refused("a check mailbox never sends (it is only read by the spam test)")
            if not m.active:
                raise Refused("the mailbox is switched off")
            pw = mailboxes.password(m.id)
            if not pw:
                raise Refused("the mailbox has no password (Settings > Mailboxes)")
            cfg = mailboxes.config(m)
            from_addr, from_name, sig = cfg.get("address"), cfg.get("from_name"), cfg.get("signature")
            if test_to:
                if test_to.lower() not in test_targets(s, cfg):
                    raise Refused("a test send goes only to one of the mailbox's test addresses or a spam-test check address")
            else:
                from .spamtest import gate      # P7 Part B: no campaign send without a valid spam-test pass (button and scheduler)
                g = gate(s, mc)
                if not g["ok"]:
                    raise Refused(g["reason"])
                br = bounces.bounce_rate(s, mc)     # P11 Part B (DevScout 35c): more than 5% of the last 50 bounced = no send (button and scheduler)
                if br["blocks"]:
                    raise Refused(br["text"] + f' Press "{bounces.OVERRIDE_LABEL}" only after cleaning it.')
            limit = max(1, min(HARD_MAX_PER_RUN, int(max_per_run or mc.max_per_run or get_setting(s, "email_max_per_run", 10) or 10)))
            today = kyiv_today()
            rows = campaign_rows(s, mc, today)
            if test_to:
                todo = [r for r in rows if r["touch_id"] in set(touch_ids or [])]
            else:
                todo = [r for r in rows if r["status"] == "due" and (touch_ids is None or r["touch_id"] in set(touch_ids))]
            Job.state = {"running": True, "mail_campaign_id": mc.id, "total": min(len(todo), limit), "sent": 0, "current": None,
                         "next_at": None, "source": source, "test_to": test_to}
            rid = progress.start("email-send", f"Sending {mc.name}" + (f" (test to {test_to})" if test_to else ""), total=min(len(todo), limit),
                                 campaign_id=mc.campaign_id, stop=lambda: Job.stop_flag.set(), by_click=(source == "manual"))
            transport = tr.FACTORY(cfg, pw)
            gap_fn = gap or (lambda: random.uniform(*TEST_GAP) if test_to else random.uniform(*(get_setting(s, "email_gap_seconds", [60, 180]) or [60, 180])))

            def report(**kw):
                Job.state.update(kw)
                progress.update(rid, done=made, current=kw.get("current"), step=kw.get("step"))
                if on_progress:
                    on_progress(dict(Job.state))

            for row in todo:
                if Job.stop_flag.is_set():
                    stopped = True
                    break
                lead = s.get(MetroLead, row["lead_id"])
                t = s.get(MetroTouch, row["touch_id"])
                s.refresh(lead)
                s.refresh(t)
                base = {"lead_id": lead.id, "step": t.step, "lead": lead.full_name, "to": test_to or lead.email}
                if made >= limit:
                    results.append({**base, "status": "skipped", "reason": "over the per-run limit (goes next run)"})
                    continue
                # the rules again, right before this message (a reply or an edit may have come in meanwhile)
                if not test_to:
                    fresh = next((r for r in lead_rows(s, lead, today, {x.idempotency_key: x for x in s.query(MetroSendLog).filter(
                        MetroSendLog.lead_id == lead.id, MetroSendLog.channel == "email").all()}) if r["touch_id"] == t.id), None)
                    if fresh is None or fresh["status"] != "due":
                        results.append({**base, "status": "skipped", "reason": (fresh or {}).get("reason") or "no longer due"})
                        continue
                to_addr = test_to or lead.email
                # TEST MODE, read now, for this message (never the page's word)
                if test_mode(s) and to_addr.lower() not in test_targets(s, cfg):
                    results.append({**base, "status": "skipped", "reason": "TEST MODE: not a test address"})
                    continue
                if not render.valid_address(to_addr):
                    results.append({**base, "status": "skipped", "reason": "the address is not valid"})
                    continue
                if not test_to and made > 0 and bounces.bounce_rate(s, mc)["blocks"]:   # 35c: a bounce found during the run stops it
                    error = "stopped: " + bounces.bounce_rate(s, mc)["text"]
                    results.append({**base, "status": "skipped", "reason": "the bounce rate passed 5% during this run"})
                    break
                cap = mailboxes.cap_today(cfg, today)["cap"]
                if used_24h(s, m.id) >= cap:
                    cap_reached = True
                    results.append({**base, "status": "skipped", "reason": f"daily cap reached ({cap} in 24 hours)"})
                    continue
                if not test_to and _same_company_today(s, lead, today):
                    results.append({**base, "status": "skipped", "reason": "another email to this company went today (one a day)"})
                    continue
                if made > 0:
                    wait_s = float(gap_fn())
                    report(current=f"waiting before the next email ({int(wait_s)} s)", step="gap", next_at=time.time() + wait_s)
                    left = wait_s
                    while left > 0 and not Job.stop_flag.is_set():
                        c = min(1.0, left)
                        sleep(c)
                        left -= c
                    if Job.stop_flag.is_set():
                        stopped = True
                        break
                key = send_key(t) if not test_to else f"emailtest:{lead.id}:{lead.current_cycle}:{t.step}:{to_addr.lower()}:{int(time.time() * 1000)}"
                in_reply_to, refs = _thread_refs(s, lead, row, test_to.lower() if test_to else None)
                plain, html_doc = render.render(t.body or "", _case(s, t), job=row["job"], signature=sig)
                mid = render.new_message_id(from_addr)
                try:
                    msg = render.build_message(from_addr=from_addr, from_name=from_name, to_addr=to_addr, subject=row["subject"],
                                               plain=plain, html_doc=html_doc, message_id=mid, in_reply_to=in_reply_to, references=refs)
                except ValueError as e:
                    results.append({**base, "status": "skipped", "reason": str(e)})
                    continue
                # fail closed: journal (fsync) and the send log BEFORE the SMTP call
                lg = s.query(MetroSendLog).filter(MetroSendLog.idempotency_key == key).first()
                if lg is not None and lg.outcome != "failed":
                    results.append({**base, "status": "skipped", "reason": "already in the send log (never sent twice)"})
                    continue
                try:
                    journal.append({"ev": "attempt", "key": key, "lead": lead.id, "touch": t.id, "to": to_addr, "message_id": mid}, eng)
                except OSError as e:
                    error = f"the send journal cannot be written ({type(e).__name__}); nothing was sent"
                    results.append({**base, "status": "failed", "reason": error})
                    break
                if lg is None:
                    lg = MetroSendLog(idempotency_key=key, sender_id=m.id, lead_id=lead.id, touch_id=t.id, channel="email")
                    s.add(lg)
                lg.outcome, lg.test_mode, lg.message_id, lg.attempted_at, lg.finished_at = "pending", bool(test_mode(s)), mid, utcnow(), None
                lg.detail = f"{source}; to {to_addr}" + ("; spam test" if source == "spam_test" else "; test send" if test_to else "")
                s.commit()
                report(current=f"{lead.full_name} · step {t.step}", step="sending")
                try:
                    transport.send(msg, from_addr, to_addr)
                except tr.Unsure as e:
                    lg.outcome, lg.detail, lg.finished_at = "unconfirmed", f"{lg.detail} | {e}", utcnow()
                    if not test_to:
                        t.status = "unconfirmed"
                    s.commit()
                    journal.append({"ev": "result", "key": key, "outcome": "unconfirmed"}, eng)
                    error = f"{lead.full_name}, step {t.step}: {e}. Unconfirmed, never retried; the run stopped."
                    results.append({**base, "status": "unconfirmed", "reason": str(e)})
                    break
                except (tr.NotSent, tr.MailError, OSError) as e:
                    lg.outcome, lg.detail, lg.finished_at = "failed", f"{lg.detail} | {e}", utcnow()
                    s.commit()
                    journal.append({"ev": "result", "key": key, "outcome": "failed"}, eng)
                    error = f"{lead.full_name}, step {t.step}: {e}. The run stopped at the first error."
                    results.append({**base, "status": "failed", "reason": str(e)})
                    break
                lg.outcome, lg.finished_at = "sent", utcnow()
                if not test_to:
                    t.status, t.sent_at, t.message_id, t.in_reply_to, t.thread_ref = "sent", utcnow(), mid, in_reply_to, " ".join(refs) or None
                s.commit()
                journal.append({"ev": "result", "key": key, "outcome": "sent", "message_id": mid}, eng)
                made += 1
                r = {**base, "status": "sent", "message_id": mid, "in_reply_to": in_reply_to}
                try:
                    r["sent_folder"] = transport.append_sent(msg)
                except tr.MailError as e:
                    r["copy_error"] = str(e)
                    lg.detail = f"{lg.detail} | copy to Sent failed: {e}"
                    s.commit()
                results.append(r)
                report(current=None, step=None, sent=made)
            line = (f"{'Test: ' if test_to else ''}{made} sent" + (f", stopped: {error}" if error else ", stopped by you" if stopped else "")
                    + (" (daily cap reached)" if cap_reached else ""))
            progress.finish(rid, line, status="failed" if error else "stopped" if stopped else "done")
            return {"sent": made, "results": results, "stopped": stopped or bool(error), "error": error, "cap_reached": cap_reached,
                    "line": line}
    finally:
        Job.state = {"running": False, "last": {"sent": made, "error": error, "stopped": stopped, "at": utcnow().isoformat()}}
        Job.lock.release()


def start_run(mc_id: int, **kw) -> dict:
    """The button: refuses at once when it cannot start, else runs in a thread and returns."""
    if Job.state.get("running") or Job.lock.locked():
        return {"started": False, "reason": "a send is already going"}
    box: dict = {}

    def work():
        try:
            box["result"] = run(mc_id, **kw)
        except Refused as e:
            box["refused"] = str(e)
            Job.state = {"running": False, "last": {"refused": str(e), "at": utcnow().isoformat()}}
        except Exception as e:                       # noqa: BLE001 - reported, never silent
            Job.state = {"running": False, "last": {"error": f"{type(e).__name__}: {e}", "at": utcnow().isoformat()}}
    th = threading.Thread(target=work, name="metro-mail-send", daemon=True)
    th.start()
    th.join(0.4)                                     # a refusal comes back at once; a real run keeps going
    if "refused" in box:
        return {"started": False, "reason": box["refused"]}
    return {"started": True, **({"result": box["result"]} if "result" in box else {})}
