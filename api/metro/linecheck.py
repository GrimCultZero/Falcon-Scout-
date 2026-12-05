"""P6 Part C, the Niche check (METRO_PLAN 15): a lead that fails the AGENCY line is not dropped at once.

The two-line check, rule-based (no model, ever), for the leads of an AGENCY campaign once their fit is scored:
  * agency      - fit at or above the shortlist threshold and its site names a marketing service: the agency line keeps it.
  * the agency line rejects it (fit under the threshold, or its site names no marketing service: clearly not a marketing agency)
    -> "Check for the direct line": its company is scored with the NICHE line's layer-1 rules (is it a possible client itself?):
      - direct_candidate   - direct fit 50 or more: offered to a Direct campaign, or the "Direct candidates" pool when none
                             exists; a move keeps its LinkedIn state and its email (the same row changes campaign);
      - direct_unmeasured  - under 50 so far, but the rules not measured yet (PageSpeed, the Business Profile ...) could still
                             lift it to 50: never excluded on missing data;
      - excluded_pending   - under 50 on BOTH lines even if every unmeasured rule matched: offered for a hard exclusion. The
                             exclusion itself is a click ("Exclude N for good"): status "excluded", the person's profile URL and
                             member id go to the HARD suppression list (never contacted, never re-imported).
  * needs_company - no company, a placeholder ("Stealth Startup", "Self-employed"), no website found or a site that never
                    answered: "Needs a company", never dropped.
Stored on the lead as `line_json`; the Leads table says which line rejected it and why.

P7 Part A item 1 (Oleh's 3 Dec answer, METRO_PLAN 34 (1)): ONLY leads that are clearly NOT marketing agencies go to the direct
line. Before the direct check, `agency_kind` reads the stored facts (rule-based) and says agency / not_agency / unclear:
  * agency_rejected - a marketing agency under the threshold: dropped from the agency line as before (not shortlisted, not
                      suppressed), NEVER routed to the direct line;
  * agency_unclear  - the rules cannot tell: "Agency? Check by hand", the lead goes nowhere until Oleh picks "Agency" or "Not an
                      agency" in the lead panel (`agency_pick` in line_json, with its date; a pick beats the rules, always);
  * not_agency      - the direct check above (direct_candidate / direct_unmeasured / excluded_pending).
`repair_moved` moves back a lead P6 already moved to the direct line when it is an agency (or the rules cannot tell): the same
row returns to the agency campaign it came from, says why, and its unsent drafts written for the direct line are cancelled.
A lead already contacted or approved on the direct line is left there with a note to check it by hand.
"""
from __future__ import annotations

import json
import re

from sqlalchemy.orm import Session

from . import scoring
from .db import MetroCampaign, MetroCompany, MetroLead, get_setting, utcnow

DIRECT_MIN = 50
POOL_NAME = "Direct candidates"
STATES = ("agency", "needs_company", "agency_rejected", "agency_unclear", "direct_candidate", "direct_unmeasured", "excluded_pending",
          "excluded", "moved")
# P7: bump when the rules below change: the app checks every agency campaign again ONCE at start (db.p7_line_recheck).
# 3 = P7.1: "Agency" / "Marketing" in the company name = an agency.
RULES_VERSION = 3
PICKS = ("agency", "not_agency")
# Marketing services named on the site that only an agency SELLS (webscan.MARKETING_TERMS keys). "web_design" and "ecommerce"
# are left out: a dentist's footer says "web design by ...", a shop says "e-commerce"; neither makes a marketing agency.
AGENCY_TERMS = ("ppc", "google_ads", "seo", "social_media", "branding", "content", "email_marketing", "white_label")
# The company's industry (Linked Helper / the LinkedIn About page) or its name says marketing.
AGENCY_INDUSTRY = re.compile(r"marketing|advertising|public relations|\bpr\b|communications services|branding", re.I)
AGENCY_NAME = re.compile(r"\b(?:marketing|agency|advertising|adverti[sz]ing|ads|media|digital|creative|branding|seo|ppc|sem|"
                         r"communications|interactive|promotions?)\b", re.I)
