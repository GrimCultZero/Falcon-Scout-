"""Enrichment orchestration (METRO_PLAN.md Phase 2, steps 1-3 and the queueing for 4-5).

Per company, in this order, each step paced and cached per domain:

  1. domain        CSV -> email-finder export -> AI lookup (verified against the site) -> LinkedIn company page
  2. website scan  webscan.scan_site (backend fetch, no LinkedIn)
  3. PageSpeed     mobile score (Google API, optional key)
     + browser jobs (queued for the extension; only issued in a Metro week): Ads Transparency, Business Profile

Every reading is a dated snapshot on `metro_companies` (`*_json` + `*_at`). A reading is reused until it is
older than its cache lifetime (Settings `cache_days`); a failed reading is retried after one day and never
overwrites a good one. Nothing here visits LinkedIn: LinkedIn pages are only QUEUED as jobs and the backend
gate decides when an account may take them.
"""
from __future__ import annotations

import json
import re
import threading
import time
from datetime import datetime, timedelta
from typing import Callable

from sqlalchemy.orm import Session

from . import aiclient, domainfinder as df, gate, lines, pagespeed, progress, scoring, webscan
from .db import (MetroCampaign, MetroCompany, MetroLead, MetroScrapeJob, MetroSetting, get_engine, get_setting, put_setting, utcnow)

from .csvimport import FREE_MAIL          # one list for free-mail providers (F3 widened it)
GENERIC_NAME_WORDS = df.GENERIC_NAME_WORDS
FAILED_RETRY_DAYS = 1


# ───────────────────────── freshness ─────────────────────────

def fresh(at: datetime | None, days: int, *, ok: bool = True, now: datetime | None = None) -> bool:
    """A snapshot is reused while it is younger than `days` (a failed one: FAILED_RETRY_DAYS)."""
    if at is None:
        return False
    limit = days if ok else FAILED_RETRY_DAYS
    return (now or utcnow()) - at < timedelta(days=limit)


def _loads(v):
    try:
        return json.loads(v) if v else None
    except ValueError:
        return None


def snapshot_ok(raw: str | None) -> bool:
    j = _loads(raw)
    return bool(j and j.get("ok"))


# ───────────────────────── domain resolution ─────────────────────────
# The name rules live in domainfinder.py (F2); these names stay importable from here.
name_tokens = df.name_tokens
verify_domain_matches_name = df.verify_domain_matches_name


def candidate_from_email(leads: list[MetroLead]) -> tuple[str, str] | None:
    """A business-email domain from an email a finder or an export gave us: (domain, email_source)."""
    for l in leads:
        if l.email and l.email_source in ("linkedhelper", "apollo", "finder", "csv") and (l.email_type or "") != "personal":
            d = webscan.normalize_site(l.email.split("@")[-1])
            if d and d[0] not in FREE_MAIL:
                return d[0], l.email_source
    return None


def candidate_from_linkedin(company: MetroCompany) -> str | None:
    page = _loads(company.linkedin_page_json) or {}
    site = page.get("website")
    n = webscan.normalize_site(site) if site else None
    if n and "linkedin.com" not in n[0]:
        return n[0]
    return None


def ai_domain_candidate(company: MetroCompany, lead: MetroLead | None, ask: Callable[..., str] | None = None,
                        web: bool = True) -> tuple[str | None, str]:
    """Ask Sonnet, with web search when it is available, for the company's website. (candidate or None, the reason).
    The answer is only a CANDIDATE: resolve_domain stores it only after the site itself confirms the name."""
    return df.ai_lookup(company.name, country=company.country, location=lead.location if lead is not None else None,
                        title=lead.title if lead is not None else None, ask=ask or aiclient.ask, web=web)


def _location_of(leads: list[MetroLead]) -> str | None:
    for l in leads:
        if l.location:
            return l.location
    return None


