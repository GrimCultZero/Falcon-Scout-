"""P6 Part E: the CRM and the reminders (METRO_PLAN "CRM and reminders", Phase 4 items 5 and 7). DevScout's rules where they fit
(baba-leada docs/crm.md, src/utils/crm.js, dueModal.js, desktopNotify.js, crmFromReplies.js).

Cards (one table, metro_crm_cards; ONE card per COMPANY, the person on it = the one the conversation is with):
  * REPLIED: any real reply on either channel makes the card or moves the company's Prospect card to Replied (mail/sweep.py
    record_inbound). An auto-reply never does. A temperature is SUGGESTED from the reply (DevScout's triage); Oleh sets it with a
    click (hot / warm / cold); a later reply never overwrites what he set.
  * PROSPECT: the top 15% of each campaign by fit score (the campaign's scored, usable leads), only those with 2+ usable hooks. No
    message needed. Made by `sync` (the CRM tab calls it on open). Never mixed with Replied (its own view).
  * OPT-OUT: no card ever; a card the company already had is archived ("opted out"). The person is on the hard suppression list.
  * ARCHIVE: no reply for 12 months (or a Prospect untouched for 12 months), or the lead was suppressed / excluded later: hidden,
    history kept, never deleted. A new reply brings it back.
  * Each card carries the person, the company, the line (agency / direct), the conversation (what we sent + what they wrote, from
    metro_touches and metro_replies, nothing copied), the next step with its due day, and dated notes.

  * P7 Part A item 2 (Oleh, 3 Dec, METRO_PLAN 34 (2)): a Prospect card gets a DEFAULT next step "Look at them: reach out
    personally?" due 90 days after the card was made, only while the company is NOT in play: while a wave of any of its leads is
    written, scheduled or sending, the step is held (no date); while a lead rests, its date is 90 days after the rest ends (and
    the later of that and card + 90). It never overwrites a step Oleh set (or cleared); a reply turns the card into a Replied
    card and drops the default; an opt-out archives the card (as P6). `apply_default` keeps it right (sync, every CRM open).

Reminders:
  * `due` = what needs Oleh today: next steps due today or overdue, emails ready to send (the Email Wizard's "due" rows), waves due,
    and replies he has not opened. The "due today" pop-up and the daily reminder email read it.
  * The daily reminder email goes to Oleh's OWN address through the configured mailbox, once a day after the hour he picked, only
    when something is due (DevScout's shouldSendReminderEmail). OFF by default and while no mailbox exists. TEST MODE rules apply:
    with test mode on, the address must be one of the mailbox's test addresses.
"""
from __future__ import annotations

import json
import math
import threading
import uuid
from datetime import date, datetime, timedelta

from sqlalchemy.orm import Session

from .db import (MetroCampaign, MetroCrmCard, MetroLead, MetroMailCampaign, MetroReply, MetroSendLog, MetroTouch, get_engine,
                 get_setting, put_setting, utcnow)
from .gate import today as kyiv_today

PROSPECT_SHARE = 0.15
PROSPECT_MIN_HOOKS = 2
ARCHIVE_DAYS = 365
TEMPS = ("hot", "warm", "cold")
LINE = {"agency": "agency", "niche": "direct"}
DEAD_LEAD = ("excluded", "junk", "invalid")
REMINDER_DEFAULT = {"on": False, "to": "", "hour": 9}
DEFAULT_STEP = "Look at them: reach out personally?"
DEFAULT_STEP_DAYS = 90


# ───────────────────────── small helpers ─────────────────────────

def _notes(c: MetroCrmCard) -> list[dict]:
    try:
        v = json.loads(c.notes_json) if c.notes_json else []
        return v if isinstance(v, list) else []
    except ValueError:
        return []


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt else None


def company_leads(s: Session, lead: MetroLead) -> list[MetroLead]:
    if lead.company_id:
        return s.query(MetroLead).filter(MetroLead.company_id == lead.company_id).all()
    return [lead]


def card_for(s: Session, lead: MetroLead) -> MetroCrmCard | None:
    """The company's card (any stage, archived too): by this lead, else by its company."""
    c = s.query(MetroCrmCard).filter(MetroCrmCard.lead_id == lead.id).first()
    if c is None and lead.company_id:
        c = s.query(MetroCrmCard).filter(MetroCrmCard.company_id == lead.company_id).order_by(MetroCrmCard.id).first()
    return c


