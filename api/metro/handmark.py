"""P11 Part A (Oleh, 18 Dec 2026): a reply or a contact done BY HAND, and "Exclude from sending".

Why: Michael Murphy (Next Level SEM, lead 317) accepted Artem's connection and wrote first on LinkedIn. Metro had him as invite
"none", no chain, and no way to record "this person replied / we answered by hand" or to keep one person out of all sending.

1. "They replied" (channel LinkedIn / email, the date, optional pasted text) and "I answered by hand". Either one at once:
   * stops every channel for the whole company (accounts.stop_company: every draft / scheduled touch of its leads cancelled, the
     leads marked stopped, so no wave, no scheduled email and no LinkedIn task goes out; the Email Wizard and the LinkedIn Wizard
     both refuse a stopped lead);
   * makes (or moves to Replied) the company's CRM card with the text (crm.on_reply), as a real reply would;
   * shows "Replied (by hand)" / "Answered by hand" in Leads (chains.chain_status).
   It is stored as a metro_replies row (kind "reply" for "They replied", "hand_contact" for "I answered by hand"; message_id
   "hand:<id>") whose stopped_json keeps what it changed, so "Undo" can put it all back: the cancelled touches' earlier status, the
   leads' earlier stop reason, the CRM card as it was (or none). Undo is possible until something new is SENT to the company after it.
2. "Exclude from sending" (a reason is required: replied / asked not to / client / not a fit / other): the PERSON is never written to
   on any channel, in any campaign, until "Include again". Every lead row of the same person (same LinkedIn profile, member id or
   email, any campaign) is stopped ("excluded: <reason>"), its unsent touches cancelled, and the person goes on the HARD suppression
   list (source "metro exclude"), so a later import or another campaign skips them too. "Include again" undoes exactly that.
   Colleagues are not touched (an exclusion is about one person; a reply stops the company).
3. The first real case, lead 317, is applied once at the start (p11_seed), only if that lead is still Michael Murphy of Next Level
   SEM: excluded with the reason "replied: wrote first after connecting, 18 Dec", invite status connected.
"""
from __future__ import annotations

import json
import uuid
from datetime import date, datetime

from sqlalchemy.orm import Session

from . import accounts
from .db import MetroCrmCard, MetroLead, MetroReply, MetroSuppression, MetroTouch, utcnow

HAND_KINDS = {"replied": "reply", "answered": "hand_contact"}
STOP_KINDS = ("reply", "opt_out", "hand_contact")             # a company with one of these never gets another message
EXCLUDE_REASONS = ("replied", "asked not to", "client", "not a fit", "other")
EXCLUDE_SOURCE = "metro exclude"
CHANNELS = ("linkedin", "email")
CARD_FIELDS = ("lead_id", "stage", "temperature_suggested", "channel", "last_reply_at", "last_snippet", "triage_tag", "archived",
               "archived_at", "archived_reason", "seen_at", "next_step", "next_due", "next_step_origin", "next_step_held")


class Refused(Exception):
    pass


def _iso(v):
    return v.isoformat() if isinstance(v, (datetime, date)) else v


def _dt(v):
    if v in (None, ""):
        return None
    return datetime.fromisoformat(v) if isinstance(v, str) else v


def _card_snapshot(c: MetroCrmCard | None) -> dict | None:
    return None if c is None else {"id": c.id, **{k: _iso(getattr(c, k)) for k in CARD_FIELDS}}


def _when(at: str | None) -> datetime:
    """The date Oleh picked (YYYY-MM-DD, Kyiv) as noon UTC that day; none or a bad one = now. A date in the future is refused."""
    if not at:
        return utcnow()
    try:
        d = date.fromisoformat(str(at)[:10])
    except ValueError:
        raise Refused("the date must be YYYY-MM-DD")
    if d > utcnow().date():
        raise Refused("the date is in the future")
    return datetime(d.year, d.month, d.day, 12, 0, 0)


