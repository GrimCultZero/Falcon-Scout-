"""P4b (METRO_PLAN 23, 28 Nov 2026): failed website scans are NOT "enriched", and they can be retried.

Real case: five connected leads with business emails had no fit score because their 25 Nov scan said "the site did not answer";
a failed scan counted as enriched, so nothing ever tried again. Now:
  * `failed_sql` / `scan_failed`: a company WITH a domain whose stored scan is a failure (never a good reading) is "site did not
    answer": the leads table says so, the Enrich card counts it ("N sites did not answer - Retry"), the "enriched" filter leaves it out;
  * "Retry website scan (N)" (`start_retry_run`) reads those sites again on the backend, first with a browser-like user agent and a
    longer timeout (some sites refuse a bot's user agent or answer slowly); a site still blocked gets the BROWSER reading queued (job
    kind `website`, the metro-linkedin extension opens the home page in Oleh's Chrome and sends its HTML back; it never touches
    LinkedIn, so it runs in both week modes). A failure never replaces a good reading;
  * after the retry the fit score is worked out as after any enrich run (`scoring.score_companies`), and a browser reading that lands
    is scored the same way (results.complete_job).
Nothing here sends anything or spends a paid service.
"""
from __future__ import annotations

import json
import threading
import time

from sqlalchemy import and_
from sqlalchemy.orm import Session

from . import gate, lines, progress, scoring, webscan
from .db import MetroCampaign, MetroCompany, MetroLead, get_engine, get_setting, utcnow

RETRY_TIMEOUT = 30.0                 # seconds per page (the first scan used 12)
FAILED_PREFIX = '{"ok": false'       # how webscan.scan_site's failure is stored (json.dumps keeps "ok" first)


def failed_sql():
    """SQL condition: the company has a domain and its stored scan is a failure."""
    return and_(MetroCompany.domain.isnot(None), MetroCompany.website_scan_json.like(FAILED_PREFIX + "%"))


def scan_failed(company: MetroCompany | None) -> bool:
    if company is None or not company.domain or not company.website_scan_json:
        return False
    try:
        snap = json.loads(company.website_scan_json)
    except ValueError:
        return False
    return isinstance(snap, dict) and snap.get("ok") is False


def failed_companies(s: Session, campaign_id: int, lead_ids: list[int] | None = None) -> list[MetroCompany]:
    """The campaign's usable companies whose site did not answer (the ticked rows only, when given)."""
    q = (s.query(MetroCompany).join(MetroLead, MetroLead.company_id == MetroCompany.id)
         .filter(MetroLead.campaign_id == campaign_id, MetroLead.status == "new", failed_sql()))
    if lead_ids is not None:
        q = q.filter(MetroLead.id.in_(lead_ids))
    seen, out = set(), []
    for c in q.order_by(MetroCompany.id).all():
        if c.id not in seen:
            seen.add(c.id)
            out.append(c)
    return out


def summary(s: Session, campaign_id: int) -> dict:
    comps = failed_companies(s, campaign_id)
    ids = [c.id for c in comps]
    leads = s.query(MetroLead).filter(MetroLead.campaign_id == campaign_id, MetroLead.status == "new", MetroLead.company_id.in_(ids)).count() if ids else 0
    queued = 0
    if ids:
        from .db import MetroScrapeJob
        queued = s.query(MetroScrapeJob).filter(MetroScrapeJob.kind == "website", MetroScrapeJob.company_id.in_(ids),
                                                MetroScrapeJob.status.in_(("queued", "leased"))).count()
    return {"companies": len(comps), "leads": leads, "browser_queued": queued,
            "list": [{"id": c.id, "name": c.name, "domain": c.domain, "error": _err(c)} for c in comps[:50]]}


def _err(c: MetroCompany) -> str:
    try:
        return str(json.loads(c.website_scan_json or "{}").get("error") or "the site did not answer")
    except ValueError:
        return "the site did not answer"


def retry_company(s: Session, company: MetroCompany, *, fetch: webscan.Fetcher, sleep=time.sleep, pace: float = 3.0,
                  queue_browser: bool = True, campaign_id: int | None = None) -> dict:
    """Read one failed site again (browser-like user agent, longer timeout). Still failing = queue the browser reading."""
    now = utcnow()
    scan = webscan.scan_site(company.domain, fetch, sleep=sleep, pace=pace)
    if scan.get("ok"):
        company.website_scan_json, company.website_scan_at = json.dumps(scan, ensure_ascii=False), now
        s.commit()
        return {"company_id": company.id, "result": "read"}
    company.website_scan_json = json.dumps({**scan, "retried": True}, ensure_ascii=False)   # still a failure (it was one already)
    company.website_scan_at = now
    if queue_browser:                       # queued now, or already waiting from an earlier retry: either way the browser reads it
        gate.enqueue(s, "website", company.domain, company_id=company.id, campaign_id=campaign_id)
    s.commit()
    return {"company_id": company.id, "result": "browser" if queue_browser else "failed"}


