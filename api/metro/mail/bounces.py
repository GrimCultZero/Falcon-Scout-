"""Bounces before and after sending. Ported from DevScout (baba-leada src/utils/bounceParse.js, bounceRate.js, addressQuality.js;
items 35b-35d, 48, 14 Dec 2026: CES 2027 sent 106, 24 bounced and kept sending).

  * bounce_kind(text): what a hard bounce says. "blocked" (the receiving server refuses US: "Message blocked", "has been blocked", 5.7.x)
    stops the whole DOMAIN (never a free-mail one) in every campaign; "nouser" / "group" / "nodomain" / "other" stay address scope;
    "temp" is not a hard bounce. Caveat (DevScout): Exchange's 5.4.1 "Access denied" is also what it answers for an address that
    does not exist, so a domain stop may hold colleagues whose addresses work. It fails closed, as DevScout's rule.
  * bounce_rate(s, mc): over the campaign's LAST 50 people sent (all when fewer), more than 5% hard bounces = the Send is refused until
    "Send anyway (I cleaned the list)" (logged; it holds until a NEW bounce arrives). People, not messages. Exactly 5% passes.
  * quality(s, rows): amber pre-flight lines, suggestions only (nothing held): the company already bounced elsewhere, a role / group
    word, one word that is not the person's name, more than 2 underscores or hyphens, digits only.
"""
from __future__ import annotations

import json
import re
import unicodedata

from sqlalchemy.orm import Session

from ..db import MetroLead, MetroMailCampaign, MetroReply, MetroSendLog, get_setting, put_setting, utcnow

BOUNCE_WINDOW = 50
BOUNCE_LIMIT = 0.05
OVERRIDE_LABEL = "Send anyway (I cleaned the list)"
HARD_KINDS = {"blocked", "nouser", "group", "nodomain", "other"}
KIND_LABEL = {"blocked": "Message blocked", "nouser": "Address not found", "group": "Group does not exist", "nodomain": "Domain not found",
              "temp": "Temporary", "other": "Bounced"}
FREE_MAIL = {"gmail.com", "googlemail.com", "yahoo.com", "yahoo.co.uk", "yahoo.ca", "ymail.com", "hotmail.com", "hotmail.co.uk", "outlook.com",
             "live.com", "msn.com", "aol.com", "icloud.com", "me.com", "mac.com", "proton.me", "protonmail.com", "gmx.com", "gmx.de", "gmx.net",
             "web.de", "mail.com", "yandex.com", "yandex.ru", "mail.ru", "zoho.com", "ukr.net", "i.ua", "comcast.net", "verizon.net",
             "att.net", "sbcglobal.net", "bellsouth.net", "rogers.com", "shaw.ca", "sympatico.ca", "btinternet.com", "t-online.de", "orange.fr",
             "free.fr", "laposte.net", "libero.it", "qq.com", "163.com", "126.com"}
ROLE_WORDS = {"info", "sales", "contact", "contacts", "hello", "hi", "marketing", "support", "admin", "office", "team", "hr", "jobs", "careers",
              "press", "media", "pr", "biz", "business", "bd", "partners", "partner", "partnership", "partnerships", "service", "services",
              "enquiries", "enquiry", "inquiries", "inquiry", "noreply", "no-reply", "mail", "email", "general", "cs", "help", "webmaster",
              "postmaster", "billing", "accounts", "orders", "shop", "store", "events", "news", "newsletter", "all", "group", "list"}
CODE_RE = re.compile(r"\b([245])\.(\d{1,3})\.(\d{1,3})\b")


def domain_of(email: str | None) -> str:
    return str(email or "").strip().lower().rpartition("@")[2]


def bounce_kind(text: str | None) -> str:
    body = str(text or "")
    if re.search(r"group you tried to contact", body, re.I):
        return "group"
    m = CODE_RE.search(body)
    code = m.group(0) if m else ""
    if re.search(r"\*\*\s*message blocked\s*\*\*|has been blocked|message blocked", body, re.I) or (m and m.group(1) == "5" and m.group(2) == "7"):
        return "blocked"
    if (re.search(r"\*\*\s*address not found\s*\*\*|address couldn.t be found|does not exist|doesn.t exist|dosn.t exist|no such user|user unknown|"
                  r"user not found|unknown (?:user|recipient)|invalid recipient|is inactive|address rejected|mailbox unavailable|recipient not found",
                  body, re.I) or code in ("5.1.1", "5.2.1", "5.1.0")):
        return "nouser"
    if re.search(r"domain (?:name )?not found|no mx|nxdomain|dns error|domain .* couldn.t be found", body, re.I) or code in ("5.1.2", "5.4.4"):
        return "nodomain"
    if (m and m.group(1) == "4") or re.search(r"mailbox (?:is )?full|over quota|try again later|temporar|delayed|will retry", body, re.I):
        return "temp"
    return "other"


def company_stop_domain(kind: str, address: str | None) -> str:
    """35b: the DOMAIN a "Message blocked" bounce stops; never a free-mail domain."""
    d = domain_of(address)
    return d if kind == "blocked" and d and d not in FREE_MAIL else ""


# ───────────────────────── 35c: the bounce-rate guard ─────────────────────────

def _bounced_lead_ids(s: Session, lead_ids: list[int]) -> set[int]:
    if not lead_ids:
        return set()
    return {lid for (lid,) in s.query(MetroReply.lead_id).filter(MetroReply.lead_id.in_(lead_ids), MetroReply.kind == "bounce").all()}