# P7.1 (METRO_PLAN 35, Oleh 5 Dec): these two words in the company NAME make it an agency on their own, even with no service found
# on the site. Whole word, any case: "Blue Fox Marketing", "XYZ Agency", "Marketing Pros LLC", "Acme-Marketing" count;
# "Marketingly", "Agencies", "Marketers", "DigitalMarketing" do not (another word). "Media" / "Digital" alone stay unclear.
AGENCY_NAME_STRONG = re.compile(r"\b(agency|marketing)\b", re.I)
# The same list the importer uses ("two people with these names are not colleagues"), plus the obvious placeholders
PLACEHOLDER_COMPANIES = {"self-employed", "self employed", "selfemployed", "freelance", "freelancer", "independent", "stealth",
                         "stealth startup", "stealth mode", "confidential", "private", "n/a", "na", "none", "-", "--", "unemployed",
                         "retired", "student", "own business", "my own company", "company", "consultant", "linkedin", "google", ""}


def placeholder(name: str | None) -> bool:
    return str(name or "").strip().lower() in PLACEHOLDER_COMPANIES


def info(lead: MetroLead) -> dict:
    try:
        return json.loads(lead.line_json) if lead.line_json else {}
    except ValueError:
        return {}


def _round(x) -> int | float:
    return int(x) if float(x).is_integer() else round(float(x), 1)


def _industries(company: MetroCompany | None, ctx: dict) -> list[str]:
    out = []
    if company is not None and company.industry:
        out.append(str(company.industry))
    li = ctx.get("linkedin_company") or {}
    if isinstance(li, dict) and li.get("industry"):
        out.append(str(li["industry"]))
    return out


def agency_kind(company: MetroCompany | None, ctx: dict, name: str | None, pick: dict | None = None) -> tuple[str, str]:
    """(agency | not_agency | unclear, the reason in plain words). Rule-based on stored facts only; Oleh's pick beats it.
      * white label named on the site, or 2+ marketing services named = an agency (unless the industry says otherwise: unclear);
      * 1 service named: the name or industry says marketing = agency; the industry says something else = not an agency;
        nothing else to go on = unclear;
      * no service named: the name or industry says marketing = unclear (the scan may have missed the service pages); else not
        an agency;
      * P7.1: the word "Agency" or "Marketing" in the NAME = an agency whatever the site and industry say (Oleh's pick still wins)."""
    if pick and pick.get("value") in PICKS:
        when = str(pick.get("at") or "")[:10]
        return pick["value"], ("Oleh marked it an agency" if pick["value"] == "agency" else "Oleh marked it not an agency") + (f" ({when})" if when else "")
    site = ctx.get("website") or {}
    terms = [t for t in AGENCY_TERMS if t in set(site.get("marketing_terms") or [])]
    inds = _industries(company, ctx)
    ind_mkt = [i for i in inds if AGENCY_INDUSTRY.search(i)]
    ind_other = [i for i in inds if not AGENCY_INDUSTRY.search(i)]
    name_mkt = bool(AGENCY_NAME.search(str(name or "")))
    hint = (f"industry \"{ind_mkt[0]}\"" if ind_mkt else f"the name \"{name}\"" if name_mkt else None)
    said = ", ".join(t.replace("_", " ") for t in terms)
    strong = AGENCY_NAME_STRONG.search(str(name or ""))
    if strong and not terms:
        return "agency", f"its name \"{name}\" has the word \"{strong.group(1).capitalize()}\""
    if strong and len(terms) >= 2 and ind_other:
        return "agency", f"its site sells {said} and its name \"{name}\" has the word \"{strong.group(1).capitalize()}\""
    if "white_label" in terms:
        return "agency", "its site offers white label work"
    if len(terms) >= 2:
        if ind_other and not hint:
            return "unclear", f"its site names {said}, but its industry is \"{ind_other[0]}\""
        return "agency", f"its site sells {said}"
    if len(terms) == 1:
        if hint:
            return "agency", f"its site names {said} and {hint} says marketing"
        if ind_other:
            return "not_agency", f"its industry is \"{ind_other[0]}\"; its site names only {said}"
        return "unclear", f"its site names only {said}, nothing else says what it sells"
    if hint:
        return "unclear", f"{hint} says marketing, but its site names no marketing service"
    return "not_agency", "its site names no marketing service" + (f" (industry \"{ind_other[0]}\")" if ind_other else "")


