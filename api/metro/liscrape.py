"""P6 Part F: LinkedIn scraping rules (METRO_PLAN 17; DevScout's extension scrapers, li-tally.js and wall handling).

  * WHO reads: LinkedIn pages go only to SCRAPER accounts (metro_senders role "scraper"). A messenger (Artem's account) reads
    nothing unless Oleh switches "also reads LinkedIn pages" on for it (config_json "scrapes": true). Each account keeps its own
    daily visit budget (gate._cap_for) and week mode (gate.account_week_mode); DevScout's per-account MONTHLY tally is counted
    from metro_visit_log (Pacific month: LinkedIn's commercial use limit resets on the 1st, Pacific time).
  * A WALL or a LIMIT pauses that account (config_json "scrape_paused"): a sign-in wall / checkpoint until Oleh resumes it;
    LinkedIn's commercial use limit until the 1st of the next Pacific month. Other accounts go on.
  * WHICH leads: a lead with a CHANNEL (a sendable email: verified or domain_ok; or a LinkedIn connection) that is SHORTLISTED, or
    not scored yet because no website was found (the company page can supply the site). Never the whole campaign.
  * HOW MUCH: per company at most 2 visits (the About page and the Jobs page); the person's last posts come from the profile page
    the deep reading already opens (its Activity section, as DevScout reads it: no extra visit). Never the same page twice in 30
    days (gate.enqueue checks the visit log).
  * WHAT is kept: each reading is a dated snapshot (the company's linkedin_jobs_json, the lead's linkedin_profile.recent_activity)
    that the hook writer reads as evidence. An open PPC / SEO / paid-media role also becomes a "hiring" hook at once, by rule
    (no model): the strongest agency hook ("a behind-the-scenes team instead of a hire").
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from .db import MetroCompany, MetroHook, MetroLead, MetroScrapeJob, MetroSender, MetroVisitLog, utcnow

PACIFIC = ZoneInfo("America/Los_Angeles")
NO_REPEAT_DAYS = 30
VISITS_PER_COMPANY = 2
POST_MAX_AGE_DAYS = 90       # P7 Part A item 4 (Oleh, 3 Dec: keep 90 days): only posts from the last 90 days are facts for hooks
POSTS_KEPT = 3               # at most 3 usable posts reach the hook writer
POSTS_STORED = 6             # on-topic posts stored per reading, older ones too (kept but unused)
CHANNEL_EMAIL = ("verified", "domain_ok")
WALL = re.compile(r"sign-?in wall|authwall|checkpoint|captcha|security verification|unusual activity|join linkedin", re.I)
LIMIT = re.compile(r"commercial use limit|weekly limit|monthly limit|too many requests|429", re.I)
# A PPC / SEO / paid-media opening (the agency line's top hook). Titles only; a "Marketing Manager" alone is not one.
PPC_ROLE = re.compile(r"\b(?:ppc|pay[- ]per[- ]click|paid (?:search|media|social|ads|acquisition)|google ads|adwords|sem\b|"
                      r"search engine (?:marketing|optimi[sz]ation)|seo|performance market\w*|media buyer|digital advertising|"
                      r"sea manager|growth marketing (?:manager|specialist))", re.I)
# On-topic for a personal hook: their work, marketing, clients, growth (a post about a holiday or a birthday is not used)
ON_TOPIC = re.compile(r"\b(?:client|customer|agency|marketing|campaign|ads?\b|ppc|seo|google|meta|lead|growth|revenue|brand|"
                      r"strategy|launch|team|hiring|hire|case study|results?|roi|traffic|conversion|website|business|sales)", re.I)


def _cfg(sender: MetroSender) -> dict:
    try:
        v = json.loads(sender.config_json) if sender.config_json else {}
        return v if isinstance(v, dict) else {}
    except ValueError:
        return {}


def _put_cfg(sender: MetroSender, **kw) -> None:
    c = _cfg(sender)
    for k, v in kw.items():
        if v is None:
            c.pop(k, None)
        else:
            c[k] = v
    sender.config_json = json.dumps(c, ensure_ascii=False)


def can_scrape(sender: MetroSender) -> bool:
    return sender.role == "scraper" or bool(_cfg(sender).get("scrapes"))


def pacific_month(now: datetime | None = None) -> str:
    return (now or utcnow()).replace(tzinfo=ZoneInfo("UTC")).astimezone(PACIFIC).strftime("%Y-%m")


def next_pacific_month_start(now: datetime | None = None) -> datetime:
    """The 1st of the next Pacific month at 00:00 Pacific, as naive UTC (LinkedIn's monthly reset)."""
    p = (now or utcnow()).replace(tzinfo=ZoneInfo("UTC")).astimezone(PACIFIC)
    y, m = (p.year + 1, 1) if p.month == 12 else (p.year, p.month + 1)
    return datetime(y, m, 1, tzinfo=PACIFIC).astimezone(ZoneInfo("UTC")).replace(tzinfo=None)


def paused(sender: MetroSender, now: datetime | None = None) -> dict | None:
    """The account's pause, or None. A pause with an `until` in the past is over."""
    p = _cfg(sender).get("scrape_paused")
    if not isinstance(p, dict):
        return None
    until = p.get("until")
    if until:
        try:
            if (now or utcnow()) >= datetime.fromisoformat(until):
                return None
        except ValueError:
            pass
    return p


def scrape_block(sender: MetroSender, now: datetime | None = None) -> str | None:
    """Why this account gets no LinkedIn page now (None = it may read)."""
    if not can_scrape(sender):
        return "this account is a messenger: LinkedIn pages go to scraper accounts (switch \"also reads LinkedIn pages\" on to use it)"
    p = paused(sender, now)
    if p:
        return f"paused: {p.get('reason')}" + (f" (until {p['until'][:10]})" if p.get("until") else " (until resumed in Senders)")
    return None


def pause_on_wall(s: Session, sender: MetroSender | None, error: str | None, now: datetime | None = None) -> dict | None:
    """A job came back with a wall or a limit: pause this account (DevScout: a wall or a limit stops that account)."""
    if sender is None or not error:
        return None
    now = now or utcnow()
    if LIMIT.search(error):
        p = {"reason": "LinkedIn's commercial use limit", "at": now.isoformat(), "until": next_pacific_month_start(now).isoformat()}
    elif WALL.search(error):
        p = {"reason": "LinkedIn showed a sign-in wall or a check", "at": now.isoformat(), "until": None}
    else:
        return None
    _put_cfg(sender, scrape_paused=p)
    # its leased LinkedIn work goes back to the queue for another account
    from . import gate
    for j in s.query(MetroScrapeJob).filter(MetroScrapeJob.sender_id == sender.id, MetroScrapeJob.status == "leased",
                                            MetroScrapeJob.kind.in_(gate.LINKEDIN_KINDS)).all():
        j.status, j.lease_until, j.error = "queued", None, f"account {sender.label} paused; waiting for another account"
    return p


def resume(sender: MetroSender) -> None:
    _put_cfg(sender, scrape_paused=None)


def set_scrapes(sender: MetroSender, on: bool) -> None:
    _put_cfg(sender, scrapes=bool(on) or None)


def month_visits(s: Session, sender_id: int, now: datetime | None = None) -> int:
    """DevScout's monthly tally: LinkedIn pages this account opened in the current Pacific month (Metro's own count; LinkedIn
    shows no counter, so it is a guide). Counted from the visit log, which is written when a visit is handed out."""
    from . import gate
    now = now or utcnow()
    start = datetime.fromisoformat(pacific_month(now) + "-01").replace(tzinfo=PACIFIC).astimezone(ZoneInfo("UTC")).replace(tzinfo=None)
    return (s.query(MetroVisitLog).filter(MetroVisitLog.sender_id == sender_id, MetroVisitLog.kind.in_(gate.LINKEDIN_KINDS),
                                          MetroVisitLog.at >= start).count())


def visited_recently(s: Session, kind: str, target: str, now: datetime | None = None, days: int = NO_REPEAT_DAYS) -> bool:
    since = (now or utcnow()) - timedelta(days=days)
    return s.query(MetroVisitLog.id).filter(MetroVisitLog.kind == kind, MetroVisitLog.target == target, MetroVisitLog.at >= since).first() is not None


# ───────────────────────── which leads ─────────────────────────

def has_channel(lead: MetroLead) -> bool:
    return bool((lead.email and lead.email_status in CHANNEL_EMAIL) or lead.invite_status == "connected")


def eligible(lead: MetroLead, company: MetroCompany | None, min_fit: float) -> tuple[bool, str]:
    """(may LinkedIn be read for this lead, why)."""
    if lead.status != "new" or lead.suppressed_reason:
        return False, "not usable"
    if not has_channel(lead):
        return False, "no channel yet (no sendable email, not connected)"
    from .scoring import shortlist_filter
    if shortlist_filter(lead, min_fit):
        return True, "shortlisted with a channel"
    if lead.fit_score is None and (company is None or not company.domain):
        return True, "not scored: no website found (the company page can name it)"
    return False, "not shortlisted"


# ───────────────────────── what is kept ─────────────────────────

def ppc_roles(snap: dict) -> list[dict]:
    """The PPC / SEO / paid-media openings in a jobs reading."""
    out = []
    for j in (snap.get("jobs") or []):
        title = (j.get("title") if isinstance(j, dict) else str(j)) or ""
        if PPC_ROLE.search(title):
            out.append({"title": title.strip()[:160], "url": (j.get("url") if isinstance(j, dict) else None)})
    return out


def hiring_hooks(s: Session, company: MetroCompany, snap: dict, campaign_id: int | None, now: datetime | None = None) -> int:
    """An open PPC / SEO / paid-media role on the company's LinkedIn jobs page = a "hiring" hook (company scope), by rule. One
    hook per role title; a title already in the ledger is not added again."""
    from .hooks import same_fact
    now = now or utcnow()
    day = now.strftime("%Y-%m-%d")
    have = [h.fact for h in s.query(MetroHook).filter(MetroHook.company_id == company.id, MetroHook.kind == "hiring").all()]
    n = 0
    for i, r in enumerate(ppc_roles(snap)[:3]):
        fact = f"They have an open {r['title']} role on their LinkedIn jobs page."
        if any(same_fact(fact, h) for h in have):
            continue
        idx = next((k for k, j in enumerate(snap.get("jobs") or []) if isinstance(j, dict) and j.get("title") == r["title"]), i)
        path = f"linkedin_company.jobs.jobs[{idx}].title"
        s.add(MetroHook(company_id=company.id, lead_id=None, scope="company", kind="hiring", fact=fact, source_field=path,
                        source_ref=r.get("url") or snap.get("target"), seen_at=now, campaign_id=campaign_id,
                        evidence_json=json.dumps([{"id": "C1", "path": path, "value": r["title"], "at": day}], ensure_ascii=False)))
        have.append(fact)
        n += 1
    return n


AGE = re.compile(r"^\s*(\d+)\s*(m|min|h|hr|d|w|wk|mo|y|yr)s?\b", re.I)
AGE_DAYS = {"m": 0, "min": 0, "h": 0, "hr": 0, "d": 1, "w": 7, "wk": 7, "mo": 30, "y": 365, "yr": 365}


def post_age_days(ago: str | None) -> int | None:
    """LinkedIn's "3d", "2w", "5mo", "1yr" (the Activity section's time stamp) in days; None when unreadable."""
    m = AGE.match(str(ago or ""))
    if not m:
        return None
    return int(m.group(1)) * AGE_DAYS[m.group(2).lower()]


def keep_posts(posts: list | None, now=None) -> list[dict]:
    """The person's last posts that could make a personal hook: on-topic, as the page lists them (newest first), at most
    POSTS_STORED. P7 Part A item 4: an OLDER post is kept too (marked by its age), but only `usable_posts` reach the hook writer:
    the ones from the last POST_MAX_AGE_DAYS days, counted from TODAY (a post ages out of the hooks by itself). An undated post
    is kept but never used. `posted_on` = the reading's day minus LinkedIn's "3w" age (an estimate, to the day)."""
    from datetime import timedelta
    from .db import utcnow
    now = now or utcnow()
    out = []
    for p in posts or []:
        if not isinstance(p, dict):
            continue
        text = re.sub(r"\s+", " ", str(p.get("text") or "")).strip()
        if not text or not ON_TOPIC.search(text):
            continue
        age = post_age_days(p.get("ago"))
        row = {"text": text[:500], "ago": str(p.get("ago") or "")[:20]}
        if age is not None:
            row["age_days"] = str(age)
            row["posted_on"] = (now - timedelta(days=age)).strftime("%Y-%m-%d")
        out.append(row)
        if len(out) >= POSTS_STORED:
            break
    return out


def usable_posts(posts: list | None, now=None) -> list[dict]:
    """The stored posts that may be facts for hooks: dated, posted in the last POST_MAX_AGE_DAYS days (from today), at most
    POSTS_KEPT. Older and undated ones stay stored, unused."""
    from datetime import datetime
    from .db import utcnow
    now = now or utcnow()
    out = []
    for p in posts or []:
        if not isinstance(p, dict) or not p.get("posted_on"):
            continue
        try:
            age = (now.date() - datetime.strptime(str(p["posted_on"])[:10], "%Y-%m-%d").date()).days
        except ValueError:
            continue
        if 0 <= age <= POST_MAX_AGE_DAYS:
            out.append(p)
        if len(out) >= POSTS_KEPT:
            break
    return out