def company_ids(s: Session, lead: MetroLead) -> list[int]:
    if not lead.company_id:
        return [lead.id]
    return [x for (x,) in s.query(MetroLead.id).filter(MetroLead.company_id == lead.company_id).all()]


def hand_event(s: Session, lead: MetroLead) -> MetroReply | None:
    """The newest hand mark of this lead's company that is still in force."""
    ids = company_ids(s, lead)
    return (s.query(MetroReply).filter(MetroReply.lead_id.in_(ids), MetroReply.message_id.like("hand:%"))
            .order_by(MetroReply.id.desc()).first())


def _sent_after(s: Session, ids: list[int], since: datetime) -> bool:
    return s.query(MetroTouch.id).filter(MetroTouch.lead_id.in_(ids), MetroTouch.status.in_(("sent", "unconfirmed", "sending")),
                                         MetroTouch.sent_at.isnot(None), MetroTouch.sent_at > since).first() is not None


def can_undo(s: Session, r: MetroReply) -> tuple[bool, str | None]:
    lead = s.get(MetroLead, r.lead_id) if r.lead_id else None
    if lead is None:
        return False, "the lead is gone"
    if _sent_after(s, company_ids(s, lead), r.created_at or utcnow()):
        return False, "something was sent to the company after it"
    return True, None


def mark(s: Session, lead: MetroLead, *, kind: str, channel: str, at: str | None = None, text: str = "") -> dict:
    """"They replied" (kind "replied") or "I answered by hand" (kind "answered"). See the module docstring."""
    if kind not in HAND_KINDS:
        raise Refused("kind is replied or answered")
    if channel not in CHANNELS:
        raise Refused("channel is linkedin or email")
    when = _when(at)
    text = (text or "").strip()[:2000]
    ids = company_ids(s, lead)
    group = s.query(MetroLead).filter(MetroLead.id.in_(ids)).all()
    undo = {"touches": [[t.id, t.status] for t in s.query(MetroTouch).filter(MetroTouch.lead_id.in_(ids),
                                                                            MetroTouch.status.in_(("draft", "scheduled"))).all()],
            "leads": [[l.id, l.stopped_reason] for l in group],
            "invite": [lead.id, lead.invite_status, _iso(lead.connected_at)]}
    from . import crm
    card_before = crm.card_for(s, lead)
    undo["card"] = _card_snapshot(card_before)
    label = "replied" if kind == "replied" else "answered by hand"
    stopped = accounts.stop_company(s, lead, f"{label} on {channel} (by hand)")
    from .mail.sweep import suggest_temperature
    from .mail import triage
    tag = triage.triage_tag(text)[0] if (kind == "replied" and text) else None
    dstr = when.strftime("%d %b %Y").lstrip("0")
    snippet = text if kind == "replied" else (f"You answered by hand ({channel}, {dstr})" + (f": {text}" if text else "."))
    if kind == "replied" and not snippet:
        snippet = f"They replied on {channel} ({dstr}); marked by hand, no text pasted."
    card = crm.on_reply(s, lead, channel=channel, at=when, snippet=snippet, tag=tag,
                        suggested=suggest_temperature(tag, text) if kind == "replied" else "warm")
    s.flush()
    if channel == "linkedin" and lead.invite_status != "connected":         # a LinkedIn conversation means they are connected
        lead.invite_status, lead.connected_at = "connected", lead.connected_at or when
    r = MetroReply(lead_id=lead.id, channel=channel, kind=HAND_KINDS[kind], received_at=when, message_id=f"hand:{uuid.uuid4().hex[:16]}",
                   snippet=snippet[:1000], stopped_json=json.dumps({**stopped, "by_hand": True, "hand_kind": kind, "undo": undo,
                                                                    "card_id": card.id, "card_made": card_before is None}))
    s.add(r)
    s.flush()
    return {"ok": True, "reply_id": r.id, "kind": kind, "stopped": stopped, "crm_card": card.id, "card_made": card_before is None}


