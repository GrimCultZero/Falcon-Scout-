# -*- coding: utf-8 -*-
"""Task 22 (owner, 2026-12-16): fit and spend. RECORD-ONLY: nothing here writes or blocks a letter or a send.

The owner's data (ChatGPT audit, verified on the DB): Oct-Dec 2026, 219 proposals, an average Connects bid of 40.6, and
43 proposals to jobs with 50+ applicants that got 1 reply. Letters are not the main problem: Connects go to jobs that
cannot be won. The owner: "I'm not willing to spend more than 200 connects daily."

  22.1  audit_price: the Google Ads audit price a letter offers (150 since 2026-12-16, 300 before), for the price test
  22.2  crowded():  the live "50+ applicants" figures the fit warning quotes (computed, never hard-coded)
  22.3  connects_today() / connects_weekly(): the header chip (Kyiv day, limit 200) and the Dashboard's 4-week line
  22.6  time-to-apply / boosted / applicants tables, and hires_by_month() from the owner's manual "Hired" control

"A reply" here is the Calibration / bid-signals definition: first_reply_at is set, or the status reached
replied / interviewing / hired (calibration.POS). The DASHBOARD_HANDOFF.md period cards are not touched.
"""
import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

OWNER_TZ = ZoneInfo("Europe/Kyiv")
CONNECTS_DAILY_LIMIT = 200
CONNECTS_AMBER_AT = 150
CROWDED_BAND = "50+"
CROWDED_SINCE = "2026-10-01"           # the audit's window: "since October"
AUDIT_PRICE = 150
AUDIT_PRICE_OLD = 300
AUDIT_PRICE_TEST_SINCE = "2026-12-16"  # the $150 test starts (lettersV2.js AUDIT_PRICE_TEST_SINCE)
AUDIT_OLD_COMPARE_SINCE = "2026-11-01" # the $300 letters it is compared with
AUDIT_OWNER_CHOICE_SINCE = "2026-12-30" # Task 25.5: the owner may set another price per client from here on
CONTRACT_TYPES = ("hourly", "fixed", "retainer")
POS = frozenset({"replied", "interviewing", "hired"})
LOW_SAMPLE_N = 30


def _naive_utc(dt):
    if dt is None:
        return None
    if isinstance(dt, str):
        s = dt.strip().replace("Z", "+00:00")
        s = re.sub(r"([+-]\d{2})(\d{2})$", r"\1:\2", s)
        try:
            dt = datetime.fromisoformat(s)
        except ValueError:
            return None
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def replied(p: dict) -> bool:
    return p.get("first_reply_at") is not None or p.get("status") in POS


def sent_at(p: dict):
    """The send clock: submitted_at, else sent_at (the Dashboard's _ref())."""
    return _naive_utc(p.get("submitted_at")) or _naive_utc(p.get("sent_at"))


# ── 22.1 the audit price a letter offers ──────────────────────────────────────
_NOT_FEE_AFTER = r"(?!\s*(?:/|per\b|a\s+(?:mo|month|day|week)\b|monthly|(?:in\s+)?(?:ad\s+)?(?:spend|budget)))"
_PRICE_RE = re.compile(r"\$\s?(150|300)\b" + _NOT_FEE_AFTER)
_SEO_AUDIT_RE = re.compile(r"\b(?:seo|technical|site)\s+audit", re.I)
# a Google Ads audit OFFER with no figure ("I can run a full audit of your Google Ads account within 1 working day",
# "I'm attaching a recent Google Ads audit sample")
_ADS_AUDIT_OFFER_RE = re.compile(
    r"\b(?:i\s+(?:can|could|would|will)|i['’](?:d|ll)|happy\s+to|ready\s+to)\b[^.!?\n]{0,70}\baudit\b[^.!?\n]{0,60}\b(?:google\s+ads|ppc|ads?\s+account|account|campaigns?)\b"
    r"|\b(?:google\s+ads|ppc)\s+(?:account\s+)?audit\b[^.!?\n]{0,60}\b(?:within|in)\s+(?:1|one)\s+working\s+day\b"
    r"|\baudit\s+of\s+your\s+google\s+ads\b"
    r"|\battach\w*\b[^.!?\n]{0,50}\bgoogle\s+ads\s+audit\s+sample\b", re.I)


