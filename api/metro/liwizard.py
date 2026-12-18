"""P5 Part B: the LinkedIn Wizard (METRO_TASK P5 Part B; METRO_PLAN Phase 5, decision 26).

Linked Helper stays for connect campaigns and Data Enrichment. The LinkedIn Wizard sends the personalised LinkedIn wave (L1-L3, P4b)
to CONNECTED leads only, through Metro's own extension (metro-linkedin/, DevScout's li-sender engine copied with its tests). The
backend decides WHAT may go (this file); the extension decides, on the page, whether it may go NOW (any earlier message in the
thread, not 1st degree, the employer does not match, anything unreadable = nothing is sent) and reports back.

  * One launch = ONE step (L1, L2 or L3) of one campaign, one confirmation. The FIRST real launch of a campaign sends to ONE lead,
    so one message can be watched. Dry run = the extension reads Messages and says what it would send; nothing is sent.
  * Caps per messenger account (config "li_caps"; DevScout's hard maxima): 20 messages a day, 60 a week, 3 an hour, 9-18 on
    weekdays in the account's time zone. Counted from metro_send_log (channel linkedin), never from a separate counter.
  * A crash mid-send = UNCONFIRMED (the engine never retries it; the backend never hands that touch out again).
  * Week mode per account (gate.account_week_mode): in a Linked Helper week no batch is handed to that account.
  * Reply check through the Messages page by name (0 profile visits, its own conversation cap). A reply stops every channel of the
    company (mail.sweep.record_inbound -> accounts.stop_company) and vice versa (the email side records its replies the same way).
"""
from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from . import gate
from .db import (MetroCompany, MetroLead, MetroLiBatch, MetroLiCampaign, MetroReply, MetroSendLog, MetroSender, MetroTouch, utcnow)
from .suppression import is_suppressed
from .holidays import lead_is_canadian
from .writing import add_working_days

DEFAULT_CAPS = {"msg_day": 20, "msg_week": 60, "msg_hour": 3, "hour_start": 9, "hour_end": 18, "tz": "Europe/Kyiv"}
HARD_MAX = {"msg_day": 25, "msg_week": 80, "msg_hour": 15}         # DevScout li-limits.js HARD_MAX; no setting goes past them
SEND_BATCH_MAX = 25
STALE_HOURS = 3                                                    # a taken batch with no report for this long is closed


def _cfg(m: MetroSender) -> dict:
    try:
        return json.loads(m.config_json) if m.config_json else {}
    except ValueError:
        return {}


def _put_cfg(m: MetroSender, **kw) -> None:
    c = _cfg(m)
    c.update(kw)
    m.config_json = json.dumps(c, ensure_ascii=False)


def caps_of(m: MetroSender) -> dict:
    raw = _cfg(m).get("li_caps") or {}
    out = dict(DEFAULT_CAPS)
    for k in ("msg_day", "msg_week", "msg_hour"):
        try:
            out[k] = max(1, min(HARD_MAX[k], int(raw.get(k, out[k]))))
        except (TypeError, ValueError):
            pass
    try:
        out["hour_start"] = max(0, min(23, int(raw.get("hour_start", out["hour_start"]))))
        out["hour_end"] = max(out["hour_start"] + 1, min(24, int(raw.get("hour_end", out["hour_end"]))))
    except (TypeError, ValueError):
        pass
    tz = raw.get("tz") or out["tz"]
    try:
        ZoneInfo(tz)
        out["tz"] = tz
    except Exception:                                              # noqa: BLE001 - an unknown zone keeps Kyiv
        pass
    return out


def local(now: datetime, tz: str) -> datetime:
    return now.replace(tzinfo=ZoneInfo("UTC")).astimezone(ZoneInfo(tz))


def within_hours(now: datetime, caps: dict) -> bool:
    t = local(now, caps["tz"])
    return t.weekday() < 5 and caps["hour_start"] <= t.hour < caps["hour_end"]


