"""The week gate, the LinkedIn account registry and the scrape-job queue (METRO_PLAN.md Phase 2, step 4).

Fail closed. Everything an extension may do on the web is decided HERE, by the backend, never by the
extension:

  * Week mode is `metro` or `linked_helper`. In a Linked Helper week the backend hands out NO LinkedIn
    job (profile or company page); jobs that never touch LinkedIn (Ads Transparency, Google Maps /
    Business Profile, Ahrefs) still run (F1, 25 Nov). Messages and reply checks are another code path
    and are never blocked by this module.
  * Switching to a Metro week needs a confirmation AND the Linked Helper program to be closed (Windows
    process list). If the process list cannot be read, the switch is refused.
  * A LinkedIn page visit is counted BEFORE the job is handed out, and only if the account is under its
    daily cap (default 60, never above `scrape_cap_max`, itself never above HARD_MAX_VISITS). So the
    counter cannot pass the cap: a job is leased only when `visits_today < cap`, in the same transaction
    that increments the counter.
  * A lease that expires is re-queued but its visit stays counted (conservative).

Counters are per account and per Kyiv calendar day.
"""
from __future__ import annotations

import json
import random
import subprocess
import sys
from datetime import datetime, timedelta
from typing import Callable
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from .db import (MetroScrapeJob, MetroSender, MetroSetting, MetroVisitLog, get_setting, put_setting, utcnow)

KYIV = ZoneInfo("Europe/Kyiv")
HARD_MAX_VISITS = 80               # a typo in Settings can never raise a daily cap past this
LINKEDIN_KINDS = ("linkedin_profile", "linkedin_company", "linkedin_jobs")   # P6 Part F: the company's Jobs page (liscrape.py)
BROWSER_KINDS = ("ads_transparency", "gbp", "ahrefs", "website")      # P4b: `website` = a site the backend could not read
ALL_KINDS = LINKEDIN_KINDS + BROWSER_KINDS
WEEK_MODES = ("metro", "linked_helper")
LEASE_MINUTES = 10
# Seconds between two jobs handed to the same account. LinkedIn pages: 30-75 s with jitter (DevScout used
# 12-30 s between pages of one lead and 30-75 s between leads); other sites: 8-20 s.
PACE = {"linkedin": (30, 75), "browser": (8, 20)}
AHREFS_PER_DAY = 15                # short batches on the shared Standard plan


def today(now: datetime | None = None) -> str:
    """The Kyiv calendar day (YYYY-MM-DD) of a naive-UTC moment (default: now)."""
    now = now or utcnow()
    return now.replace(tzinfo=ZoneInfo("UTC")).astimezone(KYIV).strftime("%Y-%m-%d")


# ───────────────────────── Linked Helper process check ─────────────────────────

def list_processes() -> list[str]:
    """Names of the running processes (lower case). Windows: `tasklist`; elsewhere: `ps`. Raises on failure."""
    if sys.platform.startswith("win"):
        out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True, timeout=20,
                             encoding="utf-8", errors="replace", check=True).stdout
        names = []
        for line in out.splitlines():
            line = line.strip()
            if line.startswith('"'):
                names.append(line.split('","')[0].strip('"').lower())
        return names
    out = subprocess.run(["ps", "-A", "-o", "comm="], capture_output=True, text=True, timeout=20, check=True).stdout
    return [l.strip().lower() for l in out.splitlines() if l.strip()]


def linked_helper_running(s: Session, lister: Callable[[], list[str]] | None = None) -> list[str]:
    """The running processes that match the Linked Helper names in Settings. Raises when the list is unreadable."""
    wanted = [str(n).lower() for n in get_setting(s, "linked_helper_process_names", ["linked-helper.exe"])]
    procs = (lister or list_processes)()
    return sorted({p for p in procs if any(p == w or (w and w in p) for w in wanted)})


class GateError(Exception):
    def __init__(self, message: str, status: int = 409, **extra):
        super().__init__(message)
        self.status, self.extra = status, extra


MAX_MESSENGERS = 3            # P5 Part B (decision 26): up to 3 messenger accounts, each with its own caps