def evaluate(s: Session, lead: MetroLead, *, rules: dict | None = None, threshold: float | None = None, pick: dict | None = None) -> dict:
    """The two-line check for one lead of an agency campaign. Pure on the stored snapshots; returns the state dict (not stored).
    `pick` = Oleh's "Agency" / "Not an agency" (defaults to the one stored on the lead)."""
    rules = rules or scoring.rules_of(s)
    if pick is None:
        pick = info(lead).get("agency_pick")
    threshold = float(threshold if threshold is not None else get_setting(s, "shortlist_min_fit", 50))
    company = s.get(MetroCompany, lead.company_id) if lead.company_id else None
    name = (company.name if company else None) or lead.company_name
    if company is None or placeholder(name):
        return {"state": "needs_company", "why": "no company on the profile" if not str(name or "").strip()
                else f"\"{name}\" is not a readable company"}
    ctx = scoring.context(company, lead)
    if lead.fit_score is None and company.enrich_tried_at is None and ctx["website"] is None:
        return {"state": None}                          # not enriched yet: nothing to say (the copy had 347 such leads)
    if not company.domain:
        return {"state": "needs_company", "why": "no website found for the company yet"}
    if ctx["website"] is None:
        return {"state": "needs_company", "why": "its website never answered, so neither line can read it"}
    fit = lead.fit_score
    kind, kind_why = agency_kind(company, ctx, name, pick)
    if fit is not None and fit >= threshold and kind != "not_agency":
        return {"state": "agency", "agency_score": _round(fit), "kind": kind, "kind_why": kind_why}
    if fit is None:
        return {"state": None}                          # not scored yet: nothing to say
    if kind == "agency":                                # P7: an agency under the threshold never goes to the direct line
        return {"state": "agency_rejected", "agency_score": _round(fit), "kind": kind, "kind_why": kind_why,
                "agency_why": f"agency fit {_round(fit)}, under {_round(threshold)}",
                "why": f"a marketing agency ({kind_why}); agency fit {_round(fit)}, under {_round(threshold)}: dropped from the agency "
                       f"line, never the direct line"}
    if kind == "unclear":
        return {"state": "agency_unclear", "agency_score": _round(fit), "kind": kind, "kind_why": kind_why,
                "agency_why": f"agency fit {_round(fit)}, under {_round(threshold)}" if fit < threshold else None,
                "why": f"Agency? Check by hand: {kind_why}. It goes nowhere until you pick Agency or Not an agency"}
    agency_why = (f"clearly not a marketing agency: {kind_why}" if fit < threshold
                  else f"clearly not a marketing agency: {kind_why} (agency fit {_round(fit)})")
    niche = scoring.evaluate(rules.get("niche") or [], ctx, 1)
    unmeasured = [r for r in (rules.get("niche") or []) if r.get("layer") == 1 and any(u["id"] == r["id"] for u in niche["not_measured"])]
    possible = min(100.0, niche["score"] + sum(max(0.0, float(r["points"])) for r in unmeasured))
    out = {"agency_score": _round(fit), "agency_why": agency_why, "kind": kind, "kind_why": kind_why,
           "niche_score": _round(niche["score"]), "niche_possible": _round(possible),
           "niche_matched": [m["label"] for m in niche["matched"]], "niche_missing": [u["label"] for u in niche["not_measured"]]}
    if niche["score"] >= DIRECT_MIN:
        out.update(state="direct_candidate", why=f"the agency line rejects it ({agency_why}); direct fit {out['niche_score']}: a possible client itself")
    elif possible >= DIRECT_MIN:
        out.update(state="direct_unmeasured", why=(f"the agency line rejects it ({agency_why}); direct fit {out['niche_score']} so far, "
                                                   f"up to {out['niche_possible']} once measured: " + ", ".join(out["niche_missing"][:3])))
    else:
        out.update(state="excluded_pending", why=f"under {DIRECT_MIN} on both lines ({agency_why}; direct fit {out['niche_score']})")
    return out


KEEP_KEYS = ("moved_from", "agency_pick", "moved_back")        # what a re-check never drops