def undo(s: Session, lead: MetroLead) -> dict:
    """Put back what the newest hand mark changed (only while nothing new was sent to the company after it)."""
    r = hand_event(s, lead)
    if r is None:
        raise Refused("nothing marked by hand to undo")
    ok, why = can_undo(s, r)
    if not ok:
        raise Refused(f"cannot undo: {why}")
    info = json.loads(r.stopped_json or "{}")
    u = info.get("undo") or {}
    back = 0
    for tid, st in u.get("touches") or []:
        t = s.get(MetroTouch, tid)
        if t is not None and t.status == "cancelled":
            # a scheduled send whose time has passed while it was stopped comes back as a draft (it never goes out by surprise)
            t.status = "draft" if (st == "scheduled" and t.scheduled_at and t.scheduled_at < utcnow()) else st
            back += 1
    for lid, why_before in u.get("leads") or []:
        l = s.get(MetroLead, lid)
        if l is not None:
            l.stopped_reason = why_before
            l.updated_at = utcnow()
    inv = u.get("invite")
    if inv:
        l = s.get(MetroLead, inv[0])
        if l is not None:
            l.invite_status, l.connected_at = inv[1], _dt(inv[2])
    card = s.get(MetroCrmCard, info.get("card_id")) if info.get("card_id") else None
    snap = u.get("card")
    if card is not None:
        if info.get("card_made") or snap is None:
            s.delete(card)
        else:
            for k in CARD_FIELDS:
                v = snap.get(k)
                setattr(card, k, _dt(v) if k in ("last_reply_at", "archived_at", "seen_at") else v)
    s.delete(r)
    s.flush()
    return {"ok": True, "touches_back": back, "card": "removed" if (card is not None and (info.get("card_made") or snap is None)) else "restored"}


# ───────────────────────── Exclude from sending ─────────────────────────

def same_person(s: Session, lead: MetroLead) -> list[MetroLead]:
    """Every lead row of this person, in any campaign: the same LinkedIn profile, member id or email."""
    q = s.query(MetroLead)
    rows = {lead.id: lead}
    for col, v in ((MetroLead.profile_key, lead.profile_key), (MetroLead.member_id, lead.member_id),
                   (MetroLead.email, (lead.email or "").strip() or None)):
        if v:
            for l in q.filter(col == v).all():
                rows[l.id] = l
    return list(rows.values())


def exclusion(lead: MetroLead) -> dict | None:
    try:
        v = json.loads(lead.excluded_json) if lead.excluded_json else None
    except ValueError:
        return None
    return v if isinstance(v, dict) and v.get("on") else None


def exclude(s: Session, lead: MetroLead, *, reason: str, note: str = "", at: datetime | None = None) -> dict:
    reason = (reason or "").strip().lower()
    if reason not in EXCLUDE_REASONS:
        raise Refused(f"a reason is required: {', '.join(EXCLUDE_REASONS)}")
    if exclusion(lead):
        raise Refused("already excluded")
    note = (note or "").strip()[:300]
    label = f"excluded: {reason}" + (f" ({note})" if note else "")
    people = same_person(s, lead)
    undo = {"leads": [], "touches": [], "suppression": []}
    for l in people:
        undo["leads"].append([l.id, l.stopped_reason])
        for t in s.query(MetroTouch).filter(MetroTouch.lead_id == l.id, MetroTouch.status.in_(("draft", "scheduled"))).all():
            undo["touches"].append([t.id, t.status])
            t.status = "cancelled"
        l.stopped_reason = label[:200]
        l.updated_at = utcnow()
    from .suppression import SCOPE_BY_KIND, normalize
    # the person goes on the HARD list (one transaction: suppression.add_entries commits by itself, so the rows are added here);
    # an entry that was already there (an opt-out, an import) is left alone and is not removed by "Include again"
    for kind, v in (("profile_url", lead.profile_url), ("member_id", lead.member_id), ("email", lead.email)):
        nv = normalize(kind, v) if v else None
        if not nv or s.query(MetroSuppression.id).filter(MetroSuppression.kind == kind, MetroSuppression.value == nv).first():
            continue
        s.add(MetroSuppression(kind=kind, value=nv, scope=SCOPE_BY_KIND[kind], reason=label[:200], source=EXCLUDE_SOURCE,
                               created_at=utcnow(), strength="hard"))
        undo["suppression"].append([kind, nv])
    rec = {"on": True, "reason": reason, "note": note, "at": (at or utcnow()).isoformat(), "undo": undo}
    lead.excluded_json = json.dumps(rec)
    s.flush()
    return {"ok": True, "label": label, "leads": [l.id for l in people], "touches_cancelled": len(undo["touches"]),
            "suppressed": len(undo["suppression"])}


