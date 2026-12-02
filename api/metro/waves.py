"""The REST between waves and the next wave (METRO_TASK P6 Part A item 4; METRO_PLAN Phase 6 "Cycles"; Oleh, 2 Dec 2026: "3
messages, then 60-90 days of quiet ... nothing new = no message").

A lead's CYCLE (`metro_leads.current_cycle`, `metro_touches.cycle`) is one contact round of the story: for a connected lead the
LinkedIn wave and, if it stayed quiet, the email wave after it; for anyone else the email wave alone. When every message of the cycle
has gone out (sent, or unconfirmed: maybe sent, never retried), the cycle is OVER and the lead RESTS for `rest_days` (a setting,
60-90, default 75) counted from the last message. A resting lead gets nothing. When the rest is over:
  * "re-read needed": the lead's company is read again (website scan + hooks) ONLY by Oleh's click "Prepare next wave" (a model
    call per company), never by itself;
  * after that re-read, "due for a new wave" when 2+ usable facts exist that no earlier message used (the ledger), else "nothing
    new, skipped" (never padded; a later Prepare may read it again after REREAD_AGAIN_DAYS);
  * at most MAX_WAVES_A_YEAR cycles in any 365 days ("the yearly limit").
Writing the new wave is the normal "Write chains" click: `chains.write_chain` calls `start_next_cycle` for a due lead.
A reply, an opt-out or a bounce stops the lead (`stopped_reason`): never again (the rest does not apply).
The state is computed from the touches; the only stored bits are in `metro_leads.wave_json` ({"reread_at", "reread_cycle",
"reread_new", "history": [{"cycle", "ended"}]}).
"""
from __future__ import annotations

import json
from datetime import date, timedelta

from sqlalchemy.orm import Session

from .db import MetroCampaign, MetroLead, MetroTouch, get_setting, utcnow

REST_DEFAULT, REST_MIN, REST_MAX = 75, 60, 90
MAX_WAVES_A_YEAR = 3
REREAD_AGAIN_DAYS = 30
GONE = ("sent", "unconfirmed")
# states in which the lead gets nothing now (chains.write_chain does not write it; chain_status shows "resting")
REST_STATES = ("resting", "reread_needed", "nothing_new", "year_limit")


def rest_days(s: Session) -> int:
    try:
        v = int(get_setting(s, "rest_days", REST_DEFAULT))
    except (TypeError, ValueError):
        v = REST_DEFAULT
    return max(REST_MIN, min(REST_MAX, v))


def info(lead: MetroLead) -> dict:
    try:
        d = json.loads(lead.wave_json) if lead.wave_json else {}
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}


def _kday(dt) -> str:
    from .gate import today
    return today(dt)


def _plus(iso: str, days: int) -> str:
    return (date.fromisoformat(iso) + timedelta(days=days)).isoformat()


def fmt(iso: str | None) -> str:
    """'4 Feb 2027'"""
    if not iso:
        return ""
    d = date.fromisoformat(iso[:10])
    return f"{d.day} {d.strftime('%b')} {d.year}"


def cycle_ended(s: Session, lead: MetroLead, touches: list[MetroTouch] | None = None) -> str | None:
    """The Kyiv day the lead's current cycle ended (its last message went out), or None while it is not over."""
    ts = touches if touches is not None else s.query(MetroTouch).filter(MetroTouch.lead_id == lead.id, MetroTouch.cycle == lead.current_cycle).all()
    live = [t for t in ts if t.status != "cancelled"]
    if not live or any(t.status not in GONE or not t.sent_at for t in live):
        return None
    notes = json.loads(lead.chain_json or "{}") if lead.chain_json else {}
    p = notes.get("plan") or {}
    if p.get("email_part") is False and not p.get("email_blocked"):
        from .emailfinder import email_sendable
        if email_sendable(lead):                 # an email arrived after the LinkedIn wave: the email wave can still be added
            return None
    return _kday(max(t.sent_at for t in live))


def cycle_starts(s: Session, lead: MetroLead) -> dict[int, str]:
    """{cycle: the Kyiv day its first message went out} for every cycle of the lead that sent something."""
    out: dict[int, str] = {}
    for t in s.query(MetroTouch).filter(MetroTouch.lead_id == lead.id, MetroTouch.status.in_(GONE), MetroTouch.sent_at.isnot(None)).all():
        d = _kday(t.sent_at)
        if t.cycle not in out or d < out[t.cycle]:
            out[t.cycle] = d
    return out


def new_facts(s: Session, lead: MetroLead) -> int:
    """Usable facts no earlier message used (the ledger): what a new wave could be written from."""
    from . import chains, hooks as hk
    camp = s.get(MetroCampaign, lead.campaign_id) if lead.campaign_id else None
    seg = hk.segment_of(camp) if camp else "agency"
    return len(chains.usable_facts(chains.available_hooks(s, lead, seg)))