def usable_lead(lead: MetroLead) -> bool:
    return (lead.status not in DEAD_LEAD and not lead.suppressed_reason and lead.persona_verdict != "junk"
            and not (lead.stopped_reason or "").startswith("opted out"))


def unseen(c: MetroCrmCard) -> bool:
    # a new reply clears seen_at (on_reply): no clock comparison (a reply is dated by its Date header, seen_at by our clock)
    return bool(c.stage == "replied" and c.last_reply_at and not c.archived and c.seen_at is None)


# ───────────────────────── a reply / an opt-out (called by mail/sweep.record_inbound) ─────────────────────────

def on_reply(s: Session, lead: MetroLead, *, channel: str, at: datetime, snippet: str, tag: str | None, suggested: str) -> MetroCrmCard:
    """A real reply: the company's card (made, or moved from Prospect to Replied, or brought back from the archive). The person on
    the card becomes the one who replied. Oleh's temperature, next step and notes are never touched."""
    c = card_for(s, lead)
    if c is None:
        c = MetroCrmCard(lead_id=lead.id, company_id=lead.company_id, campaign_id=lead.campaign_id)
        s.add(c)
    elif c.lead_id != lead.id and s.query(MetroCrmCard.id).filter(MetroCrmCard.lead_id == lead.id).first() is None:
        c.lead_id = lead.id
    c.stage, c.channel, c.last_reply_at = "replied", channel, at
    c.last_snippet, c.triage_tag, c.temperature_suggested = (snippet or "")[:600], tag, suggested
    c.campaign_id = c.campaign_id or lead.campaign_id
    c.archived, c.archived_at, c.archived_reason = False, None, None
    c.seen_at = None                                          # not opened since this reply: the CRM dot and the desktop alert
    if c.next_step_origin == "default":                       # P7: the Prospect's default step is not a step for a reply
        c.next_step = c.next_due = c.next_step_origin = c.next_step_held = None
    return c


def on_opt_out(s: Session, lead: MetroLead) -> bool:
    """An opt-out: never a card. A card the company already had (a Prospect, an earlier reply) is archived, history kept."""
    c = card_for(s, lead)
    if c is None or (c.archived and c.archived_reason == "opted out"):
        return False
    c.archived, c.archived_at, c.archived_reason = True, utcnow(), "opted out"
    return True


# P11 Part B: DevScout items 36d and 39 (replies from someone else, a no never becomes a card)
SOFT_NO_DAYS = 180
SOFT_NO_STEP = "Write again: they said not now"
NO_ARCHIVED = "Removed: their answer was a no"


def touched(c: MetroCrmCard) -> bool:
    """Oleh worked on the card: a temperature, a note, or a next step of his own."""
    return bool(c.temperature or _notes(c) or c.next_step_origin == "oleh")


def is_no(tag: str | None, points_elsewhere: str | None = None, left_company: bool = False, suggested: dict | None = None) -> bool:
    """DevScout 39: a no, or a wrong person with no new contact, makes NO card (the reply is still stored and still stops the company)."""
    if tag == "not_interested":
        return True
    return tag == "wrong_person" and not points_elsewhere and not suggested


def on_no(s: Session, lead: MetroLead, at: datetime | None = None) -> str | None:
    """A no: never a new card. An untouched card the company had is archived ("Removed: their answer was a no"); a card Oleh touched
    asks "Their answer was a no: archive?" (Archive / Keep). Returns what it did."""
    c = card_for(s, lead)
    if c is None or c.archived:
        return None
    if touched(c):
        c.no_answer_at = at or utcnow()
        return "asked"
    c.archived, c.archived_at, c.archived_reason = True, utcnow(), NO_ARCHIVED
    return "archived"


def keep_after_no(c: MetroCrmCard) -> None:
    c.no_answer_at = None


def _add_note(c: MetroCrmCard, text: str, at: datetime | None = None) -> None:
    notes = _notes(c)
    if any(n.get("text") == text for n in notes):
        return
    c.notes_json = json.dumps([*notes, {"at": (at or utcnow()).isoformat(), "text": text[:4000], "by": "metro"}], ensure_ascii=False)