class RetryRun:
    lock = threading.Lock()
    state: dict = {"running": False}
    stop_flag = threading.Event()


def stop() -> None:
    RetryRun.stop_flag.set()


def start_retry_run(campaign_id: int, lead_ids: list[int] | None = None, *, fetch: webscan.Fetcher | None = None, sleep=time.sleep,
                    background: bool = True) -> dict:
    with Session(get_engine()) as s:
        if s.get(MetroCampaign, campaign_id) is None:
            return {"started": False, "reason": "no such campaign"}
        ids = [c.id for c in failed_companies(s, campaign_id, lead_ids)]
        pace = float((get_setting(s, "pace_seconds", {}) or {}).get("web", 3))
    if not ids:
        return {"started": False, "reason": "no site in this campaign is marked \"did not answer\""}
    with RetryRun.lock:
        if RetryRun.state.get("running"):
            return {"started": False, "reason": "a website retry is already going"}
        RetryRun.stop_flag.clear()
        rid = progress.start("rescan", "Retrying website scans", total=len(ids), campaign_id=campaign_id, stop=stop, by_click=True)
        RetryRun.state = {"running": True, "done": 0, "read": 0, "browser": 0, "failed": 0, "progress_id": rid}
    fetch = fetch or webscan.http_fetcher(timeout=RETRY_TIMEOUT, user_agent=webscan.BROWSER_USER_AGENT)

    def work():
        st = RetryRun.state
        try:
            for cid in ids:
                if RetryRun.stop_flag.is_set():
                    st["stopped"] = True
                    break
                with Session(get_engine()) as s:
                    c = s.get(MetroCompany, cid)
                    progress.update(rid, current=f"{c.name} ({c.domain})" if c else str(cid), step="reading the site")
                    try:
                        r = retry_company(s, c, fetch=fetch, sleep=sleep, pace=pace, campaign_id=campaign_id)
                        st[r["result"]] = st.get(r["result"], 0) + 1
                    except Exception:            # one site never stops the run
                        s.rollback()
                        st["failed"] += 1
                st["done"] += 1
                progress.update(rid, done=st["done"])
            progress.update(rid, step="scoring")
            try:
                with Session(get_engine()) as s2:
                    st["scored"] = scoring.score_companies(s2, ids, campaign_id=campaign_id).get("scored", 0)
            except Exception:
                st["scored"] = 0
        finally:
            st["running"] = False
            line = lines.line(f"Website retry for {lines.plural(st['done'], 'site')}" + (" (stopped)" if st.get("stopped") else ""),
                              lines.part(st["read"], "read now", "read now"),
                              lines.part(st["browser"], "still blocked: the browser reading is queued",
                                         "still blocked: the browser readings are queued"),
                              lines.part(st["failed"], "failed", "failed"))
            progress.finish(rid, line, "stopped" if st.get("stopped") else "done")

    if background:
        threading.Thread(target=work, name="metro-rescan", daemon=True).start()
    else:
        work()
    return {"started": True, "total": len(ids), "progress_id": rid}


def store_browser_reading(s: Session, company: MetroCompany, html: str, final_url: str | None, now=None) -> dict:
    """The extension's reading of a site's home page (job kind `website`): analysed by the same scanner as a backend fetch, with
    the home page served from the HTML it sent (the other pages are not read in the browser). A failure never replaces a good
    reading. -> the stored snapshot."""
    now = now or utcnow()
    home = final_url or f"https://{company.domain}/"
    text = str(html or "")[:webscan.MAX_BYTES]

    def served(url: str):
        if text and url.rstrip("/").split("://")[-1].removeprefix("www.") == home.rstrip("/").split("://")[-1].removeprefix("www."):
            return 200, home, text
        if text and url.rstrip("/").split("://")[-1].removeprefix("www.") == company.domain:
            return 200, home, text
        return 0, url, ""
    scan = webscan.scan_site(company.domain, served, sleep=lambda _x: None, pace=0)
    scan["source"] = "browser"
    if scan.get("ok") or not _good(company):
        company.website_scan_json, company.website_scan_at = json.dumps(scan, ensure_ascii=False), now
    return scan


def _good(company: MetroCompany) -> bool:
    try:
        return bool(company.website_scan_json and json.loads(company.website_scan_json).get("ok"))
    except ValueError:
        return False


def fit_note(lead: MetroLead, company: MetroCompany | None) -> str | None:
    """P4b (METRO_PLAN 23c): the Fit cell's words when there is no score. A lead whose fit could not be measured at all (coverage 0)
    is "not scored: no website data", never fit 0 and never silently missing."""
    if lead.fit_score is not None or company is None:
        return None
    if scan_failed(company):
        return "not scored: the site did not answer"
    if company.enrich_tried_at is not None or company.website_scan_at is not None:
        return "not scored: no website data"
    return None