def resolve_domain(s: Session, company: MetroCompany, leads: list[MetroLead], *, fetch: webscan.Fetcher,
                   ask: Callable[..., str] | None = None, use_ai: bool = True, sleep=time.sleep, pace: float = 3.0,
                   web: bool | None = None, use_patterns: bool = True) -> dict:
    """Step 1, cheapest first: stored domain -> email-finder business address -> the LinkedIn page already read ->
    name patterns (<= 6 paced fetches) -> AI lookup with web search. A guessed domain is stored only when its site
    carries the company name and is not parked. Returns {domain, source, tried: [strings], steps: [dicts]} and stores
    domain + source on the company when found. (The LinkedIn jobs of step d are queued by enrich_company.)"""
    if company.domain:
        return {"domain": company.domain, "source": company.domain_source, "tried": [], "steps": []}
    tried: list[str] = []
    steps: list[dict] = []

    def other_has(domain: str):
        return s.query(MetroCompany).filter(MetroCompany.domain == domain, MetroCompany.id != company.id).first()

    def take(domain: str, source: str):
        other = other_has(domain)
        if other is not None:
            tried.append(f"{source}: {domain} already belongs to company {other.id}")
            return None
        company.domain, company.domain_source = domain, source
        s.commit()
        return {"domain": domain, "source": source, "tried": tried, "steps": steps}

    # a. data we already hold
    c = candidate_from_email(leads)
    if c:
        tried.append("email-finder")
        got = take(c[0], "email-finder")
        steps.append({"step": "email-finder", "result": f"found {c[0]}" if got else "already used by another company"})
        if got:
            return got
    li = candidate_from_linkedin(company)
    if li:
        tried.append("linkedin")
        got = take(li, "linkedin")
        steps.append({"step": "linkedin", "result": f"found {li} on the company page" if got else "already used by another company"})
        if got:
            return got

    # b. name patterns
    if use_patterns:
        hit, entry = df.try_name_patterns(company.name, country=company.country, location=_location_of(leads), fetch=fetch,
                                          taken=lambda d: other_has(d) is not None, sleep=sleep, pace=pace)
        steps.append(entry)
        tried.append(f"name-pattern x{entry['tried']}: {entry['result']}")
        if hit:
            got = take(hit, "name-pattern")
            if got:
                return got

    # c. AI lookup, with web search where the app can do it
    if use_ai:
        if web is None:
            web, why_not = (True, "") if ask is not None else aiclient.web_search_available()
        else:
            why_not = "" if web else "web search is off"
        lead0 = leads[0] if leads else None
        cand, reason = ai_domain_candidate(company, lead0, ask, web=bool(web))
        mode = "web" if web else f"no web ({why_not})"
        if not cand:
            steps.append({"step": "ai", "result": reason, "mode": mode})
            tried.append(f"ai-lookup: {reason}")
        else:
            p = webscan.probe_home(cand, fetch)
            if not p.get("ok"):
                msg = f"{cand} rejected (the site did not answer)"
            elif p.get("parked"):
                msg = f"{cand} rejected (parked or for sale)"
            elif not df.verify_domain_matches_name(company.name, p, place=_location_of(leads), strict=False):
                msg = f"{cand} rejected (the site does not carry the company name)"
            else:
                msg = None
            if msg:
                steps.append({"step": "ai", "result": msg, "mode": mode})
                tried.append(f"ai-lookup: {msg}")
            else:
                got = take(cand, "ai-lookup")
                steps.append({"step": "ai", "result": f"found {cand}" if got else f"{cand} already used by another company", "mode": mode})
                if got:
                    return got
    return {"domain": None, "source": None, "tried": tried, "steps": steps}


def queue_linkedin_for_domain(s: Session, company: MetroCompany, leads: list[MetroLead], campaign: MetroCampaign | None) -> dict:
    """Step d. Only QUEUES; the gate decides when (Metro weeks only, counted against the visits). A `keep` lead's profile
    names the current company's LinkedIn page; the page names the website. Returns one trail entry."""
    cid = campaign.id if campaign else None
    if company.linkedin_url and not snapshot_ok(company.linkedin_page_json):
        if gate.enqueue(s, "linkedin_company", company.linkedin_url, company_id=company.id, campaign_id=cid):
            return {"step": "linkedin", "result": "queued the company page (Metro week only)"}
        return {"step": "linkedin", "result": "company page already queued"}
    if company.linkedin_url:
        return {"step": "linkedin", "result": "company page read, no website on it"}
    keep = [l for l in leads if l.persona_verdict == "keep" and l.profile_url and l.status == "new"]
    if not keep:
        return {"step": "linkedin", "result": "not queued (no persona-keep lead with a profile)"}
    lead = keep[0]
    raw = _loads(lead.raw_json) or {}
    if (raw.get("linkedin_profile") or {}).get("ok"):
        return {"step": "linkedin", "result": "profile read, no company page named"}
    if gate.enqueue(s, "linkedin_profile", lead.profile_url, company_id=company.id, lead_id=lead.id, campaign_id=cid):
        return {"step": "linkedin", "result": "queued the profile (Metro week only)"}
    return {"step": "linkedin", "result": "profile already queued"}