def account_week_mode(s: Session, sender: MetroSender | None) -> str:
    """P5 Part B: an account is in a Linked Helper week or a Metro week. Its own setting (config_json "week_mode") wins over the
    global switch; never both on one account in one week. In a Linked Helper week Metro issues no LinkedIn job and sends no
    LinkedIn message from that account."""
    import json as _json
    try:
        own = (_json.loads(sender.config_json) if sender is not None and sender.config_json else {}).get("week_mode")
    except ValueError:
        own = None
    return own if own in ("metro", "linked_helper") else week_mode(s)


def week_mode(s: Session) -> str:
    m = get_setting(s, "week_mode", "metro")
    return m if m in WEEK_MODES else "linked_helper"      # an unreadable value fails closed


def set_week_mode(s: Session, mode: str, *, confirmed: bool, lister: Callable[[], list[str]] | None = None) -> dict:
    """The header switch. Needs `confirmed` (the pop-up). Entering a Metro week also needs Linked Helper closed."""
    if mode not in WEEK_MODES:
        raise GateError("week mode must be metro or linked_helper", 400)
    if not confirmed:
        raise GateError("the week switch needs a confirmation", 400)
    current = week_mode(s)
    if mode == "metro":
        try:
            running = linked_helper_running(s, lister)
        except Exception as e:                      # cannot see the process list -> do not allow scraping
            raise GateError(f"could not read the Windows process list ({type(e).__name__}); "
                            "staying in the current week mode", 503)
        if running:
            raise GateError("Linked Helper is running (" + ", ".join(running) + "). Close it before a Metro week: "
                            "LinkedIn must not be visited by two tools at once.", 409, running=running)
    put_setting(s, "week_mode", mode)
    if mode == "linked_helper":
        # No extension job may survive the switch: leased work is cancelled, queued work waits.
        for j in s.query(MetroScrapeJob).filter(MetroScrapeJob.status == "leased").all():
            j.status, j.error, j.finished_at = "queued", "week switched to Linked Helper; waiting", None
            j.lease_until = None
    s.commit()
    return {"week_mode": mode, "changed": mode != current}


# ───────────────────────── account registry ─────────────────────────

def _cap_for(s: Session, sender: MetroSender) -> int:
    hard = min(int(get_setting(s, "scrape_cap_max", HARD_MAX_VISITS) or HARD_MAX_VISITS), HARD_MAX_VISITS)
    want = sender.daily_cap or int(get_setting(s, "scrape_cap_per_day", 60) or 60)
    return max(0, min(int(want), hard))


def _roll_day(sender: MetroSender, day: str) -> None:
    if sender.counter_date != day:
        sender.counter_date, sender.visits_today, sender.sent_today = day, 0, 0


def register_account(s: Session, *, account_ref: str, label: str | None = None, chrome_profile: str | None = None) -> MetroSender:
    """Who is signed in. Keyed by the account's profile URL / public id. A new account is a `scraper`; Oleh makes
    Artem's account the `messenger` in Settings. Holds no secrets."""
    ref = (account_ref or "").strip().lower().rstrip("/")
    if not ref:
        raise GateError("the account has no profile reference", 400)
    row = s.query(MetroSender).filter_by(kind="linkedin", account_ref=ref).first()
    if row is None:
        row = MetroSender(kind="linkedin", label=(label or ref)[:120], account_ref=ref, role="scraper",
                          chrome_profile=chrome_profile, active=True, counter_date=today(), visits_today=0, sent_today=0)
        s.add(row)
    else:
        if label:
            row.label = label[:120]
        if chrome_profile:
            row.chrome_profile = chrome_profile
    s.commit()
    return row


def sender_dict(s: Session, r: MetroSender) -> dict:
    day = today()
    visits = r.visits_today if r.counter_date == day else 0
    from . import liscrape
    p = liscrape.paused(r)
    return {"id": r.id, "kind": r.kind, "label": r.label, "account_ref": r.account_ref, "role": r.role,
            "chrome_profile": r.chrome_profile, "active": bool(r.active), "daily_cap": r.daily_cap,
            "cap_today": _cap_for(s, r), "visits_today": visits, "day": day,
            # P6 Part F: who reads LinkedIn pages, the pause after a wall or a limit, DevScout's monthly tally
            "scrapes": liscrape.can_scrape(r), "scrapes_set": r.role != "scraper" and liscrape.can_scrape(r), "paused": p,
            "month": liscrape.pacific_month(), "month_visits": liscrape.month_visits(s, r.id)}