def include(s: Session, lead: MetroLead) -> dict:
    rec = exclusion(lead)
    if rec is None:
        raise Refused("not excluded")
    u = rec.get("undo") or {}
    for lid, why_before in u.get("leads") or []:
        l = s.get(MetroLead, lid)
        if l is not None and (l.stopped_reason or "").startswith("excluded:"):
            l.stopped_reason = why_before
            l.updated_at = utcnow()
    back = 0
    for tid, st in u.get("touches") or []:
        t = s.get(MetroTouch, tid)
        if t is not None and t.status == "cancelled":
            t.status = "draft" if (st == "scheduled" and t.scheduled_at and t.scheduled_at < utcnow()) else st
            back += 1
    for kind, v in u.get("suppression") or []:
        for row in s.query(MetroSuppression).filter(MetroSuppression.kind == kind, MetroSuppression.value == v,
                                                    MetroSuppression.source == EXCLUDE_SOURCE).all():
            s.delete(row)
    lead.excluded_json = json.dumps({**rec, "on": False, "included_at": utcnow().isoformat()})
    s.flush()
    return {"ok": True, "touches_back": back}


# ───────────────────────── what the panel and the card show ─────────────────────────

def view(s: Session, lead: MetroLead) -> dict:
    out: dict = {"hand": None, "excluded": None, "reasons": list(EXCLUDE_REASONS)}
    r = hand_event(s, lead)
    if r is not None:
        info = json.loads(r.stopped_json or "{}")
        ok, why = can_undo(s, r)
        out["hand"] = {"kind": info.get("hand_kind"), "channel": r.channel, "at": _iso(r.received_at), "text": r.snippet,
                       "lead_id": r.lead_id, "can_undo": ok, "why_not": why}
    ex = exclusion(lead)
    if ex is not None:
        out["excluded"] = {"reason": ex.get("reason"), "note": ex.get("note"), "at": ex.get("at")}
    return out


def status_label(lead: MetroLead) -> dict | None:
    """The Chain cell for a lead stopped by hand (chains.chain_status uses it)."""
    why = lead.stopped_reason or ""
    if why.startswith("excluded:"):
        return {"state": "excluded", "label": "Excluded from sending: " + why[len("excluded:"):].strip()}
    if "(by hand)" in why:
        colleague = "(a colleague" in why
        base = "Replied (by hand)" if why.startswith("replied") else "Answered by hand"
        return {"state": "replied", "label": base + (" · a colleague" if colleague else "")}
    return None


# ───────────────────────── the first real case (once, at the start) ─────────────────────────

P11_SEED_VERSION = 1
MICHAEL = {"id": 317, "name": "michael murphy", "company": "next level sem"}


def apply_michael(s: Session) -> dict | None:
    lead = s.get(MetroLead, MICHAEL["id"])
    if lead is None or (lead.full_name or "").strip().lower() != MICHAEL["name"] or MICHAEL["company"] not in (lead.company_name or "").lower():
        return None
    if exclusion(lead):
        return None
    if lead.invite_status != "connected":
        lead.invite_status = "connected"
        lead.connected_at = lead.connected_at or datetime(2026, 12, 18, 12, 0, 0)
    return exclude(s, lead, reason="replied", note="wrote first after connecting, 18 Dec", at=datetime(2026, 12, 18, 12, 0, 0))