def reply_extras(s: Session, c: MetroCrmCard, lead: MetroLead, *, tag: str | None, at: datetime, who: dict | None, points: str | None,
                 left_company: bool, from_addr: str | None) -> None:
    """36d: a reply that says the lead left adds the note "Jane left the company (reply from Vincent, 11 Dec 2026)" and a suggested
    contact (the person they point to, else the colleague who answered from the same address); the lead's address is not touched.
    A soft no ("not now") gets a next step to write again in 180 days, unless Oleh set his own step."""
    first = (lead.first_name or (lead.full_name or "").split(" ")[0] or "The lead").strip()
    who = who or {}
    day = f"{at.day} {at.strftime('%b %Y')}"
    if left_company:
        by = f"reply from {who['name']}, {day}" if who.get("name") else f"reply of {day}"
        _add_note(c, f"{first} left the company ({by})", at)
    name = None
    if points:
        m = __import__("re").search(r"([A-ZÀ-ÖØ-Þ][a-zß-öø-ÿ]+)$", points)
        name = m.group(1) if m else None
    if name or (who.get("someone_else") and who.get("name")):
        sug = {"name": name or who.get("name"), "email": None if name else (from_addr or None),
               "why": "they pointed to this person" if name else f"answered for {first}"}
        c.suggested_contact_json = json.dumps(sug, ensure_ascii=False)
    if tag == "follow_up_later" and c.next_step_origin != "oleh":
        c.next_step, c.next_due, c.next_step_origin, c.next_step_held = SOFT_NO_STEP, _plus_days(kyiv_today(), SOFT_NO_DAYS), "default", None


def suggested_contact(c: MetroCrmCard) -> dict | None:
    try:
        v = json.loads(c.suggested_contact_json) if c.suggested_contact_json else None
        return v if isinstance(v, dict) else None
    except ValueError:
        return None


# ───────────────────────── Prospect cards and the archive ─────────────────────────

def prospect_ids(s: Session, campaign: MetroCampaign) -> list[int]:
    """The campaign's top 15% by fit score (of its scored, usable leads; at least 1 when any is scored), only leads with 2+
    usable hooks. Ties at the edge are not added (the count is exact)."""
    from . import chains, hooks as hk
    leads = [l for l in s.query(MetroLead).filter(MetroLead.campaign_id == campaign.id, MetroLead.fit_score.isnot(None)).all()
             if usable_lead(l)]
    if not leads:
        return []
    leads.sort(key=lambda l: (-(l.fit_score or 0), l.id))
    top = leads[:max(1, math.ceil(len(leads) * PROSPECT_SHARE))]
    seg = "agency" if campaign.type == "agency" else "niche"
    return [l.id for l in top if len(chains.usable_facts(hk.hooks_query(s, l).all(), seg)) >= PROSPECT_MIN_HOOKS]


# ───────────────────────── P7: the Prospect card's default next step ─────────────────────────

def _plus_days(iso: str, days: int) -> str:
    return (date.fromisoformat(iso) + timedelta(days=days)).isoformat()


def play_state(s: Session, c: MetroCrmCard, today: str | None = None) -> tuple[str, str | None, int | None]:
    """(wave | rest | free, the day the rest ends or the last rest ended, the wave number) for the card's company: "wave" while
    any usable lead's chain is written, scheduled or sending; "rest" while one rests; else "free"."""
    from . import waves
    lead = s.get(MetroLead, c.lead_id)
    if lead is None:
        return "free", None, None
    rest_ends: list[str] = []
    resting: list[str] = []
    for l in company_leads(s, lead):
        if not usable_lead(l):
            continue
        st = waves.cycle_state(s, l, today=today)
        if st["state"] == "in_wave":
            return "wave", None, l.current_cycle
        if st.get("rest_until"):
            (resting if st["state"] == "resting" else rest_ends).append(st["rest_until"])
    if resting:
        return "rest", max(resting), None
    return "free", (max(rest_ends) if rest_ends else None), None


