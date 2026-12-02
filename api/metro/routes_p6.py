"""P6 routes: the waves and the rest between them (Part A), and the later Parts of P6."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from sqlalchemy.orm import Session

from . import waves
from .db import MetroCampaign, MetroLead, get_engine

p6 = APIRouter()


def _campaign(s: Session, cid: int) -> MetroCampaign:
    c = s.get(MetroCampaign, cid)
    if c is None:
        raise HTTPException(404, "no such campaign")
    return c


@p6.get("/campaigns/{cid}/waves")
def campaign_waves(cid: int):
    """The Chains station's Waves box: "Waves due: N" (a click lists them), leads whose rest is over and that need a re-read
    ("Prepare next wave (N leads)"), resting leads (until when), "nothing new, skipped" and the yearly limit."""
    with Session(get_engine()) as s:
        _campaign(s, cid)
        return waves.campaign_waves(s, cid)


@p6.post("/campaigns/{cid}/waves/prepare")
def campaign_waves_prepare(cid: int):
    """"Prepare next wave (N leads)": ONLY re-reads (the website again + hooks, one model call per company) the leads whose rest is
    over. Writing the new wave is the normal Write chains click. Never automatic."""
    from . import hooks as hk
    with Session(get_engine()) as s:
        _campaign(s, cid)
        ids = [x["id"] for x in waves.campaign_waves(s, cid)["reread_needed"]]
        # the whole company is read once: its colleagues are not asked (only the leads that rest)
        ids = [l.id for l in s.query(MetroLead).filter(MetroLead.id.in_(ids)).all()] if ids else []
    if not ids:
        return {"started": False, "reason": "no lead's rest is over (nothing to re-read)"}
    return hk.start_hooks_run(cid, ids, reread=True)


# ───────────────────────── Part C: the Niche check (METRO_PLAN 15) ─────────────────────────

@p6.get("/campaigns/{cid}/line-check")
def line_check(cid: int):
    """The Shortlist station's "Check for the direct line" box: direct candidates, the ones that could fit once measured, the ones
    that need a company, and the ones under 50 on both lines (offered for a hard exclusion), with the Direct campaigns to move to."""
    from . import linecheck
    with Session(get_engine()) as s:
        _campaign(s, cid)
        return linecheck.summary(s, cid)


@p6.post("/campaigns/{cid}/line-check/run")
def line_check_run(cid: int):
    """Check every usable lead again (rule-based, no model; it also runs by itself after every fit score)."""
    from . import linecheck
    with Session(get_engine()) as s:
        c = _campaign(s, cid)
        if c.type != "agency":
            raise HTTPException(400, "the two-line check runs on agency campaigns")
        return linecheck.run(s, cid)


@p6.post("/campaigns/{cid}/line-check/move")
def line_check_move(cid: int, body: dict):
    """Move direct candidates to a Direct campaign (`target`: its id) or the "Direct candidates" pool (`target`: "pool").
    `lead_ids` limits it to those; without it every direct candidate moves."""
    from . import linecheck
    target = body.get("target")
    if target in (None, ""):
        raise HTTPException(400, "say where to: a Direct campaign id or \"pool\"")
    with Session(get_engine()) as s:
        _campaign(s, cid)
        try:
            return linecheck.move(s, cid, target, body.get("lead_ids") or None)
        except ValueError as e:
            raise HTTPException(400, str(e))


@p6.post("/campaigns/{cid}/line-check/exclude")
def line_check_exclude(cid: int, body: dict | None = None):
    """"Exclude N for good": the leads under 50 on both lines get status "excluded" and go to the HARD suppression list."""
    from . import linecheck
    with Session(get_engine()) as s:
        _campaign(s, cid)
        return linecheck.exclude(s, cid, (body or {}).get("lead_ids") or None)


# ───────────────────────── Part E: the CRM and the reminders (crm.py) ─────────────────────────

def _card(s: Session, card_id: int):
    from .db import MetroCrmCard
    c = s.get(MetroCrmCard, card_id)
    if c is None:
        raise HTTPException(404, "no such card")
    return c


@p6.post("/crm/sync")
def crm_sync():
    """The CRM tab on open: the missing Prospect cards (top 15% of fit, 2+ hooks) and the 12-month archive. Never deletes a card."""
    from . import crm
    with Session(get_engine()) as s:
        return crm.sync_commit(s)


@p6.get("/crm/cards/{card_id}")
def crm_card(card_id: int):
    """The full card: person, company, line, the conversation (what we sent, what they wrote), next step, notes."""
    from . import crm
    with Session(get_engine()) as s:
        return crm.card_detail(s, _card(s, card_id))


@p6.patch("/crm/cards/{card_id}")
def crm_card_update(card_id: int, body: dict):
    """Oleh's edits: temperature (hot / warm / cold, or accept_suggested), next_step, next_due (YYYY-MM-DD), note (appended)."""
    from . import crm
    with Session(get_engine()) as s:
        c = _card(s, card_id)
        try:
            crm.update(s, c, body or {})
        except ValueError as e:
            raise HTTPException(400, str(e) or "a bad value")
        s.commit()
        return crm.card_detail(s, c)


@p6.post("/crm/cards/{card_id}/seen")
def crm_card_seen(card_id: int):
    """Oleh opened the card: its reply no longer lights the CRM dot."""
    from .db import utcnow
    with Session(get_engine()) as s:
        c = _card(s, card_id)
        c.seen_at = utcnow()
        s.commit()
        return {"ok": True}


@p6.get("/crm/due")
def crm_due():
    """The "due today" pop-up and the CRM dot: next steps due, emails ready to send, waves due, replies not opened. Read-only."""
    from . import crm
    with Session(get_engine()) as s:
        return crm.due(s)


@p6.get("/crm/replies/new")
def crm_new_replies(after: int = 0):
    """Real replies newer than `after` (a reply id), for the desktop alert. With after=0 only the newest id comes back."""
    from . import crm
    with Session(get_engine()) as s:
        return crm.new_replies(s, after)


@p6.get("/crm/reminder")
def crm_reminder():
    from . import crm
    with Session(get_engine()) as s:
        return crm.reminder_view(s)


@p6.put("/crm/reminder")
def crm_reminder_save(body: dict):
    """The daily reminder email: {on, to, hour (Kyiv)}. Off by default."""
    from . import crm
    with Session(get_engine()) as s:
        try:
            crm.save_reminder(s, body or {})
        except (ValueError, TypeError) as e:
            raise HTTPException(400, str(e) or "a bad value")
        s.commit()
        return crm.reminder_view(s)


@p6.post("/crm/reminder/send-now")
def crm_reminder_send_now():
    """"Send a test reminder now": today's reminder at once, to Oleh's own address (the mailbox, the address and TEST MODE still apply)."""
    from . import crm
    with Session(get_engine()) as s:
        return crm.send_reminder(s, force=True)
