"""P7 Part C: the mini-audit draft (METRO_PLAN Phase 6 item 3; METRO_TASK P7 C).

The Direct line's chains promise a free mini-audit. Metro drafts it from what it ALREADY stored, for the team to finish:
rule-based, no model call, no new scraping. One page:

  who      - who it is for (the lead, the company, where and what it is), each from a stored field;
  checked  - what we checked, each with its source and date (website scan, PageSpeed, Ads Transparency, Business Profile,
             LinkedIn, Metro's hooks); a source with no reading says "Not checked yet", never a guess;
  found    - what we found, each line tied to a stored fact (the fact's source and date travel with it);
  why      - why it matters, a FIXED wording per finding type (audit_words.py; no numbers, P4d voice);
  wins     - 3 quick wins picked from the findings (audit_words rank);
  by_hand  - "Check by hand before sending" (Ahrefs, page speed, Search Console, the live site, every source not checked).

Every line is {id, text, source, at, kind}. The team edits a line (kept by its id in `edits_json`; None = removed), adds lines
(`extra_json`), writes an opening note, picks an IT Force case from the case list. "Draft again" rebuilds Metro's lines from the
stored data and keeps every hand edit; an edit whose line is gone stays, marked as such. Statuses: draft -> finished -> sent (date).
Agency line: not now (their pilot audit is for a client of theirs we have no data on).
"""
from __future__ import annotations

import html
import json
import re
from datetime import datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import audit_words as W
from .db import (MetroAudit, MetroCampaign, MetroCaseLink, MetroCompany, MetroCrmCard, MetroHook, MetroLead, MetroReply, utcnow)
from .gate import today as kyiv_today

SECTIONS = ("who", "checked", "found", "why", "wins", "by_hand")
TITLES = {"who": "Who it is for", "checked": "What we checked", "found": "What we found", "why": "Why it matters",
          "wins": "3 quick wins", "by_hand": "Check by hand before sending"}
STATUSES = ("draft", "finished", "sent")
FEW_REVIEWS = 20                 # fewer = a finding (a rule threshold; the line itself shows the stored count only)
LOW_RATING = 4.2
SLOW_SCORE = 50
STALE_DAYS = 365
MAX_HOOKS = 5
WINS = 3
AUDIT_ASK = re.compile(r"\b(?:mini[- ]?)?audit\b|\bsend (?:it|that|them|this) over\b|\bgo ahead\b", re.I)
POLISH_REASON = "Polish with Claude: later. The CLI bridge is not available (unpaid), so nothing here calls a model."
NOT_DIRECT = ("The mini-audit draft is for the Direct line only. Agency line: not now (their pilot audit is for a client of theirs "
              "we have no data on).")


class AuditError(ValueError):
    pass


def _j(raw, default):
    if isinstance(raw, (dict, list)):
        return raw
    try:
        v = json.loads(raw) if raw else default
    except (TypeError, ValueError):
        return default
    return v if isinstance(v, type(default)) else default


def _day(dt) -> str | None:
    if dt is None:
        return None
    if isinstance(dt, str):
        return dt[:10]
    return dt.strftime("%Y-%m-%d")


