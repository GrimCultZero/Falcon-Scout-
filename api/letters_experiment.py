# -*- coding: utf-8 -*-
"""Task 14 Part 2 G (2026-12-09): the "Short reply" vs "Standard" letter experiment. RECORD-ONLY.

Nothing here writes or changes a letter. It records, per generation and then per proposal:
  letter_variant      "short_reply" | "standard"            (NOT proposals.style_variant: that column holds the T13
                                                             opening-shape class and feeds the /style-variants card)
  variant_suggested   what Falcon Scout suggested for a job scored 5+ ("short_reply" | "standard"), else NULL
  observation_source  "owner" (typed in the Short reply box) | "generated" | NULL (standard letters)
  variant_reason      Task 19.2: "alternation" | "multi_part" (a posting with 3+ scope items gets "standard" by rule and
                      does not advance the alternation); NULL on rows from before 2026-12-14 (all of them alternation)
  first_line_rule     1 = direct price / scope / timing / availability questions answered first,
                      2 = agency replacement (keeps + checks first), 3 = the observation; NULL for standard
  minutes_post_to_send  job posted_date -> proposal submitted_at, whole minutes (NULL when either is unknown)
  boosted             connects bid > the job's base connects (jobs.connects_required); NULL when either is unknown
  reply_quality       "qualified" | "polite" | "none"; set by rule when the first client reply text arrives,
                      unless the owner set it by hand (reply_quality_source = "manual")
  reply_first_sentence  the first substantive sentence of the client's first reply (written once)

Why the generations row carries the letter fields: the generation is what exists when the letter is written;
/proposal-submitted links the latest generation made before the submission (generations.link_latest) and the
fields are copied onto the proposal then, immutable once set. A chat edit is recorded as a "chat" generation and
inherits the variant of the job's latest generation, so a chat-edited Short reply stays a Short reply.
"""
import json
import re
import statistics
from datetime import datetime, timezone

VARIANTS = ("short_reply", "standard")
OBS_SOURCES = ("owner", "generated")
REPLY_QUALITIES = ("qualified", "polite", "none")
SUGGEST_MIN_SCORE = 5
LOW_SAMPLE_N = 30
FAST_SEND_MINUTES = 6 * 60
POS = frozenset({"replied", "interviewing", "hired"})
REACHED_VIEWED = POS | {"viewed"}
LETTER_FIELDS = ("letter_variant", "variant_suggested", "variant_reason", "observation_source", "first_line_rule")
REASONS = ("alternation", "multi_part")
MULTI_PART_MIN_ITEMS = 3        # lettersV2.js MULTI_PART_MIN_ITEMS


def _naive_utc(dt):
    if dt is None:
        return None
    if isinstance(dt, str):
        s = dt.strip().replace("Z", "+00:00")
        s = re.sub(r"([+-]\d{2})(\d{2})$", r"\1:\2", s)          # "2026-12-09T20:25:17+0000"
        try:
            dt = datetime.fromisoformat(s)
        except ValueError:
            return None
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def clean_meta(data) -> dict:
    """The letter fields of a /generations body; anything malformed is NULL."""
    d = data or {}
    v = str(d.get("letter_variant") or "").strip()
    s = str(d.get("variant_suggested") or "").strip()
    o = str(d.get("observation_source") or "").strip()
    why = str(d.get("variant_reason") or "").strip()
    try:
        r = int(d.get("first_line_rule"))
    except (TypeError, ValueError):
        r = None
    return {
        "letter_variant": v if v in VARIANTS else None,
        "variant_suggested": s if s in VARIANTS else None,
        "variant_reason": why if why in REASONS and s in VARIANTS else None,
        "observation_source": o if o in OBS_SOURCES and v == "short_reply" else None,
        "first_line_rule": r if r in (1, 2, 3) and v == "short_reply" else None,
    }


def inherit_for_chat(session, Generation, job_id, meta: dict) -> dict:
    """A chat edit keeps the variant of the job's latest generation when the body names none."""
    if meta.get("letter_variant"):
        return meta
    prev = (session.query(Generation).filter(Generation.job_id == job_id, Generation.letter_variant.isnot(None))
            .order_by(Generation.ts.desc(), Generation.id.desc()).first())
    if prev is None:
        return meta
    return {f: getattr(prev, f) for f in LETTER_FIELDS}