def default_step(s: Session, c: MetroCrmCard, today: str | None = None) -> dict:
    """What the default step is now: {"due": day | None, "held": why | None}."""
    today = today or kyiv_today()
    made = kyiv_today(c.created_at) if c.created_at else today
    base = _plus_days(made, DEFAULT_STEP_DAYS)
    state, day, wave = play_state(s, c, today)
    if state == "wave":
        return {"due": None, "held": f"held while wave {wave or 1} runs: due {DEFAULT_STEP_DAYS} days after it and its rest end"}
    if state == "rest":
        return {"due": max(base, _plus_days(day, DEFAULT_STEP_DAYS)),
                "held": f"moved: resting until {day}, so due {DEFAULT_STEP_DAYS} days after the rest ends"}
    if day:
        return {"due": max(base, _plus_days(day, DEFAULT_STEP_DAYS)), "held": None}
    return {"due": base, "held": None}


def apply_default(s: Session, c: MetroCrmCard, today: str | None = None) -> bool:
    """Set or move the Prospect card's default step. Never a card whose step Oleh set (or cleared), never a Replied or archived
    card. True when something changed."""
    if c.stage != "prospect" or c.archived or c.next_step_origin == "oleh":
        return False
    if c.next_step_origin is None and (c.next_step or c.next_due):
        c.next_step_origin = "oleh"                           # a step set before P7 is his
        return True
    d = default_step(s, c, today)
    new = (DEFAULT_STEP, d["due"], "default", d["held"])
    if (c.next_step, c.next_due, c.next_step_origin, c.next_step_held) == new:
        return False
    c.next_step, c.next_due, c.next_step_origin, c.next_step_held = new
    return True


SYNC_LOCK = threading.Lock()


def sync_commit(s: Session, now: datetime | None = None) -> dict:
    """`sync` + commit under one lock: two CRM tabs (or a double effect) opening at once never race on the same card."""
    with SYNC_LOCK:
        r = sync(s, now)
        s.commit()
        return r


def sync(s: Session, now: datetime | None = None) -> dict:
    """Make the missing Prospect cards, archive what is over. Idempotent; the CRM tab runs it on open. Never deletes a card."""
    now = now or utcnow()
    added = archived = 0
    for camp in s.query(MetroCampaign).order_by(MetroCampaign.id).all():
        for lid in prospect_ids(s, camp):
            lead = s.get(MetroLead, lid)
            if card_for(s, lead) is not None:                 # the company has a card already (any stage, archived too)
                continue
            s.add(MetroCrmCard(lead_id=lead.id, company_id=lead.company_id, campaign_id=camp.id, stage="prospect"))
            s.flush()
            added += 1
    cutoff = now - timedelta(days=ARCHIVE_DAYS)
    for c in s.query(MetroCrmCard).filter(MetroCrmCard.archived.is_(False)).all():
        lead = s.get(MetroLead, c.lead_id)
        last = c.last_reply_at or c.created_at
        why = None
        if lead is None or not usable_lead(lead):
            why = "the lead was excluded or suppressed" if c.stage == "prospect" else None
        if why is None and last and last < cutoff:
            why = "no reply for 12 months"
        if why:
            c.archived, c.archived_at, c.archived_reason = True, now, why
            archived += 1
    today = kyiv_today(now)
    stepped = 0
    for c in s.query(MetroCrmCard).filter(MetroCrmCard.archived.is_(False), MetroCrmCard.stage == "prospect").all():
        stepped += 1 if apply_default(s, c, today) else 0
    s.flush()
    return {"prospects_added": added, "archived": archived, "default_steps": stepped}


# ───────────────────────── reading a card ─────────────────────────

