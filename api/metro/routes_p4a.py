"""P4a routes (METRO_TASK.md, 28 Nov 2026): Hunter as the second email finder, Linked Helper's webhook and the people it sent who
are in no campaign. Included into the /metro router by router.py. Nothing here sends a message.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel
from sqlalchemy.orm import Session

from . import hunter, lhwebhook
from .db import MetroCampaign, get_engine

p4a = APIRouter()


def _campaign(s: Session, cid: int) -> MetroCampaign:
    c = s.get(MetroCampaign, cid)
    if c is None:
        raise HTTPException(404, "no such campaign")
    return c


# ───────────────────────── Hunter ─────────────────────────

class HunterIn(BaseModel):
    lead_ids: list[int] | None = None        # ticked rows (still shortlisted only: Oleh's #21); None = the campaign's shortlist


@p4a.get("/campaigns/{cid}/hunter/plan")
def hunter_plan(cid: int, lead_ids: str | None = None):
    """What "Find work emails (Hunter)" would do: companies, people, the most credits it may spend, and the credits left this
    month (Hunter's free /v2/account; cached a minute). No key = says so."""
    ids = [int(x) for x in lead_ids.split(",") if x.strip().isdigit()] if lead_ids else None
    with Session(get_engine()) as s:
        p = hunter.plan(s, _campaign(s, cid), ids)
    acc = hunter.account() if hunter.has_key() else {"ok": False, "key": False, "error": f"no Hunter API key ({hunter.KEY_NAME} in .env)"}
    return {"key": hunter.has_key(), "companies": p["n_companies"], "people": p["n_people"], "max_credits": p["max_credits"],
            "skipped": p["skipped"], "account": acc, "running": bool(hunter.HunterRun.state.get("running")),
            "list": [{"name": c["name"], "domain": c["domain"], "people": len(c["people"])} for c in p["companies"][:50]]}


@p4a.get("/hunter/account")
def hunter_account():
    """Settings: is there a key, and the credits left this month (numbers and the plan only; never the key or the account's email)."""
    if not hunter.has_key():
        return {"key": False, "account": {"ok": False, "key": False, "error": f"no Hunter API key ({hunter.KEY_NAME} in .env)"}}
    return {"key": True, "account": hunter.account()}


@p4a.post("/campaigns/{cid}/hunter")
def hunter_run(cid: int, body: HunterIn | None = None):
    with Session(get_engine()) as s:
        _campaign(s, cid)
    return hunter.start_run(cid, (body.lead_ids if body else None))


# ───────────────────────── Linked Helper's webhook ─────────────────────────

@p4a.post("/lh-webhook/{secret}")
async def lh_webhook(secret: str, request: Request):
    """Linked Helper's "Send person to webhook". A wrong secret is a plain 404 (nothing is logged for it)."""
    if not lhwebhook.secret_ok(secret):
        raise HTTPException(404, "Not Found")
    raw = await request.body()
    if len(raw) > lhwebhook.MAX_BODY:
        raise HTTPException(413, "body too large")
    ctype = request.headers.get("content-type")

    def work():
        with Session(get_engine()) as s:
            return lhwebhook.receive(s, raw, ctype)
    return await run_in_threadpool(work)


@p4a.get("/lh-connection")
def lh_connection():
    """Settings > Linked Helper connection: the URL to paste (the secret is made and written to .env on first use), the last call,
    calls today, the samples kept, and how many people wait under Import."""
    with Session(get_engine()) as s:
        return lhwebhook.info(s)


@p4a.post("/lh-connection/test")
def lh_connection_test():
    """Post a fake person to our own webhook URL, over HTTP, the way Linked Helper would. Nothing is stored but the call count."""
    r = lhwebhook.self_test()
    with Session(get_engine()) as s:
        return {**r, "info": lhwebhook.info(s)}


class PendingIn(BaseModel):
    ids: list[int]
    campaign_id: int | None = None


@p4a.get("/lh-pending")
def lh_pending():
    with Session(get_engine()) as s:
        return lhwebhook.pending_list(s)


@p4a.post("/lh-pending/add")
def lh_pending_add(body: PendingIn):
    if not body.campaign_id:
        raise HTTPException(400, "which campaign? (campaign_id)")
    with Session(get_engine()) as s:
        c = _campaign(s, body.campaign_id)
        try:
            return lhwebhook.add_pending(s, c, body.ids)
        except ValueError as e:
            raise HTTPException(400, str(e))


@p4a.post("/lh-pending/dismiss")
def lh_pending_dismiss(body: PendingIn):
    with Session(get_engine()) as s:
        return {"dismissed": lhwebhook.dismiss_pending(s, body.ids)}
