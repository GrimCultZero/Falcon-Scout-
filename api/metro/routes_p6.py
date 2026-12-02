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
