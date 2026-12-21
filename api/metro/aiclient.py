"""Metro's only way to reach an AI model: the app's own `/claude` proxy (METRO_PLAN.md hard rule: every call
goes through `/claude`, which picks the provider - API or the CLI bridge on the subscription).

The backend calls itself over HTTP, like the frontend does. `ask` is injectable in every caller, so tests
never reach a model.
"""
from __future__ import annotations

import json
import os
import re

SONNET = "claude-sonnet-5-5"        # /claude rewrites any Sonnet name to the one model name kept in api/main.py
HAIKU = "claude-haiku-5-5"          # cheap passes; thinks by default, so max_tokens needs headroom (>= 2000)


class AIError(RuntimeError):
    pass


class AILimitError(AIError):
    """P12 Part A 2: the subscription's usage limit ("You've hit your 5-hour limit · resets 1:10am (Europe/Kyiv)"). A long run
    PAUSES on it (runqueue.pause) and starts again by itself after `resets_at` (UTC), instead of failing every item that is left."""
    def __init__(self, message: str, resets_at=None):
        super().__init__(message)
        self.resets_at = resets_at


# The CLI's and the API's words for a used-up quota (never an auth problem: cli-bridge.js keeps those apart)
LIMIT_RE = re.compile(r"hit your [\w\s-]*limit|usage limit|session limit|limit reached|rate[_ ]limit|quota|\b429\b", re.I)
_RESET_RE = re.compile(r"resets?\s+(?:at\s+)?(?:(?P<mon>[A-Z][a-z]{2})\w*\s+(?P<day>\d{1,2}),?\s+(?:at\s+)?)?"
                       r"(?P<h>\d{1,2})(?::(?P<m>\d{2}))?\s*(?P<ap>am|pm)?(?:\s*\((?P<tz>[\w/+-]+)\))?", re.I)
_MONTHS = {m: i for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}
LIMIT_FALLBACK_MIN = 30          # no readable reset time: try again in 30 minutes (and pause again if it is still used up)


def is_limit(message: str) -> bool:
    return bool(LIMIT_RE.search(str(message or "")))


def limit_resets_at(message: str, now=None):
    """The UTC moment a limit message says it resets, or None. Reads "resets 1:10am (Europe/Kyiv)", "resets 3pm",
    "resets Dec 22, 3pm (Europe/Kyiv)" and the older "usage limit reached|<epoch seconds>". The clock without a zone is Kyiv's
    (the bridge runs on Oleh's machine). A time already past today means tomorrow."""
    from datetime import datetime, timedelta, timezone
    from zoneinfo import ZoneInfo
    text = str(message or "")
    now = now or datetime.now(timezone.utc)
    m = re.search(r"limit reached\|(\d{9,11})", text, re.I)
    if m:
        return datetime.fromtimestamp(int(m.group(1)), tz=timezone.utc)
    m = _RESET_RE.search(text)
    if not m:
        return None
    h, mi, ap = int(m.group("h")), int(m.group("m") or 0), (m.group("ap") or "").lower()
    if ap == "pm" and h < 12:
        h += 12
    if ap == "am" and h == 12:
        h = 0
    if h > 23 or mi > 59:
        return None
    try:
        tz = ZoneInfo(m.group("tz")) if m.group("tz") and "/" in m.group("tz") else ZoneInfo("Europe/Kyiv")
    except Exception:
        tz = ZoneInfo("Europe/Kyiv")
    local = now.astimezone(tz)
    if m.group("mon") and m.group("mon").lower()[:3] in _MONTHS:
        mon, day = _MONTHS[m.group("mon").lower()[:3]], int(m.group("day"))
        try:
            at = local.replace(month=mon, day=day, hour=h, minute=mi, second=0, microsecond=0)
        except ValueError:
            return None
        if at < local - timedelta(days=180):          # "Jan 2" read in December is next year
            at = at.replace(year=at.year + 1)
    else:
        at = local.replace(hour=h, minute=mi, second=0, microsecond=0)
        if at <= local:
            at += timedelta(days=1)
    return at.astimezone(timezone.utc)


def limit_error(message: str, now=None) -> AILimitError:
    return AILimitError(message, limit_resets_at(message, now))


def _base(base_url: str | None) -> str:
    return (base_url or os.getenv("METRO_SELF_URL") or "http://127.0.0.1:8000").rstrip("/")


def provider(base_url: str | None = None) -> str:
    """The AI provider the app is on ("api" or "cli"), or "unknown" when the backend does not answer."""
    import httpx
    try:
        r = httpx.get(_base(base_url) + "/ai-provider", timeout=10.0)
        return str(r.json().get("provider") or "unknown") if r.status_code == 200 else "unknown"
    except Exception:
        return "unknown"


def web_search_available(base_url: str | None = None) -> tuple[bool, str]:
    """(available, why not). A web-searching call needs the CLI bridge: the API path has no web-search tool enabled
    in this app and Metro adds no new paid service."""
    p = provider(base_url)
    if p == "cli":
        return True, ""
    return False, f"web search needs the CLI provider (provider is {p})"


def ask(prompt: str, *, system: str = "", model: str = SONNET, max_tokens: int = 4000, kind: str = "metro",
        base_url: str | None = None, timeout: float = 240.0, web: bool = False) -> str:
    """One call through /claude. `web=True` lets the CLI bridge search and read the web for this call (nothing else)."""
    import httpx
    base = _base(base_url)
    body = {"model": model, "max_tokens": max_tokens, "messages": [{"role": "user", "content": prompt}], "_kind": kind}
    if web:
        body["_web"] = True
    if system:
        body["system"] = system
    try:
        r = httpx.post(base + "/claude", json=body, timeout=timeout)
    except Exception as e:
        raise AIError(f"/claude not reachable: {type(e).__name__}")
    if r.status_code != 200:
        msg = f"/claude answered {r.status_code}: {r.text[:300]}"
        if is_limit(r.text) or r.status_code == 429:
            raise limit_error(msg)
        raise AIError(msg)
    data = r.json()
    if data.get("stop_reason") == "max_tokens":
        raise AIError("the answer was cut off (max_tokens)")
    text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text").strip()
    if not text:
        raise AIError("empty answer")
    return text


def parse_json(text: str):
    """The first JSON object or array in a model answer (it may be wrapped in a code fence)."""
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.I)
    for opener, closer in (("{", "}"), ("[", "]")):
        a, b = t.find(opener), t.rfind(closer)
        if a != -1 and b > a:
            try:
                return json.loads(t[a:b + 1])
            except ValueError:
                continue
    raise AIError("the answer is not JSON")