def counters(s: Session, m: MetroSender, now: datetime | None = None) -> dict:
    """Messages sent (or maybe sent) by this account: today, this ISO week, the last hour (account's local time)."""
    now = now or utcnow()
    caps = caps_of(m)
    t = local(now, caps["tz"])
    rows = s.query(MetroSendLog.attempted_at).filter(MetroSendLog.sender_id == m.id, MetroSendLog.channel == "linkedin",
                                                     MetroSendLog.outcome.in_(("sent", "unconfirmed", "pending"))).all()
    day = week = hour = 0
    for (at,) in rows:
        if at is None:
            continue
        lt = local(at, caps["tz"])
        if lt.date() == t.date():
            day += 1
        if lt.isocalendar()[:2] == t.isocalendar()[:2]:
            week += 1
        if now - at <= timedelta(hours=1):
            hour += 1
    st = _cfg(m).get("li_state") or {}
    return {"msgs_today": day, "msgs_week": week, "msgs_hour": hour, "caps": caps,
            "left_today": max(0, min(caps["msg_day"] - day, caps["msg_week"] - week)), "within_hours": within_hours(now, caps),
            "week_mode": gate.account_week_mode(s, m), "convos_today": (st.get("counters") or {}).get("convos"),
            "engine_visits_today": st.get("visits"), "tally": st.get("tally"), "reported_at": st.get("at")}


# ───────────────────────── rows ─────────────────────────

PUBLIC_ID = __import__("re").compile(r"^[A-Za-z0-9%_\-]{3,100}$")


def public_profile_url(lead: MetroLead) -> str | None:
    """The public profile URL the engine needs (linkedin.com/in/...). Linked Helper exports often store a Sales Navigator link as
    the profile URL; their row keeps the public id (`public_id`, `public_id_2`), found on the copy on 1 Dec: 19 of 19 connected leads."""
    u = str(lead.profile_url or "")
    m = __import__("re").search(r"linkedin\.com/in/([^/?#\s]+)", u)
    if m:
        return f"https://www.linkedin.com/in/{m.group(1)}/"
    try:
        raw = json.loads(lead.raw_json) if lead.raw_json else {}
    except ValueError:
        raw = {}
    for src in (raw.get("row") or {}, raw.get("mapped") or {}):
        for k in ("public_id", "public_id_2", "public_profile_url", "public_url"):
            v = str(src.get(k) or "").strip()
            mm = __import__("re").search(r"linkedin\.com/in/([^/?#\s]+)", v)
            if mm:
                return f"https://www.linkedin.com/in/{mm.group(1)}/"
            if v and PUBLIC_ID.match(v):
                return f"https://www.linkedin.com/in/{v}/"
    return None


def _steps(lead: MetroLead) -> dict[int, dict]:
    try:
        notes = json.loads(lead.chain_json) if lead.chain_json else {}
    except ValueError:
        notes = {}
    return {int(x["step"]): x for x in (notes.get("plan") or {}).get("steps", []) if "step" in x}


def li_key(t: MetroTouch) -> str:
    return f"linkedin:{t.lead_id}:{t.cycle}:{t.step}"


def _replied(s: Session, lead: MetroLead) -> bool:
    ids = [lead.id] if not lead.company_id else [x for (x,) in s.query(MetroLead.id).filter(MetroLead.company_id == lead.company_id).all()]
    return s.query(MetroReply.id).filter(MetroReply.lead_id.in_(ids), MetroReply.kind.in_(("reply", "opt_out", "hand_contact"))).first() is not None


def _kyiv_day(dt: datetime | None) -> str | None:
    return gate.today(dt) if dt else None


