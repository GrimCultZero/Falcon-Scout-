"""P5 Part A routes: the Email Wizard (/metro/mail/*). See api/metro/mail/__init__.py for the parts.

Nothing here sends without a button press AND `confirm: true` in the request (the page asks first), or a schedule Oleh created.
Test mode is changed only by its own route, and turning it OFF needs `confirm: true` too. No route returns a password.
"""
from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from . import exports
from .db import (MetroCampaign, MetroCaseLink, MetroCrmCard, MetroLead, MetroMailCampaign, MetroMailSchedule, MetroReply, MetroSender,
                 MetroTouch, get_engine, get_setting, put_setting, utcnow)
from .gate import today as kyiv_today
from .mail import journal, mailboxes, render, schedule, sender, sweep
from .mail import transport as tr


def _startup() -> None:
    try:
        with Session(get_engine()) as s:
            n = sender.recover_crashed(s)
            if n:
                print(f"[metro] email: {n} send attempts left half done by the last run are UNCONFIRMED (never retried)")
    except Exception as e:                                   # noqa: BLE001 - startup never fails on this
        print(f"[metro] email startup check failed: {type(e).__name__}: {e}")
    schedule.start_loops()


p5 = APIRouter(on_startup=[_startup], on_shutdown=[schedule.stop_loops])


class MailboxIn(BaseModel):
    label: str | None = None
    address: str | None = None
    from_name: str | None = None
    username: str | None = None
    smtp_host: str | None = None
    smtp_port: int | None = None
    smtp_security: str | None = None
    imap_host: str | None = None
    imap_port: int | None = None
    imap_security: str | None = None
    sent_folder: str | None = None
    test_addresses: list[str] | str | None = None
    daily_cap: int | None = None
    signature: str | None = None
    active: bool | None = None


class PasswordIn(BaseModel):
    password: str


class TestModeIn(BaseModel):
    on: bool
    confirm: bool = False


class MailCampaignIn(BaseModel):
    campaign_id: int
    lead_ids: list[int] | None = None
    sender_id: int | None = None
    name: str | None = None


class MailCampaignPatch(BaseModel):
    name: str | None = None
    sender_id: int | None = None
    max_per_run: int | None = None
    status: str | None = None


class SendIn(BaseModel):
    confirm: bool = False
    max_per_run: int | None = None


class TestSendIn(BaseModel):
    lead_id: int
    to: str
    confirm: bool = False
    steps: list[int] | None = None


class ScheduleIn(BaseModel):
    run_at: str                    # Kyiv wall time, "YYYY-MM-DDTHH:MM"
    max_per_run: int | None = None
    keep_going: bool = True


def _body(m: BaseModel) -> dict:
    return {k: v for k, v in m.model_dump().items() if v is not None}


@p5.get("/mail/state")
def mail_state():
    with Session(get_engine()) as s:
        today = kyiv_today()
        return {"test_mode": sender.test_mode(s), "journal": journal.health(s), "job": sender.job_state(),
                "mailboxes": [mailboxes.view(m, today) for m in mailboxes.mailboxes(s)],
                "schedules_open": s.query(MetroMailSchedule).filter(MetroMailSchedule.status.in_(schedule.OPEN)).count(),
                "max_per_run": get_setting(s, "email_max_per_run", 10), "gap_seconds": get_setting(s, "email_gap_seconds", [60, 180]),
                "sweep_minutes": get_setting(s, "email_sweep_minutes", 15)}


@p5.post("/mail/test-mode")
def mail_test_mode(body: TestModeIn):
    if not body.on and not body.confirm:
        raise HTTPException(400, "turning TEST MODE off needs a confirm: emails will go to real people")
    with Session(get_engine()) as s:
        put_setting(s, "email_test_mode", bool(body.on))
        s.commit()
        return {"test_mode": sender.test_mode(s)}


# ───────── mailboxes ─────────

@p5.get("/mail/mailboxes")
def mail_mailboxes():
    with Session(get_engine()) as s:
        return {"mailboxes": [mailboxes.view(m, kyiv_today()) for m in mailboxes.mailboxes(s)]}


@p5.post("/mail/mailboxes")
def mail_mailbox_create(body: MailboxIn):
    with Session(get_engine()) as s:
        try:
            m = mailboxes.save(s, None, _body(body))
        except ValueError as e:
            raise HTTPException(400, str(e))
        s.commit()
        return mailboxes.view(m, kyiv_today())


