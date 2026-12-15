"""P8 (Oleh, 8 Dec): the Cases list in Settings. Every stored IT Force case page with the SHORT English description the writer must
use, the pages that count as the SAME case (caseid.py), the titles and addresses that read as translations, and the Excluded
switch (date and reason). Nothing here writes a chain: an edit or an exclusion runs the checks again over the unapproved chains
that link the case, so they turn "Do not send as is" and "Rewrite flagged" can write them again.
"""
from __future__ import annotations

import re
import threading

from sqlalchemy.orm import Session

from . import caseid, cases
from .db import MetroCampaign, MetroCaseLink, MetroLead, MetroTouch, get_engine, utcnow

MAX_DESCRIPTION = 120


def linking(s: Session, case_ids: list[int]) -> dict[int, set[int]]:
    """{case id: lead ids} whose CURRENT wave links it (any state)."""
    out: dict[int, set[int]] = {}
    if not case_ids:
        return out
    q = (s.query(MetroTouch.case_link_id, MetroLead.id).join(MetroLead, MetroLead.id == MetroTouch.lead_id)
         .filter(MetroTouch.case_link_id.in_(case_ids), MetroTouch.status != "cancelled", MetroTouch.cycle == MetroLead.current_cycle))
    for cid, lid in q.all():
        out.setdefault(cid, set()).add(lid)
    return out


def view(s: Session) -> dict:
    rows = caseid.all_rows(s)
    groups = caseid.groups(rows)
    same = {i: g for g in groups for i in g["ids"]}
    used = linking(s, [r["id"] for r in rows])
    for r in rows:
        g = same.get(r["id"])
        r["same_as"] = [i for i in g["ids"] if i != r["id"]] if g else []
        r["same_why"] = g["why"] if g else None
        r["services"] = sorted(cases.case_services(r))
        r["sectors"] = caseid.case_sectors(r)
        r["fact"] = caseid.case_fact(r)
        r["chains"] = len(used.get(r["id"], ()))
    tags = sorted({t for r in rows for t in r["industry_tags"]})
    return {"total": len(rows), "industry_tags": tags, "cases": rows, "groups": groups,
            "counts": {"excluded": sum(1 for r in rows if r["excluded"]), "translated": sum(1 for r in rows if r["translated_title"]),
                       "no_description": sum(1 for r in rows if not r["description"]), "groups": len(groups)}}


def recheck_linking(s: Session, case_ids: list[int]) -> dict:
    """The checks again over the UNAPPROVED chains that link one of these cases (no text changes; an approved or sending chain is
    left as it is). -> {"chains", "flagged"}"""
    from . import chains
    leads = sorted({l for v in linking(s, case_ids).values() for l in v})
    n = flagged = 0
    for lid in leads:
        lead = s.get(MetroLead, lid)
        camp = s.get(MetroCampaign, lead.campaign_id) if lead and lead.campaign_id else None
        ts = chains._current(s, lead) if lead else []
        if camp is None or lead.chain_approved_at is not None or any(t.status != "draft" for t in ts):
            continue
        n += 1
        flagged += int(not chains.recheck(s, lead, camp)["ok"])
    return {"chains": n, "flagged": flagged}


def patch(s: Session, case_id: int, *, description: str | None = None, excluded: bool | None = None, reason: str | None = None) -> dict:
    row = s.get(MetroCaseLink, case_id)
    if row is None:
        raise LookupError("no such case")
    if description is not None:
        d = re.sub(r"\s+", " ", description).strip().rstrip(".")
        if not d:
            raise ValueError("the description cannot be empty: it is the wording every message uses for this case")
        if len(d) > MAX_DESCRIPTION:
            raise ValueError(f"keep the description under {MAX_DESCRIPTION} characters: it goes inside a sentence")
        if re.search(r"https?://|www\.|[\u0400-\u04ff]", d):
            raise ValueError("plain English words only: no address, no Cyrillic")
        if d != row.description:
            row.description, row.description_source = d, "edited"
    if excluded is True:
        why = str(reason or "").strip()
        if not why and not row.excluded_reason:
            raise ValueError("say why this case is excluded (the reason is stored with the date)")
        if row.excluded_at is None:
            row.excluded_at = utcnow()
        row.excluded_reason = why[:200] or row.excluded_reason
    elif excluded is False:
        row.excluded_at = row.excluded_reason = None
    row.updated_at = utcnow()
    s.flush()
    r = recheck_linking(s, [case_id])
    s.commit()
    return {"case": next(x for x in view(s)["cases"] if x["id"] == case_id), **r}


# ───────────────────────── "Read the case pages again" (background, paced, stoppable) ─────────────────────────

class ReadRun:
    lock = threading.Lock()
    running = False
    stop_flag = threading.Event()


def start_read_run(*, fetch=None, background: bool = True, **kw) -> dict:
    """The listing pages (new cases, tags), then every case's own page (client, results), then the checks over the stored chains.
    An exclusion and a description that is there always stay."""
    from . import lines as _l
    from . import progress
    with ReadRun.lock:
        if ReadRun.running:
            return {"started": False, "reason": "the case pages are being read already"}
        ReadRun.running = True
        ReadRun.stop_flag.clear()
    rid = progress.start("cases", "Reading the IT Force case pages", stop=ReadRun.stop_flag.set, by_click=True)

    def work():
        status, line = "failed", "Case pages not read"
        try:
            with Session(get_engine()) as s:
                r = cases.import_cases(s, fetch, **kw)
                if not r.get("ok"):
                    line = f"Case pages not read: {r.get('error')}"
                    return
                p = cases.read_case_pages(s, fetch, stopped=ReadRun.stop_flag.is_set,
                                          on_page=lambda i, n, title: progress.update(rid, total=n, done=i, current=title, step="case page"),
                                          **{k: v for k, v in kw.items() if k in ("sleep", "pace")})
                from . import chains
                chains.recheck_all(s)
                empty = s.query(MetroCaseLink).filter(MetroCaseLink.description.is_(None)).count()
            status = "stopped" if p["stopped"] else "done"
            line = _l.line(f"Case pages: {p['read']} of {r['total']} read" + (" (stopped)" if p["stopped"] else ""),
                           _l.part(r["added"], "new", "new"), _l.part(r["updated"], "updated", "updated"),
                           _l.part(p["failed"], "did not answer", "did not answer"),
                           _l.part(empty, "without an English description", "without an English description", "(Settings > Cases)"))
        except Exception as e:                     # noqa: BLE001 - the run says why it ended
            line = f"Case pages not read: {type(e).__name__}: {e}"[:200]
        finally:
            ReadRun.running = False
            progress.finish(rid, line, status)

    if background:
        threading.Thread(target=work, name="metro-cases", daemon=True).start()
    else:
        work()
    return {"started": True, "progress_id": rid}