def lead_rows(s: Session, lead: MetroLead, today: str, last_detail: dict[int, str] | None = None) -> list[dict]:
    steps = _steps(lead)
    company = s.get(MetroCompany, lead.company_id) if lead.company_id else None
    ca = lead_is_canadian(lead, company)        # P10 Part B 1: holidays (Canada Day too for a Canadian lead)
    lis = s.query(MetroTouch).filter(MetroTouch.lead_id == lead.id, MetroTouch.cycle == lead.current_cycle,
                                     MetroTouch.channel == "linkedin").order_by(MetroTouch.step).all()
    hits = [h for h in is_suppressed(s, member_id=lead.member_id, profile_url=lead.profile_url, domain=company.domain if company else None,
                                     company=company.name if company else lead.company_name) if (h.get("strength") or "hard") == "hard"]
    block = (f"stopped: {lead.stopped_reason}" if lead.stopped_reason else
             f"not usable ({lead.status})" if lead.status != "new" else
             "held (a colleague is the company's contact)" if lead.account_role == "held" else
             "not connected on LinkedIn (Linked Helper sends the invite; the wizard writes only to connections)" if lead.invite_status != "connected" else
             "no public profile URL (linkedin.com/in/...; a Sales Navigator link alone is not enough)" if not public_profile_url(lead) else
             "the company replied (every channel stops)" if _replied(s, lead) else
             f"suppressed ({hits[0]['kind']}: {hits[0].get('reason') or 'never contact'})" if hits else None)
    out, prev, l1_day = [], None, None
    for t in lis:
        st = steps.get(t.step) or {}
        row = {"touch_id": t.id, "lead_id": lead.id, "step": t.step, "label": f"L{len(out) + 1}", "job": st.get("job"), "status": "blocked",
               "reason": "", "due": None, "sent_at": t.sent_at.isoformat() if t.sent_at else None, "text": t.body or ""}
        if t.status == "sent":
            row.update(status="sent", reason="sent" + (" (marked by hand: Linked Helper)" if (t.thread_ref or "").startswith("marked") else ""))
            if out == [] or l1_day is None:
                l1_day = l1_day or _kyiv_day(t.sent_at)
        elif t.status in ("unconfirmed", "sending"):
            row.update(status="unconfirmed", reason="unconfirmed: the browser stopped mid-send; never retried (check the thread by hand)")
        elif t.status == "cancelled":
            row.update(reason="cancelled (a reply or an opt-out stopped the company)")
        elif block:
            row.update(reason=block)
        elif not (t.approved_at or t.send_anyway_at):
            row.update(reason="not approved (Approve, or Send anyway)")
        elif prev is not None:
            row.update(status="waiting", reason=f"waiting for {prev} to go first")
        else:
            wd = int(st.get("wd") if st.get("wd") is not None else st.get("day") or 0)
            if not out:
                due = add_working_days(today, 0, ca)
            else:
                base = l1_day or today
                due = add_working_days(base, wd, ca)
                last = max((x["sent_at"] for x in out if x["sent_at"]), default=None)
                if last:
                    due = max(due, add_working_days(_kyiv_day(datetime.fromisoformat(last)), 1, ca))
            row["due"] = due
            row.update(status="due" if due <= today else "not_due", reason="due now" if due <= today else f"due {due}")
            if last_detail and t.id in last_detail:
                row["last_check"] = last_detail[t.id]
        if row["status"] != "sent" and prev is None:
            prev = row["label"]
        out.append(row)
    return out


def lead_ids_of(lc: MetroLiCampaign) -> list[int]:
    try:
        return [int(x) for x in json.loads(lc.lead_ids_json or "[]")]
    except (ValueError, TypeError):
        return []


def last_details(s: Session, lc: MetroLiCampaign) -> dict[int, str]:
    """{touch_id: what the extension said last time} (HOLD_THREAD, LEFT_COMPANY, WOULD_SEND ...)."""
    out = {}
    for b in s.query(MetroLiBatch).filter(MetroLiBatch.li_campaign_id == lc.id, MetroLiBatch.mode != "replies").order_by(MetroLiBatch.id).all():
        for it in json.loads(b.items_json or "[]"):
            if it.get("touch_id") and it.get("status") not in (None, "PENDING"):
                out[int(it["touch_id"])] = f"{it['status']}: {it.get('detail') or ''}".strip()
    return out


def campaign_rows(s: Session, lc: MetroLiCampaign, today: str | None = None) -> list[dict]:
    today = today or gate.today()
    det = last_details(s, lc)
    out = []
    ids = lead_ids_of(lc)
    for lead in s.query(MetroLead).filter(MetroLead.id.in_(ids)).order_by(MetroLead.id).all() if ids else []:
        for r in lead_rows(s, lead, today, det):
            r.update(lead=lead.full_name, company=lead.company_name, profile_url=lead.profile_url)
            out.append(r)
    return out