def _plural(n, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def is_direct(s: Session, lead: MetroLead) -> bool:
    camp = s.get(MetroCampaign, lead.campaign_id) if lead.campaign_id else None
    return bool(camp and camp.type == "niche")


def _line(sec: str, key: str, text: str, source: str, at, kind: str = "fact", **kw) -> dict:
    return {"id": f"{sec}:{key}", "section": sec, "text": text, "source": source, "at": _day(at), "kind": kind, **kw}


def _snap(company: MetroCompany | None, col: str) -> tuple[dict | None, str | None, bool]:
    """(snapshot, its day, tried): the stored reading of one source, or (None, None, False) when never read."""
    if company is None:
        return None, None, False
    raw = getattr(company, f"{col}_json")
    at = getattr(company, f"{col}_at")
    if raw is None:
        return None, None, False
    d = _j(raw, {})
    return (d if d.get("ok") else None), _day(at), True


# ───────────────────────── Metro's draft ─────────────────────────

def draft(s: Session, lead: MetroLead) -> dict:
    """{section: [line]} from what is stored. Pure reading (no model, no network)."""
    company = s.get(MetroCompany, lead.company_id) if lead.company_id else None
    out = {sec: [] for sec in SECTIONS}
    dom = (company.domain if company else None) or None
    cname = (company.name if company else None) or lead.company_name or "the company"
    imported = lead.created_at
    raw = _j(lead.raw_json, {})
    facts = ((raw.get("mapped") or {}).get("company_facts") or {}) if isinstance(raw, dict) else {}

    # who it is for
    who = lead.full_name or "the contact"
    role = f", {lead.title}" if lead.title else ""
    out["who"].append(_line("who", "person", f"{who}{role}, {cname}" + (f" ({dom})" if dom else ""), "the lead's import", imported))
    where = facts.get("location") or (company.country if company else None) or lead.location
    if where:
        out["who"].append(_line("who", "where", f"Where: {where}", "Linked Helper company facts" if facts.get("location") else "the lead's import",
                                imported))
    ind = facts.get("industry") or facts.get("organization_industry") or (company.industry if company else None)
    if ind:
        out["who"].append(_line("who", "industry", f"Industry on LinkedIn: {ind}", "Linked Helper company facts" if facts else "the lead's import",
                                imported))
    if facts.get("organization_size"):
        out["who"].append(_line("who", "size", f"Company size on LinkedIn: {facts['organization_size']}", "Linked Helper company facts", imported))

    scan, scan_at, scan_tried = _snap(company, "website_scan")
    ps, ps_at, ps_tried = _snap(company, "pagespeed")
    ads, ads_at, ads_tried = _snap(company, "ads")
    gbp, gbp_at, gbp_tried = _snap(company, "gbp")
    ah, ah_at, _ah_tried = _snap(company, "ahrefs")
    lij, lij_at, _ = _snap(company, "linkedin_jobs")
    lip, lip_at, _ = _snap(company, "linkedin_page")
    if gbp and gbp.get("found") and gbp.get("categories"):
        out["who"].append(_line("who", "gbp_category", f"Google lists it as: {', '.join(map(str, gbp['categories'][:3]))}",
                                "Google Business Profile", gbp_at))

    # what we checked
    def checked(key, label, snap, at, tried, what):
        if snap is not None:
            out["checked"].append(_line("checked", key, f"{label}: {what}", label, at))
        elif tried:
            out["checked"].append(_line("checked", key, f"{label}: tried on {at or 'an earlier day'}, no usable answer. {W.NOT_CHECKED}.",
                                        label, at, kind="missing"))
        else:
            out["checked"].append(_line("checked", key, f"{label}: {W.NOT_CHECKED}.", label, None, kind="missing"))
    checked("website", "Website scan", scan, scan_at, scan_tried,
            f"{dom or cname}, pages read: {', '.join((scan or {}).get('pages_read') or []) or 'home'}")
    checked("pagespeed", "PageSpeed (mobile)", ps, ps_at, ps_tried, f"the home page{(' (' + ps['final_url'] + ')') if ps and ps.get('final_url') else ''}")
    checked("ads", "Google Ads Transparency", ads, ads_at, ads_tried, f"ads for {(ads or {}).get('target') or dom or cname}")
    checked("gbp", "Google Business Profile", gbp, gbp_at, gbp_tried, f"a search for {(gbp or {}).get('target') or cname}")
    li_bits = []
    if facts:
        li_bits.append(("Linked Helper company facts", _day(imported)))
    if lip:
        li_bits.append(("the LinkedIn company page", lip_at))
    if lij:
        li_bits.append(("the LinkedIn Jobs page", lij_at))
    if li_bits:
        out["checked"].append(_line("checked", "linkedin", "LinkedIn: " + ", ".join(b for b, _ in li_bits), "LinkedIn",
                                    max(a for _, a in li_bits if a) if any(a for _, a in li_bits) else imported))
    else:
        out["checked"].append(_line("checked", "linkedin", f"LinkedIn: {W.NOT_CHECKED}.", "LinkedIn", None, kind="missing"))
    hooks = _hooks(s, lead)
    if hooks:
        out["checked"].append(_line("checked", "hooks", f"Metro's notes (hooks): {_plural(len(hooks), 'fact', 'facts')}, each with its source",
                                    "Metro hooks", max(h.seen_at for h in hooks)))
    else:
        out["checked"].append(_line("checked", "hooks", f"Metro's notes (hooks): {W.NOT_CHECKED}.", "Metro hooks", None, kind="missing"))

    # what we found (each from a stored fact), why it matters, quick wins
    found: list[tuple[str, dict, str, str | None]] = []           # (type, values, source, at)
    if scan is not None:
        sig = scan.get("signals") or {}
        pages = ", ".join(scan.get("pages_read") or []) or "home"
        has_gtm = bool(sig.get("tag_manager"))
        has_ga = bool(sig.get("ga4") or sig.get("universal_analytics"))
        if ads and ads.get("running") and not sig.get("google_ads") and not has_gtm:
            found.append(("ads_no_tag", {"ads": _plural(ads.get("ads_count") or 0, "ad", "ads") if ads.get("ads_count") else "ads",
                                         "target": ads.get("target") or dom or cname}, "Website scan + Google Ads Transparency", scan_at))
        if not has_ga and not has_gtm:
            found.append(("no_analytics", {"pages": pages}, "Website scan", scan_at))
        tags = [n for k, n in (("ga4", "Google Analytics 4"), ("universal_analytics", "Universal Analytics"), ("tag_manager", "Tag Manager"),
                               ("google_ads", "the Google Ads tag"), ("meta_pixel", "the Meta pixel"), ("call_tracking", "call tracking"))
                if sig.get(k)]
        if tags:
            found.append(("analytics_found", {"tags": ", ".join(tags)}, "Website scan", scan_at))
        b = scan.get("booking") or {}
        if b and not (b.get("form") or b.get("cta") or b.get("tool")):
            found.append(("no_booking", {"pages": pages}, "Website scan", scan_at))
        if "meta_description" in scan and not scan.get("meta_description"):
            found.append(("no_meta_description", {}, "Website scan", scan_at))
        if gbp and gbp.get("found") and scan.get("location_pages") == 0:
            found.append(("no_location_pages", {"service_pages": scan.get("service_pages") or 0}, "Website scan", scan_at))
        blog = scan.get("blog") or {}
        if blog.get("found") and isinstance(blog.get("days_since"), (int, float)) and blog["days_since"] > STALE_DAYS and blog.get("newest_post"):
            found.append(("stale_blog", {"newest": str(blog["newest_post"])[:10]}, "Website scan", scan_at))
        elif blog and blog.get("found") is False:
            found.append(("no_blog", {}, "Website scan", scan_at))
    if ps is not None and isinstance(ps.get("score"), (int, float)):
        lcp = f" (largest content shown after {ps['lcp_ms'] / 1000:.1f} s)" if isinstance(ps.get("lcp_ms"), (int, float)) else ""
        found.append(("slow_mobile" if ps["score"] < SLOW_SCORE else "fast_mobile", {"score": int(ps["score"]), "lcp": lcp}, "PageSpeed (mobile)", ps_at))
    if ads is not None:
        tgt = ads.get("target") or dom or cname
        if ads.get("running"):
            if not any(t == "ads_no_tag" for t, *_ in found):
                found.append(("ads_running", {"ads": _plural(ads.get("ads_count") or 0, "ad", "ads") if ads.get("ads_count") else "ads",
                                              "target": tgt}, "Google Ads Transparency", ads_at))
        else:
            found.append(("no_search_ads", {"target": tgt}, "Google Ads Transparency", ads_at))
    if gbp is not None:
        if not gbp.get("found"):
            found.append(("no_gbp", {"target": gbp.get("target") or cname}, "Google Business Profile", gbp_at))
        else:
            vals = {"name": gbp.get("name") or cname, "rating": gbp.get("rating") if gbp.get("rating") is not None else "not shown",
                    "reviews": _plural(int(gbp.get("review_count") or 0), "review", "reviews")}
            if gbp.get("claimed") is False:
                found.append(("gbp_unclaimed", vals, "Google Business Profile", gbp_at))
            rc, rt = gbp.get("review_count"), gbp.get("rating")
            if isinstance(rt, (int, float)) and rt < LOW_RATING and rc:
                found.append(("low_rating", vals, "Google Business Profile", gbp_at))
            elif isinstance(rc, (int, float)) and rc < FEW_REVIEWS:
                found.append(("few_reviews", vals, "Google Business Profile", gbp_at))
            else:
                found.append(("gbp_ok", vals, "Google Business Profile", gbp_at))
    if lij is not None:
        from .liscrape import PPC_ROLE
        for job in (lij.get("jobs") or [])[:2]:
            t = str((job or {}).get("title") or "")
            if t and PPC_ROLE.search(t):
                found.append(("hiring_ppc", {"title": t}, "LinkedIn Jobs", lij_at))
                break

    for typ, vals, src, at in found:
        spec = W.FINDINGS.get(typ)
        text = (spec["found"] if spec else W.INFO[typ]).format(**vals)
        out["found"].append(_line("found", typ, text, src, at, kind="finding" if spec else "info", type=typ))
        if spec:
            out["why"].append(_line("why", typ, spec["why"], src, at, kind="why", type=typ, of=f"found:{typ}"))
    for h in hooks:
        out["found"].append(_line("found", f"hook{h.id}", h.fact.strip(), f"{h.source_field}" + (f" ({h.source_ref})" if h.source_ref else ""),
                                  h.seen_at, kind="hook"))
    wins = sorted((t for t, *_ in found if W.FINDINGS.get(t, {}).get("win")), key=lambda t: W.FINDINGS[t]["rank"])
    seen_win = set()
    for typ in wins:
        w = W.FINDINGS[typ]["win"]
        if w in seen_win:
            continue
        seen_win.add(w)
        f = next(x for x in out["found"] if x["id"] == f"found:{typ}")
        out["wins"].append(_line("wins", typ, w, f["source"], f["at"], kind="win", type=typ, of=f"found:{typ}"))
        if len(out["wins"]) >= WINS:
            break
    if not out["wins"]:
        out["wins"].append(_line("wins", "none", W.NO_WINS, "the checks above", None, kind="missing"))

    # check by hand before sending
    out["by_hand"].append(_line("by_hand", "ahrefs", W.BY_HAND["ahrefs_stored" if ah else "ahrefs"], "Ahrefs", ah_at, kind="by_hand"))
    out["by_hand"].append(_line("by_hand", "pagespeed", W.BY_HAND["pagespeed_stored" if ps else "pagespeed"], "PageSpeed", ps_at, kind="by_hand"))
    out["by_hand"].append(_line("by_hand", "search_console", W.BY_HAND["search_console"], "Search Console", None, kind="by_hand"))
    if gbp and gbp.get("found") and not _same_business(gbp, dom, cname):
        out["by_hand"].append(_line("by_hand", "gbp_match", f"The Business Profile found is \"{gbp.get('name')}\""
                                    + (f" (website {gbp['website']})" if gbp.get("website") else "") + ": check it is theirs before "
                                    "using its lines.", "Google Business Profile", gbp_at, kind="by_hand"))
    for x in out["checked"]:
        if x["kind"] == "missing" and x["id"] not in ("checked:pagespeed", "checked:hooks"):
            label = x["text"].split(":")[0]
            out["by_hand"].append(_line("by_hand", f"missing_{x['id'].split(':')[1]}", f"{label}: Metro has no reading; look by hand.",
                                        x["source"], None, kind="by_hand"))
    out["by_hand"].append(_line("by_hand", "live_site", W.BY_HAND["live_site"], "the live site", None, kind="by_hand"))
    return out


def _same_business(gbp: dict, dom: str | None, cname: str) -> bool:
    """Is the Business Profile found theirs? Its website is the company's domain, or its name shares a real word with the company."""
    site = re.sub(r"^https?://(www\.)?", "", str(gbp.get("website") or "")).split("/")[0].lower()
    if dom and site and (site == dom.lower() or site.endswith("." + dom.lower())):
        return True
    stop = {"the", "and", "inc", "llc", "ltd", "group", "company", "services", "service", "media", "digital", "marketing", "agency"}
    a = {w for w in re.findall(r"[a-z0-9]{3,}", str(gbp.get("name") or "").lower())} - stop
    b = {w for w in re.findall(r"[a-z0-9]{3,}", str(cname or "").lower())} - stop
    return bool(a & b) and not site


def _hooks(s: Session, lead: MetroLead) -> list[MetroHook]:
    """Metro's stored notes about this company or person (each with its source and date), the newest first."""
    q = s.query(MetroHook).filter((MetroHook.lead_id == lead.id) | ((MetroHook.company_id == lead.company_id) & (MetroHook.scope == "company"))
                                  if lead.company_id else (MetroHook.lead_id == lead.id))
    rows = [h for h in q.order_by(MetroHook.seen_at.desc()).all() if (h.fact or "").strip() and h.source_field and h.seen_at]
    out, seen = [], set()
    for h in rows:
        k = h.fact.strip().lower()
        if k not in seen:
            seen.add(k)
            out.append(h)
    return out[:MAX_HOOKS]


# ───────────────────────── the stored audit ─────────────────────────

def get(s: Session, lead: MetroLead) -> MetroAudit | None:
    return s.query(MetroAudit).filter(MetroAudit.lead_id == lead.id).first()


def open_for(s: Session, lead: MetroLead, now: datetime | None = None) -> MetroAudit:
    """The lead's draft (made the first time). Direct line only."""
    a = get(s, lead)
    if a is not None:
        return a
    if not is_direct(s, lead):
        raise AuditError(NOT_DIRECT)
    now = now or utcnow()
    a = MetroAudit(lead_id=lead.id, company_id=lead.company_id, campaign_id=lead.campaign_id, status="draft",
                   auto_json=json.dumps(draft(s, lead), ensure_ascii=False), drafted_at=now, created_at=now)
    s.add(a)
    try:
        s.commit()
    except IntegrityError:
        # Two opens at once (the page asks twice): the other one made the draft first; one draft per lead, so use it.
        s.rollback()
        a = get(s, lead)
        if a is None:
            raise
    return a


def redraw(s: Session, a: MetroAudit, now: datetime | None = None) -> MetroAudit:
    """Metro's lines again from the stored data. Hand edits, added lines, the note and the case are kept."""
    lead = s.get(MetroLead, a.lead_id)
    a.auto_json = json.dumps(draft(s, lead), ensure_ascii=False)
    a.drafted_at = now or utcnow()
    s.commit()
    return a


def lines(a: MetroAudit) -> dict:
    """The audit as the team sees it: Metro's lines with the hand edits applied, the removed ones flagged, the added lines, and
    the edits whose line is no longer in Metro's draft (kept, marked)."""
    auto = _j(a.auto_json, {})
    edits = _j(a.edits_json, {})
    extra = _j(a.extra_json, {})
    out = {}
    ids = set()
    for sec in SECTIONS:
        rows = []
        for x in auto.get(sec) or []:
            ids.add(x["id"])
            r = dict(x, auto_text=x["text"], edited=x["id"] in edits, removed=x["id"] in edits and edits[x["id"]] is None)
            if r["edited"] and not r["removed"]:
                r["text"] = edits[x["id"]]
            rows.append(r)
        for i, t in enumerate(extra.get(sec) or []):
            rows.append({"id": f"{sec}:extra{i}", "section": sec, "text": t, "source": "added by the team", "at": None, "kind": "added",
                         "edited": True, "removed": False, "extra_index": i})
        out[sec] = rows
    for lid, txt in edits.items():
        if lid not in ids and txt is not None:
            sec = lid.split(":")[0] if lid.split(":")[0] in SECTIONS else "found"
            out[sec].append({"id": lid, "section": sec, "text": txt, "source": "your edit (its fact is no longer in Metro's data)",
                             "at": None, "kind": "orphan", "edited": True, "removed": False})
    return out


def update(s: Session, a: MetroAudit, body: dict, now: datetime | None = None) -> MetroAudit:
    """The team's changes: `edits` {line id: text | null}, `reset` [line id] (back to Metro's text), `extra` {section: [text]},
    `note`, `case_link_id`, `status` (draft | finished | sent) with `sent_on`."""
    now = now or utcnow()
    body = body or {}
    edits = _j(a.edits_json, {})
    for lid, txt in (body.get("edits") or {}).items():
        if not isinstance(lid, str) or lid.split(":")[0] not in SECTIONS:
            raise AuditError(f"no such line: {lid}")
        edits[lid] = None if txt is None or not str(txt).strip() else str(txt).strip()[:2000]
    for lid in body.get("reset") or []:
        edits.pop(lid, None)
    a.edits_json = json.dumps(edits, ensure_ascii=False)
    if "extra" in body:
        extra = _j(a.extra_json, {})
        for sec, items in (body.get("extra") or {}).items():
            if sec not in SECTIONS:
                raise AuditError(f"no such section: {sec}")
            extra[sec] = [str(t).strip()[:2000] for t in (items or []) if str(t or "").strip()]
        a.extra_json = json.dumps(extra, ensure_ascii=False)
    if "note" in body:
        a.note = (str(body["note"] or "").strip() or None)
    if "case_link_id" in body:
        cid = body["case_link_id"]
        if cid is not None and s.get(MetroCaseLink, int(cid)) is None:
            raise AuditError("no such case in the case list")
        a.case_link_id = int(cid) if cid is not None else None
    if "status" in body:
        st = body["status"]
        if st not in STATUSES:
            raise AuditError(f"the status is one of {', '.join(STATUSES)}")
        if st == "sent":
            day = str(body.get("sent_on") or kyiv_today())[:10]
            try:
                datetime.strptime(day, "%Y-%m-%d")
            except ValueError:
                raise AuditError("the sent date is YYYY-MM-DD") from None
            a.sent_on = day
            a.finished_at = a.finished_at or now
        elif st == "finished":
            a.finished_at, a.sent_on = now, None
        else:
            a.sent_on = None
        a.status = st
    a.updated_at = now
    s.commit()
    return a


# ───────────────────────── the case list, the CRM link ─────────────────────────

def cases(s: Session, lead: MetroLead) -> list[dict]:
    """The IT Force case list, the ones sharing an industry word with the company first (a suggestion; the team picks)."""
    company = s.get(MetroCompany, lead.company_id) if lead.company_id else None
    gbp = _j(company.gbp_json, {}) if company else {}
    hay = " ".join(str(x) for x in [company.industry if company else "", *(gbp.get("categories") or [])]).lower()
    words = set(re.findall(r"[a-z]{4,}", hay))
    rows = []
    for c in s.query(MetroCaseLink).filter(MetroCaseLink.excluded_at.is_(None)).order_by(MetroCaseLink.id).all():      # P8: never an excluded case
        tags = set(re.findall(r"[a-z]{4,}", f"{c.industry_tags or ''} {c.title or ''}".lower()))
        rows.append({"id": c.id, "title": c.title, "url": c.url, "industry_tags": c.industry_tags, "service_tags": c.service_tags,
                     "match": len(words & tags)})
    rows.sort(key=lambda r: -r["match"])
    return rows


def asks_for_audit(s: Session, lead_id: int) -> bool:
    """A reply (or the CRM card's last reply) that asks for the audit."""
    card = s.query(MetroCrmCard).filter(MetroCrmCard.lead_id == lead_id).first()
    texts = [card.last_snippet] if card and card.last_snippet else []
    texts += [r.snippet for r in s.query(MetroReply).filter(MetroReply.lead_id == lead_id, MetroReply.kind == "reply").all() if r.snippet]
    return any(AUDIT_ASK.search(t or "") for t in texts)


def card_info(s: Session, lead_id: int) -> dict | None:
    """What a CRM card shows about the audit: None off the Direct line."""
    lead = s.get(MetroLead, lead_id)
    if lead is None or not is_direct(s, lead):
        return None
    a = get(s, lead)
    return {"id": a.id if a else None, "status": a.status if a else None, "sent_on": a.sent_on if a else None,
            "asked": asks_for_audit(s, lead_id)}


# ───────────────────────── views and exports ─────────────────────────

def view(s: Session, a: MetroAudit) -> dict:
    lead = s.get(MetroLead, a.lead_id)
    case = s.get(MetroCaseLink, a.case_link_id) if a.case_link_id else None
    return {"id": a.id, "lead_id": a.lead_id, "lead": lead.full_name if lead else None, "company": lead.company_name if lead else None,
            "status": a.status, "sent_on": a.sent_on, "note": a.note, "titles": TITLES, "sections": list(SECTIONS),
            "lines": lines(a), "case": {"id": case.id, "title": case.title, "url": case.url} if case else None,
            "drafted_at": a.drafted_at.isoformat() if a.drafted_at else None,
            "finished_at": a.finished_at.isoformat() if a.finished_at else None,
            "polish": {"enabled": False, "reason": POLISH_REASON}, "asked": asks_for_audit(s, a.lead_id)}


def to_text(s: Session, a: MetroAudit) -> str:
    v = view(s, a)
    out = [f"Mini-audit: {v['company'] or ''}".strip()]
    if v["note"]:
        out += ["", v["note"]]
    for sec in SECTIONS:
        rows = [r for r in v["lines"][sec] if not r["removed"]]
        if not rows:
            continue
        out += ["", TITLES[sec]]
        for i, r in enumerate(rows, 1):
            src = f" [{r['source']}{', ' + r['at'] if r.get('at') else ''}]" if sec in ("checked", "found") and r["kind"] not in ("added", "orphan") else ""
            out.append(f"{i}. {r['text']}{src}" if sec == "wins" else f"- {r['text']}{src}")
    if v["case"]:
        out += ["", "A similar case of ours", f"- {v['case']['title']}: {v['case']['url']}"]
    out += ["", "IT Force · itforce.ua"]
    return "\n".join(out)


# IT Force colors (no red): ink, teal, cyan, ice, lime (frontend/src/metro/theme.js)
PRINT_CSS = """
body{font-family:Manrope,Inter,Arial,sans-serif;color:#000c0e;max-width:780px;margin:32px auto;padding:0 24px;line-height:1.5}
header{border-bottom:4px solid #37bbd5;padding-bottom:10px;margin-bottom:18px;display:flex;justify-content:space-between;align-items:end}
h1{color:#005669;font-size:24px;margin:0}.brand{color:#005669;font-weight:800;letter-spacing:.04em}
h2{color:#005669;font-size:15px;text-transform:uppercase;letter-spacing:.06em;margin:22px 0 6px;border-left:4px solid #B8F82C;padding-left:8px}
li{margin:4px 0}.src{color:#4a6d74;font-size:12px}.note{background:#eaf6f9;padding:10px 14px;border-radius:8px}
a{color:#005669}.bar{margin:0 0 16px}.bar button{background:#005669;color:#fff;border:0;border-radius:6px;padding:7px 14px;cursor:pointer}
@media print{.bar{display:none}body{margin:0 auto}}
"""


def print_html(s: Session, a: MetroAudit) -> str:
    v = view(s, a)
    e = lambda t: html.escape(str(t or ""), quote=True)       # noqa: E731
    parts = [f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>Mini-audit: {e(v['company'])}</title><style>{PRINT_CSS}</style>"
             "</head><body>", "<div class='bar'><button onclick='window.print()'>Print / save as PDF</button></div>",
             f"<header><h1>Mini-audit: {e(v['company'])}</h1><span class='brand'>IT FORCE</span></header>"]
    if v["note"]:
        parts.append(f"<p class='note'>{e(v['note'])}</p>")
    for sec in SECTIONS:
        rows = [r for r in v["lines"][sec] if not r["removed"]]
        if not rows:
            continue
        tag = "ol" if sec == "wins" else "ul"
        parts.append(f"<h2>{e(TITLES[sec])}</h2><{tag}>")
        for r in rows:
            src = (f" <span class='src'>({e(r['source'])}{', ' + e(r['at']) if r.get('at') else ''})</span>"
                   if sec in ("checked", "found") and r["kind"] not in ("added", "orphan") else "")
            parts.append(f"<li>{e(r['text'])}{src}</li>")
        parts.append(f"</{tag}>")
    if v["case"]:
        parts.append(f"<h2>A similar case of ours</h2><p><a href='{e(v['case']['url'])}'>{e(v['case']['title'])}</a></p>")
    parts.append("<p class='src'>IT Force · itforce.ua</p></body></html>")
    return "\n".join(parts)