@p5.patch("/mail/mailboxes/{sid}")
def mail_mailbox_update(sid: int, body: MailboxIn):
    with Session(get_engine()) as s:
        try:
            m = mailboxes.save(s, sid, _body(body))
        except LookupError as e:
            raise HTTPException(404, str(e))
        except ValueError as e:
            raise HTTPException(400, str(e))
        s.commit()
        return mailboxes.view(m, kyiv_today())


@p5.post("/mail/mailboxes/{sid}/password")
def mail_mailbox_password(sid: int, body: PasswordIn):
    """Writes the password to .env (never to the database, never echoed back)."""
    with Session(get_engine()) as s:
        m = s.get(MetroSender, sid)
        if m is None or m.kind != "email":
            raise HTTPException(404, "no such mailbox")
    try:
        mailboxes.set_password(sid, body.password)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"ok": True, "has_password": True}


@p5.post("/mail/mailboxes/{sid}/test")
def mail_mailbox_test(sid: int):
    """Test connection: SMTP login + IMAP login. Sends nothing."""
    with Session(get_engine()) as s:
        m = s.get(MetroSender, sid)
        if m is None or m.kind != "email":
            raise HTTPException(404, "no such mailbox")
        cfg = mailboxes.config(m)
    pw = mailboxes.password(sid)
    if not pw:
        return {"smtp": "no password yet", "imap": "no password yet"}
    return tr.FACTORY(cfg, pw).test_connection()


# ───────── email campaigns ─────────

def _approved_with_email(s: Session, campaign_id: int, lead_ids: list[int] | None = None) -> tuple[list[MetroLead], set[int]]:
    taken = set()
    for mc in s.query(MetroMailCampaign).filter(MetroMailCampaign.status == "active").all():
        taken |= set(sender.lead_ids_of(mc))
    out = []
    for l in exports._approved_leads(s, campaign_id, lead_ids):
        has = s.query(MetroTouch.id).filter(MetroTouch.lead_id == l.id, MetroTouch.cycle == l.current_cycle, MetroTouch.channel == "email",
                                            MetroTouch.status == "draft").first()
        if has and l.id not in taken:
            out.append(l)
    return out, taken


@p5.get("/mail/approved/{campaign_id}")
def mail_approved(campaign_id: int):
    """For the Leads page button "Create email campaign (N approved)"."""
    with Session(get_engine()) as s:
        leads, _taken = _approved_with_email(s, campaign_id)
        return {"approved": len(leads), "lead_ids": [l.id for l in leads]}


def _card(s: Session, mc: MetroMailCampaign) -> dict:
    rows = sender.campaign_rows(s, mc)
    ids = sender.lead_ids_of(mc)
    reps = s.query(MetroReply).filter(MetroReply.lead_id.in_(ids), MetroReply.channel == "email").all() if ids else []
    m = s.get(MetroSender, mc.sender_id) if mc.sender_id else None
    job = sender.job_state()
    camp = s.get(MetroCampaign, mc.campaign_id)
    nxt = s.query(MetroMailSchedule).filter(MetroMailSchedule.mail_campaign_id == mc.id, MetroMailSchedule.status.in_(("pending", "partial"))) \
        .order_by(MetroMailSchedule.run_at).first()
    return {"id": mc.id, "name": mc.name, "campaign_id": mc.campaign_id, "campaign": camp.name if camp else None,
            "line": camp.type if camp else None, "status": mc.status, "sender_id": mc.sender_id,
            "mailbox": mailboxes.config(m).get("address") if m else None, "leads": len(ids), "max_per_run": mc.max_per_run,
            "sent": sum(1 for r in rows if r["status"] == "sent"), "due": sum(1 for r in rows if r["status"] == "due"),
            "later": sum(1 for r in rows if r["status"] in ("not_due", "waiting")), "rows": len(rows),
            "replies": sum(1 for r in reps if r.kind in ("reply", "opt_out")), "bounces": sum(1 for r in reps if r.kind == "bounce"),
            "auto_replies": sum(1 for r in reps if r.kind == "auto_reply"),
            "sending": ({"sent": job.get("sent", 0), "total": job.get("total", 0), "current": job.get("current")}
                        if job.get("running") and job.get("mail_campaign_id") == mc.id else None),
            "next_schedule": schedule.view(nxt) if nxt else None}