def audit_price_stated(text):
    """150 or 300 when the letter states a Google Ads audit price (same sentence as "audit", not an SEO audit)."""
    t = str(text or "")
    for m in _PRICE_RE.finditer(t):
        a = max(t.rfind(".", 0, m.start()), t.rfind("\n", 0, m.start())) + 1
        ends = [i for i in (t.find(".", m.end()), t.find("\n", m.end())) if i != -1]
        sent = t[a:min(ends) if ends else len(t)]
        if re.search(r"\baudit", sent, re.I) and not _SEO_AUDIT_RE.search(sent):
            return int(m.group(1))
        # "I can run a full audit of your Google Ads account ... . $150 flat, delivered ...": the price opens its own sentence
        before = t[max(0, m.start() - 200):m.start()]
        if re.search(r"(?:^|[.!?]\s+|\n\s*)$", before) and re.search(r"\baudit", before, re.I) \
                and not re.search(r"\b(?:seo|technical|site)\s+audit\b[^.!?]*$", before, re.I):
            return int(m.group(1))
    return None


def audit_price_offered(text, written_at=None):
    """The Google Ads audit price a letter offers: the figure it states, else (an audit offered with no figure) the price
    in force when it was written (150 from 2026-12-16, 300 before). None when no Google Ads audit is offered."""
    stated = audit_price_stated(text)
    if stated is not None:
        return stated
    if not _ADS_AUDIT_OFFER_RE.search(str(text or "")):
        return None
    w = _naive_utc(written_at)
    if w is None:
        return AUDIT_PRICE
    return AUDIT_PRICE if w >= datetime.fromisoformat(AUDIT_PRICE_TEST_SINCE) else AUDIT_PRICE_OLD


def clean_fit(data) -> dict:
    """The 22.2 fields of a letter-record body: fit_override (bool or NULL) and fit_warnings (the codes, comma-joined)."""
    d = data or {}
    fo = d.get("fit_override")
    codes = d.get("fit_warnings")
    if isinstance(codes, list):
        codes = ",".join(str(c).strip() for c in codes if str(c).strip())[:400] or None
    else:
        codes = (str(codes).strip()[:400] or None) if codes else None
    return {"fit_override": bool(fo) if fo is not None else None, "fit_warnings": codes}


def audit_price_test(rows, now=None):
    """Dashboard line: letters at $150 since 2026-12-16 vs letters at $300 since 2026-11-01, with replies.
    rows: dicts with status, first_reply_at, submitted_at / sent_at, audit_price (stored) and sent_text."""
    new_since = datetime.fromisoformat(AUDIT_PRICE_TEST_SINCE)
    old_since = datetime.fromisoformat(AUDIT_OLD_COMPARE_SINCE)
    out = {"new": {"price": AUDIT_PRICE, "since": AUDIT_PRICE_TEST_SINCE, "letters": 0, "replies": 0},
           "old": {"price": AUDIT_PRICE_OLD, "since": AUDIT_OLD_COMPARE_SINCE, "letters": 0, "replies": 0}}
    for p in rows:
        at = sent_at(p)
        if at is None:
            continue
        price = p.get("audit_price") or audit_price_offered(p.get("sent_text"), at)
        # from AUDIT_OWNER_CHOICE_SINCE a $300 letter is a price the owner chose for that client (Task 25.5), not the old price
        key = ("new" if price == AUDIT_PRICE and at >= new_since
               else "old" if price == AUDIT_PRICE_OLD and old_since <= at < datetime.fromisoformat(AUDIT_OWNER_CHOICE_SINCE) else None)
        if key:
            out[key]["letters"] += 1
            out[key]["replies"] += int(replied(p))
    out["line"] = (f"Audit ${AUDIT_PRICE} test since {AUDIT_PRICE_TEST_SINCE}: {out['new']['letters']} letters, {out['new']['replies']} replies"
                   f" · ${AUDIT_PRICE_OLD} letters since {AUDIT_OLD_COMPARE_SINCE}: {out['old']['letters']} letters, {out['old']['replies']} replies")
    return out


# ── 22.2 the crowded-job figures ──────────────────────────────────────────────
def crowded(rows, since=CROWDED_SINCE):
    """Proposals sent since `since` whose applicants band at send was 50+, and how many replied."""
    s = datetime.fromisoformat(since)
    n = r = 0
    for p in rows:
        at = sent_at(p)
        if at is None or at < s or p.get("applicants_band") != CROWDED_BAND:
            continue
        n += 1
        r += int(replied(p))
    return {"since": since, "band": CROWDED_BAND, "proposals": n, "replies": r}


