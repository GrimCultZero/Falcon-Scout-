"""P4b routes (METRO_TASK.md, 30 Nov 2026): failed website scans and "Retry website scan" (METRO_PLAN 23). Included into the
/metro router by router.py. Nothing here sends a message.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from . import rescan
from .db import MetroCampaign, get_engine

p4b = APIRouter()


class RetryIn(BaseModel):
    lead_ids: list[int] | None = None       # ticked rows; None = every failed site of the campaign


@p4b.get("/campaigns/{cid}/scan-failed")
def scan_failed(cid: int):
    """For the Enrich card: how many sites of this campaign did not answer (and how many browser readings are waiting)."""
    with Session(get_engine()) as s:
        if s.get(MetroCampaign, cid) is None:
            raise HTTPException(404, "no such campaign")
        return {**rescan.summary(s, cid), "running": bool(rescan.RetryRun.state.get("running"))}


@p4b.post("/campaigns/{cid}/retry-scan")
def retry_scan(cid: int, body: RetryIn | None = None):
    """"Retry website scan (N)": a browser-like user agent and a longer timeout; still blocked = the browser reading is queued."""
    return rescan.start_retry_run(cid, (body.lead_ids if body else None))