def minutes_post_to_send(posted_date, submitted_at):
    p, s = _naive_utc(posted_date), _naive_utc(submitted_at)
    if p is None or s is None or s < p:
        return None
    return int((s - p).total_seconds() // 60)


def boosted(connects_bid, base_connects):
    """True when the owner bid more connects than the job's base cost (a boost); None when either is unknown."""
    try:
        bid, base = int(connects_bid), int(base_connects)
    except (TypeError, ValueError):
        return None
    if bid <= 0 or base <= 0:
        return None
    return bid > base


def fill_snapshot(proposal, job, gen, submitted_at=None) -> list:
    """At submit: copy the linked generation's letter fields and derive the timing / boost fields. Empty fields only."""
    wrote = []
    sub = submitted_at if submitted_at is not None else getattr(proposal, "submitted_at", None)
    values = {}
    if gen is not None:
        values.update({f: getattr(gen, f, None) for f in LETTER_FIELDS})
    values["minutes_post_to_send"] = minutes_post_to_send(getattr(job, "posted_date", None), sub)
    values["boosted"] = boosted(getattr(proposal, "connects_bid", None), getattr(job, "connects_required", None))
    for name, value in values.items():
        if value is not None and getattr(proposal, name, None) is None:
            setattr(proposal, name, value)
            wrote.append(name)
    return wrote


# ── reply quality ─────────────────────────────────────────────────────────────
# qualified: the client moves the job forward: shares account / site details, scope or budget, asks about
# availability, a next step, a call or the price, or says to go ahead. polite: thanks / acknowledgement / a
# no only. A question back to Artem about the work counts as qualified. The owner can override in Outcomes.
_QUALIFIED_RE = re.compile(
    r"\b(?:access|login|log\s*in|credentials|invite\s+you|add(?:ed)?\s+you|manager\s+account|mcc|account\s+id|"
    r"our\s+(?:site|website|store|account|url|budget|ads?\s+account)|https?://|www\.|\.com\b|"
    r"budget|spend(?:ing)?\s+(?:is|of|about|around)|per\s+month|/mo\b|scope|deliverables?|timeline|deadline|"
    r"available|availability|when\s+can\s+you|how\s+soon|start\s+(?:date|on|this|next|tomorrow|today|asap)|"
    r"next\s+step|schedule|a\s+call|hop\s+on|zoom|meet|chat\s+(?:more|further)|interview|"
    r"how\s+much|price|pricing|rate|quote|cost|"
    r"go\s+ahead|proceed|let'?s\s+(?:do|start|move|go)|sounds\s+good,?\s+(?:let|please)|hire\s+you|send\s+(?:you\s+)?(?:an?\s+)?(?:offer|contract))\b", re.I)
_POLITE_RE = re.compile(
    r"\b(?:thanks?|thank\s+you|appreciate|got\s+it|noted|received|will\s+(?:review|get\s+back|be\s+in\s+touch|let\s+you\s+know)|"
    r"went\s+(?:with|another)|hired\s+(?:someone|another)|no\s+longer|not\s+(?:moving|interested|a\s+fit)|filled|closed)\b", re.I)
_GREETING_ONLY_RE = re.compile(r"^\s*(?:hi|hello|hey|dear|good\s+(?:morning|afternoon|evening))\b[^.!?\n]{0,40}[,.!]?\s*$", re.I)


def _sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", str(text or "")) if s and s.strip()]


def classify_reply(text):
    """The rule: qualified / polite for a reply text; None when there is no reply."""
    t = str(text or "").strip()
    if not t:
        return None
    if _QUALIFIED_RE.search(t):
        return "qualified"
    if "?" in t and not re.fullmatch(r"[^?]*\b(?:how\s+are\s+you|hope\s+you(?:'re|\s+are)\s+well)\b[^?]*\?\s*", t, re.I):
        return "qualified"
    return "polite"


def first_substantive_sentence(text):
    """The first sentence that is not a bare greeting ("Hi Artem,") or a bare thanks."""
    for s in _sentences(text):
        if _GREETING_ONLY_RE.match(s):
            continue
        if re.fullmatch(r"(?:thanks?|thank\s+you)(?:\s+(?:so\s+much|for\s+(?:your|the)\s+(?:proposal|application|reply|message)))?[.!]?", s, re.I):
            continue
        return s[:300]
    sents = _sentences(text)
    return sents[0][:300] if sents else None


def apply_reply(proposal, text) -> None:
    """When the client's reply text arrives: the rule sets reply_quality (never over a manual value) and the first
    sentence, both written once (the FIRST reply is what counts, DASHBOARD_HANDOFF.md)."""
    t = str(text or "").strip()
    if not t:
        return
    if getattr(proposal, "reply_first_sentence", None) is None:
        proposal.reply_first_sentence = first_substantive_sentence(t)
    if getattr(proposal, "reply_quality_source", None) != "manual" and getattr(proposal, "reply_quality", None) is None:
        proposal.reply_quality = classify_reply(t)
        proposal.reply_quality_source = "auto"


def install_reply_listener(Proposal):
    """Every write of proposals.client_reply_text (inbox sync, status sync, the extension, the Outcomes form) runs
    apply_reply. One hook instead of six call sites."""
    from sqlalchemy import event
    if getattr(Proposal, "_letters_v2_reply_hook", False):
        return
    @event.listens_for(Proposal.client_reply_text, "set")
    def _on_reply(target, value, oldvalue, initiator):          # noqa: ARG001
        apply_reply(target, value)
    Proposal._letters_v2_reply_hook = True


def set_manual_quality(proposal, value) -> None:
    """The owner's override in Outcomes. None/"" goes back to the rule."""
    v = str(value or "").strip().lower()
    if v in REPLY_QUALITIES:
        proposal.reply_quality, proposal.reply_quality_source = v, "manual"
    else:
        proposal.reply_quality, proposal.reply_quality_source = classify_reply(getattr(proposal, "client_reply_text", None)), "auto"


# ── the A/B suggestion ────────────────────────────────────────────────────────

def job_score(job):
    try:
        return int((json.loads(job.last_analysis_json or "{}") or {}).get("score"))
    except (TypeError, ValueError, AttributeError):
        return None


def suggest_variant(session, Generation, job, scope_items=None):
    """Jobs scored 5+: alternate. A job keeps the suggestion it was given; a new job gets the opposite of the
    latest ALTERNATION suggestion recorded for another job ("short_reply" first).

    Task 19.2: a posting with 3+ scope items (the frontend counts them with lettersV2.postingScopeItems and passes
    `scope_items`) gets "standard" by rule, source "multi_part", and does NOT advance the alternation: the next simple
    job continues as if this one was not there. A 60-110 word Short reply cannot carry a six-part brief (job 28883)."""
    score = job_score(job)
    if score is None or score < SUGGEST_MIN_SCORE:
        return {"suggested": None, "score": score, "reason": "only jobs scored 5+ get a suggestion", "source": None}
    own = (session.query(Generation).filter(Generation.job_id == job.id, Generation.variant_suggested.isnot(None))
           .order_by(Generation.id.asc()).first())
    if own is not None:
        return {"suggested": own.variant_suggested, "score": score, "reason": "already suggested for this job",
                "source": getattr(own, "variant_reason", None) or "alternation"}
    try:
        n = int(scope_items) if scope_items is not None else None
    except (TypeError, ValueError):
        n = None
    if n is not None and n >= MULTI_PART_MIN_ITEMS:
        return {"suggested": "standard", "score": score, "reason": f"multi-part posting ({n} items)", "source": "multi_part"}
    last = (session.query(Generation).filter(Generation.job_id != job.id, Generation.variant_suggested.isnot(None),
                                             (Generation.variant_reason.is_(None)) | (Generation.variant_reason != "multi_part"))
            .order_by(Generation.ts.desc(), Generation.id.desc()).first())
    if last is None:
        return {"suggested": "short_reply", "score": score, "reason": "first suggestion", "source": "alternation"}
    nxt = "standard" if last.variant_suggested == "short_reply" else "short_reply"
    return {"suggested": nxt, "score": score, "reason": f"alternating (last: {last.variant_suggested})", "source": "alternation"}


# ── the Dashboard card ────────────────────────────────────────────────────────

def _pct(k, n):
    return round(100.0 * k / n, 1) if n else None


def _quality(p):
    """The reply quality the card counts: the stored value, else the rule on the reply text, else "none"."""
    q = p.get("reply_quality")
    if q in REPLY_QUALITIES:
        return q
    replied = p.get("first_reply_at") is not None or p.get("status") in POS
    if not replied:
        return "none"
    return classify_reply(p.get("client_reply_text")) or "polite"


def _cell(rows):
    n = len(rows)
    mins = [r["minutes_post_to_send"] for r in rows if r.get("minutes_post_to_send") is not None]
    known_boost = [r for r in rows if r.get("boosted") is not None]
    q = [_quality(r) for r in rows]
    return {
        "n": n,
        "low_sample": n < LOW_SAMPLE_N,
        "opened_pct": _pct(sum(1 for r in rows if r.get("status") in REACHED_VIEWED), n),
        "qualified_pct": _pct(q.count("qualified"), n),
        "polite_pct": _pct(q.count("polite"), n),
        "hires": sum(1 for r in rows if r.get("status") == "hired"),
        "median_minutes_post_to_send": statistics.median(mins) if mins else None,
        "boosted_share_pct": _pct(sum(1 for r in known_boost if r["boosted"]), len(known_boost)),
        "boost_known_n": len(known_boost),
    }


def _from_alternation(p):
    """Task 19.2: the variants are compared only on jobs whose suggestion came from the alternation (NULL reason =
    a row from before 2026-12-14, when every suggestion was alternation). Multi-part postings get "standard" by rule
    and jobs scored under 5 get no suggestion: neither was assigned at random, so neither is in the comparison."""
    return bool(p.get("variant_suggested")) and p.get("variant_reason") != "multi_part"


def experiment_card(proposals):
    """proposals: dicts with letter_variant, variant_suggested, variant_reason, status, first_reply_at,
    client_reply_text, reply_quality, minutes_post_to_send, boosted. Auto-captured rows and proposals with no variant
    are not in the experiment; the variant rows count alternation jobs only (19.2)."""
    all_rows = [p for p in proposals if p.get("letter_variant") in VARIANTS and not p.get("auto_captured")]
    rows = [p for p in all_rows if _from_alternation(p)]
    multi = [p for p in all_rows if p.get("variant_reason") == "multi_part"]
    out = {"variants": [], "fair": [], "low_sample_n": LOW_SAMPLE_N,
           "note": ("Per variant: proposals sent from a letter of that variant, on jobs where the suggestion came from the "
                    "alternation (multi-part postings get Standard by rule and are counted apart). Opened = viewed / "
                    "replied / interviewing / hired. Qualified / polite = the first reply's quality (rule, or the owner's "
                    "override in Outcomes). Under n = 30 a variant shows \"not enough data\". Second row: only letters sent "
                    "within 6 h of posting and not boosted, so speed and boosts do not decide the comparison.")}
    out["multi_part"] = {"n": len(multi), "standard": sum(1 for p in multi if p["letter_variant"] == "standard"),
                         "short_reply": sum(1 for p in multi if p["letter_variant"] == "short_reply")}
    out["not_compared_no_suggestion"] = sum(1 for p in all_rows if not p.get("variant_suggested"))
    for v in VARIANTS:
        mine = [p for p in rows if p["letter_variant"] == v]
        out["variants"].append({"variant": v, **_cell(mine)})
        fair = [p for p in mine if p.get("minutes_post_to_send") is not None and p["minutes_post_to_send"] <= FAST_SEND_MINUTES
                and p.get("boosted") is False]
        out["fair"].append({"variant": v, **_cell(fair)})
    out["suggested_vs_used"] = {
        "followed": sum(1 for p in all_rows if p.get("variant_suggested") and p["variant_suggested"] == p["letter_variant"]),
        "overridden": sum(1 for p in all_rows if p.get("variant_suggested") and p["variant_suggested"] != p["letter_variant"]),
        "no_suggestion": sum(1 for p in all_rows if not p.get("variant_suggested")),
    }
    return out