# ── 22.3 Connects ─────────────────────────────────────────────────────────────
def kyiv_day_bounds(now=None):
    """[start, end) of the owner's current Kyiv day, as naive UTC."""
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    local = now.astimezone(OWNER_TZ)
    start = local.replace(hour=0, minute=0, second=0, microsecond=0)
    end = (start + timedelta(days=1)).replace(tzinfo=None)
    end = end.replace(tzinfo=OWNER_TZ)                 # DST-safe: midnight of the next local day
    return (start.astimezone(timezone.utc).replace(tzinfo=None), end.astimezone(timezone.utc).replace(tzinfo=None),
            start.date().isoformat())


def connects_of(p: dict):
    """The connects a proposal spent: connects_bid, else bid_amount when its currency is Connects."""
    if p.get("connects_bid") is not None:
        try:
            return int(p["connects_bid"])
        except (TypeError, ValueError):
            return None
    if str(p.get("bid_currency") or "").strip().lower() == "connects":
        m = re.fullmatch(r"\d+", str(p.get("bid_amount") or "").strip())
        return int(m.group(0)) if m else None
    return None


def connects_today(rows, now=None):
    a, b, day = kyiv_day_bounds(now)
    spent = n = 0
    for p in rows:
        at = _naive_utc(p.get("submitted_at"))
        if at is None or not (a <= at < b):
            continue
        c = connects_of(p)
        if c is None:
            continue
        spent += c
        n += 1
    level = "red" if spent >= CONNECTS_DAILY_LIMIT else "amber" if spent >= CONNECTS_AMBER_AT else "ok"
    return {"day": day, "spent": spent, "proposals": n, "limit": CONNECTS_DAILY_LIMIT, "amber_at": CONNECTS_AMBER_AT, "level": level}


