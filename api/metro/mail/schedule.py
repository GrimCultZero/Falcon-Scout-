"""Scheduled sending (DevScout's gmail-scheduler.js + docs/scheduled-sending.md, ported). A schedule is the Send button pressed by
the backend at a Kyiv time Oleh picked. Nothing ever sends by itself without one.

  * Created with a SNAPSHOT: the email rows due by the run time and the fingerprint of each (address, subject, text, case,
    approval). At the time, a row whose fingerprint changed (or that is gone) makes the whole entry SKIPPED: "the chain changed
    after scheduling: review and schedule again" (DevScout's reconcile rule; stricter than a row count).
  * It runs only while the app runs (a backend thread ticks every 30 s). A pending entry whose time passed while the app was down
    runs only within the catch-up window (setting `email_schedule_catchup_hours`, default 2; 0 = never), else MISSED.
  * The same run as the button (sender.run): test mode exactly as set (never changed), the cap, the gaps, stop at the first error.
    The cap running out mid-way = PARTIAL; with "keep going" it looks again every 5 minutes until the end of the next Kyiv day.
  * One run at a time: a manual send going makes a due entry wait.
Statuses: pending, running, partial, done, skipped, missed, cancelled, failed.
"""
from __future__ import annotations

import json
import threading
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from ..db import MetroLead, MetroMailCampaign, MetroMailSchedule, MetroTouch, get_engine, get_setting, utcnow
from . import sender

KYIV = ZoneInfo("Europe/Kyiv")
TICK_SECONDS = 30
RECHECK = timedelta(minutes=5)
OPEN = ("pending", "running", "partial")
STATUS_TEXT = {"pending": "Waiting for its time", "running": "Sending now", "partial": "Part sent, waiting for room under the daily cap",
               "done": "Done", "skipped": "Skipped (not sent)", "missed": "Missed (not sent)", "cancelled": "Cancelled", "failed": "Failed"}


def kyiv_to_utc(text: str) -> datetime:
    """'YYYY-MM-DDTHH:MM' in Kyiv wall time -> naive UTC."""
    local = datetime.strptime(str(text).strip()[:16], "%Y-%m-%dT%H:%M").replace(tzinfo=KYIV)
    return local.astimezone(ZoneInfo("UTC")).replace(tzinfo=None)


def utc_to_kyiv_text(dt: datetime | None) -> str | None:
    return dt.replace(tzinfo=ZoneInfo("UTC")).astimezone(KYIV).strftime("%a %d %b %H:%M") if dt else None


def snapshot(s: Session, mc: MetroMailCampaign, run_at: datetime) -> dict:
    """{touch_id: fingerprint} of the rows due by the run time (the Kyiv day of run_at)."""
    day = run_at.replace(tzinfo=ZoneInfo("UTC")).astimezone(KYIV).strftime("%Y-%m-%d")
    out = {}
    for r in sender.campaign_rows(s, mc, day):
        if r["status"] == "due":
            t, lead = s.get(MetroTouch, r["touch_id"]), s.get(MetroLead, r["lead_id"])
            out[str(t.id)] = sender.fingerprint(lead, t)
    return out


def changed(s: Session, snap: dict) -> list[int]:
    bad = []
    for tid, fp in snap.items():
        t = s.get(MetroTouch, int(tid))
        lead = s.get(MetroLead, t.lead_id) if t else None
        if t is None or lead is None or (t.status != "sent" and sender.fingerprint(lead, t) != fp):
            bad.append(int(tid))
    return bad