def conversation(s: Session, c: MetroCrmCard) -> list[dict]:
    """What we sent (sent touches) and what they wrote (replies, auto-replies tagged), every lead of the company, oldest first."""
    lead = s.get(MetroLead, c.lead_id)
    if lead is None:
        return []
    group = company_leads(s, lead)
    names = {l.id: l.full_name for l in group}
    ids = list(names)
    out = []
    for t in s.query(MetroTouch).filter(MetroTouch.lead_id.in_(ids), MetroTouch.status.in_(("sent", "unconfirmed"))).all():
        out.append({"at": _iso(t.sent_at or t.updated_at), "who": "us", "channel": t.channel, "subject": t.subject, "text": t.body or "",
                    "person": names.get(t.lead_id), "wave": t.cycle, "step": t.step})
    for r in s.query(MetroReply).filter(MetroReply.lead_id.in_(ids), MetroReply.kind.in_(("reply", "auto_reply", "opt_out", "hand_contact"))).all():
        # P11 Part A: "I answered by hand" is ours; a reply marked by hand says so
        out.append({"at": _iso(r.received_at or r.created_at), "who": "us" if r.kind == "hand_contact" else "them", "channel": r.channel,
                    "subject": None, "text": r.snippet or "", "person": names.get(r.lead_id), "kind": r.kind,
                    "by_hand": (r.message_id or "").startswith("hand:")})
    out.sort(key=lambda x: x["at"] or "")
    return out


def card_row(s: Session, c: MetroCrmCard, today: str | None = None) -> dict:
    lead = s.get(MetroLead, c.lead_id)
    cid = c.campaign_id or (lead.campaign_id if lead else None)
    camp = s.get(MetroCampaign, cid) if cid else None
    today = today or kyiv_today()
    return {"id": c.id, "lead_id": c.lead_id, "stage": c.stage, "person": lead.full_name if lead else None,
            "title": lead.title if lead else None, "company": lead.company_name if lead else None,
            "campaign": camp.name if camp else None, "campaign_id": camp.id if camp else None,
            "line": LINE.get(camp.type) if camp else None, "fit": lead.fit_score if lead else None,
            "temperature": c.temperature, "suggested": c.temperature_suggested, "tag": c.triage_tag, "channel": c.channel,
            "at": _iso(c.last_reply_at), "snippet": c.last_snippet, "next_step": c.next_step, "next_due": c.next_due,
            "next_step_origin": c.next_step_origin, "next_step_held": c.next_step_held,
            "due": bool(c.next_due and c.next_due <= today and not c.archived), "unseen": unseen(c),
            "archived": c.archived, "archived_reason": c.archived_reason, "archived_at": _iso(c.archived_at),
            "ask_archive": bool(c.no_answer_at and not c.archived), "suggested_contact": suggested_contact(c),
            "notes": len(_notes(c)), "created_at": _iso(c.created_at), "audit": _audit_info(s, c.lead_id)}


def _audit_info(s: Session, lead_id: int) -> dict | None:
    """P7 Part C: the mini-audit draft of a Direct-line card (None on the agency line): its status, and whether a reply asks for it."""
    from .audit import card_info
    return card_info(s, lead_id)


def list_cards(s: Session, view: str = "replied") -> dict:
    rows = s.query(MetroCrmCard).all()
    counts = {"replied": 0, "prospect": 0, "archived": 0}
    for c in rows:
        counts["archived" if c.archived else c.stage if c.stage in counts else "replied"] += 1
    if view == "archived":
        pick = [c for c in rows if c.archived]
    else:
        stage = "prospect" if view in ("prospect", "prospects") else "replied"
        pick = [c for c in rows if not c.archived and c.stage == stage]
    today = kyiv_today()
    out = [card_row(s, c, today) for c in pick]
    # replied: unseen first, then the newest reply; prospects: the best fit first; archived: the newest archived first
    if view == "archived":
        out.sort(key=lambda x: x["archived_at"] or "", reverse=True)
    elif view in ("prospect", "prospects"):
        out.sort(key=lambda x: -(x["fit"] or 0))
    else:
        out.sort(key=lambda x: x["at"] or "", reverse=True)
        out.sort(key=lambda x: (not x["unseen"], not x["due"]))
    return {"cards": out, "counts": counts, "view": view}


def card_detail(s: Session, c: MetroCrmCard) -> dict:
    lead = s.get(MetroLead, c.lead_id)
    return {**card_row(s, c), "notes_list": _notes(c), "conversation": conversation(s, c),
            "email": lead.email if lead else None, "profile_url": lead.profile_url if lead else None,
            "location": lead.location if lead else None, "temperature_at": _iso(c.temperature_at)}