def approved_connected(s: Session, campaign_id: int) -> list[MetroLead]:
    taken = set()
    for lc in s.query(MetroLiCampaign).filter(MetroLiCampaign.status == "active").all():
        taken |= set(lead_ids_of(lc))
    from .exports import _approved_leads
    out = []
    for l in _approved_leads(s, campaign_id):
        if l.invite_status != "connected" or l.id in taken:
            continue
        if s.query(MetroTouch.id).filter(MetroTouch.lead_id == l.id, MetroTouch.cycle == l.current_cycle, MetroTouch.channel == "linkedin",
                                         MetroTouch.status == "draft").first():
            out.append(l)
    return out


# ───────────────────────── launches ─────────────────────────

class Refused(Exception):
    pass


def _open_batch(s: Session, *, lc_id: int | None = None, sender_id: int | None = None) -> MetroLiBatch | None:
    q = s.query(MetroLiBatch).filter(MetroLiBatch.status.in_(("queued", "taken")))
    if lc_id is not None:
        q = q.filter(MetroLiBatch.li_campaign_id == lc_id)
    if sender_id is not None:
        q = q.filter(MetroLiBatch.sender_id == sender_id)
    return q.first()


def _messenger(s: Session, lc: MetroLiCampaign) -> MetroSender:
    m = s.get(MetroSender, lc.sender_id) if lc.sender_id else None
    if m is None or m.kind != "linkedin":
        raise Refused("choose the messenger account for this campaign first")
    if m.role != "messenger":
        raise Refused(f"{m.label} is a scraper account; only a messenger sends (Senders)")
    if not m.active:
        raise Refused(f"{m.label} is switched off")
    if gate.account_week_mode(s, m) != "metro":
        raise Refused(f"{m.label} is in a Linked Helper week: Metro sends no LinkedIn message from it this week")
    return m


def ever_sent(s: Session, lc: MetroLiCampaign) -> bool:
    ids = lead_ids_of(lc)
    return bool(ids) and s.query(MetroSendLog.id).filter(MetroSendLog.channel == "linkedin", MetroSendLog.lead_id.in_(ids),
                                                         MetroSendLog.outcome.in_(("sent", "unconfirmed", "pending"))).first() is not None


def launch(s: Session, lc_id: int, *, step_label: str, mode: str, confirm: bool, now: datetime | None = None) -> MetroLiBatch:
    """One step (L1 / L2 / L3) of one campaign, one confirmation. Returns the queued batch the extension will take."""
    now = now or utcnow()
    if mode not in ("send", "dry"):
        raise Refused("mode is send or dry")
    if mode == "send" and not confirm:
        raise Refused("a send needs a confirm")
    lc = s.get(MetroLiCampaign, lc_id)
    if lc is None:
        raise LookupError("no such LinkedIn campaign")
    m = _messenger(s, lc)
    if _open_batch(s, lc_id=lc.id) or _open_batch(s, sender_id=m.id):
        raise Refused("a launch or reply check is already waiting or running for this campaign or account (Stop it, or wait)")
    rows = [r for r in campaign_rows(s, lc) if r["label"] == step_label and r["status"] == "due"]
    if not rows:
        raise Refused(f"no {step_label} message is due")
    limit = SEND_BATCH_MAX
    note = ""
    if mode == "send":
        c = counters(s, m, now)
        limit = min(limit, c["left_today"])
        if limit <= 0:
            raise Refused(f"{m.label} has no message left today / this week (caps {c['caps']['msg_day']} a day, {c['caps']['msg_week']} a week)")
        if not ever_sent(s, lc):
            limit, note = 1, "first launch: ONE message, to be watched"
    items = []
    for r in rows[:limit]:
        lead = s.get(MetroLead, r["lead_id"])
        items.append({"id": str(r["touch_id"]), "touch_id": r["touch_id"], "lead_id": lead.id, "url": public_profile_url(lead),
                      "name": lead.full_name or "", "company": lead.company_name or "", "text": r["text"], "account": m.label,
                      "ours": our_steps(s, lead.id), "metro": True, "status": "PENDING", "detail": ""})
    b = MetroLiBatch(li_campaign_id=lc.id, sender_id=m.id, mode=mode, step=int(step_label[1:]) if step_label[1:].isdigit() else None,
                     status="queued", items_json=json.dumps(items, ensure_ascii=False), report_json=json.dumps({"note": note}) if note else None)
    s.add(b)
    s.commit()
    return b