def create(s: Session, mc_id: int, run_at_kyiv: str, *, max_per_run: int | None = None, keep_going: bool = True,
           now: datetime | None = None) -> MetroMailSchedule:
    mc = s.get(MetroMailCampaign, mc_id)
    if mc is None:
        raise LookupError("no such email campaign")
    run_at = kyiv_to_utc(run_at_kyiv)
    if run_at <= (now or utcnow()):
        raise ValueError("the time is already past: pick a time in the future (Kyiv)")
    from .spamtest import gate          # P7 Part B: never scheduled (nor started: tick) without a valid spam-test pass
    g = gate(s, mc)
    if not g["ok"]:
        raise ValueError(g["reason"])
    snap = snapshot(s, mc, run_at)
    if not snap:
        raise ValueError("nothing would be due at that time")
    e = MetroMailSchedule(mail_campaign_id=mc.id, run_at=run_at, status="pending", keep_going=bool(keep_going),
                          max_per_run=max(1, min(sender.HARD_MAX_PER_RUN, int(max_per_run or mc.max_per_run or 10))),
                          snapshot_json=json.dumps(snap))
    s.add(e)
    s.commit()
    return e


def view(e: MetroMailSchedule) -> dict:
    return {"id": e.id, "mail_campaign_id": e.mail_campaign_id, "run_at": e.run_at.isoformat() + "Z", "run_at_kyiv": utc_to_kyiv_text(e.run_at),
            "status": e.status, "status_text": STATUS_TEXT.get(e.status, e.status), "reason": e.reason, "sent": e.sent,
            "planned": len(json.loads(e.snapshot_json or "{}")), "max_per_run": e.max_per_run, "keep_going": e.keep_going}


def cancel(s: Session, sid: int) -> MetroMailSchedule:
    e = s.get(MetroMailSchedule, sid)
    if e is None:
        raise LookupError("no such schedule")
    if e.status not in ("pending", "partial"):
        raise ValueError(f"a schedule that is {e.status} cannot be cancelled (Stop stops a send that is going)")
    e.status, e.reason, e.finished_at = "cancelled", "cancelled by you", utcnow()
    s.commit()
    return e


def _deadline(e: MetroMailSchedule) -> datetime:
    """The end of the Kyiv day after the run day: a partial entry not finished by then is missed."""
    k = e.run_at.replace(tzinfo=ZoneInfo("UTC")).astimezone(KYIV)
    end = (k + timedelta(days=2)).replace(hour=0, minute=0, second=0, microsecond=0)
    return end.astimezone(ZoneInfo("UTC")).replace(tzinfo=None)