def store_trail(company: MetroCompany, steps: list[dict], now: datetime) -> None:
    company.domain_tried_json = json.dumps({"at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "steps": steps}, ensure_ascii=False)


def trail_of(company: MetroCompany) -> dict | None:
    t = _loads(company.domain_tried_json)
    return t if isinstance(t, dict) else None


def domain_why(company: MetroCompany) -> str | None:
    """Why a company has no domain, in the words the table shows; None when it has one."""
    if company.domain:
        return None
    t = trail_of(company)
    return df.trail_text(t["steps"]) if t else "not tried yet"


# ───────────────────────── one company ─────────────────────────

def pagespeed_wanted(campaign: MetroCampaign | None) -> bool:
    """PageSpeed runs only for niche (direct-client) campaigns. No campaign given (a direct call) keeps the old behaviour."""
    return campaign is None or campaign.type != "agency"


def _cache_days(s: Session) -> dict:
    return get_setting(s, "cache_days", {}) or {}


def enrich_company(s: Session, company: MetroCompany, *, fetch: webscan.Fetcher, get_json: pagespeed.JsonGetter | None = None,
                   ask: Callable[..., str] | None = None, use_ai: bool = True, campaign: MetroCampaign | None = None,
                   queue_browser_jobs: bool = True, sleep=time.sleep, now: datetime | None = None,
                   web: bool | None = None, on_step: Callable[[str], None] | None = None, logo_fetch=None) -> dict:
    """Steps 1-3 for one company; queues the browser-only readings. Returns what it did (for the progress view).
    `logo_fetch` (P3b #2): a bytes fetcher; when given, the company's logo is read from its own site after the scan."""
    now = now or utcnow()
    days = _cache_days(s)
    pace = float((get_setting(s, "pace_seconds", {}) or {}).get("web", 3))
    out: dict = {"company_id": company.id, "name": company.name, "did": [], "skipped": []}
    leads = s.query(MetroLead).filter_by(company_id=company.id).order_by(MetroLead.persona_score.desc()).all()
    step = on_step or (lambda _x: None)

    company.enrich_tried_at = now            # attempted: "Enrich next N" never picks this company again
    had_domain = bool(company.domain)
    step("reading the site" if had_domain else "finding the website")
    r = resolve_domain(s, company, leads, fetch=fetch, ask=ask, use_ai=use_ai, sleep=sleep, pace=pace, web=web)
    out["domain"], out["domain_source"] = r["domain"], r["source"]
    out["domain_new"] = bool(company.domain) and not had_domain
    if r["tried"]:
        out["domain_tried"] = r["tried"]
    if not company.domain:
        out["skipped"].append("no domain")
        steps = list(r["steps"])
        if queue_browser_jobs:
            li = queue_linkedin_for_domain(s, company, leads, campaign)
            steps.append(li)
            if li["result"].startswith("queued"):
                out["did"].append("LinkedIn: " + li["result"])
        store_trail(company, steps, now)
        out["domain_why"] = df.trail_text(steps)
        s.commit()
        return out
    if r["steps"]:
        store_trail(company, r["steps"], now)
    dom = company.domain

    # step 2: website scan
    step("website scan")
    if (not fresh(company.website_scan_at, int(days.get("website", 30)), ok=snapshot_ok(company.website_scan_json), now=now)
            or (snapshot_ok(company.website_scan_json) and not webscan.scan_current(company.website_scan_json))):   # Phase 3: older scanner
        scan = webscan.scan_site(dom, fetch, sleep=sleep, pace=pace)
        if scan.get("ok") or not snapshot_ok(company.website_scan_json):    # a failure never replaces a good reading
            company.website_scan_json, company.website_scan_at = json.dumps(scan, ensure_ascii=False), now
        out["did"].append("website scan" + ("" if scan.get("ok") else " (site did not answer)"))
    else:
        out["skipped"].append("website scan is fresh")
    s.commit()

    # step 2b (P3b #2): the company logo, from its own site (never a LinkedIn visit); no session is held across the fetch
    if logo_fetch is not None and dom and not company.logo_data and snapshot_ok(company.website_scan_json):
        step("logo")
        from . import logos
        found = logos.find_logo(dom, fetch, logo_fetch, sleep=sleep)
        if logos.store_logo(company, found):
            out["did"].append("logo")
        s.commit()

    # step 3a: PageSpeed (only for a site that answered, and ONLY for niche campaigns: decision "PageSpeed by segment", 25 Nov.
    # We sell an agency delivery capacity, not fixes to its own site, so an agency run never measures it; the agency's fit does
    # not count it as missing data either, see scoring.SEGMENT_SKIPPED_ROOTS)
    scan_ok = snapshot_ok(company.website_scan_json)
    if scan_ok and get_json is not None and pagespeed_wanted(campaign):
        step("PageSpeed")
        if not fresh(company.pagespeed_at, int(days.get("pagespeed", 14)), ok=snapshot_ok(company.pagespeed_json), now=now):
            key_row = s.get(MetroSetting, "pagespeed_api_key")
            key = json.loads(key_row.value_json) if key_row else None
            snap = pagespeed.measure(f"https://{dom}/", get_json, key or None)
            if snap.get("ok") or not snapshot_ok(company.pagespeed_json):
                company.pagespeed_json, company.pagespeed_at = json.dumps(snap), now
            out["did"].append("PageSpeed" + ("" if snap.get("ok") else f" failed ({snap.get('error')})"))
            sleep(float((get_setting(s, "pace_seconds", {}) or {}).get("pagespeed", 2)))
        else:
            out["skipped"].append("PageSpeed is fresh")
        s.commit()

    # step 3b: browser-only readings, queued (the gate hands them out only in a Metro week)
    if queue_browser_jobs and scan_ok:
        cid = campaign.id if campaign else None
        if not fresh(company.ads_at, int(days.get("ads", 14)), ok=snapshot_ok(company.ads_json), now=now):
            if gate.enqueue(s, "ads_transparency", dom, company_id=company.id, campaign_id=cid):
                out["did"].append("queued Ads Transparency")
        if not fresh(company.gbp_at, int(days.get("gbp", 30)), ok=snapshot_ok(company.gbp_json), now=now):
            q = " ".join(x for x in (company.name, company.country or (leads[0].location if leads else "")) if x)
            if gate.enqueue(s, "gbp", q.strip(), company_id=company.id, campaign_id=cid):
                out["did"].append("queued Business Profile")
        s.commit()
    return out


# ───────────────────────── a run over a campaign (background) ─────────────────────────

class Run:
    """One enrichment run at a time; progress is in memory (the snapshots themselves are the durable state)."""
    lock = threading.Lock()
    state: dict = {"running": False}
    stop_flag = threading.Event()


def status() -> dict:
    return dict(Run.state)


def stop() -> None:
    Run.stop_flag.set()


def order_group(domain: str | None, scanned_at) -> int:
    """F4: the order a run takes companies in. 0 = has a domain and no website scan yet (the cheap, useful ones), 1 = has a
    domain and a scan (a refresh), 2 = no domain (name patterns, AI lookup: slow, often fruitless, so they go last).
    "Enrich next N" and every other run share this, so the button's count and the run agree."""
    if domain:
        return 1 if scanned_at else 0
    return 2


def _company_ids(s: Session, campaign_id: int, lead_ids: list[int] | None) -> list[int]:
    q = (s.query(MetroLead.company_id, MetroCompany.domain, MetroCompany.website_scan_at)
         .join(MetroCompany, MetroCompany.id == MetroLead.company_id)
         .filter(MetroLead.campaign_id == campaign_id, MetroLead.status == "new", MetroLead.company_id.isnot(None)))
    if lead_ids is not None:             # an explicit (possibly empty) list is the scope; None = the whole campaign (API only)
        q = q.filter(MetroLead.id.in_(lead_ids))
    seen, rows = set(), []
    for cid, dom, scan in q.order_by(MetroLead.persona_score.desc(), MetroLead.id).all():
        if cid not in seen:
            seen.add(cid)
            rows.append((order_group(dom, scan), len(rows), cid))
    rows.sort()                          # stable: inside a group the best persona stays first
    return [cid for _g, _i, cid in rows]


def start_run(campaign_id: int, lead_ids: list[int] | None = None, *, fetch: webscan.Fetcher | None = None,
              get_json: pagespeed.JsonGetter | None = None, ask=None, use_ai: bool = True, background: bool = True,
              limit: int | None = None, sleep=time.sleep, web: bool | None = None, company_ids: list[int] | None = None) -> dict:
    """Start enrichment for a campaign's `new` leads (or only the given ones). Refuses a second run.
    Progress is the backend's (progress.py); the companies this run touches are marked for the "just enriched" filter.
    `company_ids`: exactly these companies (a resumed run: runqueue.py). The queue is kept in metro_runs (P3b #4b)."""
    from . import runqueue
    with Run.lock:
        if Run.state.get("running"):
            return {"started": False, "reason": "a run is already going", **Run.state}
        with Session(get_engine()) as s:
            ids = list(company_ids) if company_ids is not None else _company_ids(s, campaign_id, lead_ids)
            real_fetch = fetch is None              # a real run also reads the company logos (tests inject a fetcher: no logo step)
            if limit:
                ids = ids[:limit]
            started = utcnow()
            put_setting(s, "last_enrich_run", {"campaign_id": campaign_id, "started_at": started.strftime("%Y-%m-%dT%H:%M:%S"),
                                               "companies": len(ids)})
            s.commit()
        Run.stop_flag.clear()
        rid = progress.start("enrich", "Enriching", total=len(ids), campaign_id=campaign_id, stop=stop, by_click=True)
        qid = runqueue.begin("enrich", campaign_id, ids, label="Enriching", params={"use_ai": use_ai}, progress_id=rid)
        progress.update(rid, queue_id=qid)
        Run.state = {"running": True, "campaign_id": campaign_id, "total": len(ids), "done": 0, "failed": 0,
                     "started_at": started.isoformat(), "current": None, "log": [], "progress_id": rid,
                     "domains_found": 0, "domains_had": 0, "domains_missing": 0}
    fetch = fetch or webscan.http_fetcher()
    get_json = get_json or pagespeed.http_json_getter()
    from . import logos as _logos
    logo_fetch = _logos.http_bytes_fetcher() if real_fetch else None

    def work():
        touched: list[int] = []
        try:
            for cid in ids:
                if Run.stop_flag.is_set():
                    Run.state["stopped"] = True
                    break
                with Session(get_engine()) as s:
                    comp = s.get(MetroCompany, cid)
                    camp = s.get(MetroCampaign, campaign_id)
                    Run.state["current"] = comp.name if comp else cid
                    touched.append(cid)
                    progress.update(rid, current=comp.name if comp else str(cid), step="starting")
                    try:
                        res = enrich_company(s, comp, fetch=fetch, get_json=get_json, ask=ask, use_ai=use_ai, campaign=camp, sleep=sleep,
                                             web=web, on_step=lambda st: progress.update(rid, step=st), logo_fetch=logo_fetch)
                        Run.state["log"] = (Run.state["log"] + [res])[-30:]
                        if res.get("domain_new"):
                            Run.state["domains_found"] += 1
                        elif res.get("domain"):
                            Run.state["domains_had"] += 1
                        else:
                            Run.state["domains_missing"] += 1
                    except aiclient.AILimitError as e:    # P12 A 2: the usage limit pauses the run; this company is not done
                        s.rollback()
                        Run.state["paused"] = runqueue.pause(qid, e.resets_at, str(e)) or "unknown"
                        break
                    except Exception as e:           # one company never stops the run
                        s.rollback()
                        Run.state["failed"] += 1
                        Run.state["log"] = (Run.state["log"] + [{"company_id": cid, "error": f"{type(e).__name__}: {e}"[:200]}])[-30:]
                Run.state["done"] += 1
                runqueue.item_done(qid, cid)
                progress.update(rid, done=Run.state["done"], failed=Run.state["failed"])
        finally:
            st = Run.state
            # F5: the fit score needs no button. Every run ends by scoring the leads of the companies it touched (a stopped run
            # too), so what was just read is already in the Fit column. A scoring problem never turns a finished run into a failed one.
            progress.update(rid, step="scoring")
            try:
                with Session(get_engine()) as s2:
                    st["scored"] = scoring.score_companies(s2, touched, campaign_id=campaign_id).get("scored", 0)
            except Exception as e:
                st["scored"] = 0
                st["score_error"] = f"{type(e).__name__}: {e}"[:160]
            Run.state["running"] = False
            Run.state["current"] = None
            Run.state["finished_at"] = utcnow().isoformat()
            line = lines.enrich_line(done=st["done"], total=st["total"], found=st["domains_found"], had=st["domains_had"],
                                     missing=st["domains_missing"], failed=st["failed"], stopped=bool(st.get("stopped")))
            if st.get("paused"):
                line = f"{line} - paused at the Claude usage limit"
            progress.finish(rid, line, "stopped" if st.get("stopped") or st.get("paused") else "done")
            runqueue.end(qid, "stopped" if st.get("stopped") else "done", line)

    if background:
        threading.Thread(target=work, name="metro-enrich", daemon=True).start()
    else:
        work()
    return {"started": True, "total": len(ids), "progress_id": rid}


# P12 A 1: the time an "Enrich all (N)" may take. A company with a website is a scan of a few paced pages (about 25 s); one
# without is name patterns plus the AI lookup with web search (about 75 s). When earlier runs finished, their own pace is used.
EST_WITH_DOMAIN, EST_WITHOUT_DOMAIN = 25.0, 75.0


def estimate(s: Session, with_domain: int, without_domain: int) -> dict:
    """{seconds, per_company, measured}: measured = the median seconds a company took in the last finished enrich runs (3+ each)."""
    from . import runqueue
    import statistics
    rates = []
    for r in (s.query(runqueue.MetroRun).filter(runqueue.MetroRun.kind == "enrich", runqueue.MetroRun.status == "done",
                                               runqueue.MetroRun.finished_at.isnot(None))
              .order_by(runqueue.MetroRun.id.desc()).limit(8).all()):
        n = len(json.loads(r.done_json or "[]"))
        if n >= 3 and r.started_at:
            rates.append((r.finished_at - r.started_at).total_seconds() / n)
    n = with_domain + without_domain
    if rates:
        per = max(5.0, statistics.median(rates))
        return {"seconds": int(per * n), "per_company": round(per, 1), "measured": True}
    secs = with_domain * EST_WITH_DOMAIN + without_domain * EST_WITHOUT_DOMAIN
    return {"seconds": int(secs), "per_company": round(secs / n, 1) if n else 0, "measured": False}


# ───────────────────────── layer 2: the deep readings, queued for the shortlist ─────────────────────────

def queue_deep(s: Session, campaign: MetroCampaign, lead_ids: list[int] | None = None, *, now: datetime | None = None) -> dict:
    """Queue the readings that need a browser and cost a visit or a shared seat. Nothing here visits anything: the gate decides
    when and who.
      * Ahrefs (niche campaigns only): SHORTLISTED leads (layer 1 at or above the threshold), as before.
      * LinkedIn (P6 Part F, METRO_PLAN 17; liscrape.eligible): a lead with a CHANNEL (a sendable email or a connection) that is
        shortlisted, or not scored because no website was found. Per company at most 2 visits: the About page (website, team
        size, specialties) and the Jobs page (open roles); the person's profile (its Activity section gives the last posts).
        Fresh readings are not queued again, and gate.enqueue never queues a LinkedIn page visited in the last 30 days."""
    from . import liscrape
    now = now or utcnow()
    days = _cache_days(s)
    min_fit = float(get_setting(s, "shortlist_min_fit", 50))
    from .scoring import shortlist_filter
    q = s.query(MetroLead).filter(MetroLead.campaign_id == campaign.id, MetroLead.status == "new")
    if lead_ids is not None:
        q = q.filter(MetroLead.id.in_(lead_ids))
    queued = {"linkedin_company": 0, "linkedin_jobs": 0, "linkedin_profile": 0, "ahrefs": 0}
    job_ids: list[int] = []
    considered = 0
    no_linkedin: dict[str, int] = {}
    seen_companies: set[int] = set()
    li_days = int(days.get("linkedin_company", 30))
    for l in q.all():
        comp = s.get(MetroCompany, l.company_id) if l.company_id else None
        shortlisted = shortlist_filter(l, min_fit)
        li_ok, why = liscrape.eligible(l, comp, min_fit)
        if not shortlisted and not li_ok:
            continue
        considered += 1
        if (shortlisted and comp is not None and campaign.type == "niche" and comp.domain
                and not fresh(comp.ahrefs_at, int(days.get("ahrefs", 30)), ok=snapshot_ok(comp.ahrefs_json), now=now)
                and (j := gate.enqueue(s, "ahrefs", comp.domain, company_id=comp.id, campaign_id=campaign.id))):
            queued["ahrefs"] += 1
            job_ids.append(j.id)
        if not li_ok:
            no_linkedin[why] = no_linkedin.get(why, 0) + 1
            continue
        if comp is not None and comp.id not in seen_companies and comp.linkedin_url:
            seen_companies.add(comp.id)
            for kind, at, raw_json in (("linkedin_company", comp.linkedin_page_at, comp.linkedin_page_json),
                                       ("linkedin_jobs", comp.linkedin_jobs_at, comp.linkedin_jobs_json)):
                if (not fresh(at, li_days, ok=snapshot_ok(raw_json), now=now)
                        and (j := gate.enqueue(s, kind, comp.linkedin_url, company_id=comp.id, lead_id=l.id, campaign_id=campaign.id))):
                    queued[kind] += 1
                    job_ids.append(j.id)
        raw = json.loads(l.raw_json or "{}")
        prof = raw.get("linkedin_profile") or {}
        prof_at = None
        if prof.get("fetched_at"):
            try:
                prof_at = datetime.strptime(prof["fetched_at"], "%Y-%m-%dT%H:%M:%SZ")
            except ValueError:
                prof_at = None
        if (l.profile_url and not fresh(prof_at, 30, ok=bool(prof.get("ok")), now=now)
                and (j := gate.enqueue(s, "linkedin_profile", l.profile_url, company_id=l.company_id, lead_id=l.id, campaign_id=campaign.id))):
            queued["linkedin_profile"] += 1
            job_ids.append(j.id)
    s.commit()
    return {"shortlisted_considered": considered, "queued": queued, "min_fit": min_fit, "job_ids": job_ids, "no_linkedin": no_linkedin}


def follow_jobs(campaign_id: int, job_ids: list[int], label: str = "Deep readings") -> str | None:
    """A progress run that follows queued extension jobs as they come back (done, failed or cancelled). It closes by
    itself when every job is in. Nothing to follow: no run."""
    if not job_ids:
        return None
    ids = list(job_ids)

    def poll() -> dict:
        with Session(get_engine()) as s:
            rows = s.query(MetroScrapeJob.status, MetroScrapeJob.kind).filter(MetroScrapeJob.id.in_(ids)).all()
            wk = gate.week_mode(s)
        done = sum(1 for st, _ in rows if st == "done")
        failed = sum(1 for st, _ in rows if st in ("failed", "cancelled"))
        waiting = sum(1 for st, k in rows if st in ("queued", "leased"))
        li_waiting = sum(1 for st, k in rows if st in ("queued", "leased") and k in gate.LINKEDIN_KINDS)
        detail = ""
        if li_waiting and wk != "metro":
            detail = f"{li_waiting} LinkedIn reading(s) wait for a Metro week"
        elif waiting:
            detail = f"{waiting} waiting for the browser extension"
        out = {"total": len(rows), "done": done + failed, "failed": failed, "detail": detail}
        if rows and waiting == 0:
            out.update(finished=True, result=lines.line("Deep readings", lines.part(done, "page", tail="read") or "nothing could be read",
                                                        lines.part(failed, "failed", "failed")))
        return out

    return progress.start("deep", label, total=len(ids), campaign_id=campaign_id, poll=poll)