def bounce_rate(s: Session, mc: MetroMailCampaign, *, window: int = BOUNCE_WINDOW, limit: float = BOUNCE_LIMIT) -> dict:
    """-> {total, bounced, window, window_bounced, rate, over, overridden, text, short}. People, not messages; real sends only (no tests)."""
    ids = json.loads(mc.lead_ids_json or "[]")
    last: dict[int, object] = {}
    q = s.query(MetroSendLog.lead_id, MetroSendLog.finished_at, MetroSendLog.attempted_at, MetroSendLog.idempotency_key).filter(
        MetroSendLog.lead_id.in_(ids), MetroSendLog.channel == "email", MetroSendLog.outcome == "sent") if ids else []
    for lid, fin, att, key in q:
        if str(key or "").startswith("emailtest:"):
            continue
        t = fin or att
        if lid not in last or (t and last[lid] and t > last[lid]):
            last[lid] = t
    sent = [lid for lid, _ in sorted(last.items(), key=lambda kv: kv[1] or utcnow(), reverse=True)]
    win = sent[:max(1, window)]
    bad = _bounced_lead_ids(s, sent)
    nb, wb = sum(1 for x in sent if x in bad), sum(1 for x in win if x in bad)
    rate = wb / len(win) if win else 0.0
    over = bool(win) and rate > limit
    ov = override_of(s, mc)
    overridden = over and ov is not None and ov.get("bounced", -1) >= nb
    pct = lambda a, b: round(a * 100 / b) if b else 0        # noqa: E731
    last_part = f" The last {len(win)} sent: {wb} bounced ({pct(wb, len(win))}%)." if len(sent) > len(win) else ""
    text = (f"{mc.name}: {nb} of {len(sent)} bounced ({pct(nb, len(sent))}%).{last_part} Mail providers and spam filters punish this. "
            f"Clean the list before sending more.") if over else ""
    return {"total": len(sent), "bounced": nb, "window": len(win), "window_bounced": wb, "rate": rate, "over": over, "overridden": overridden,
            "blocks": over and not overridden, "text": text, "short": f"{nb} of {len(sent)} bounced ({pct(nb, len(sent))}%)" if sent else ""}


def override_of(s: Session, mc: MetroMailCampaign) -> dict | None:
    v = get_setting(s, f"bounce_override_{mc.id}", None)
    return v if isinstance(v, dict) else None


def override(s: Session, mc: MetroMailCampaign) -> dict:
    """48: "Send anyway (I cleaned the list)": logged; it holds until a NEW bounce arrives (the count it was given for is kept)."""
    r = bounce_rate(s, mc)
    entry = {"at": utcnow().isoformat(), "bounced": r["bounced"], "total": r["total"]}
    put_setting(s, f"bounce_override_{mc.id}", entry)
    log = get_setting(s, "bounce_override_log", []) or []
    put_setting(s, "bounce_override_log", [*log[-49:], {"campaign_id": mc.id, **entry}])
    return entry


# ───────────────────────── 35d: address warnings (suggestions only) ─────────────────────────

def _fold(t: str | None) -> str:
    x = unicodedata.normalize("NFKD", str(t or ""))
    return re.sub(r"[^a-z0-9]", "", "".join(c for c in x if not unicodedata.combining(c)).lower())


def address_shape(email: str | None, first: str | None = "", last: str | None = "") -> str:
    local = str(email or "").strip().lower().split("@")[0]
    if not local:
        return ""
    if re.fullmatch(r"\d+", local):
        return "the part before @ is only digits"
    if len(re.findall(r"[_-]", local)) > 2:
        return "more than 2 underscores or hyphens before @"
    bare = re.sub(r"\+.*$", "", local)
    if bare in ROLE_WORDS:
        return f'"{bare}@" is a role or group address, not a person'
    if re.fullmatch(r"[a-z]+", bare):
        names = [n for n in (_fold(first), _fold(last)) if n]
        if names and not any(n == bare or (len(n) >= 3 and (bare.startswith(n) or n.startswith(bare))) for n in names):
            return f'"{bare}@" is one word and not this person\'s name (it may be a group or someone else)'
    return ""


def quality(s: Session, rows: list[dict]) -> list[dict]:
    """Amber pre-flight lines for the rows due now (never a block)."""
    due = [r for r in rows if r.get("status") == "due"]
    if not due:
        return []
    leads = {l.id: l for l in s.query(MetroLead).filter(MetroLead.id.in_({r["lead_id"] for r in due})).all()}
    bounced = {}
    for (lid,) in s.query(MetroReply.lead_id).filter(MetroReply.kind == "bounce").all():
        l = s.get(MetroLead, lid) if lid else None
        if l and l.email and domain_of(l.email) not in FREE_MAIL:
            bounced.setdefault(domain_of(l.email), set()).add(l.email.lower())
    co, shape = [], []
    for lid in sorted({r["lead_id"] for r in due}):
        l = leads.get(lid)
        if not l or not l.email:
            continue
        others = sorted(a for a in bounced.get(domain_of(l.email), set()) if a != l.email.lower())
        if others:
            co.append(f"{l.full_name or l.email} ({', '.join(others[:2])}{' and more' if len(others) > 2 else ''} at the same company bounced)")
        why = address_shape(l.email, l.first_name, (l.full_name or "").split(" ")[-1] if l.full_name and " " in l.full_name else "")
        if why:
            shape.append(f"{l.full_name or l.email}: {why}")
    out = []
    if co:
        out.append({"level": "warn", "key": "company_bounced", "text": f"The company already bounced (the address pattern may be wrong): {'; '.join(co[:5])}"
                                                                       + (f"; and {len(co) - 5} more" if len(co) > 5 else "") + "."})
    if shape:
        out.append({"level": "warn", "key": "address_shape", "text": f"Check these addresses (suggestions, nothing is held): {'; '.join(shape[:5])}"
                                                                     + (f"; and {len(shape) - 5} more" if len(shape) > 5 else "") + "."})
    return out
