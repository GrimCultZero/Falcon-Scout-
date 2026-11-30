"""Hunter.io as Metro's second email finder (METRO_PLAN.md Minor fixes 18, 20b and 21; METRO_TASK.md P4a, Part A).

Facts (28 Nov 2026): Hunter's FREE plan has API access; Email Finder by first name + last name + domain; 1 credit per email
FOUND (a miss costs nothing). Oleh's key is `HUNTER_API_KEY` in `.env`. It is sent as the `X-API-KEY` header only (Hunter is
deprecating keys in the URL), never printed, logged, stored in the database or returned by any route.

The policy (Oleh's #21, binding), `plan()`:
  * only SHORTLISTED leads (fit at or above `shortlist_min_fit`, default 50) of the campaign;
  * only companies where no usable lead has a WORK email yet (none, or only a personal one: gmail, outlook, icloud ...);
  * ONE person per company: the highest-fit decision-maker (owner / founder / CEO / president / managing partner before other
    titles at equal fit); when Hunter finds nothing for that person, the next person of the company is asked; it stops at the
    first work email. The colleagues stay held, like in chains;
  * best-fit companies first. At most one credit per company (one found email), so "up to N credits" = N companies.
  * a person Hunter found nothing for is not asked again for MISS_DAYS (the next one of the company is).
Never automatic: `start_run` is only called by the button.

Storing (`store_found`): source `hunter`; Hunter `valid` -> `verified`; `accept_all` -> `catch_all` (the company's server accepts
any address, so this one could not be confirmed: NOT sendable until Oleh marks it verified); `invalid` -> `invalid` (decision of
P4a: Hunter's own "invalid" is never stored as sendable); anything else -> `unverified`. A work email beats a personal one (the
personal one is kept as a second address in `raw_json.mapped.other_emails`, never deleted); a `verified` work address is never
replaced. An address on the suppression list is never stored.

`import_csv` reads Oleh's one-off test file (`Claude outputs/Hunter test results.csv`: First, Last, Company, Website, Email we had,
Hunter email, Score, Verification) through the one Import button: rows are matched by first + last name AND the company's domain
(or name) within the campaign, then stored with the same `store_found`.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import timedelta
from typing import Callable

from sqlalchemy.orm import Session

from . import accounts
from . import csvimport as ci
from . import lhenrich, progress
from . import scoring as sc
from .db import ROOT, MetroCampaign, MetroCompany, MetroLead, get_engine, get_setting, utcnow
from .suppression import normalize

API = "https://api.hunter.io/v2"
TIMEOUT = 30
BACKOFF = (3, 8, 20)            # seconds to wait after a 429 before trying again (Retry-After wins when Hunter sends it)
PACE = 0.4                      # seconds between two Finder calls (Hunter allows 15 a second; we never need that)
MISS_DAYS = 30                  # a person Hunter found nothing for is not asked again for this long
ACCOUNT_CACHE_SECONDS = 60
KEY_NAME = "HUNTER_API_KEY"

# Personal (free-mail) domains: Linked Helper's "personal" type, or any of these (csvimport.FREE_MAIL has the long list).
PERSONAL_HINTS = ("gmail.", "googlemail.", "outlook.", "hotmail.", "live.", "me.com", "icloud.", "yahoo.", "aol.", "msn.")
STATUS_FROM_HUNTER = {"valid": "verified", "accept_all": "catch_all", "invalid": "invalid"}
CATCH_ALL_TIP = "the company's server accepts any address, so this one could not be confirmed"


class HunterError(Exception):
    """kind: key (no key / refused), limit (429 after the back-offs, or credits used up), network, bad (Hunter could not read the
    request). The message never carries the key."""

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind


# ───────────────────────── the key and the HTTP call ─────────────────────────

def _env_file_value(name: str) -> str | None:
    p = ROOT / ".env"
    try:
        for line in p.read_text(encoding="utf-8-sig").splitlines():
            if line.strip().startswith(name + "="):
                return line.split("=", 1)[1].strip().strip('"').strip("'") or None
    except OSError:
        return None
    return None


def _key_from_env() -> str | None:
    return (os.getenv(KEY_NAME) or "").strip() or _env_file_value(KEY_NAME)


KEY_SOURCE: Callable[[], str | None] = _key_from_env   # tests and the offline scratch run replace it


def api_key() -> str | None:
    try:
        return KEY_SOURCE() or None
    except Exception:
        return None


def has_key() -> bool:
    return bool(api_key())


def _http_default(url: str, headers: dict, timeout: float) -> tuple[int, dict, bytes]:
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read()
    except urllib.error.HTTPError as e:
        try:
            body = e.read()
        except Exception:
            body = b""
        return e.code, {k.lower(): v for k, v in (e.headers or {}).items()}, body


HTTP: Callable[[str, dict, float], tuple[int, dict, bytes]] = _http_default   # tests and the offline scratch run replace it
SLEEP: Callable[[float], None] = time.sleep


def _errors_text(body: bytes) -> str:
    try:
        d = json.loads(body or b"{}")
        errs = d.get("errors") or []
        return "; ".join(str(e.get("details") or e.get("id") or "") for e in errs if isinstance(e, dict))[:200]
    except Exception:
        return ""


def _get(path: str, params: dict | None = None, *, key: str | None = None, http=None, sleep=None) -> dict:
    """One GET to Hunter with the key in the X-API-KEY header. 429 = wait and try again (Retry-After, else BACKOFF); 401 = the
    key is refused; 451 = the person asked Hunter to leave them out (no email, not an error); 400 / 404 / 422 = Hunter could not
    use the request (no email for it); 5xx and network errors: one more try. Returns the JSON answer."""
    key = key or api_key()
    if not key:
        raise HunterError("key", f"no Hunter API key ({KEY_NAME} in .env)")
    http = http or HTTP
    sleep = sleep or SLEEP
    url = f"{API}/{path}" + ("?" + urllib.parse.urlencode(params) if params else "")
    headers = {"X-API-KEY": key, "Accept": "application/json", "User-Agent": "Metro (Falcon Scout)"}
    limit_tries, net_tries = 0, 0
    while True:
        try:
            status, hdrs, body = http(url, headers, TIMEOUT)
        except (urllib.error.URLError, OSError, TimeoutError) as e:
            if net_tries < 1:
                net_tries += 1
                sleep(BACKOFF[0])
                continue
            raise HunterError("network", f"Hunter did not answer ({type(e).__name__})")
        if status == 429:
            if limit_tries < len(BACKOFF):
                try:
                    wait = float((hdrs or {}).get("retry-after") or BACKOFF[limit_tries])
                except ValueError:
                    wait = BACKOFF[limit_tries]
                limit_tries += 1
                sleep(min(max(wait, 1.0), 60.0))
                continue
            raise HunterError("limit", "Hunter says the limit is reached (429 after waiting three times): "
                              + (_errors_text(body) or "too many requests, or this month's credits are used up"))
        if status == 401:
            raise HunterError("key", "Hunter refused the API key (401). Check HUNTER_API_KEY in .env")
        if status == 403:
            raise HunterError("limit", "Hunter refused the request (403): " + (_errors_text(body) or "the plan does not allow it"))
        if status == 451:
            return {"_excluded": True}
        if status in (400, 404, 422):
            return {"_bad": status, "_why": _errors_text(body)}
        if status >= 500:
            if net_tries < 1:
                net_tries += 1
                sleep(BACKOFF[0])
                continue
            raise HunterError("network", f"Hunter answered {status}")
        try:
            return json.loads(body or b"{}")
        except ValueError:
            raise HunterError("network", "Hunter's answer was not JSON")


def find_email(first: str, last: str, domain: str, *, key: str | None = None, http=None, sleep=None) -> dict:
    """{"found", "email", "score", "status" (Hunter's verification word), "note"}. A miss (no email) costs no credit."""
    d = _get("email-finder", {"domain": domain, "first_name": first, "last_name": last}, key=key, http=http, sleep=sleep)
    if d.get("_excluded"):
        return {"found": False, "email": None, "score": None, "status": None, "note": "excluded (the person asked Hunter to leave them out)"}
    if d.get("_bad"):
        return {"found": False, "email": None, "score": None, "status": None, "note": f"Hunter could not use this request ({d['_bad']}{': ' + d['_why'] if d.get('_why') else ''})"}
    data = d.get("data") or {}
    email = normalize("email", data.get("email")) if data.get("email") else None
    ver = (data.get("verification") or {}).get("status")
    return {"found": bool(email), "email": email, "score": data.get("score"), "status": ver, "note": None if email else "not found"}


_account_cache: dict = {"at": 0.0, "value": None}


def account(*, key: str | None = None, http=None, fresh: bool = False) -> dict:
    """Credits left this month from Hunter's /v2/account (free). Only numbers and the plan are kept; the account's name and
    email are dropped. {"ok", "credits_left", "credits_available", "credits_used", "reset_date", "plan"} or {"ok": False, "error"}."""
    if not (key or api_key()):
        return {"ok": False, "key": False, "error": f"no Hunter API key ({KEY_NAME} in .env)"}
    now = time.time()
    if not fresh and _account_cache["value"] is not None and now - _account_cache["at"] < ACCOUNT_CACHE_SECONDS:
        return _account_cache["value"]
    try:
        d = (_get("account", None, key=key, http=http, sleep=lambda _s: None).get("data") or {})
    except HunterError as e:
        return {"ok": False, "key": e.kind != "key", "error": str(e)}
    req = d.get("requests") or {}
    pool = req.get("credits") if isinstance(req.get("credits"), dict) else req.get("searches") if isinstance(req.get("searches"), dict) else {}

    def num(x):
        try:
            return float(x)
        except (TypeError, ValueError):
            return None
    avail, used, left = num(pool.get("available")), num(pool.get("used")), num(pool.get("remaining"))
    if left is None and avail is not None and used is not None:
        left = avail - used
    out = {"ok": left is not None, "key": True, "credits_left": int(left) if left is not None else None,
           "credits_available": int(avail) if avail is not None else None, "credits_used": used,
           "reset_date": d.get("reset_date"), "plan": d.get("plan_name")}
    if left is None:
        out["error"] = "Hunter's account answer had no credit numbers"
    _account_cache.update(at=now, value=out)
    return out


def forget_account() -> None:
    _account_cache.update(at=0.0, value=None)


# ───────────────────────── who has a work email, who is asked ─────────────────────────

def is_personal_address(email: str | None) -> bool:
    e = (email or "").lower()
    return bool(e) and (ci.email_is_free_mail(e) or any(h in e.split("@")[-1] + "." for h in PERSONAL_HINTS))


def has_work_email(lead: MetroLead) -> bool:
    """A business address that is not known to be bad (Linked Helper's "personal" type or a free-mail domain is not work)."""
    return bool(lead.email) and (lead.email_type or "") != "personal" and not is_personal_address(lead.email) and lead.email_status != "invalid"


def decision_maker(lead: MetroLead) -> bool:
    return bool(accounts.SENIOR.search(lead.title or ""))


def _mapped(lead: MetroLead) -> dict:
    try:
        return (json.loads(lead.raw_json) if lead.raw_json else {}).get("mapped") or {}
    except ValueError:
        return {}


def _set_mapped(lead: MetroLead, key: str, value) -> None:
    try:
        raw = json.loads(lead.raw_json) if lead.raw_json else {}
    except ValueError:
        raw = {}
    raw.setdefault("mapped", {})[key] = value
    lead.raw_json = json.dumps(raw, ensure_ascii=False)


def recently_missed(lead: MetroLead, now=None) -> bool:
    h = _mapped(lead).get("hunter") or {}
    if h.get("result") not in ("not found", "excluded", "bad request"):
        return False
    try:
        from datetime import datetime
        at = datetime.strptime(str(h.get("at"))[:19], "%Y-%m-%dT%H:%M:%S")
    except ValueError:
        return False
    return (now or utcnow()) - at < timedelta(days=MISS_DAYS)


def names_of(lead: MetroLead) -> tuple[str, str]:
    """(first, last) as Hunter wants them: the stored names, else split from the full name."""
    first, last = (lead.first_name or "").strip(), (lead.last_name or "").strip()
    if (not first or not last) and lead.full_name:
        parts = [p for p in re.split(r"\s+", lead.full_name.strip()) if p]
        if len(parts) >= 2:
            first = first or parts[0]
            last = last or parts[-1]
    last = re.sub(r",.*$", "", last).strip()          # "Smith, MBA" -> "Smith"
    return first, last


def order_key(lead: MetroLead) -> tuple:
    """Within a company: highest fit, then the decision-maker, then persona, then the older lead."""
    return (-(lead.fit_score or 0), not decision_maker(lead), -(lead.persona_score or 0), lead.id)


def plan(s: Session, campaign: MetroCampaign, lead_ids: list[int] | None = None) -> dict:
    """Who "Find work emails (Hunter)" would ask, company by company (see the module docstring). Reads only."""
    threshold = float(get_setting(s, "shortlist_min_fit", 50))
    usable = s.query(MetroLead).filter(MetroLead.campaign_id == campaign.id, MetroLead.status == "new").all()
    by_company: dict[int, list[MetroLead]] = {}
    for l in usable:
        if l.company_id:
            by_company.setdefault(l.company_id, []).append(l)
    short = [l for l in usable if sc.shortlist_filter(l, threshold) and (lead_ids is None or l.id in set(lead_ids))]
    skipped = Counter()
    groups: dict[int, list[MetroLead]] = {}
    for l in short:
        if not l.company_id:
            skipped["no company"] += 1
            continue
        groups.setdefault(l.company_id, []).append(l)
    companies = []
    now = utcnow()
    for cid, leads in groups.items():
        comp = s.get(MetroCompany, cid)
        if any(has_work_email(x) for x in by_company.get(cid, [])):
            skipped["company already has a work email"] += 1
            continue
        if comp is None or not comp.domain:
            skipped["company has no website"] += 1
            continue
        people = []
        for l in sorted(leads, key=order_key):
            first, last = names_of(l)
            if accounts.is_company_page(l):
                skipped["a company page, not a person"] += 1
            elif not first or not last:
                skipped["no first and last name"] += 1
            elif recently_missed(l, now):
                skipped[f"Hunter found nothing in the last {MISS_DAYS} days"] += 1
            else:
                people.append(l)
        if not people:
            continue
        companies.append({"company_id": cid, "name": comp.name, "domain": comp.domain, "fit": max(p.fit_score or 0 for p in people),
                          "people": [{"id": p.id, "name": p.full_name, "title": p.title, "decision_maker": decision_maker(p),
                                      "has_personal": bool(p.email)} for p in people]})
    companies.sort(key=lambda c: (-c["fit"], c["name"] or ""))
    return {"companies": companies, "n_companies": len(companies), "n_people": sum(len(c["people"]) for c in companies),
            "max_credits": len(companies), "skipped": dict(skipped), "min_fit": threshold}


# ───────────────────────── storing a found address ─────────────────────────

def status_of(word: str | None) -> str:
    return STATUS_FROM_HUNTER.get((word or "").strip().lower(), "unverified")


def _suppressed(s: Session, email: str) -> str | None:
    from .emailfinder import _suppressed_address       # local import: emailfinder does not import this module
    return _suppressed_address(s, email)


def store_found(s: Session, lead: MetroLead, email: str, hunter_status: str | None, score=None, *, dry_run: bool = False,
                source: str = "hunter") -> str:
    """Put a Hunter address on the lead by the rules of the module docstring. Returns the outcome:
    stored | replaced_personal | replaced_unverified | upgraded | same_email | kept_verified | kept_existing | refused_suppressed |
    invalid_address."""
    e = normalize("email", email)
    if not e:
        return "invalid_address"
    if _suppressed(s, e):
        return "refused_suppressed"
    status = status_of(hunter_status)
    typ = "personal" if is_personal_address(e) else "business"
    rank = {"invalid": 0, "unverified": 1, "domain_ok": 2, "catch_all": 2, "verified": 3}

    def put(outcome: str, stash: bool) -> str:
        if dry_run:
            return outcome
        if stash:
            lhenrich.stash_other_email(lead, lead.email)
        lead.email, lead.email_source, lead.email_type = e, source, typ
        lead.email_status, lead.email_verified = status, status == "verified"
        lead.email_checked_at = utcnow() if status != "unverified" else None
        _set_mapped(lead, "hunter", {"at": utcnow().strftime("%Y-%m-%dT%H:%M:%S"), "result": "found", "status": hunter_status,
                                     "score": score})
        return outcome

    if lead.email and lead.email == e:
        if rank.get(status, 1) > rank.get(lead.email_status or "unverified", 1) and lead.email_status != "verified":
            if not dry_run:
                lead.email_status, lead.email_verified = status, status == "verified"
                lead.email_checked_at = utcnow()
                lead.email_source = lead.email_source or source
                _set_mapped(lead, "hunter", {"at": utcnow().strftime("%Y-%m-%dT%H:%M:%S"), "result": "found", "status": hunter_status, "score": score})
            return "upgraded"
        return "same_email"
    if lead.email and not has_work_email(lead) and lead.email_status != "invalid":
        if typ == "business":
            return put("replaced_personal", True)          # a work email beats a personal one (even a verified personal one: F4)
        return "kept_existing"
    if lead.email and has_work_email(lead):
        if lead.email_status == "verified":
            return "kept_verified"                         # a verified work address is never replaced
        if status == "verified":
            return put("replaced_unverified", True)        # Hunter's verified address beats a work address nobody confirmed
        return "kept_existing"
    return put("stored", bool(lead.email))                 # no address (or an invalid one, kept as a second address)


def record_miss(lead: MetroLead, note: str | None) -> None:
    result = "excluded" if note and note.startswith("excluded") else "bad request" if note and note.startswith("Hunter could not") else "not found"
    _set_mapped(lead, "hunter", {"at": utcnow().strftime("%Y-%m-%dT%H:%M:%S"), "result": result, "note": note})


# ───────────────────────── the run (background, one at a time) ─────────────────────────

class HunterRun:
    lock = threading.Lock()
    state: dict = {"running": False}
    stop_flag = threading.Event()


def stop_run() -> None:
    HunterRun.stop_flag.set()


def result_line(st: dict) -> str:
    from . import lines as _l
    asked = st.get("companies_done", 0)
    if not asked:
        return "Hunter: " + (st.get("error") or "nothing was asked")
    head = f"Found {st['found']} of {asked}" + (" (stopped)" if st.get("stopped") else "")
    bits = [_l.part(st.get("catch_all"), "catch-all", "catch-all", "(check before sending)"),
            _l.part(st.get("not_found"), "company", "companies", "not found"),
            _l.part(st.get("kept"), "lead", "leads", "kept the address they had"),
            _l.part(st.get("credits"), "credit", tail="used"),
            (f"{st['credits_left']} credits left this month" if st.get("credits_left") is not None else None),
            (st.get("error") if st.get("error") else None)]
    return _l.line(head, *bits)


def start_run(campaign_id: int, lead_ids: list[int] | None = None, *, background: bool = True, http=None, sleep=None) -> dict:
    """The button. Plans by the policy, checks the credits, then asks Hunter company by company (progress in the header strip,
    Stop). Nothing happens without a key; nothing is spent when no credit is left."""
    if not has_key():
        return {"started": False, "reason": f"no Hunter API key: add {KEY_NAME} to .env and restart Falcon Scout"}
    with Session(get_engine()) as s:
        camp = s.get(MetroCampaign, campaign_id)
        if camp is None:
            return {"started": False, "reason": "no such campaign"}
        p = plan(s, camp, lead_ids)
    if not p["companies"]:
        why = "; ".join(f"{n} {k}" for k, n in p["skipped"].items())
        return {"started": False, "reason": "nobody to ask: no shortlisted company is still without a work email" + (f" ({why})" if why else "")}
    acc = account(http=http, fresh=True)
    if acc.get("ok") and (acc.get("credits_left") or 0) < 1:
        return {"started": False, "reason": f"no Hunter credits left this month (they reset on {acc.get('reset_date') or 'the next billing date'})"}
    with HunterRun.lock:
        if HunterRun.state.get("running"):
            return {"started": False, "reason": "a Hunter run is already going"}
        HunterRun.stop_flag.clear()
        rid = progress.start("hunter", "Finding work emails (Hunter)", total=len(p["companies"]), campaign_id=campaign_id,
                             stop=stop_run, by_click=True)
        HunterRun.state = {"running": True, "campaign_id": campaign_id, "progress_id": rid, "companies_done": 0, "found": 0,
                           "catch_all": 0, "verified": 0, "not_found": 0, "kept": 0, "credits": 0,
                           "credits_left": acc.get("credits_left") if acc.get("ok") else None, "asked": 0, "log": []}
    budget = acc.get("credits_left") if acc.get("ok") else None
    sleep = sleep or SLEEP

    def work():
        st = HunterRun.state
        unverified_ids: list[int] = []
        try:
            for comp in p["companies"]:
                if HunterRun.stop_flag.is_set():
                    st["stopped"] = True
                    break
                if budget is not None and st["credits"] >= budget:
                    st["error"] = "stopped: this month's credits are used up"
                    break
                found_here = False
                for person in comp["people"]:
                    if HunterRun.stop_flag.is_set():
                        break
                    with Session(get_engine()) as s:
                        lead = s.get(MetroLead, person["id"])
                        if lead is None or lead.status != "new":
                            continue
                        first, last = names_of(lead)
                        progress.update(rid, current=comp["name"], step=f"asking for {first} {last[:1]}.")
                        r = find_email(first, last, comp["domain"], http=http, sleep=sleep)
                        st["asked"] += 1
                        if r["found"]:
                            outcome = store_found(s, lead, r["email"], r["status"], r["score"])
                            st["credits"] += 1                     # a found email costs one credit, whatever we do with it
                            s.commit()
                            if outcome in ("stored", "replaced_personal", "replaced_unverified", "upgraded"):
                                st["found"] += 1
                                if lead.email_status == "catch_all":
                                    st["catch_all"] += 1
                                elif lead.email_status == "verified":
                                    st["verified"] += 1
                                elif lead.email_status == "unverified":
                                    unverified_ids.append(lead.id)
                            else:
                                st["kept"] += 1
                            found_here = True
                        else:
                            record_miss(lead, r["note"])
                            s.commit()
                    if found_here:
                        break
                    sleep(PACE)
                if not found_here and not HunterRun.stop_flag.is_set():
                    st["not_found"] += 1
                st["companies_done"] += 1
                progress.update(rid, done=st["companies_done"])
            if unverified_ids:                                     # Hunter could not judge them: the free domain check can
                from .emailfinder import check_emails
                with Session(get_engine()) as s:
                    check_emails(s, s.query(MetroLead).filter(MetroLead.id.in_(unverified_ids)).all())
        except HunterError as e:
            st["error"] = str(e)
            if e.kind in ("key", "limit"):
                st["stopped"] = True
        except Exception as e:
            st["error"] = f"{type(e).__name__}: {str(e)[:150]}"
        finally:
            forget_account()
            after = account(http=http, fresh=True) if has_key() else {}
            if after.get("ok"):
                st["credits_left"] = after.get("credits_left")
            elif st.get("credits_left") is not None:
                st["credits_left"] = max(0, st["credits_left"] - st["credits"])
            st["running"] = False
            status = "failed" if st.get("error") and not st["companies_done"] else "stopped" if st.get("stopped") else "done"
            progress.finish(rid, result_line(st), status)

    if background:
        threading.Thread(target=work, name="metro-hunter", daemon=True).start()
    else:
        work()
    return {"started": True, "companies": len(p["companies"]), "people": p["n_people"], "max_credits": p["max_credits"], "progress_id": rid}


# ───────────────────────── Oleh's test file, through the one Import button ─────────────────────────

_HUNTER_COLS = {
    "first": ("first", "firstname"), "last": ("last", "lastname"), "company": ("company", "companyname"),
    "website": ("website", "domain", "companydomain", "companywebsite"), "email": ("hunteremail",),
    "had": ("emailwehad", "emailwehave"), "score": ("score", "hunterscore"), "status": ("verification", "verificationstatus", "hunterstatus"),
}


def _k(h: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (h or "").lower())


def is_hunter_file(headers: list[str]) -> bool:
    keys = {_k(h) for h in headers}
    return "hunteremail" in keys or ({"verification", "score"} <= keys and bool(keys & {"first", "firstname"}) and bool(keys & {"website", "domain"}))


def hunter_cols(headers: list[str]) -> dict:
    keyed = {_k(h): h for h in headers}
    out = {f: next((keyed[k] for k in ks if k in keyed), None) for f, ks in _HUNTER_COLS.items()}
    if not out["email"]:
        out["email"] = keyed.get("email")
    return out


def _person_key(first: str | None, last: str | None) -> str:
    return ci.name_key(f"{first or ''} {last or ''}")


def import_csv(s: Session, raw: bytes, *, campaign_id: int, filename: str | None = None, dry_run: bool = True) -> dict:
    """Hunter results (one row per person asked) into the campaign's leads. Dry run by default (the one import runs it as a dry run
    first to see whether the file fits this campaign)."""
    rows, headers, delim = ci.read_csv(raw)
    if not is_hunter_file(headers):
        raise ValueError("this is not a Hunter results file (no 'Hunter email' column)")
    cols = hunter_cols(headers)
    if not (cols["first"] and cols["last"] and (cols["website"] or cols["company"])):
        raise ValueError("a Hunter results file needs First, Last and Website (or Company) columns")
    leads = s.query(MetroLead).filter(MetroLead.campaign_id == campaign_id).all()
    comps = {c.id: c for c in s.query(MetroCompany).filter(MetroCompany.id.in_([l.company_id for l in leads if l.company_id])).all()} if leads else {}
    by_name: dict[str, list[MetroLead]] = {}
    for l in leads:
        keys = {_person_key(l.first_name, l.last_name), ci.name_key(l.full_name)}
        for k in keys:
            if k:
                by_name.setdefault(k, []).append(l)
    res = Counter()
    unmatched, ambiguous = [], []
    g = lambda row, f: (row.get(cols[f]) or "").strip() if cols.get(f) else ""  # noqa: E731
    for row in rows:
        first, last = g(row, "first"), g(row, "last")
        label = f"{first} {last}".strip() + (f" ({g(row, 'company')})" if g(row, "company") else "")
        cands = list({l.id: l for l in by_name.get(_person_key(first, last), [])}.values())
        dom = normalize("domain", g(row, "website")) if g(row, "website") else None
        ck = ci.company_key(g(row, "company"))

        def same_company(l: MetroLead) -> bool:
            c = comps.get(l.company_id)
            return bool((dom and c is not None and c.domain == dom) or (ck and ci.company_key(l.company_name) == ck))
        hits = [l for l in cands if same_company(l)]
        if len(hits) != 1:
            if len(hits) > 1:
                res["ambiguous"] += 1
                ambiguous.append(label)
            else:
                res["no_matching_lead"] += 1
                unmatched.append(label)
            continue
        lead = hits[0]
        res["matched"] += 1
        email = g(row, "email")
        if not email:
            res["not_found"] += 1
            if not dry_run:
                record_miss(lead, "not found (Hunter test file)")
            continue
        res["found"] += 1
        outcome = store_found(s, lead, email, g(row, "status") or None, g(row, "score") or None, dry_run=dry_run)
        res[outcome] += 1
        if outcome in ("stored", "replaced_personal", "replaced_unverified", "upgraded"):
            res[f"status_{status_of(g(row, 'status'))}"] += 1
    if dry_run:
        s.rollback()
    else:
        s.commit()
    stored = res["stored"] + res["replaced_personal"] + res["replaced_unverified"] + res["upgraded"]
    return {"dry_run": dry_run, "source": "hunter", "filename": filename, "delimiter": delim, "rows_read": len(rows),
            "matched": res["matched"], "found": res["found"], "not_found": res["not_found"], "stored": stored,
            "new_address": res["stored"], "replaced_personal": res["replaced_personal"], "replaced_unverified": res["replaced_unverified"],
            "upgraded": res["upgraded"], "same_email": res["same_email"], "kept_verified_email": res["kept_verified"],
            "kept_existing_email": res["kept_existing"], "refused_suppressed": res["refused_suppressed"],
            "no_matching_lead": res["no_matching_lead"], "ambiguous": res["ambiguous"],
            "unmatched_rows": unmatched[:20], "ambiguous_rows": ambiguous[:20],
            "status": {k: res[f"status_{k}"] for k in ("verified", "catch_all", "unverified", "invalid")}}