REPLY_CHECK_MAX = 60


def our_steps(s: Session, lead_id: int) -> list[str]:
    """P11 (DevScout 9c2d85f): the texts of the LinkedIn steps Metro already sent to this person (any wave). The extension lets a
    chat that holds only these through (our own L1 never holds L2) and reads anything they wrote as a reply."""
    return [t.body for t in s.query(MetroTouch).filter(MetroTouch.lead_id == lead_id, MetroTouch.channel == "linkedin",
                                                      MetroTouch.status.in_(("sent", "unconfirmed"))).order_by(MetroTouch.id).all() if t.body]


def _full_name(lead: MetroLead) -> bool:
    return len([w for w in (lead.full_name or "").split() if len(w) > 1]) >= 2


def reply_check_items(s: Session, lc: MetroLiCampaign) -> list[dict]:
    """Who a reply check reads (Messages page by name, 0 profile visits), at most REPLY_CHECK_MAX:
    1. the LinkedIn campaign's people Metro already wrote to (as before);
    2. P11 Part A 3 (Michael, 18 Dec: he accepted and WROTE FIRST): the Metro campaign's people Metro has NOT written to on LinkedIn
       but who are connected or invited (connected first, then the most recent invite). A message from them counts as a reply
       (the extension says THEY_WROTE); the report marks the connection.
    Stopped, excluded and held people are never read."""
    out, seen = [], set()

    def add(lead: MetroLead):
        if lead is None or lead.id in seen or lead.stopped_reason or lead.status != "new" or not _full_name(lead):
            return
        seen.add(lead.id)
        out.append({"id": f"r{lead.id}", "lead_id": lead.id, "url": public_profile_url(lead) or "", "name": lead.full_name,
                    "company": lead.company_name or "", "status": "PENDING", "detail": ""})
    for lid in lead_ids_of(lc):
        if s.query(MetroTouch.id).filter(MetroTouch.lead_id == lid, MetroTouch.channel == "linkedin", MetroTouch.status == "sent").first():
            add(s.get(MetroLead, lid))
    wrote = {lid for (lid,) in s.query(MetroTouch.lead_id).filter(MetroTouch.channel == "linkedin", MetroTouch.status.in_(("sent", "unconfirmed"))).all()}
    rest = [l for l in s.query(MetroLead).filter(MetroLead.campaign_id == lc.campaign_id, MetroLead.invite_status.in_(("connected", "invited"))).all()
            if l.id not in wrote]
    rest.sort(key=lambda l: (l.invite_status != "connected", -(l.connected_at or l.invited_at or datetime(2000, 1, 1)).timestamp(), l.id))
    for l in rest:
        if len(out) >= REPLY_CHECK_MAX:
            break
        add(l)
    return out


def reply_check(s: Session, lc_id: int) -> MetroLiBatch:
    lc = s.get(MetroLiCampaign, lc_id)
    if lc is None:
        raise LookupError("no such LinkedIn campaign")
    m = s.get(MetroSender, lc.sender_id) if lc.sender_id else None
    if m is None:
        raise Refused("choose the messenger account for this campaign first")
    if gate.account_week_mode(s, m) != "metro":
        raise Refused(f"{m.label} is in a Linked Helper week: Metro opens no LinkedIn page from it this week")
    if _open_batch(s, sender_id=m.id):
        raise Refused("a launch or reply check is already waiting or running for this account")
    items = reply_check_items(s, lc)
    if not items:
        raise Refused("nobody to check: no LinkedIn message sent yet and nobody connected or invited in this campaign (or the names are incomplete)")
    b = MetroLiBatch(li_campaign_id=lc.id, sender_id=m.id, mode="replies", status="queued", items_json=json.dumps(items[:REPLY_CHECK_MAX], ensure_ascii=False))
    s.add(b)
    s.commit()
    return b