def totals_today(s: Session) -> dict:
    """What the header chip shows: LinkedIn visits today against the cap, summed over active accounts."""
    day, visits, cap, n = today(), 0, 0, 0
    for r in s.query(MetroSender).filter_by(kind="linkedin", active=True).all():
        n += 1
        visits += r.visits_today if r.counter_date == day else 0
        cap += _cap_for(s, r)
    if n == 0:
        cap = max(0, min(int(get_setting(s, "scrape_cap_per_day", 60) or 60), HARD_MAX_VISITS))
    return {"visits": visits, "cap": cap, "account_count": n, "day": day}


def update_account(s: Session, sender_id: int, *, role: str | None = None, daily_cap: int | None = None,
                   active: bool | None = None, set_cap: bool = False, scrapes: bool | None = None, resume: bool = False) -> MetroSender:
    r = s.get(MetroSender, sender_id)
    if r is None or r.kind != "linkedin":
        raise GateError("no such LinkedIn account", 404)
    if role is not None:
        if role not in ("messenger", "scraper"):
            raise GateError("role must be messenger or scraper", 400)
        if role == "messenger":
            others = s.query(MetroSender).filter(MetroSender.kind == "linkedin", MetroSender.role == "messenger",
                                                 MetroSender.id != r.id).all()
            if len(others) >= MAX_MESSENGERS:
                raise GateError(f"already {MAX_MESSENGERS} messengers ({', '.join(o.label for o in others)}); make one a scraper first", 409)
        r.role = role
    if set_cap:
        if daily_cap is not None and not (1 <= int(daily_cap) <= HARD_MAX_VISITS):
            raise GateError(f"the daily cap must be between 1 and {HARD_MAX_VISITS}", 400)
        r.daily_cap = int(daily_cap) if daily_cap is not None else None
    if active is not None:
        r.active = bool(active)
    from . import liscrape
    if scrapes is not None:                       # P6 Part F: a messenger that also reads LinkedIn pages (Oleh's choice)
        liscrape.set_scrapes(r, scrapes)
    if resume:                                    # P6 Part F: Oleh resumes an account a wall or a limit paused
        liscrape.resume(r)
    s.commit()
    return r


# ───────────────────────── the queue ─────────────────────────

def enqueue(s: Session, kind: str, target: str, *, company_id: int | None = None, lead_id: int | None = None,
            campaign_id: int | None = None) -> MetroScrapeJob | None:
    """Queue a job unless the same (kind, target) is already queued or leased. Returns the job, or None if it already waits."""
    if kind not in ALL_KINDS:
        raise GateError(f"unknown job kind {kind}", 400)
    if kind in LINKEDIN_KINDS:                    # P6 Part F: never the same LinkedIn page twice within 30 days
        from . import liscrape
        if liscrape.visited_recently(s, kind, target):
            return None
    dup = s.query(MetroScrapeJob).filter(MetroScrapeJob.kind == kind, MetroScrapeJob.target == target,
                                         MetroScrapeJob.status.in_(("queued", "leased"))).first()
    if dup is not None:
        return None
    j = MetroScrapeJob(kind=kind, target=target, company_id=company_id, lead_id=lead_id, campaign_id=campaign_id, status="queued")
    s.add(j)
    s.flush()
    return j


def _expire_leases(s: Session, now: datetime) -> int:
    n = 0
    for j in s.query(MetroScrapeJob).filter(MetroScrapeJob.status == "leased", MetroScrapeJob.lease_until < now).all():
        j.status, j.lease_until, j.error = "queued", None, "lease expired; queued again (its visit stays counted)"
        n += 1
    return n