def update(s: Session, c: MetroCrmCard, body: dict) -> MetroCrmCard:
    """Oleh's edits: temperature (hot / warm / cold / none, or accept the suggestion), next step, its due day, a new note."""
    if body.get("accept_suggested") and c.temperature_suggested in TEMPS:
        c.temperature, c.temperature_at = c.temperature_suggested, utcnow()
    if "temperature" in body:
        t = body["temperature"]
        if t not in (*TEMPS, None, ""):
            raise ValueError("temperature is hot, warm or cold")
        c.temperature, c.temperature_at = (t or None), utcnow()
    if "next_due" in body:
        d = str(body["next_due"] or "").strip()[:10]
        if d:
            date.fromisoformat(d)                             # ValueError on a bad day
    if "next_step" in body:
        c.next_step = (str(body["next_step"] or "").strip() or None)
    if "next_due" in body:
        c.next_due = d or None
    if "next_step" in body or "next_due" in body:             # P7: his step (or his empty one) from now on: Metro never moves it
        c.next_step_origin, c.next_step_held = "oleh", None
    note = str(body.get("note") or "").strip()
    if note:
        c.notes_json = json.dumps([*_notes(c), {"at": utcnow().isoformat(), "text": note[:4000]}], ensure_ascii=False)
    after = body.get("after_no")                              # P11 Part B (DevScout 39): "Their answer was a no: archive?"
    if after == "archive":
        c.archived, c.archived_at, c.archived_reason, c.no_answer_at = True, utcnow(), NO_ARCHIVED, None
    elif after == "keep":
        keep_after_no(c)
    elif after not in (None, ""):
        raise ValueError("after_no is archive or keep")
    return c


# ───────────────────────── reminders ─────────────────────────

def is_weekend(iso: str) -> bool:
    return date.fromisoformat(iso).weekday() >= 5


def due(s: Session, today: str | None = None) -> dict:
    """What needs Oleh today (read-only). total = next steps due + emails ready + waves due (unseen replies are told apart:
    they light the CRM dot and make a desktop alert, they do not make the pop-up by themselves)."""
    from . import waves
    from .mail import sender
    today = today or kyiv_today()
    steps = []
    for c in s.query(MetroCrmCard).filter(MetroCrmCard.archived.is_(False), MetroCrmCard.next_due.isnot(None)).all():
        if c.next_due and c.next_due <= today:
            if c.next_step_origin == "default" and c.stage == "prospect":
                live = default_step(s, c, today)              # read-only: a wave or rest started since the last sync holds it
                if not live["due"] or live["due"] > today:
                    continue
            lead = s.get(MetroLead, c.lead_id)
            steps.append({"card_id": c.id, "person": lead.full_name if lead else None, "company": lead.company_name if lead else None,
                          "next_step": c.next_step, "next_due": c.next_due, "overdue": c.next_due < today})
    steps.sort(key=lambda x: x["next_due"])
    emails = []
    for mc in s.query(MetroMailCampaign).filter(MetroMailCampaign.status == "active").all():
        try:
            n = sum(1 for r in sender.campaign_rows(s, mc, today) if r["status"] == "due")
        except Exception:                                     # noqa: BLE001 - one broken campaign never hides the others
            n = 0
        if n:
            emails.append({"id": mc.id, "name": mc.name, "n": n})
    wv = []
    for camp in s.query(MetroCampaign).filter(MetroCampaign.status != "done").all():
        try:
            n = waves.campaign_waves(s, camp.id)["counts"].get("due", 0)
        except Exception:                                     # noqa: BLE001
            n = 0
        if n:
            wv.append({"id": camp.id, "name": camp.name, "n": n})
    unseen_n = sum(1 for c in s.query(MetroCrmCard).filter(MetroCrmCard.archived.is_(False), MetroCrmCard.stage == "replied").all() if unseen(c))
    n_emails, n_waves = sum(x["n"] for x in emails), sum(x["n"] for x in wv)
    return {"today": today, "next_steps": steps, "emails": n_emails, "email_campaigns": emails, "waves": n_waves, "wave_campaigns": wv,
            "unseen_replies": unseen_n, "total": len(steps) + n_emails + n_waves,
            "weekend_dated": any(x["next_due"] == today for x in steps)}