def cycle_state(s: Session, lead: MetroLead, touches: list[MetroTouch] | None = None, today: str | None = None) -> dict:
    """{"state": none | in_wave | resting | reread_needed | nothing_new | year_limit | due | stopped, "label", ...}."""
    if lead.stopped_reason:
        return {"state": "stopped", "label": "stopped: " + lead.stopped_reason}
    ts = touches if touches is not None else s.query(MetroTouch).filter(MetroTouch.lead_id == lead.id, MetroTouch.cycle == lead.current_cycle,
                                                                         MetroTouch.status != "cancelled").all()
    if not ts:
        return {"state": "none", "label": "no wave written"}
    ended = cycle_ended(s, lead, ts)
    if ended is None:
        return {"state": "in_wave", "label": f"wave {lead.current_cycle} in progress"}
    from .gate import today as kyiv_today
    today = today or kyiv_today()
    cyc = lead.current_cycle or 1
    rest = rest_days(s)
    until = _plus(ended, rest)
    base = {"cycle": cyc, "ended": ended, "rest_until": until, "rest_days": rest}
    if today < until:
        return {**base, "state": "resting", "label": f"resting until {fmt(until)} (wave {cyc} ended {fmt(ended)})"}
    starts = cycle_starts(s, lead)
    year_ago = _plus(today, -365)
    recent = sorted(d for d in starts.values() if d > year_ago)
    if len(recent) >= MAX_WAVES_A_YEAR:
        nxt = _plus(recent[0], 365)
        return {**base, "state": "year_limit", "next_possible": nxt,
                "label": f"{MAX_WAVES_A_YEAR} waves in a year: the next one no earlier than {fmt(nxt)}"}
    w = info(lead)
    rr = str(w.get("reread_at") or "")[:10]
    if not rr or w.get("reread_cycle") != cyc or rr < until:
        return {**base, "state": "reread_needed", "label": f"rest over ({fmt(until)}): Prepare next wave re-reads it"}
    n = new_facts(s, lead)
    if n >= 2:
        return {**base, "state": "due", "new_facts": n, "reread_at": rr,
                "label": f"due for wave {cyc + 1}: {n} new facts (re-read {fmt(rr)}); Write chains writes it"}
    again = _plus(rr, REREAD_AGAIN_DAYS)
    if today >= again:
        return {**base, "state": "reread_needed", "new_facts": n, "reread_at": rr,
                "label": f"nothing new at the last re-read ({fmt(rr)}): Prepare next wave reads it again"}
    return {**base, "state": "nothing_new", "new_facts": n, "reread_at": rr, "again": again,
            "label": f"nothing new, skipped (re-read {fmt(rr)}: {n} new {'fact' if n == 1 else 'facts'}; looks again from {fmt(again)})"}


def mark_reread(lead: MetroLead, new: int | None = None) -> None:
    """After "Prepare next wave" read the lead's company again (website + hooks)."""
    w = info(lead)
    w.update(reread_at=utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"), reread_cycle=lead.current_cycle or 1)
    if new is not None:
        w["reread_new"] = new
    lead.wave_json = json.dumps(w, ensure_ascii=False)


def start_next_cycle(s: Session, lead: MetroLead) -> int:
    """A due lead's next wave: a new cycle (the old one's messages and their ledger stay as they are). Returns the new cycle."""
    w = info(lead)
    ended = cycle_ended(s, lead)
    w.setdefault("history", []).append({"cycle": lead.current_cycle or 1, "ended": ended})
    lead.wave_json = json.dumps(w, ensure_ascii=False)
    lead.current_cycle = (lead.current_cycle or 1) + 1
    lead.chain_approved_at = None
    lead.chain_written_at = None
    lead.chain_json = None
    lead.chain_track = None
    s.flush()
    return lead.current_cycle


def campaign_waves(s: Session, cid: int, *, shortlisted_only: bool = True) -> dict:
    """The Chains station's "Waves" box: who is due, who needs a re-read, who rests (and until when), who has nothing new."""
    from . import scoring as sc
    if shortlisted_only:
        th = float(get_setting(s, "shortlist_min_fit", 50))
        leads = [l for l in s.query(MetroLead).filter(MetroLead.campaign_id == cid, MetroLead.status == "new").all() if sc.shortlist_filter(l, th)]
    else:
        leads = s.query(MetroLead).filter(MetroLead.campaign_id == cid, MetroLead.status == "new").all()
    groups: dict[str, list[dict]] = {k: [] for k in ("due", "reread_needed", "resting", "nothing_new", "year_limit")}
    for l in leads:
        if l.chain_written_at is None and not (l.current_cycle or 1) > 1:
            continue
        st = cycle_state(s, l)
        if st["state"] in groups:
            groups[st["state"]].append({"id": l.id, "full_name": l.full_name, "company_name": l.company_name, "label": st["label"],
                                        "rest_until": st.get("rest_until"), "new_facts": st.get("new_facts"), "cycle": st.get("cycle")})
    groups["resting"].sort(key=lambda x: x.get("rest_until") or "")
    return {"counts": {k: len(v) for k, v in groups.items()}, **groups, "rest_days": rest_days(s), "max_a_year": MAX_WAVES_A_YEAR,
            "next_rest_end": groups["resting"][0]["rest_until"] if groups["resting"] else None}