def cancel(s: Session, batch_id: int) -> MetroLiBatch:
    b = s.get(MetroLiBatch, batch_id)
    if b is None:
        raise LookupError("no such launch")
    if b.status == "queued":
        b.status, b.finished_at = "cancelled", utcnow()
    elif b.status == "taken":
        b.report_json = json.dumps({**json.loads(b.report_json or "{}"), "stop_requested": True})
    s.commit()
    return b


# ───────────────────────── the extension's side ─────────────────────────

def engine_cfg(caps: dict) -> dict:
    """The DevScout engine's config (li-limits.js sanitizeConfig names)."""
    return {"msgCapDay": caps["msg_day"], "msgCapWeek": caps["msg_week"], "msgPerHour": caps["msg_hour"], "hourStart": caps["hour_start"],
            "hourEnd": caps["hour_end"], "tz": caps["tz"]}


def close_stale(s: Session, now: datetime | None = None) -> int:
    now = now or utcnow()
    n = 0
    for b in s.query(MetroLiBatch).filter(MetroLiBatch.status == "taken").all():
        rep = json.loads(b.report_json or "{}")
        last = datetime.fromisoformat(rep["at"]) if rep.get("at") else b.taken_at
        if last and now - last > timedelta(hours=STALE_HOURS):
            items = json.loads(b.items_json or "[]")
            for it in items:
                if it.get("status") == "SENDING":
                    _set_unconfirmed(s, b, it, "the extension stopped reporting mid-send")
            b.items_json = json.dumps(items, ensure_ascii=False)
            b.status, b.finished_at = "stopped", now
            n += 1
    s.commit()
    return n


def next_batch(s: Session, sender_id: int, now: datetime | None = None) -> dict:
    now = now or utcnow()
    m = s.get(MetroSender, sender_id)
    if m is None or m.kind != "linkedin" or not m.active:
        return {"batch": None, "reason": "unknown or inactive account"}
    close_stale(s, now)
    if gate.account_week_mode(s, m) != "metro":
        return {"batch": None, "reason": "Linked Helper week for this account: no LinkedIn job, no message"}
    b = s.query(MetroLiBatch).filter(MetroLiBatch.sender_id == m.id, MetroLiBatch.status == "queued").order_by(MetroLiBatch.id).first()
    if b is None:
        return {"batch": None, "reason": "nothing launched"}
    caps = caps_of(m)
    if b.mode == "send" and not within_hours(now, caps):
        return {"batch": None, "reason": f"outside {caps['hour_start']}-{caps['hour_end']} on a weekday ({caps['tz']}): the launch waits"}
    b.status, b.taken_at = "taken", now
    s.commit()
    items = [{k: it.get(k) for k in ("id", "url", "name", "company", "text", "account", "ours", "metro") if k in it}
             for it in json.loads(b.items_json or "[]")]
    return {"batch": {"id": b.id, "run_id": f"metro-{b.id}", "mode": b.mode, "items": items, "cfg": engine_cfg(caps)}}


def _touch_of(s: Session, it: dict) -> MetroTouch | None:
    return s.get(MetroTouch, int(it["touch_id"])) if it.get("touch_id") else None


def _log_row(s: Session, b: MetroLiBatch, t: MetroTouch) -> MetroSendLog:
    key = li_key(t)
    lg = s.query(MetroSendLog).filter(MetroSendLog.idempotency_key == key).first()
    if lg is None:
        lg = MetroSendLog(idempotency_key=key, sender_id=b.sender_id, lead_id=t.lead_id, touch_id=t.id, channel="linkedin",
                          test_mode=False, outcome="pending", detail=f"LinkedIn Wizard batch {b.id}")
        s.add(lg)
    return lg


