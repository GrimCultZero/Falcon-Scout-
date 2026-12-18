"""P11 routes: a reply or a contact done by hand, "Exclude from sending" (Part A; handmark.py)."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from sqlalchemy.orm import Session

from . import handmark
from .db import MetroLead, get_engine

p11 = APIRouter()


def _lead(s: Session, lead_id: int) -> MetroLead:
    l = s.get(MetroLead, lead_id)
    if l is None:
        raise HTTPException(404, "no such lead")
    return l


def _run(lead_id: int, fn):
    with Session(get_engine()) as s:
        l = _lead(s, lead_id)
        try:
            r = fn(s, l)
        except handmark.Refused as e:
            s.rollback()
            raise HTTPException(409, str(e))
        s.commit()
        return {**r, "hand": handmark.view(s, l)}


@p11.get("/leads/{lead_id}/hand")
def hand_view(lead_id: int):
    with Session(get_engine()) as s:
        return handmark.view(s, _lead(s, lead_id))


@p11.post("/leads/{lead_id}/hand")
def hand_mark(lead_id: int, body: dict):
    """"They replied" (kind replied) or "I answered by hand" (kind answered): {kind, channel linkedin|email, at YYYY-MM-DD, text}.
    Stops every channel of the company at once, makes the CRM card, shows "Replied (by hand)" in Leads. Undo below."""
    b = body or {}
    return _run(lead_id, lambda s, l: handmark.mark(s, l, kind=str(b.get("kind") or ""), channel=str(b.get("channel") or ""),
                                                    at=b.get("at") or None, text=str(b.get("text") or "")))


@p11.post("/leads/{lead_id}/hand/undo")
def hand_undo(lead_id: int):
    return _run(lead_id, lambda s, l: handmark.undo(s, l))


@p11.post("/leads/{lead_id}/exclude")
def lead_exclude(lead_id: int, body: dict):
    """"Exclude from sending": {reason replied|asked not to|client|not a fit|other, note}. The person is never written to, on any
    channel, in any campaign, until "Include again"."""
    b = body or {}
    return _run(lead_id, lambda s, l: handmark.exclude(s, l, reason=str(b.get("reason") or ""), note=str(b.get("note") or "")))


@p11.post("/leads/{lead_id}/include")
def lead_include(lead_id: int):
    return _run(lead_id, lambda s, l: handmark.include(s, l))


# ───────────────────────── Part B (DevScout 35c / 48): "Send anyway (I cleaned the list)" ─────────────────────────

@p11.post("/mail/campaigns/{mc_id}/bounce-override")
def bounce_override(mc_id: int):
    from .db import MetroMailCampaign
    from .mail import bounces
    with Session(get_engine()) as s:
        mc = s.get(MetroMailCampaign, mc_id)
        if mc is None:
            raise HTTPException(404, "no such email campaign")
        r = bounces.bounce_rate(s, mc)
        if not r["over"]:
            raise HTTPException(409, "the bounce rate is not over 5%: nothing to override")
        e = bounces.override(s, mc)
        s.commit()
        return {"override": e, "bounce_rate": bounces.bounce_rate(s, mc)}
