"""Long runs that survive a backend restart (P3b, Minor fixes list #4b, 27 Nov 2026).

What happened: Oleh started falconscout.bat a second time while a hooks run was at 3 of 8 companies; the backend restarted and the
run died with it (the progress board lives in memory, by design). Now every long run (enrich and "Retry domain", hooks, chains)
keeps its queue in `metro_runs`: the items it was given and the ones it finished. When the backend starts again, a run that was
still `running` becomes `interrupted`, the strip shows it ("stopped by a backend restart at 3 of 8") with a Resume button, and
Resume starts the same run on the items that are LEFT: a finished item is never redone. A run a restart stopped never resumes by
itself: it spends model calls and site visits, so the person who started it decides (DevScout's auto-continue asks too).

P12 Part A 2 (Oleh, 19 Dec): a run that reaches the SUBSCRIPTION's usage limit ("You've hit your 5-hour limit · resets 1:10am")
is `paused`, not failed: the item it was on is not counted as done, the strip says "paused at the usage limit, resumes by itself at
01:10 Kyiv · 83 left" with a Resume button (one click, now), and `auto_resume_due` starts it again by itself once the reset time has
passed (Oleh started that run; the limit only interrupted it). A pause survives a backend restart (only `running` rows become
`interrupted`). Still used up at the reset = paused again.

The rows hold ids only (no lead data). One short transaction per write, never held across a model call or a fetch.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Integer, String, Text
from sqlalchemy.orm import Session

from .db import MetroBase, get_engine, utcnow

RESUMABLE = ("enrich", "hooks", "chains", "fixsites")


class MetroRun(MetroBase):
    """One long run's queue: the items it was given and the ones it finished (ids only)."""
    __tablename__ = "metro_runs"
    id = Column(Integer, primary_key=True, autoincrement=True)
    kind = Column(String, nullable=False, index=True)           # enrich | hooks | chains
    campaign_id = Column(Integer, nullable=True, index=True)
    label = Column(String, nullable=True)
    items_json = Column(Text, nullable=False, default="[]")     # enrich: company ids; hooks: [[company key, [lead ids]]]; chains: lead ids
    done_json = Column(Text, nullable=False, default="[]")      # the item keys that are finished (done or failed: never redone)
    params_json = Column(Text, nullable=True)
    status = Column(String, nullable=False, default="running", index=True)   # running | done | stopped | failed | interrupted | paused | resumed | dismissed
    progress_id = Column(String, nullable=True)
    result = Column(String, nullable=True)
    started_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)
    finished_at = Column(DateTime, nullable=True)


def item_key(item) -> str:
    return str(item[0]) if isinstance(item, (list, tuple)) else str(item)


def begin(kind: str, campaign_id: int | None, items: list, *, label: str = "", params: dict | None = None,
          progress_id: str | None = None) -> int:
    with Session(get_engine()) as s:
        r = MetroRun(kind=kind, campaign_id=campaign_id, label=label, items_json=json.dumps(items), done_json="[]",
                     params_json=json.dumps(params or {}), status="running", progress_id=progress_id)
        s.add(r)
        s.commit()
        return r.id


def item_done(qid: int | None, item) -> None:
    if not qid:
        return
    with Session(get_engine()) as s:
        r = s.get(MetroRun, qid)
        if r is None:
            return
        done = json.loads(r.done_json or "[]")
        k = item_key(item)
        if k not in done:
            done.append(k)
            r.done_json = json.dumps(done)
            s.commit()


def end(qid: int | None, status: str, result: str = "") -> None:
    if not qid:
        return
    with Session(get_engine()) as s:
        r = s.get(MetroRun, qid)
        if r is None or r.status != "running":
            return
        r.status, r.result, r.finished_at = status, (result or "")[:300], utcnow()
        s.commit()


def remaining(r: MetroRun) -> list:
    done = set(json.loads(r.done_json or "[]"))
    return [it for it in json.loads(r.items_json or "[]") if item_key(it) not in done]