@p5.get("/mail/campaigns")
def mail_campaigns():
    with Session(get_engine()) as s:
        return {"campaigns": [_card(s, mc) for mc in s.query(MetroMailCampaign).order_by(MetroMailCampaign.id.desc()).all()],
                "test_mode": sender.test_mode(s), "job": sender.job_state()}


@p5.post("/mail/campaigns")
def mail_campaign_create(body: MailCampaignIn):
    with Session(get_engine()) as s:
        camp = s.get(MetroCampaign, body.campaign_id)
        if camp is None:
            raise HTTPException(404, "no such campaign")
        leads, taken = _approved_with_email(s, camp.id, body.lead_ids)
        if not leads:
            raise HTTPException(400, "no approved chain with emails here that is not already in an email campaign")
        sid = body.sender_id
        if sid is None:
            boxes = mailboxes.mailboxes(s, active_only=True)
            sid = boxes[0].id if len(boxes) == 1 else None
        n = s.query(MetroMailCampaign).filter(MetroMailCampaign.campaign_id == camp.id).count()
        mc = MetroMailCampaign(campaign_id=camp.id, name=body.name or f"{camp.name} · email {n + 1}", sender_id=sid,
                               lead_ids_json=json.dumps([l.id for l in leads]),
                               max_per_run=int(get_setting(s, "email_max_per_run", 10) or 10))
        s.add(mc)
        s.commit()
        return {**_card(s, mc), "already_in_another": len(taken & set(body.lead_ids or []))}


@p5.patch("/mail/campaigns/{mid}")
def mail_campaign_patch(mid: int, body: MailCampaignPatch):
    with Session(get_engine()) as s:
        mc = s.get(MetroMailCampaign, mid)
        if mc is None:
            raise HTTPException(404, "no such email campaign")
        if body.name:
            mc.name = body.name.strip()[:120]
        if body.sender_id is not None:
            m = s.get(MetroSender, body.sender_id)
            if m is None or m.kind != "email":
                raise HTTPException(400, "no such mailbox")
            mc.sender_id = m.id
        if body.max_per_run is not None:
            mc.max_per_run = max(1, min(sender.HARD_MAX_PER_RUN, int(body.max_per_run)))
        if body.status in ("active", "archived"):
            mc.status = body.status
        s.commit()
        return _card(s, mc)


@p5.get("/mail/campaigns/{mid}")
def mail_campaign(mid: int):
    with Session(get_engine()) as s:
        mc = s.get(MetroMailCampaign, mid)
        if mc is None:
            raise HTTPException(404, "no such email campaign")
        rows = sender.campaign_rows(s, mc)
        return {"campaign": _card(s, mc), "rows": rows, "preflight": sender.preflight(s, mc, rows),
                "schedules": [schedule.view(e) for e in s.query(MetroMailSchedule).filter(MetroMailSchedule.mail_campaign_id == mc.id)
                              .order_by(MetroMailSchedule.id.desc()).limit(20).all()],
                "test_addresses": mailboxes.test_addresses(mailboxes.config(s.get(MetroSender, mc.sender_id))) if mc.sender_id else [],
                "job": sender.job_state()}


@p5.get("/mail/preview/{touch_id}")
def mail_preview(touch_id: int):
    """The email exactly as it would go: subject, threading headers, plain text, HTML, and the review segments."""
    with Session(get_engine()) as s:
        t = s.get(MetroTouch, touch_id)
        if t is None or t.channel != "email":
            raise HTTPException(404, "no such email")
        lead = s.get(MetroLead, t.lead_id)
        mc = next((x for x in s.query(MetroMailCampaign).all() if lead.id in sender.lead_ids_of(x)), None)
        m = s.get(MetroSender, mc.sender_id) if mc and mc.sender_id else None
        sig = mailboxes.config(m).get("signature") if m else None
        row = next((r for r in sender.lead_rows(s, lead, kyiv_today(), {}) if r["touch_id"] == t.id), None) or {}
        c = s.get(MetroCaseLink, t.case_link_id) if t.case_link_id else None
        case = {"title": c.title, "url": c.url} if c else None
        plain, html_doc = render.render(t.body or "", case, job=row.get("job"), signature=sig)
        in_reply_to, refs = sender._thread_refs(s, lead, row, None) if row else (None, [])
        return {"to": lead.email, "subject": row.get("subject"), "in_reply_to": in_reply_to, "references": refs, "plain": plain,
                "html": html_doc, "segments": render.preview_segments(t.body or "", case, job=row.get("job"), signature=sig),
                "status": row.get("status"), "reason": row.get("reason")}