def _set_unconfirmed(s: Session, b: MetroLiBatch, it: dict, why: str) -> None:
    t = _touch_of(s, it)
    if t is None:
        return
    if t.status == "sent":                                        # P11 Part B (DevScout 57): a step already sent (by hand too) is never written over
        it["status"], it["detail"] = "SENT", f"already marked sent; the run said: {why}"
        return
    lg = _log_row(s, b, t)
    if lg.outcome != "sent":
        lg.outcome, lg.finished_at, lg.detail = "unconfirmed", utcnow(), f"{lg.detail} | {why}"
        t.status = "unconfirmed"
    it["status"], it["detail"] = "UNCONFIRMED", why


def report(s: Session, sender_id: int, payload: dict) -> dict:
    """The extension's run snapshot (BL_LIMS_UPDATE): item statuses, counters, visits, the monthly tally."""
    m = s.get(MetroSender, sender_id)
    if m is None:
        raise LookupError("unknown account")
    _put_cfg(m, li_state={"at": utcnow().isoformat(), "counters": payload.get("counters"), "visits": payload.get("visits"),
                          "tally": payload.get("tally"), "accounts": payload.get("accounts")})
    run = payload.get("run") or {}
    rid = str(run.get("runId") or "")
    if not rid.startswith("metro-"):
        s.commit()
        return {"ok": True, "batch": None}
    b = s.get(MetroLiBatch, int(rid.split("-", 1)[1]))
    if b is None or b.sender_id != m.id:
        s.commit()
        return {"ok": False, "reason": "not this account's launch"}
    items = json.loads(b.items_json or "[]")
    by = {str(x.get("id")): x for x in run.get("items") or []}
    did = {"sent": 0, "unconfirmed": 0, "replies": 0}
    from .mail import triage
    from .mail.sweep import record_inbound
    for it in items:
        got = by.get(str(it["id"]))
        if not got:
            continue
        st, det = str(got.get("status") or ""), str(got.get("detail") or "")[:400]
        if b.mode in ("send", "dry"):
            t = _touch_of(s, it)
            if t is None:
                continue
            if b.mode == "send" and st == "SENDING" and t.status not in ("sent", "unconfirmed"):
                lg = _log_row(s, b, t)
                lg.outcome, lg.attempted_at = "pending", utcnow()
                t.status = "sending"
            elif b.mode == "send" and st == "SENT" and t.status != "sent":
                lg = _log_row(s, b, t)
                lg.outcome, lg.finished_at = "sent", utcnow()
                t.status, t.sent_at = "sent", utcnow()
                did["sent"] += 1
            elif b.mode == "send" and st == "UNCONFIRMED":
                _set_unconfirmed(s, b, it, det or "unconfirmed")
                did["unconfirmed"] += 1
            elif b.mode == "send" and st not in ("PENDING", "OPENING", "SENDING", "SENT") and t.status == "sending":
                lg = _log_row(s, b, t)
                if lg.outcome == "pending":                       # held after all (it never typed): the attempt is closed as refused
                    lg.outcome, lg.finished_at, lg.detail = "refused", utcnow(), f"{lg.detail} | {st}: {det}"
                t.status = "draft"
        if b.mode in ("send", "dry") and st == "REPLIED" and it.get("status") != "REPLIED" and it.get("lead_id"):
            # P11 Part A 3 (DevScout item 50, widened): the page found their message (after our steps, or they wrote first): nothing
            # was sent; it is a reply like a reply check's (every channel of the company stops, a CRM card, the connection marked)
            did["replies"] += _store_li_reply(s, s.get(MetroLead, int(it["lead_id"])), got)
        elif b.mode == "replies" and st in ("REPLIED", "THEY_WROTE") and it.get("status") not in ("REPLIED", "THEY_WROTE"):
            lead = s.get(MetroLead, int(it["lead_id"]))
            text = str(got.get("reply") or "")
            c = triage.classify({"from": "", "subject": "", "text": text})
            kind = "opt_out" if c["kind"] == "opt_out" else "reply"
            mid = "li:" + hashlib.sha1(f"{lead.id}|{got.get('replyTime')}|{text}".encode("utf-8")).hexdigest()[:20]
            r = record_inbound(s, lead, channel="linkedin", kind=kind, message_id=mid, snippet=text, tag=c.get("tag"))
            mark_connected(lead)
            if not r.get("duplicate"):
                did["replies"] += 1
        it["status"], it["detail"] = st or it["status"], det
    b.items_json = json.dumps(items, ensure_ascii=False)
    keep = {k: run.get(k) for k in ("status", "stopReason", "pauseReason", "idx")}
    b.report_json = json.dumps({**json.loads(b.report_json or "{}"), **keep, "at": utcnow().isoformat()})
    if run.get("status") in ("done", "stopped"):
        b.status, b.finished_at = ("done" if run.get("status") == "done" else "stopped"), utcnow()
    s.commit()
    stop = json.loads(b.report_json).get("stop_requested", False)
    return {"ok": True, "batch": b.id, "status": b.status, "stop": bool(stop), **did}