def new_replies(s: Session, after: int = 0) -> dict:
    """Real replies with an id above `after` (the desktop alert). `last_id` = the newest reply id (the page starts from it)."""
    last = s.query(MetroReply.id).order_by(MetroReply.id.desc()).first()
    rows = (s.query(MetroReply).filter(MetroReply.id > int(after or 0), MetroReply.kind == "reply").order_by(MetroReply.id).limit(50).all()
            if after else [])
    out = []
    for r in rows:
        lead = s.get(MetroLead, r.lead_id) if r.lead_id else None
        out.append({"id": r.id, "person": lead.full_name if lead else None, "company": lead.company_name if lead else None,
                    "channel": r.channel})
    return {"last_id": last[0] if last else 0, "replies": out}


def reminder_settings(s: Session) -> dict:
    v = get_setting(s, "crm_reminder_email", None)
    return {**REMINDER_DEFAULT, **(v if isinstance(v, dict) else {})}


def should_send_reminder(d: dict, today: str, last_day: str | None) -> bool:
    """DevScout's shouldSendReminderEmail: at most once a day, only when something is due, a weekend only with weekend-dated items."""
    if not d or not d.get("total"):
        return False
    if is_weekend(today) and not d.get("weekend_dated"):
        return False
    return last_day != today


def reminder_text(d: dict) -> tuple[str, str]:
    """(subject, plain text) of the daily reminder. Oleh's own inbox only."""
    parts, lines = [], []
    if d["emails"]:
        parts.append(f"{d['emails']} email{'s' if d['emails'] != 1 else ''} ready to send")
        lines += [f"  - {x['name']}: {x['n']}" for x in d["email_campaigns"]]
    if d["next_steps"]:
        parts.append(f"{len(d['next_steps'])} next step{'s' if len(d['next_steps']) != 1 else ''} due")
        lines += [f"  - {x['person'] or '(no name)'}, {x['company'] or 'no company'}: {x['next_step'] or 'next step'} "
                  f"({'overdue since ' if x['overdue'] else 'due '}{x['next_due']})" for x in d["next_steps"]]
    if d["waves"]:
        parts.append(f"{d['waves']} lead{'s' if d['waves'] != 1 else ''} due for a new wave")
        lines += [f"  - {x['name']}: {x['n']}" for x in d["wave_campaigns"]]
    if d.get("unseen_replies"):
        parts.append(f"{d['unseen_replies']} repl{'ies' if d['unseen_replies'] != 1 else 'y'} not opened yet")
    subject = f"Metro, {d['today']}: " + ", ".join(parts)
    body = "\n".join([subject + ".", "", *lines, "", "Open Metro to review and send. Nothing was sent by this reminder.", "",
                      "(The daily reminder from Metro; switch it off in Metro > CRM > Reminders.)"])
    return subject, body