def tick(now: datetime | None = None, *, run_fn=None) -> list[dict]:
    """One look at the schedules. Returns what it did. `run_fn` (tests) replaces sender.run."""
    now = now or utcnow()
    run_fn = run_fn or sender.run
    did = []
    with Session(get_engine()) as s:
        hours = float(get_setting(s, "email_schedule_catchup_hours", 2) or 0)
        for e in s.query(MetroMailSchedule).filter(MetroMailSchedule.status.in_(("pending", "partial", "running"))).order_by(MetroMailSchedule.created_at).all():
            if e.status == "running" and not sender.Job.state.get("running"):
                e.status, e.reason = "partial", "the app restarted during the send; the rest waits for the next look"
                e.next_check_at = now
            if e.status == "pending" and e.run_at <= now and (now - e.run_at) > timedelta(hours=hours):
                e.status, e.reason, e.finished_at = "missed", "the app was not running at the planned time; never sent late on its own", now
                did.append({"id": e.id, "status": "missed"})
            elif e.status == "partial" and now > _deadline(e):
                e.status, e.reason, e.finished_at = "missed", "not finished by the end of the next day", now
                did.append({"id": e.id, "status": "missed"})
        s.commit()
        due = [e for e in s.query(MetroMailSchedule).filter(MetroMailSchedule.status.in_(("pending", "partial"))).order_by(MetroMailSchedule.created_at).all()
               if (e.status == "pending" and e.run_at <= now) or (e.status == "partial" and e.next_check_at and e.next_check_at <= now)]
        if not due or sender.Job.state.get("running"):
            return did
        e = due[0]
        snap = json.loads(e.snapshot_json or "{}")
        bad = changed(s, snap)
        if bad:
            e.status, e.reason, e.finished_at = "skipped", "the chain changed after scheduling: review and schedule again", now
            s.commit()
            return did + [{"id": e.id, "status": "skipped"}]
        from .spamtest import gate              # P7 Part B: the scheduler never starts without a valid spam-test pass
        g = gate(s, s.get(MetroMailCampaign, e.mail_campaign_id), now)
        if not g["ok"]:
            e.status, e.reason, e.finished_at = "skipped", f"no valid spam test: {g['reason']}", now
            s.commit()
            return did + [{"id": e.id, "status": "skipped"}]
        e.status = "running"
        s.commit()
        eid, mc_id, maxr, keep = e.id, e.mail_campaign_id, e.max_per_run, e.keep_going
        ids = [int(x) for x in snap]
    try:
        r = run_fn(mc_id, touch_ids=ids, max_per_run=maxr, source="scheduled")
    except sender.Refused as ex:
        r = {"sent": 0, "error": str(ex), "refused": True}
    with Session(get_engine()) as s:
        e = s.get(MetroMailSchedule, eid)
        e.sent = (e.sent or 0) + int(r.get("sent") or 0)
        mc = s.get(MetroMailCampaign, mc_id)
        left = [x for x in sender.campaign_rows(s, mc) if x["touch_id"] in set(ids) and x["status"] in ("due", "not_due")]
        if r.get("refused"):
            e.status, e.reason, e.finished_at = "skipped", r["error"], utcnow()
        elif r.get("error"):
            e.status, e.reason, e.finished_at = "failed", f"{r['error']} ({e.sent} sent before it)", utcnow()
        elif r.get("stopped"):
            e.status, e.reason, e.finished_at = "cancelled", "stopped by you", utcnow()
        elif left and r.get("cap_reached") and keep:
            e.status, e.reason, e.next_check_at = "partial", "the daily cap ran out; looks again every 5 minutes", utcnow() + RECHECK
        elif left and r.get("cap_reached"):
            e.status, e.reason, e.finished_at = "partial", "the daily cap ran out (keep going is off)", utcnow()
        elif any(x["status"] == "due" for x in left) and keep:
            e.status, e.reason, e.next_check_at = "partial", "more were due than one run sends; looks again in 5 minutes", utcnow() + RECHECK
        else:
            e.status, e.reason, e.finished_at = "done", None, utcnow()
        s.commit()
        did.append({"id": eid, "status": e.status, "sent": r.get("sent")})
    return did


# ───────────────────────── the loops (only while the app runs) ─────────────────────────

class Loops:
    started = False
    stop = threading.Event()


def start_loops() -> None:
    """Started by the app (router startup). METRO_MAIL_LOOPS=0 keeps them off (tests)."""
    import os
    if Loops.started or os.getenv("METRO_MAIL_LOOPS", "1") == "0":
        return
    Loops.started = True
    Loops.stop.clear()

    def sched():
        while not Loops.stop.wait(TICK_SECONDS):
            try:
                tick()
            except Exception as e:                       # noqa: BLE001 - one bad tick never kills the loop
                print(f"[metro] mail schedule tick failed: {type(e).__name__}: {e}")

    def sweeper():
        from . import sweep
        last = 0.0
        while not Loops.stop.wait(30):
            try:
                with Session(get_engine()) as s:
                    every = max(5, int(get_setting(s, "email_sweep_minutes", 15) or 15)) * 60
                if time.time() - last >= every:
                    last = time.time()
                    sweep.sweep_all(source="timer")
            except Exception as e:                       # noqa: BLE001
                print(f"[metro] inbox sweep failed: {type(e).__name__}: {e}")
            try:                                         # P6 Part E: the daily reminder email (once a day, off by default)
                from .. import crm
                crm.reminder_tick()
            except Exception as e:                       # noqa: BLE001
                print(f"[metro] daily reminder failed: {type(e).__name__}")
    threading.Thread(target=sched, name="metro-mail-schedule", daemon=True).start()
    threading.Thread(target=sweeper, name="metro-mail-sweep", daemon=True).start()


def stop_loops() -> None:
    Loops.stop.set()
    Loops.started = False