def check_lead(s: Session, lead: MetroLead, campaign_type: str | None = None, *, rules: dict | None = None) -> dict | None:
    """Store the check on the lead (agency campaigns, usable leads). A lead already moved or excluded keeps that state."""
    if campaign_type is None:
        c = s.get(MetroCampaign, lead.campaign_id) if lead.campaign_id else None
        campaign_type = c.type if c else None
    if campaign_type != "agency" or lead.status != "new":
        return None
    old = info(lead)
    if old.get("state") in ("excluded", "moved"):
        return old
    r = evaluate(s, lead, rules=rules)
    if r.get("state") is None:
        kept = {k: old[k] for k in KEEP_KEYS if k in old}
        if old:
            lead.line_json = json.dumps(kept, ensure_ascii=False) if kept else None
        return None
    r["at"] = utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
    keep = {k: old[k] for k in KEEP_KEYS if k in old}
    lead.line_json = json.dumps({**r, **keep}, ensure_ascii=False)
    return r


def run(s: Session, cid: int) -> dict:
    """Check every usable lead of an agency campaign again (after a rules change), and bring back the leads moved to the direct
    line that are agencies (`repair_moved`). No model call."""
    camp = s.get(MetroCampaign, cid)
    if camp is None or camp.type != "agency":
        return {"checked": 0}
    rules = scoring.rules_of(s)
    back = repair_moved(s, cid, rules=rules)
    n = 0
    for l in s.query(MetroLead).filter(MetroLead.campaign_id == cid, MetroLead.status == "new").all():
        if check_lead(s, l, "agency", rules=rules) is not None:
            n += 1
    s.commit()
    return {"checked": n, "moved_back": back["moved_back"], "left_on_direct": back["left"]}


# ───────────────────────── P7: Oleh's pick, and the leads P6 routed wrongly ─────────────────────────

GONE_OR_APPROVED = ("sent", "unconfirmed")


def _kind_of(s: Session, lead: MetroLead, pick: dict | None = None) -> tuple[str, str]:
    company = s.get(MetroCompany, lead.company_id) if lead.company_id else None
    name = (company.name if company else None) or lead.company_name
    ctx = scoring.context(company, lead)
    return agency_kind(company, ctx, name, pick if pick is not None else info(lead).get("agency_pick"))


def _contacted_or_approved(s: Session, lead: MetroLead) -> bool:
    from .db import MetroTouch
    if lead.chain_approved_at:
        return True
    return s.query(MetroTouch.id).filter(MetroTouch.lead_id == lead.id, MetroTouch.status.in_(GONE_OR_APPROVED)).first() is not None


def _cancel_drafts(s: Session, lead: MetroLead) -> int:
    """The unsent drafts written for the direct line are cancelled (kept as history, never sent); the chain is "not written"."""
    from .db import MetroTouch
    n = 0
    for t in s.query(MetroTouch).filter(MetroTouch.lead_id == lead.id, MetroTouch.status.in_(("draft", "scheduled"))).all():
        t.status = "cancelled"
        n += 1
    lead.chain_written_at = None
    lead.chain_json = None
    lead.chain_track = None
    return n