def mark_interrupted(eng) -> int:
    """At start-up: a run still `running` in the table died with the previous backend process."""
    with Session(eng) as s:
        n = 0
        for r in s.query(MetroRun).filter(MetroRun.status == "running").all():
            r.status = "interrupted"
            left = len(remaining(r))
            total = len(json.loads(r.items_json or "[]"))
            r.result = f"Stopped by a backend restart at {total - left} of {total}; Resume continues with the {left} left"
            r.finished_at = utcnow()
            n += 1
        s.commit()
    return n


def interrupted(campaign_id: int | None = None) -> list[dict]:
    """The runs the strip offers to resume, shaped like progress runs (status "interrupted", can_resume)."""
    with Session(get_engine()) as s:
        q = s.query(MetroRun).filter(MetroRun.status.in_(("interrupted", "paused")))
        if campaign_id is not None:
            q = q.filter((MetroRun.campaign_id == campaign_id) | (MetroRun.campaign_id.is_(None)))
        out = []
        for r in q.order_by(MetroRun.id.desc()).limit(10).all():
            total = len(json.loads(r.items_json or "[]"))
            left = len(remaining(r))
            ts = (r.finished_at or r.started_at or utcnow()).replace(tzinfo=timezone.utc).timestamp()
            params = json.loads(r.params_json or "{}")
            paused = r.status == "paused"
            out.append({"id": f"q{r.id}", "queue_id": r.id, "kind": r.kind, "label": r.label or r.kind, "campaign_id": r.campaign_id,
                        "status": "interrupted", "total": total, "done": total - left, "failed": 0, "current": None, "step": None,
                        "detail": "", "started_at": ts, "finished_at": ts,
                        "result": pause_line(total - left, total, params.get("resume_at")) if paused else r.result,
                        "can_stop": False, "stopping": False, "paused": paused, "resume_at": params.get("resume_at") if paused else None,
                        "left": left, "can_resume": left > 0, "by_click": True, "attention": True})
        return out


def resume(qid: int) -> dict:
    """Start the run again on the items it did not finish. The old row becomes `resumed`."""
    with Session(get_engine()) as s:
        r = s.get(MetroRun, qid)
        if r is None:
            return {"started": False, "reason": "no such run"}
        if r.status not in ("interrupted", "paused"):
            return {"started": False, "reason": f"this run is {r.status}, not interrupted"}
        left, kind, cid = remaining(r), r.kind, r.campaign_id
        params = json.loads(r.params_json or "{}")
        if not left:
            r.status = "done"
            s.commit()
            return {"started": False, "reason": "nothing is left to do: every item was finished"}
    if kind == "enrich":
        from . import enrich
        res = enrich.start_run(cid, None, company_ids=[int(x) for x in left], use_ai=params.get("use_ai", True))
    elif kind == "hooks":
        from . import hooks
        res = hooks.start_hooks_run(cid, [int(i) for _k, ids in left for i in ids])
    elif kind == "chains":
        from . import chains
        res = chains.start_chains_run(cid, [int(x) for x in left])
    elif kind == "fixsites":
        from . import rescan
        res = rescan.start_fix_run(cid, company_ids=[int(x) for x in left])
    else:
        return {"started": False, "reason": f"a {kind} run cannot be resumed"}
    if res.get("started"):
        with Session(get_engine()) as s:
            r = s.get(MetroRun, qid)
            r.status = "resumed"
            s.commit()
    return res


def dismiss(qid: int) -> bool:
    with Session(get_engine()) as s:
        r = s.get(MetroRun, qid)
        if r is None or r.status not in ("interrupted", "paused"):
            return False
        r.status = "dismissed"
        s.commit()
        return True


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ───────────────────────── P12 Part A 2: paused at the usage limit, resumed by itself after the reset ─────────────────────────