@p5.post("/mail/campaigns/{mid}/send")
def mail_send(mid: int, body: SendIn):
    """Send due now. The page asks first; without confirm nothing starts."""
    if not body.confirm:
        raise HTTPException(400, "Send needs a confirm")
    return sender.start_run(mid, max_per_run=body.max_per_run, source="manual")


@p5.post("/mail/campaigns/{mid}/test-send")
def mail_test_send(mid: int, body: TestSendIn):
    """A lead's emails, in order and threaded, to one of the mailbox's TEST addresses (the real lead's chain is not touched)."""
    if not body.confirm:
        raise HTTPException(400, "a test send needs a confirm")
    with Session(get_engine()) as s:
        mc = s.get(MetroMailCampaign, mid)
        if mc is None or body.lead_id not in sender.lead_ids_of(mc):
            raise HTTPException(404, "that lead is not in this email campaign")
        lead = s.get(MetroLead, body.lead_id)
        ids = [t.id for t in s.query(MetroTouch).filter(MetroTouch.lead_id == lead.id, MetroTouch.cycle == lead.current_cycle,
                                                        MetroTouch.channel == "email").order_by(MetroTouch.step).all()
               if body.steps is None or t.step in body.steps]
    return sender.start_run(mid, touch_ids=ids, test_to=body.to.strip(), max_per_run=len(ids) or 1, source="test")


@p5.post("/mail/stop")
def mail_stop():
    return {"stopping": sender.stop()}


@p5.post("/mail/campaigns/{mid}/schedule")
def mail_schedule(mid: int, body: ScheduleIn):
    with Session(get_engine()) as s:
        try:
            e = schedule.create(s, mid, body.run_at, max_per_run=body.max_per_run, keep_going=body.keep_going)
        except LookupError as ex:
            raise HTTPException(404, str(ex))
        except ValueError as ex:
            raise HTTPException(400, str(ex))
        return schedule.view(e)


@p5.delete("/mail/schedules/{sid}")
def mail_schedule_cancel(sid: int):
    with Session(get_engine()) as s:
        try:
            return schedule.view(schedule.cancel(s, sid))
        except LookupError as ex:
            raise HTTPException(404, str(ex))
        except ValueError as ex:
            raise HTTPException(400, str(ex))


@p5.post("/mail/sweep")
def mail_sweep():
    return sweep.sweep_all(source="button")


@p5.post("/mail/leads/{lead_id}/linkedin-done")
def mail_linkedin_done(lead_id: int):
    """The LinkedIn wave went out through Linked Helper (outside Metro): its messages are marked sent today, so the email wave
    "only if no reply" can follow on its dates. A LinkedIn reply must still be recorded (it stops the email wave)."""
    with Session(get_engine()) as s:
        lead = s.get(MetroLead, lead_id)
        if lead is None:
            raise HTTPException(404, "no such lead")
        n = 0
        open_ = s.query(MetroTouch).filter(MetroTouch.lead_id == lead.id, MetroTouch.cycle == lead.current_cycle,
                                           MetroTouch.channel == "linkedin", MetroTouch.status.in_(("draft", "scheduled"))).all()
        # P6 Part D: only an APPROVED wave can have gone out through Linked Helper (its CSV export holds approved chains only)
        if open_ and not any(t.approved_at or t.send_anyway_at for t in open_):
            raise HTTPException(400, "approve the chain first: only an approved LinkedIn wave goes to Linked Helper")
        for t in open_:
            if not (t.approved_at or t.send_anyway_at):
                continue
            t.status, t.sent_at = "sent", utcnow()
            t.thread_ref = "marked sent by hand (Linked Helper)"
            n += 1
        s.commit()
        return {"marked": n}


@p5.get("/crm/cards")
def crm_cards():
    with Session(get_engine()) as s:
        out = []
        for c in s.query(MetroCrmCard).filter(MetroCrmCard.archived.is_(False)).order_by(MetroCrmCard.last_reply_at.desc()).all():
            l = s.get(MetroLead, c.lead_id)
            out.append({"id": c.id, "lead_id": c.lead_id, "person": l.full_name if l else None, "company": l.company_name if l else None,
                        "stage": c.stage, "channel": c.channel, "temperature": c.temperature, "suggested": c.temperature_suggested,
                        "tag": c.triage_tag, "snippet": c.last_snippet, "at": c.last_reply_at.isoformat() if c.last_reply_at else None})
        return {"cards": out}