def move_back(s: Session, lead: MetroLead, why: str, *, rules: dict | None = None) -> bool:
    """A lead P6 moved to the direct line returns to the agency campaign it came from (the same row: LinkedIn state, email and
    history stay) and is checked again there. False when it cannot (contacted or approved there, or its campaign is gone)."""
    j = info(lead)
    src = s.get(MetroCampaign, j.get("moved_from")) if j.get("moved_from") else None
    if src is None or src.type != "agency" or lead.status != "new":
        return False
    if _contacted_or_approved(s, lead):
        lead.line_json = json.dumps({**j, "wrong_line": f"{why}; it was already approved or contacted on the direct line, so it was "
                                                         f"left there: check it by hand"}, ensure_ascii=False)
        return False
    cancelled = _cancel_drafts(s, lead)
    frm = lead.campaign_id
    lead.campaign_id = src.id
    lead.shortlisted = False
    note = {"from": frm, "at": utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"), "why": why, "drafts_cancelled": cancelled}
    lead.line_json = json.dumps({k: j[k] for k in ("agency_pick",) if k in j} | {"moved_back": note}, ensure_ascii=False)
    scoring.score_lead(s, lead, "agency", rules=rules or scoring.rules_of(s))      # the agency fit again, then check_lead
    return True


def repair_moved(s: Session, cid: int | None = None, *, rules: dict | None = None) -> dict:
    """P7 Part A item 1: a lead P6 moved to the direct line that is an agency (or that the rules cannot tell, and Oleh has not
    picked "Not an agency") goes back to its agency campaign and says why. `cid` limits it to leads moved from that campaign."""
    rules = rules or scoring.rules_of(s)
    back = left = 0
    for l in s.query(MetroLead).filter(MetroLead.line_json.like('%"moved_from"%'), MetroLead.status == "new").all():
        j = info(l)
        if j.get("state") != "moved" or (cid is not None and j.get("moved_from") != cid):
            continue
        kind, why = _kind_of(s, l)
        if kind == "not_agency":
            continue
        reason = (f"moved back from the direct line: it is a marketing agency ({why})" if kind == "agency"
                  else f"moved back from the direct line: Agency? Check by hand ({why})")
        if move_back(s, l, reason, rules=rules):
            back += 1
        else:
            left += 1
    s.flush()
    return {"moved_back": back, "left": left}


def set_pick(s: Session, lead: MetroLead, value: str | None) -> dict:
    """Oleh's "Agency" / "Not an agency" in the lead panel (stored with its date; None clears it). It beats the rules: the lead is
    checked again at once. "Agency" on a lead P6 moved to the direct line brings it back."""
    if value not in (*PICKS, None, ""):
        raise ValueError("pick Agency or Not an agency")
    j = info(lead)
    if value:
        j["agency_pick"] = {"value": value, "at": utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")}
    else:
        j.pop("agency_pick", None)
    lead.line_json = json.dumps(j, ensure_ascii=False) if j else None
    camp = s.get(MetroCampaign, lead.campaign_id) if lead.campaign_id else None
    if j.get("state") == "moved" and value == "agency":
        move_back(s, lead, "moved back from the direct line: Oleh marked it an agency")
    elif camp is not None and camp.type == "agency":
        check_lead(s, lead, "agency")
    s.commit()
    return info(lead)


def recheck_all(s: Session) -> dict:
    """Every agency campaign checked again, once, after the rules changed (db.p7_line_recheck at start). No model call."""
    out = {"campaigns": 0, "checked": 0, "moved_back": 0, "left_on_direct": 0}
    camps = s.query(MetroCampaign).filter(MetroCampaign.type == "agency").order_by(MetroCampaign.id).all()
    ids = [c.id for c in camps]

    def unclear() -> set[int]:                     # P7.1: the "Agency? Check by hand" leads, to report how many the new rule sorted
        return {l.id for l in s.query(MetroLead).filter(MetroLead.campaign_id.in_(ids)).all() if info(l).get("state") == "agency_unclear"}

    before = unclear() if ids else set()
    for c in camps:
        r = run(s, c.id)
        out["campaigns"] += 1
        out["checked"] += r["checked"]
        out["moved_back"] += r["moved_back"]
        out["left_on_direct"] += r["left_on_direct"]
    after = unclear() if ids else set()
    went: dict[str, int] = {}
    for lid in before - after:
        st = info(s.get(MetroLead, lid)).get("state") or "none"
        went[st] = went.get(st, 0) + 1
    out |= {"unclear_before": len(before), "unclear_after": len(after), "unclear_sorted": len(before - after), "unclear_went": went}
    return out


def summary(s: Session, cid: int) -> dict:
    """The Shortlist station's "Check for the direct line" box."""
    groups: dict[str, list] = {k: [] for k in ("direct_candidate", "direct_unmeasured", "agency_unclear", "agency_rejected", "needs_company",
                                               "excluded_pending", "excluded")}
    for l in s.query(MetroLead).filter(MetroLead.campaign_id == cid).all():
        j = info(l)
        st = j.get("state")
        if st in groups and (l.status == "new" or st == "excluded"):
            groups[st].append({"id": l.id, "name": l.full_name, "company": l.company_name, "why": j.get("why"),
                               "agency_score": j.get("agency_score"), "niche_score": j.get("niche_score")})
    for v in groups.values():
        v.sort(key=lambda x: -(x.get("niche_score") or 0))
    targets = [{"id": c.id, "name": c.name, "status": c.status, "pool": c.name == POOL_NAME}
               for c in s.query(MetroCampaign).filter(MetroCampaign.type == "niche", MetroCampaign.status != "done").order_by(MetroCampaign.id).all()]
    moved = sum(1 for l in s.query(MetroLead).filter(MetroLead.line_json.like('%"moved_from"%')).all()
                if info(l).get("moved_from") == cid and info(l).get("state") == "moved")
    back = [{"id": l.id, "name": l.full_name, "company": l.company_name, "why": (info(l).get("moved_back") or {}).get("why")}
            for l in s.query(MetroLead).filter(MetroLead.campaign_id == cid, MetroLead.line_json.like('%"moved_back"%')).all()]
    return {"counts": {k: len(v) for k, v in groups.items()} | {"moved": moved, "moved_back": len(back)}, **groups, "moved_back": back,
            "targets": targets, "direct_min": DIRECT_MIN}


def pool(s: Session, source: MetroCampaign) -> MetroCampaign:
    """The "Direct candidates" pool: a draft Direct (niche) campaign, made on the first move when no Direct campaign exists."""
    c = s.query(MetroCampaign).filter(MetroCampaign.type == "niche", MetroCampaign.name == POOL_NAME).first()
    if c is None:
        c = MetroCampaign(name=POOL_NAME, type="niche", status="draft", region=source.region, brief_json="{}",
                          offer="a free mini-audit")
        s.add(c)
        s.flush()
    return c


def move(s: Session, cid: int, target: int | str, lead_ids: list[int] | None = None) -> dict:
    """Move direct candidates of agency campaign `cid` to a Direct campaign (`target` = its id) or the pool (`target` = "pool").
    The same row changes campaign, so its LinkedIn state, email and history stay; it is scored again by the niche rules."""
    src = s.get(MetroCampaign, cid)
    if src is None:
        raise ValueError("no such campaign")
    if target == "pool":
        dst = pool(s, src)
    else:
        dst = s.get(MetroCampaign, int(target))
        if dst is None or dst.type != "niche":
            raise ValueError("the target must be a Direct (niche) campaign")
    q = s.query(MetroLead).filter(MetroLead.campaign_id == cid, MetroLead.status == "new")
    if lead_ids:
        q = q.filter(MetroLead.id.in_([int(x) for x in lead_ids]))
    have = {k for (k,) in s.query(MetroLead.profile_key).filter(MetroLead.campaign_id == dst.id, MetroLead.profile_key.isnot(None)).all()}
    moved = already = 0
    rules = scoring.rules_of(s)
    for l in q.all():
        j = info(l)
        if j.get("state") != "direct_candidate":
            continue
        if l.profile_key and l.profile_key in have:
            already += 1
            continue
        l.campaign_id = dst.id
        l.shortlisted = False
        l.line_json = json.dumps({**j, "state": "moved", "moved_from": cid, "moved_to": dst.id, "moved_at": utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")},
                                 ensure_ascii=False)
        scoring.score_lead(s, l, "niche", rules=rules)
        moved += 1
    s.commit()
    return {"moved": moved, "already": already, "target": {"id": dst.id, "name": dst.name}}


def exclude(s: Session, cid: int, lead_ids: list[int] | None = None) -> dict:
    """The click "Exclude N for good": leads under 50 on both lines get status "excluded" and their person goes to the HARD
    suppression list (profile URL, member id): never contacted, never re-imported."""
    from . import suppression
    q = s.query(MetroLead).filter(MetroLead.campaign_id == cid, MetroLead.status == "new")
    if lead_ids:
        q = q.filter(MetroLead.id.in_([int(x) for x in lead_ids]))
    leads = [l for l in q.all() if info(l).get("state") == "excluded_pending"]
    entries = []
    for l in leads:
        j = info(l)
        reason = f"under {DIRECT_MIN} on both lines (agency {j.get('agency_score')}, direct {j.get('niche_score')})"
        l.status = "excluded"
        l.suppressed_reason = reason
        l.line_json = json.dumps({**j, "state": "excluded", "excluded_at": utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")}, ensure_ascii=False)
        if l.profile_url:
            entries.append({"kind": "profile_url", "value": l.profile_url, "reason": reason})
        if l.member_id:
            entries.append({"kind": "member_id", "value": l.member_id, "reason": reason})
    s.flush()
    res = suppression.add_entries(s, entries, source="line_check", strength="hard") if entries else None
    s.commit()
    return {"excluded": len(leads), "suppressed": res.added if res else 0}