def _kyiv_clock(iso: str | None) -> str:
    if not iso:
        return ""
    from zoneinfo import ZoneInfo
    try:
        at = datetime.fromisoformat(iso)
    except ValueError:
        return ""
    if at.tzinfo is None:
        at = at.replace(tzinfo=timezone.utc)
    local, today = at.astimezone(ZoneInfo("Europe/Kyiv")), _now().astimezone(ZoneInfo("Europe/Kyiv")).date()
    return local.strftime("%H:%M") if local.date() == today else local.strftime("%d %b %H:%M").lstrip("0")


def pause_line(done: int, total: int, resume_at: str | None) -> str:
    left = max(0, total - done)
    when = _kyiv_clock(resume_at)
    return (f"Paused at the Claude usage limit at {done} of {total}; "
            + (f"resumes by itself at {when} Kyiv" if when else "resumes by itself after the reset")
            + f" · {left} left (Resume starts it now)")


def pause(qid: int | None, resets_at=None, reason: str = "", now: datetime | None = None) -> str | None:
    """The run reached the usage limit: keep its queue (`paused`) and when it may start again (UTC ISO). -> resume_at or None."""
    if not qid:
        return None
    from datetime import timedelta
    from . import aiclient
    now = now or _now()
    if resets_at is None:
        resets_at = now + timedelta(minutes=5 if "rate" in str(reason).lower() else aiclient.LIMIT_FALLBACK_MIN)
    resets_at = max(resets_at, now + timedelta(minutes=1)) + timedelta(minutes=1)     # a minute after the reset, never in the past
    iso = resets_at.astimezone(timezone.utc).isoformat()
    with Session(get_engine()) as s:
        r = s.get(MetroRun, qid)
        if r is None or r.status != "running":
            return None
        params = json.loads(r.params_json or "{}")
        params["resume_at"], params["limit_reason"] = iso, str(reason)[:200]
        r.params_json, r.status, r.finished_at = json.dumps(params), "paused", utcnow()
        total, left = len(json.loads(r.items_json or "[]")), len(remaining(r))
        r.result = pause_line(total - left, total, iso)
        s.commit()
    start_auto_resume()
    return iso


def paused_due(now: datetime | None = None) -> list[int]:
    now = now or _now()
    out = []
    with Session(get_engine()) as s:
        for r in s.query(MetroRun).filter(MetroRun.status == "paused").order_by(MetroRun.id).all():
            at = json.loads(r.params_json or "{}").get("resume_at")
            try:
                when = datetime.fromisoformat(at) if at else None
            except ValueError:
                when = None
            if when is not None and when.tzinfo is None:
                when = when.replace(tzinfo=timezone.utc)
            if when is None or when <= now:
                out.append(r.id)
    return out


def auto_resume_due(now: datetime | None = None) -> list[dict]:
    """Start every paused run whose reset time has passed. A run that cannot start now (another run of its kind is going) stays
    paused and is tried again at the next tick. -> what each attempt answered."""
    out = []
    for qid in paused_due(now):
        try:
            out.append({"queue_id": qid, **resume(qid)})
        except Exception as e:                       # never kills the watcher
            out.append({"queue_id": qid, "started": False, "reason": f"{type(e).__name__}: {e}"[:160]})
    return out


class _Watcher:
    import threading as _t
    lock = _t.Lock()
    thread = None
    tick = 60.0


def any_paused() -> bool:
    with Session(get_engine()) as s:
        return s.query(MetroRun).filter(MetroRun.status == "paused").first() is not None


def start_auto_resume() -> bool:
    """One background watcher while any run is paused (started by a pause and at backend start). It ends when none is left."""
    import threading
    import time as _time
    with _Watcher.lock:
        if _Watcher.thread is not None and _Watcher.thread.is_alive():
            return False

        def loop():
            while True:
                _time.sleep(_Watcher.tick)
                try:
                    auto_resume_due()
                    if not any_paused():
                        return
                except Exception:
                    pass
        _Watcher.thread = threading.Thread(target=loop, name="metro-auto-resume", daemon=True)
        _Watcher.thread.start()
        return True