def connects_weekly(rows, now=None, weeks=4):
    """The last `weeks` Kyiv weeks (Monday start, the current week included): Connects spent, proposals, replies,
    Connects per reply (None when no reply). By the send clock (submitted_at)."""
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    local = now.astimezone(OWNER_TZ)
    monday = (local - timedelta(days=local.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    out = []
    for k in range(weeks - 1, -1, -1):
        s_local = (monday - timedelta(weeks=k)).replace(tzinfo=None)
        e_local = s_local + timedelta(weeks=1)
        s = s_local.replace(tzinfo=OWNER_TZ).astimezone(timezone.utc).replace(tzinfo=None)
        e = e_local.replace(tzinfo=OWNER_TZ).astimezone(timezone.utc).replace(tzinfo=None)
        spent = n = rep = 0
        unknown = 0
        for p in rows:
            at = _naive_utc(p.get("submitted_at")) or _naive_utc(p.get("sent_at"))
            if at is None or not (s <= at < e):
                continue
            n += 1
            rep += int(replied(p))
            c = connects_of(p)
            if c is None:
                unknown += 1
            else:
                spent += c
        out.append({"week_start": s_local.date().isoformat(), "connects": spent, "proposals": n, "replies": rep,
                    "connects_per_reply": round(spent / rep, 1) if rep else None, "connects_unknown": unknown})
    return {"weeks": out}


# ── 22.6 data tables ──────────────────────────────────────────────────────────
TIME_BANDS = (("<1h", 0, 60), ("1-3h", 60, 180), ("3-12h", 180, 720), ("12-24h", 720, 1440), (">24h", 1440, None))


def time_band(minutes):
    if minutes is None:
        return None
    for label, lo, hi in TIME_BANDS:
        if minutes >= lo and (hi is None or minutes < hi):
            return label
    return None


def _cell(label, items):
    n = len(items)
    r = sum(1 for p in items if replied(p))
    return {"group": label, "proposals": n, "replies": r, "reply_rate_pct": round(100 * r / n, 1) if n else None,
            "low_sample": n < LOW_SAMPLE_N}


def table(rows, keyfn, order):
    groups = {k: [] for k in order}
    unknown = []
    for p in rows:
        k = keyfn(p)
        (groups.setdefault(k, []) if k is not None else unknown).append(p)
    cells = [_cell(k, v) for k, v in groups.items() if v]
    if unknown:
        cells.append(_cell("unknown", unknown))
    return cells


def data_tables(rows, since="2026-05-01"):
    """22.6 report tables, May-Dec by default: time to apply, boosted vs not, applicants band."""
    s = datetime.fromisoformat(since)
    rs = [p for p in rows if (sent_at(p) or datetime.min) >= s]
    return {
        "since": since, "n": len(rs),
        "time_to_apply": table(rs, lambda p: time_band(p.get("minutes_post_to_send")), [b[0] for b in TIME_BANDS]),
        "boosted": table(rs, lambda p: None if p.get("boosted") is None else ("boosted" if p["boosted"] else "not boosted"),
                         ("boosted", "not boosted")),
        "applicants": table(rs, lambda p: p.get("applicants_band"), ("<5", "5-10", "10-15", "15-20", "20-50", "50+")),
    }


# ── 22.6 hires and money ──────────────────────────────────────────────────────
def parse_money(v):
    """The owner's contract value as a number: "1,200", "$1.2k", "600/mo" -> 1200.0 / 1200.0 / 600.0. None when empty."""
    m = re.search(r"(\d[\d,]*(?:\.\d+)?)\s*([kK])?", str(v or ""))
    if not m:
        return None
    return float(m.group(1).replace(",", "")) * (1000 if m.group(2) else 1)


def clean_hire(data) -> dict:
    d = data or {}
    t = str(d.get("contract_type") or "").strip().lower()
    return {"hired": bool(d.get("hired")), "contract_value": (str(d.get("contract_value")).strip()[:60] or None)
            if d.get("contract_value") not in (None, "") else None,
            "contract_type": t if t in CONTRACT_TYPES else None}


def hires_by_month(rows):
    """Hires and contract value by the Kyiv month of the hire (hired_at, else the status change, else the send date).
    rows: dicts with status, hired_at, status_updated_at, submitted_at / sent_at, contract_value, contract_type."""
    months = {}
    for p in rows:
        if p.get("status") != "hired" and not p.get("hired_at"):
            continue
        at = _naive_utc(p.get("hired_at")) or _naive_utc(p.get("status_updated_at")) or sent_at(p)
        if at is None:
            continue
        key = at.replace(tzinfo=timezone.utc).astimezone(OWNER_TZ).strftime("%Y-%m")
        m = months.setdefault(key, {"month": key, "hires": 0, "revenue": 0.0, "by_type": {}, "no_value": 0})
        m["hires"] += 1
        v = parse_money(p.get("contract_value"))
        if v is None:
            m["no_value"] += 1
        else:
            m["revenue"] += v
            t = p.get("contract_type") or "unspecified"
            m["by_type"][t] = m["by_type"].get(t, 0.0) + v
    return {"months": [months[k] for k in sorted(months)]}


def fill_snapshot(proposal, gen, submitted_at=None) -> list:
    """At submit (record-only, empty fields only): the audit price, fit override and warnings of the linked
    generation; the audit price falls back to what the sent text itself offers (the letter the client read)."""
    wrote = []
    sub = submitted_at if submitted_at is not None else getattr(proposal, "submitted_at", None)
    sent_price = audit_price_offered(getattr(proposal, "sent_text", None), sub)
    chosen = getattr(gen, "audit_price", None)
    if chosen and re.search(r"\$\s?" + f"{int(chosen):,}".replace(",", ",?") + r"\b", str(getattr(proposal, "sent_text", None) or "")):
        sent_price = int(chosen)                      # Task 25.5: the owner's own audit price for this client ($750) is in the letter
    values = {
        "audit_price": sent_price if sent_price is not None else getattr(gen, "audit_price", None),
        "fit_override": getattr(gen, "fit_override", None),
        "fit_warnings": getattr(gen, "fit_warnings", None),
    }
    for name, value in values.items():
        if value is not None and getattr(proposal, name, None) is None:
            setattr(proposal, name, value)
            wrote.append(name)
    return wrote


def apply_hire(proposal, data, now=None) -> None:
    """The owner's manual "Hired" control (22.6). hired=True: status hired, hired_at stamped once, value and type kept.
    hired=False: clears hired_at and the type (the status is the owner's to change in the dropdown)."""
    h = clean_hire(data)
    now = now or datetime.now(timezone.utc)
    if h["hired"]:
        if proposal.status != "hired":
            proposal.status = "hired"
            proposal.status_updated_at = now
        if proposal.hired_at is None:
            proposal.hired_at = now
        if "contract_value" in (data or {}):
            proposal.contract_value = h["contract_value"]
        if "contract_type" in (data or {}):
            proposal.contract_type = h["contract_type"]
    else:
        proposal.hired_at = None
        proposal.contract_type = None
