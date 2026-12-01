"""P5 Part B routes: the LinkedIn Wizard (/metro/li/*). The page launches (one step, one confirm); the extension takes the launch
(`/li/next`) and reports item by item (`/li/report`). See api/metro/liwizard.py."""
from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from . import gate, liwizard as lw
from .db import MetroCampaign, MetroLiBatch, MetroLiCampaign, MetroSender, get_engine

p5b = APIRouter()


class LiCampaignIn(BaseModel):
    campaign_id: int
    sender_id: int | None = None
    name: str | None = None


class LiCampaignPatch(BaseModel):
    sender_id: int | None = None
    status: str | None = None
    name: str | None = None


class LaunchIn(BaseModel):
    step: str                     # "L1" | "L2" | "L3"
    mode: str = "dry"             # dry | send
    confirm: bool = False


class AccountIn(BaseModel):
    week_mode: str | None = None
    clear_week: bool = False
    caps: dict | None = None


def _batch_view(b: MetroLiBatch) -> dict:
    items = json.loads(b.items_json or "[]")
    rep = json.loads(b.report_json or "{}")
    return {"id": b.id, "mode": b.mode, "step": f"L{b.step}" if b.step else None, "status": b.status, "note": rep.get("note"),
            "run_status": rep.get("status"), "pause": rep.get("pauseReason"), "stop_reason": rep.get("stopReason"),
            "items": [{k: it.get(k) for k in ("id", "lead_id", "name", "status", "detail")} for it in items],
            "created_at": b.created_at.isoformat() if b.created_at else None}


def _card(s: Session, lc: MetroLiCampaign) -> dict:
    rows = lw.campaign_rows(s, lc)
    camp = s.get(MetroCampaign, lc.campaign_id)
    m = s.get(MetroSender, lc.sender_id) if lc.sender_id else None
    open_b = lw._open_batch(s, lc_id=lc.id)
    return {"id": lc.id, "name": lc.name, "campaign": camp.name if camp else None, "line": camp.type if camp else None, "status": lc.status,
            "sender_id": lc.sender_id, "account": m.label if m else None, "leads": len(lw.lead_ids_of(lc)),
            "sent": sum(1 for r in rows if r["status"] == "sent"), "due": {k: sum(1 for r in rows if r["label"] == k and r["status"] == "due")
                                                                           for k in ("L1", "L2", "L3")},
            "first_launch": not lw.ever_sent(s, lc), "open_batch": _batch_view(open_b) if open_b else None}


@p5b.get("/li/approved/{campaign_id}")
def li_approved(campaign_id: int):
    with Session(get_engine()) as s:
        leads = lw.approved_connected(s, campaign_id)
        return {"approved": len(leads), "lead_ids": [l.id for l in leads]}


@p5b.get("/li/campaigns")
def li_campaigns():
    with Session(get_engine()) as s:
        return {"campaigns": [_card(s, lc) for lc in s.query(MetroLiCampaign).order_by(MetroLiCampaign.id.desc()).all()],
                "accounts": lw.accounts_view(s)}


@p5b.post("/li/campaigns")
def li_campaign_create(body: LiCampaignIn):
    with Session(get_engine()) as s:
        camp = s.get(MetroCampaign, body.campaign_id)
        if camp is None:
            raise HTTPException(404, "no such campaign")
        leads = lw.approved_connected(s, camp.id)
        if not leads:
            raise HTTPException(400, "no approved chain of a CONNECTED lead that is not already in a LinkedIn campaign")
        sid = body.sender_id
        if sid is None:
            ms = s.query(MetroSender).filter(MetroSender.kind == "linkedin", MetroSender.role == "messenger", MetroSender.active.is_(True)).all()
            sid = ms[0].id if len(ms) == 1 else None
        n = s.query(MetroLiCampaign).filter(MetroLiCampaign.campaign_id == camp.id).count()
        lc = MetroLiCampaign(campaign_id=camp.id, name=body.name or f"{camp.name} · LinkedIn {n + 1}", sender_id=sid,
                             lead_ids_json=json.dumps([l.id for l in leads]))
        s.add(lc)
        s.commit()
        return _card(s, lc)


@p5b.patch("/li/campaigns/{lid}")
def li_campaign_patch(lid: int, body: LiCampaignPatch):
    with Session(get_engine()) as s:
        lc = s.get(MetroLiCampaign, lid)
        if lc is None:
            raise HTTPException(404, "no such LinkedIn campaign")
        if body.sender_id is not None:
            m = s.get(MetroSender, body.sender_id)
            if m is None or m.kind != "linkedin":
                raise HTTPException(400, "no such LinkedIn account")
            lc.sender_id = m.id
        if body.status in ("active", "archived"):
            lc.status = body.status
        if body.name:
            lc.name = body.name.strip()[:120]
        s.commit()
        return _card(s, lc)


@p5b.get("/li/campaigns/{lid}")
def li_campaign(lid: int):
    with Session(get_engine()) as s:
        lc = s.get(MetroLiCampaign, lid)
        if lc is None:
            raise HTTPException(404, "no such LinkedIn campaign")
        return {"campaign": _card(s, lc), "rows": lw.campaign_rows(s, lc),
                "batches": [_batch_view(b) for b in s.query(MetroLiBatch).filter(MetroLiBatch.li_campaign_id == lc.id)
                            .order_by(MetroLiBatch.id.desc()).limit(10).all()]}


@p5b.post("/li/campaigns/{lid}/launch")
def li_launch(lid: int, body: LaunchIn):
    with Session(get_engine()) as s:
        try:
            b = lw.launch(s, lid, step_label=body.step, mode=body.mode, confirm=body.confirm)
        except LookupError as e:
            raise HTTPException(404, str(e))
        except lw.Refused as e:
            return {"started": False, "reason": str(e)}
        return {"started": True, "batch": _batch_view(b)}


@p5b.post("/li/campaigns/{lid}/reply-check")
def li_reply_check(lid: int):
    with Session(get_engine()) as s:
        try:
            b = lw.reply_check(s, lid)
        except LookupError as e:
            raise HTTPException(404, str(e))
        except lw.Refused as e:
            return {"started": False, "reason": str(e)}
        return {"started": True, "batch": _batch_view(b)}


@p5b.post("/li/batches/{bid}/stop")
def li_batch_stop(bid: int):
    with Session(get_engine()) as s:
        try:
            return _batch_view(lw.cancel(s, bid))
        except LookupError as e:
            raise HTTPException(404, str(e))


@p5b.get("/li/next")
def li_next(sender_id: int = Query(...)):
    """For the extension: the launch waiting for this account (one at a time), or why there is none."""
    with Session(get_engine()) as s:
        return lw.next_batch(s, sender_id)


@p5b.post("/li/report")
def li_report(payload: dict, sender_id: int = Query(...)):
    with Session(get_engine()) as s:
        try:
            return lw.report(s, sender_id, payload)
        except LookupError as e:
            raise HTTPException(404, str(e))


@p5b.get("/li/accounts")
def li_accounts():
    with Session(get_engine()) as s:
        return {"accounts": lw.accounts_view(s), "global_week_mode": gate.week_mode(s)}


@p5b.patch("/li/accounts/{sid}")
def li_account_patch(sid: int, body: AccountIn):
    with Session(get_engine()) as s:
        try:
            lw.set_account(s, sid, week_mode=body.week_mode, caps=body.caps, clear_week=body.clear_week)
        except LookupError as e:
            raise HTTPException(404, str(e))
        except ValueError as e:
            raise HTTPException(400, str(e))
        return {"accounts": lw.accounts_view(s)}
