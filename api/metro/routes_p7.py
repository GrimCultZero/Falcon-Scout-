"""P7 routes: Oleh's 3 Dec answers (Part A), the pre-campaign spam test (Part B), the mini-audit draft (Part C)."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from sqlalchemy.orm import Session

from .db import MetroLead, get_engine

p7 = APIRouter()


def _lead(s: Session, lead_id: int) -> MetroLead:
    l = s.get(MetroLead, lead_id)
    if l is None:
        raise HTTPException(404, "no such lead")
    return l


# ───────────────────────── Part A item 1: "Agency" / "Not an agency" ─────────────────────────

@p7.post("/leads/{lead_id}/agency-pick")
def agency_pick(lead_id: int, body: dict):
    """Oleh's pick for a lead the rules cannot tell ("Agency? Check by hand"): `value` agency | not_agency | null (clear). Stored with
    its date; it beats the rules. The lead is checked again at once (an agency is never routed to the direct line)."""
    from . import linecheck
    with Session(get_engine()) as s:
        l = _lead(s, lead_id)
        try:
            line = linecheck.set_pick(s, l, (body or {}).get("value") or None)
        except ValueError as e:
            raise HTTPException(400, str(e))
        return {"id": l.id, "campaign_id": l.campaign_id, "line": line}