def send_reminder(s: Session, *, force: bool = False, now: datetime | None = None) -> dict:
    """Send today's reminder to Oleh's own address. `force` = the "Send a test reminder now" button (ignores the day and the
    'nothing due' rule, never the mailbox, the address or TEST MODE). Never raises; the result says what happened."""
    from .mail import mailboxes, render, sender
    from .mail import transport as tr
    now = now or utcnow()
    today = kyiv_today(now)
    cfg_r = reminder_settings(s)
    if not force and not cfg_r.get("on"):
        return {"sent": False, "reason": "the daily reminder is off"}
    boxes = mailboxes.mailboxes(s, active_only=True)
    if not boxes:
        return {"sent": False, "reason": "no mailbox yet: add one in the Email Wizard first"}
    m = boxes[0]
    cfg = mailboxes.config(m)
    tests = mailboxes.test_addresses(cfg)
    to = (cfg_r.get("to") or "").strip().lower() or (tests[0] if tests else "")
    if not render.valid_address(to):
        return {"sent": False, "reason": "no address to send the reminder to"}
    if sender.test_mode(s) and to not in tests:
        return {"sent": False, "reason": "TEST MODE: the reminder address is not one of the mailbox's test addresses"}
    d = due(s, today)
    state = get_setting(s, "crm_reminder_state", {}) or {}
    if not force and not should_send_reminder(d, today, state.get("last_day")):
        return {"sent": False, "reason": "nothing due" if not d["total"] else "already sent today" if state.get("last_day") == today else "weekend"}
    subject, plain = reminder_text(d) if d["total"] or d.get("unseen_replies") else (f"Metro, {today}: nothing due today",
                                                                                     "Nothing is due today. (A test of Metro's daily reminder.)")
    from_addr = cfg.get("address") or m.account_ref
    key = f"reminder:{today}" + (f":test:{uuid.uuid4().hex[:12]}" if force else "")   # every test send is its own row
    if s.query(MetroSendLog.id).filter(MetroSendLog.idempotency_key == key).first():
        return {"sent": False, "reason": "already sent today"}
    mid = render.new_message_id(from_addr)
    html_doc = "<html><body><pre style=\"font-family:sans-serif;white-space:pre-wrap\">" + \
        plain.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;") + "</pre></body></html>"
    lg = MetroSendLog(idempotency_key=key, sender_id=m.id, lead_id=None, touch_id=None, channel="email", test_mode=bool(sender.test_mode(s)),
                      outcome="pending", message_id=mid, detail="Metro daily reminder to Oleh's own address")
    s.add(lg)
    s.commit()
    try:
        msg = render.build_message(from_addr=from_addr, from_name=cfg.get("from_name") or "Metro", to_addr=to, subject=subject,
                                   plain=plain, html_doc=html_doc, message_id=mid, now=now)
        tr.FACTORY(cfg, mailboxes.password(m.id)).send(msg, from_addr, to)
        lg.outcome, lg.finished_at = "sent", utcnow()
        if not force:
            put_setting(s, "crm_reminder_state", {**state, "last_day": today, "last_error": None})
        s.commit()
        return {"sent": True, "to": to, "subject": subject}
    except Exception as e:                                    # noqa: BLE001 - a failed reminder is reported, never fatal
        lg.outcome, lg.finished_at = ("unconfirmed" if type(e).__name__ == "Unsure" else "failed"), utcnow()
        lg.detail = f"reminder: {type(e).__name__}"
        put_setting(s, "crm_reminder_state", {**state, "last_error": f"{today}: {type(e).__name__}: {str(e)[:200]}"})
        s.commit()
        return {"sent": False, "reason": f"the send failed ({type(e).__name__})"}


def reminder_tick(now: datetime | None = None) -> dict | None:
    """Called by the mail loop every 30 s: sends the day's reminder once, after the hour Oleh picked (Kyiv), if it is on."""
    from zoneinfo import ZoneInfo
    now = now or utcnow()
    with Session(get_engine()) as s:
        r = reminder_settings(s)
        if not r.get("on"):
            return None
        state = get_setting(s, "crm_reminder_state", {}) or {}
        today = kyiv_today(now)
        hour = now.replace(tzinfo=ZoneInfo("UTC")).astimezone(ZoneInfo("Europe/Kyiv")).hour
        if state.get("last_day") == today or hour < int(r.get("hour") or 9) or state.get("tried_day") == today:
            return None
        put_setting(s, "crm_reminder_state", {**state, "tried_day": today})   # one try a day: a failure is reported, not hammered
        s.commit()
        return send_reminder(s, now=now)


def reminder_view(s: Session) -> dict:
    from .mail import mailboxes, sender
    r = reminder_settings(s)
    boxes = mailboxes.mailboxes(s, active_only=True)
    tests = mailboxes.test_addresses(mailboxes.config(boxes[0])) if boxes else []
    state = get_setting(s, "crm_reminder_state", {}) or {}
    return {**r, "mailbox": (boxes[0].label if boxes else None), "test_addresses": tests, "test_mode": bool(sender.test_mode(s)),
            "default_to": tests[0] if tests else None, "last_day": state.get("last_day"), "last_error": state.get("last_error")}


def save_reminder(s: Session, body: dict) -> dict:
    from .mail import render
    r = reminder_settings(s)
    if "on" in body:
        r["on"] = bool(body["on"])
    if "to" in body:
        to = str(body["to"] or "").strip().lower()
        if to and not render.valid_address(to):
            raise ValueError("not a valid address")
        r["to"] = to
    if "hour" in body:
        h = int(body["hour"])
        if not 0 <= h <= 23:
            raise ValueError("the hour is 0 to 23 (Kyiv)")
        r["hour"] = h
    put_setting(s, "crm_reminder_email", r)
    return r