def mark_connected(lead: MetroLead | None) -> None:
    """P11 Part A 3: a LinkedIn conversation with them means they are a 1st-degree connection (Michael was "none" in Metro)."""
    if lead is not None and lead.invite_status != "connected":
        lead.invite_status, lead.connected_at = "connected", lead.connected_at or utcnow()


def _store_li_reply(s: Session, lead: MetroLead | None, got: dict) -> int:
    if lead is None:
        return 0
    from .mail import triage
    from .mail.sweep import record_inbound
    text = str(got.get("reply") or "")
    c = triage.classify({"from": "", "subject": "", "text": text})
    kind = "opt_out" if c["kind"] == "opt_out" else "reply"
    mid = "li:" + hashlib.sha1(f"{lead.id}|{got.get('replyTime')}|{text}".encode("utf-8")).hexdigest()[:20]
    r = record_inbound(s, lead, channel="linkedin", kind=kind, message_id=mid, snippet=text or "(their message could not be read)", tag=c.get("tag"))
    mark_connected(lead)
    return 0 if r.get("duplicate") else 1


def accounts_view(s: Session, now: datetime | None = None) -> list[dict]:
    out = []
    for m in s.query(MetroSender).filter(MetroSender.kind == "linkedin").order_by(MetroSender.id).all():
        c = counters(s, m, now)
        out.append({"id": m.id, "label": m.label, "role": m.role, "active": bool(m.active), "account_ref": m.account_ref,
                    "visits_today": m.visits_today if m.counter_date == gate.today(now) else 0, "visit_cap": gate._cap_for(s, m),
                    "own_week_mode": _cfg(m).get("week_mode"), **c})
    return out


def set_account(s: Session, sender_id: int, *, week_mode: str | None = None, caps: dict | None = None, clear_week: bool = False) -> MetroSender:
    m = s.get(MetroSender, sender_id)
    if m is None or m.kind != "linkedin":
        raise LookupError("no such LinkedIn account")
    if week_mode is not None:
        if week_mode not in ("metro", "linked_helper"):
            raise ValueError("week mode is metro or linked_helper")
        if week_mode == "metro" and _open_batch(s, sender_id=m.id) is None:
            pass
        _put_cfg(m, week_mode=week_mode)
        if week_mode == "linked_helper":                       # never both on one account in one week: queued launches are cancelled
            for b in s.query(MetroLiBatch).filter(MetroLiBatch.sender_id == m.id, MetroLiBatch.status == "queued").all():
                b.status, b.finished_at = "cancelled", utcnow()
    if clear_week:
        c = _cfg(m)
        c.pop("week_mode", None)
        m.config_json = json.dumps(c)
    if caps is not None:
        cur = _cfg(m).get("li_caps") or {}
        cur.update({k: v for k, v in caps.items() if k in DEFAULT_CAPS})
        _put_cfg(m, li_caps=cur)
        _put_cfg(m, li_caps={k: caps_of(m)[k] for k in DEFAULT_CAPS})
    s.commit()
    return m
