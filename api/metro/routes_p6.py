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
