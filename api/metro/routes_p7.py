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


# ───────────────────────── Part B: the pre-campaign spam test ─────────────────────────

def _spam():
    from .mail import spamtest
    return spamtest


@p7.get("/mail/spam-check-addresses")
def spam_check_addresses():
    sp = _spam()
    with Session(get_engine()) as s:
        return {"addresses": sp.check_addresses(s),
                "check_mailboxes": [{"id": m.id, "address": sp.mailboxes.config(m).get("address"), "gmail": sp.is_gmail(sp.mailboxes.config(m)),
                                     "has_password": bool(sp.mailboxes.password(m.id))} for m in sp.check_mailboxes(s)]}


@p7.put("/mail/spam-check-addresses")
def spam_check_addresses_set(body: dict):
    sp = _spam()
    with Session(get_engine()) as s:
        try:
            return {"addresses": sp.set_check_addresses(s, (body or {}).get("addresses"))}
        except sp.TestError as e:
            raise HTTPException(400, str(e))


@p7.get("/mail/campaigns/{mid}/spam-test")
def spam_test_state(mid: int):
    """The campaign's spam test: the gate (may it send?), the newest test, the E1s Oleh can pick, the check addresses."""
    from .db import MetroMailCampaign
    sp = _spam()
    with Session(get_engine()) as s:
        mc = s.get(MetroMailCampaign, mid)
        if mc is None:
            raise HTTPException(404, "no such email campaign")
        g = sp.gate(s, mc)
        boxes = {sp.mailboxes.config(m).get("address", "").lower() for m in sp.check_mailboxes(s)}
        return {"gate": {"ok": g["ok"], "reason": g["reason"]}, "test": g["test"], "e1s": sp.e1_choices(s, mc),
                "check_addresses": sp.check_addresses(s), "readable": sorted(boxes & set(sp.check_addresses(s))),
                "valid_days": sp.VALID_DAYS, "not_arrived_minutes": sp.NOT_ARRIVED_MINUTES}


@p7.post("/mail/campaigns/{mid}/spam-test")
def spam_test_start(mid: int, body: dict):
    """Send the test E1 (one approved chain: `touch_id`, else the first) to the check addresses. Needs `confirm: true`."""
    sp = _spam()
    if not (body or {}).get("confirm"):
        raise HTTPException(400, "the spam test sends a real email to your check addresses: it needs a confirm")
    try:
        return sp.start(mid, (body or {}).get("touch_id"))
    except LookupError as e:
        raise HTTPException(404, str(e))
    except sp.TestError as e:
        raise HTTPException(400, str(e))


def _spam_do(fn, tid: int, *a):
    sp = _spam()
    with Session(get_engine()) as s:
        try:
            st = fn(s, tid, *a)
        except LookupError as e:
            raise HTTPException(404, str(e))
        except sp.TestError as e:
            raise HTTPException(400, str(e))
        return sp.view(st)


@p7.post("/mail/spam-tests/{tid}/landed")
def spam_test_landed(tid: int, body: dict):
    """Oleh's word for one check inbox: `address`, `folder` inbox | promotions | spam | not_arrived."""
    return _spam_do(_spam().report, tid, (body or {}).get("address"), (body or {}).get("folder"))


@p7.post("/mail/spam-tests/{tid}/read")
def spam_test_read(tid: int):
    """Read the check mailboxes over IMAP (by Message-ID): folder and SPF / DKIM / DMARC."""
    return _spam_do(_spam().read_mailbox, tid)


@p7.post("/mail/spam-tests/{tid}/confirm")
def spam_test_confirm(tid: int):
    """Promotions: Oleh confirms and may start (valid 7 days)."""
    return _spam_do(_spam().confirm, tid)


# ───────────────────────── Part C: the mini-audit draft ─────────────────────────

def _audit_of(s: Session, aid: int):
    from .db import MetroAudit
    a = s.get(MetroAudit, aid)
    if a is None:
        raise HTTPException(404, "no such mini-audit")
    return a


@p7.get("/leads/{lead_id}/audit")
def audit_get(lead_id: int):
    """The lead's mini-audit draft if there is one; `direct` says whether the button applies (Direct line only)."""
    from . import audit
    with Session(get_engine()) as s:
        l = _lead(s, lead_id)
        a = audit.get(s, l)
        return {"direct": audit.is_direct(s, l), "reason": None if audit.is_direct(s, l) else audit.NOT_DIRECT,
                "audit": audit.view(s, a) if a else None}


@p7.post("/leads/{lead_id}/audit")
def audit_open(lead_id: int):
    """"Mini-audit draft": the stored draft, made from the stored data the first time (rule-based; no model, no scraping)."""
    from . import audit
    with Session(get_engine()) as s:
        l = _lead(s, lead_id)
        try:
            a = audit.open_for(s, l)
        except audit.AuditError as e:
            raise HTTPException(400, str(e))
        return audit.view(s, a)


@p7.get("/leads/{lead_id}/audit/cases")
def audit_cases(lead_id: int):
    from . import audit
    with Session(get_engine()) as s:
        return {"cases": audit.cases(s, _lead(s, lead_id))}


@p7.patch("/audits/{aid}")
def audit_update(aid: int, body: dict):
    from . import audit
    with Session(get_engine()) as s:
        a = _audit_of(s, aid)
        try:
            audit.update(s, a, body)
        except audit.AuditError as e:
            raise HTTPException(400, str(e))
        return audit.view(s, a)


@p7.post("/audits/{aid}/redraw")
def audit_redraw(aid: int):
    """Metro's lines again from the stored data; every hand edit kept."""
    from . import audit
    with Session(get_engine()) as s:
        a = _audit_of(s, aid)
        audit.redraw(s, a)
        return audit.view(s, a)


@p7.get("/audits/{aid}/text")
def audit_text(aid: int):
    from . import audit
    with Session(get_engine()) as s:
        return {"text": audit.to_text(s, _audit_of(s, aid))}


@p7.get("/audits/{aid}/print")
def audit_print(aid: int):
    """The print / PDF view (IT Force colors, no red): the browser's Print saves it as a PDF."""
    from fastapi.responses import HTMLResponse
    from . import audit
    with Session(get_engine()) as s:
        return HTMLResponse(audit.print_html(s, _audit_of(s, aid)))