def next_job(s: Session, sender_id: int, kinds: list[str] | None = None, *, now: datetime | None = None,
             rng: random.Random | None = None) -> dict:
    """What an extension may do next. Returns {"job": {...}} or {"job": None, "reason": ..., "wait_seconds": n}."""
    now = now or utcnow()
    rng = rng or random
    sender = s.get(MetroSender, sender_id)
    if sender is None or sender.kind != "linkedin" or not sender.active:
        return {"job": None, "reason": "unknown or inactive account"}
    mode = account_week_mode(s, sender)
    day = today(now)
    _roll_day(sender, day)
    _expire_leases(s, now)
    allowed = [k for k in (kinds or ALL_KINDS) if k in ALL_KINDS]
    if mode != "metro":
        # Linked Helper week: no LinkedIn job at all; jobs on other sites keep running.
        allowed = [k for k in allowed if k not in LINKEDIN_KINDS]
        if not allowed:
            s.commit()
            return {"job": None, "reason": "Linked Helper week: no LinkedIn jobs", "week_mode": mode}
    # P6 Part F: LinkedIn pages go to scraper accounts only (a messenger only when Oleh says so), never to a paused account
    from . import liscrape
    block = liscrape.scrape_block(sender, now)
    if block:
        allowed = [k for k in allowed if k not in LINKEDIN_KINDS]
        if not allowed:
            s.commit()
            return {"job": None, "reason": block}

    # pacing: the gap since this account's last handed-out job
    last = s.query(MetroVisitLog).filter_by(sender_id=sender.id).order_by(MetroVisitLog.id.desc()).first()
    last_at = last.at if last else None

    cap = _cap_for(s, sender)
    q = s.query(MetroScrapeJob).filter(MetroScrapeJob.status == "queued", MetroScrapeJob.kind.in_(allowed)).order_by(MetroScrapeJob.id)
    ahrefs_today = (s.query(MetroScrapeJob).filter(MetroScrapeJob.kind == "ahrefs", MetroScrapeJob.status.in_(("leased", "done", "failed")))
                    .filter(MetroScrapeJob.created_at >= now - timedelta(hours=24)).count())
    pick, skipped = None, []
    for j in q.limit(200).all():
        if j.kind in LINKEDIN_KINDS and sender.visits_today >= cap:
            if "cap" not in skipped:
                skipped.append("cap")
            continue
        if j.kind == "ahrefs" and ahrefs_today >= AHREFS_PER_DAY:
            if "ahrefs" not in skipped:
                skipped.append("ahrefs")
            continue
        pick = j
        break
    if pick is None:
        s.commit()
        why = ("daily cap reached" if "cap" in skipped else
               "Ahrefs batch limit for today reached" if "ahrefs" in skipped else block or "queue empty")   # P6 F: say why
        return {"job": None, "reason": why, "visits_today": sender.visits_today, "cap": cap}

    lo, hi = PACE["linkedin" if pick.kind in LINKEDIN_KINDS else "browser"]
    gap = rng.uniform(lo, hi)
    if last_at is not None and (now - last_at).total_seconds() < gap:
        wait = int(gap - (now - last_at).total_seconds()) + 1
        s.commit()
        return {"job": None, "reason": "pacing", "wait_seconds": wait, "visits_today": sender.visits_today, "cap": cap}

    # Reserve: check the cap, count the visit and lease the job in ONE transaction.
    if pick.kind in LINKEDIN_KINDS and mode != "metro":       # belt and braces: never reached (filtered above)
        s.commit()
        return {"job": None, "reason": "Linked Helper week: no LinkedIn jobs", "week_mode": mode}
    if pick.kind in LINKEDIN_KINDS:
        if sender.visits_today >= cap:
            s.commit()
            return {"job": None, "reason": "daily cap reached", "visits_today": sender.visits_today, "cap": cap}
        sender.visits_today += 1
        s.add(MetroVisitLog(sender_id=sender.id, job_id=pick.id, kind=pick.kind, target=pick.target, day=day,
                            week_mode=mode, at=now))
    else:
        s.add(MetroVisitLog(sender_id=sender.id, job_id=pick.id, kind=pick.kind, target=pick.target, day=day,
                            week_mode=mode, at=now))     # logged for pacing; not a LinkedIn visit, not counted against the cap
    pick.status, pick.sender_id, pick.lease_until, pick.error = "leased", sender.id, now + timedelta(minutes=LEASE_MINUTES), None
    s.commit()
    return {"job": {"id": pick.id, "kind": pick.kind, "target": pick.target, "company_id": pick.company_id,
                    "lead_id": pick.lead_id}, "visits_today": sender.visits_today, "cap": cap}


def counted_visits(s: Session, sender_id: int, day: str | None = None) -> int:
    """LinkedIn visits recorded in the audit log for an account on a day (kinds that count against the cap)."""
    return (s.query(MetroVisitLog).filter(MetroVisitLog.sender_id == sender_id, MetroVisitLog.day == (day or today()),
                                          MetroVisitLog.kind.in_(LINKEDIN_KINDS)).count())
