"""Linked Helper pushes results into Metro by webhook (METRO_PLAN.md Minor fix 20; METRO_TASK.md P4a, Part B).

Linked Helper 2 (desktop, on the same Windows PC) has a campaign action "Send person to webhook". Its campaigns end with it
(after "Find profile emails" / Data Enrichment, and after "Pass only 1st-degree connections"), so emails, the email type and
acceptances reach Metro with no CSV moved by hand. The CSV import stays as the fallback.

  * URL: POST http://127.0.0.1:8000/metro/lh-webhook/<secret>. The secret is `METRO_LH_WEBHOOK_SECRET` in `.env`; when it is
    missing the app makes one and writes it to `.env` (`secret()`); Metro Settings shows the URL with a Copy button.
    127.0.0.1, not "localhost": the backend listens on IPv4 only, and newer Node / Electron builds resolve localhost to ::1 first.
  * The body is taken as it arrives (JSON, a JSON list, or a form). The first MAX_SAMPLES raw bodies are kept in
    `lh_webhook_samples.local.json` (git-ignored: it holds lead data) so the real field names can be checked.
  * Mapping uses the CSV import's own code: the person is flattened into a row with CSV-like keys (`flatten`), then
    `csvimport.detect_cols` / `normalize_row` / `lhenrich.row_enrichment` read it exactly like a "Profiles downloaded" row.
  * Matching like the CSV import: member id, then the profile URL, then the email, then name + company (only when exactly one
    lead fits and no strong id disagrees). A match gets the CSV import's repeat-sighting rules (`leads._fill_existing` +
    `_update_existing`): empty fields filled, the email with its type and source `linkedhelper` (a business address beats a
    personal one, a verified one is never replaced), invite status only forward (DISTANCE_1 / connected_at = `connected`: this is
    how acceptances arrive). Idempotent: the same person twice changes nothing.
  * An unknown person is stored as a PENDING row (`metro_lh_pending`), never silently added to a campaign.
  * A test call (`{"metro_test": true}`, sent by Settings > Test) is counted and answered, nothing else.
"""
from __future__ import annotations

import csv
import hmac
import io
import json
import os
import re
import secrets as _secrets
import threading
import urllib.parse
from collections import Counter
from pathlib import Path

from sqlalchemy.orm import Session

from . import csvimport as ci
from . import lhenrich
from .db import ROOT, MetroCampaign, MetroCompany, MetroLead, MetroLhPending, get_engine, get_setting, put_setting, utcnow

ENV_KEY = "METRO_LH_WEBHOOK_SECRET"
SAMPLES_FILE = ROOT / "lh_webhook_samples.local.json"
MAX_SAMPLES = 25
MAX_BODY = 2 * 1024 * 1024
STATS_KEY = "lh_webhook_stats"
_lock = threading.Lock()


# ───────────────────────── the secret ─────────────────────────

def env_path() -> Path:
    """The .env the secret is written to. `METRO_ENV_FILE` points a scratch run or a test at its own file."""
    return Path(os.getenv("METRO_ENV_FILE") or (ROOT / ".env"))


def _read_env_value(p: Path, name: str) -> str | None:
    try:
        for line in p.read_text(encoding="utf-8-sig").splitlines():
            if line.strip().startswith(name + "="):
                return line.split("=", 1)[1].strip().strip('"').strip("'") or None
    except OSError:
        return None
    return None


def secret(*, create: bool = True) -> str | None:
    """The webhook secret: the environment, else the .env file, else (create=True) a new one written to the .env file."""
    with _lock:
        v = (os.getenv(ENV_KEY) or "").strip() or _read_env_value(env_path(), ENV_KEY)
        if v or not create:
            if v:
                os.environ[ENV_KEY] = v
            return v
        v = _secrets.token_urlsafe(24)
        p = env_path()
        try:
            old = p.read_text(encoding="utf-8-sig") if p.exists() else ""
        except OSError:
            old = ""
        sep = "" if (not old or old.endswith("\n")) else "\n"
        with open(p, "a", encoding="utf-8", newline="\n") as f:
            f.write(f"{sep}# Metro: the secret in Linked Helper's webhook URL (made by the app, P4a)\n{ENV_KEY}={v}\n")
        os.environ[ENV_KEY] = v
        return v


def secret_ok(given: str | None) -> bool:
    want = secret(create=False)
    return bool(want and given and hmac.compare_digest(str(given), want))


def self_base() -> str:
    return (os.getenv("METRO_SELF_URL") or "http://127.0.0.1:8000").rstrip("/")


def webhook_url() -> str:
    return f"{self_base()}/metro/lh-webhook/{secret()}"


# ───────────────────────── reading the body ─────────────────────────

def parse_body(raw: bytes, content_type: str | None = None) -> object:
    """JSON (object or list), else a form, else the text itself."""
    text = raw.decode("utf-8-sig", errors="replace").strip()
    if not text:
        return {}
    try:
        return json.loads(text)
    except ValueError:
        pass
    if "=" in text and ("form" in (content_type or "") or "&" in text or text.count("=") == 1):
        d = dict(urllib.parse.parse_qsl(text, keep_blank_values=True))
        for k in ("payload", "data", "json", "body"):       # some senders wrap the JSON in one form field
            if isinstance(d.get(k), str) and d[k].strip()[:1] in "{[":
                try:
                    return json.loads(d[k])
                except ValueError:
                    pass
        return d
    return {"_text": text[:4000]}


def persons_of(payload) -> list[dict]:
    """One person, a list of them, or a wrapper with a list ({"data": [...]})."""
    if isinstance(payload, list):
        return [p for p in payload if isinstance(p, dict)]
    if isinstance(payload, dict):
        for k in ("persons", "people", "profiles", "items", "data", "results"):
            v = payload.get(k)
            if isinstance(v, list) and v and all(isinstance(x, dict) for x in v):
                return v
        return [payload]
    return []


def _k(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(s or "").lower())


ORG_LISTS = {"positions", "position", "organizations", "organization", "experience", "experiences", "jobs", "companies", "work",
             "workexperience", "currentpositions"}
ORG_FIELD = {"companyname": "organization", "company": "organization", "organization": "organization", "organizationname": "organization",
             "name": "organization", "title": "organization_title", "position": "organization_title", "jobtitle": "organization_title",
             "companyurl": "organization_url", "companylinkedinurl": "organization_url", "linkedinurl": "organization_url",
             "organizationurl": "organization_url", "url": "organization_url", "website": "organization_website",
             "companywebsite": "organization_website", "domain": "organization_domain", "companydomain": "organization_domain",
             "start": "organization_start", "startdate": "organization_start", "startedon": "organization_start",
             "end": "organization_end", "enddate": "organization_end", "endedon": "organization_end",
             "location": "organization_location", "description": "organization_description", "industry": "organization_industry",
             "companyindustry": "organization_industry", "companyid": "organization_id", "id": "organization_id"}
EMAIL_LISTS = {"emails", "emailaddresses", "contactemails"}
DISTANCE_KEYS = {"memberdistance", "distance", "degree", "connectiondegree", "networkdistance"}
CONNECTED_FLAGS = {"isconnected", "connected", "isfirstdegree", "firstdegree"}


def _scalar(v) -> str | None:
    if v is None:
        return None
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, str):
        return v.strip() or None
    return None


def flatten(person: dict) -> dict[str, str]:
    """A person (possibly nested) -> one row with CSV-like keys. Shallow keys win over deeper ones; a list of positions becomes
    organization_1, organization_title_1, organization_url_1 ...; a list of emails becomes `email` (the addresses, comma
    separated, as Linked Helper's "Email (Any)" cell) and `email_type`; a list of words (skills) is joined."""
    row: dict[str, str] = {}
    seen_keys: set[str] = set()

    def put(k: str, v) -> None:
        val = _scalar(v)
        if val is None or _k(k) in seen_keys:
            return
        row[k] = val
        seen_keys.add(_k(k))

    queue: list[dict] = [person]
    depth = 0
    while queue and depth < 4:
        nxt: list[dict] = []
        for d in queue:
            for k, v in d.items():
                kk = _k(k)
                if isinstance(v, dict):
                    nxt.append(v)
                elif isinstance(v, list):
                    if kk in ORG_LISTS and v and all(isinstance(x, dict) for x in v):
                        if not any(re.match(r"^organization_\d+$", h) for h in row):
                            for i, item in enumerate(v, 1):
                                for ik, iv in item.items():
                                    f = ORG_FIELD.get(_k(ik))
                                    if f and _scalar(iv) is not None and f"{f}_{i}" not in row:
                                        row[f"{f}_{i}"] = _scalar(iv)
                    elif kk in EMAIL_LISTS:
                        addrs, types = [], []
                        for x in v:
                            if isinstance(x, dict):
                                a = _scalar(x.get("email") or x.get("address") or x.get("value"))
                                if a:
                                    addrs.append(a)
                                    t = _scalar(x.get("type") or x.get("email_type") or x.get("kind"))
                                    if t:
                                        types.append(t)
                            elif _scalar(x):
                                addrs.append(_scalar(x))
                        if addrs and "email" not in seen_keys:
                            put("email", ",".join(addrs))
                        if types and "emailtype" not in seen_keys:
                            put("email_type", types[0])
                    elif v and all(_scalar(x) is not None for x in v):
                        put(k, ", ".join(_scalar(x) for x in v))
                else:
                    put(k, v)
        queue = nxt
        depth += 1
    # distances and "connected" flags as the CSV import reads them (member_distance DISTANCE_1 = accepted)
    for k in list(row):
        kk = _k(k)
        if kk in DISTANCE_KEYS and row[k].strip().lower() in ("1", "1st", "first", "distance_1", "first_degree"):
            row[k] = "DISTANCE_1"
            if kk != "memberdistance":
                row.setdefault("member_distance", "DISTANCE_1")
        if kk in CONNECTED_FLAGS and row[k].strip().lower() == "true":
            row.setdefault("member_distance", "DISTANCE_1")
    for k in list(row):                                     # "connected" with a true/false value is a flag, not a date
        if _k(k) in CONNECTED_FLAGS and row[k].strip().lower() in ("true", "false"):
            row.pop(k)
    return row


def map_person(person: dict) -> tuple[dict, dict, dict, dict]:
    """(row, cols, normalized, enrichment) with the CSV import's own functions."""
    row = flatten(person)
    cols = ci.detect_cols(list(row.keys()))
    n = ci.normalize_row(row, cols)
    enr = lhenrich.row_enrichment(row, n, cols)
    return row, cols, n, enr


# ───────────────────────── matching and applying ─────────────────────────

def find_lead(s: Session, n: dict) -> MetroLead | None:
    """Like the CSV import: member id, profile URL, email, then name + company (exactly one lead, no strong id that differs)."""
    q = s.query(MetroLead)
    for attr, key in ((MetroLead.member_id, "member_id"), (MetroLead.profile_key, "profile_key"), (MetroLead.email, "email")):
        if n.get(key):
            hit = q.filter(attr == n[key]).order_by(MetroLead.id).first()
            if hit is not None:
                return hit
    if n.get("name_company_key"):
        from .leads import _strong_differs
        hits = [l for l in q.filter(MetroLead.name_company_key == n["name_company_key"]).all()
                if not _strong_differs(n.get("member_id"), n.get("profile_key"), l.member_id, l.profile_key)]
        if len(hits) == 1:
            return hits[0]
    return None


def person_key(n: dict) -> str | None:
    if n.get("member_id"):
        return f"member:{n['member_id']}"
    if n.get("profile_key"):
        return f"profile:{n['profile_key']}"
    if n.get("email"):
        return f"email:{n['email']}"
    if n.get("name_company_key"):
        return f"nc:{n['name_company_key']}"
    return None


def _snapshot(l: MetroLead) -> tuple:
    return (l.email, l.email_type, l.email_status, l.invite_status, l.connected_at, l.invited_at, l.company_id, l.status,
            l.full_name, l.title, l.raw_json, l.open_profile, l.premium, l.hiring, l.job_seeker)


def apply_to_lead(s: Session, lead: MetroLead, row: dict, n: dict, enr: dict) -> list[str]:
    """The CSV import's repeat-sighting rules on one matched lead. Returns what changed (empty = nothing new)."""
    from . import leads as leadsmod
    camp = s.get(MetroCampaign, lead.campaign_id) if lead.campaign_id else None
    before = _snapshot(lead)
    had_email, had_invite = lead.email, lead.invite_status
    companies = {c.name_key: c for c in s.query(MetroCompany).filter(MetroCompany.name_key.isnot(None)).all()}
    domains = {c.domain: c for c in s.query(MetroCompany).filter(MetroCompany.domain.isnot(None)).all()}
    if camp is not None:
        leadsmod._fill_existing(s, lead, n, row, campaign=camp, rules=leadsmod.rules_of(s), sup=leadsmod._Suppression(s),
                                companies=companies, domains=domains, dry_run=False, is_lh=True, enr=enr, enr_stats=Counter(),
                                pending=set())
    leadsmod._update_existing(lead, n)
    changed = []
    if lead.email != had_email:
        changed.append(f"email ({lead.email_type or 'type unknown'})")
        if lead.email and not lead.email_source:
            lead.email_source = "linkedhelper"
    if lead.invite_status != had_invite:
        changed.append(lead.invite_status)
    if _snapshot(lead) != before and not changed:
        changed.append("details")
    return changed


_mx_pending: set[int] = set()
_mx_lock = threading.Lock()


def _check_new_addresses_later(lead_ids: list[int]) -> None:
    """The free domain check for addresses that came by webhook, a few seconds later and in one go (a burst of webhook calls
    is checked together; no progress chip for each call)."""
    with _mx_lock:
        fresh = not _mx_pending
        _mx_pending.update(lead_ids)
    if not fresh:
        return

    def work():
        import time
        time.sleep(4)
        with _mx_lock:
            ids = list(_mx_pending)
            _mx_pending.clear()
        try:
            from .emailfinder import check_emails
            with Session(get_engine()) as s:
                check_emails(s, s.query(MetroLead).filter(MetroLead.id.in_(ids)).all())
        except Exception:
            pass
    if MX_LATER:
        threading.Thread(target=work, name="metro-lh-mx", daemon=True).start()
    else:
        with _mx_lock:
            _mx_pending.clear()


MX_LATER = True          # tests switch it off


def _store_pending(s: Session, row: dict, n: dict) -> MetroLhPending | None:
    key = person_key(n)
    if not key:
        return None
    p = s.query(MetroLhPending).filter_by(person_key=key).first()
    now = utcnow()
    if p is None:
        p = MetroLhPending(person_key=key, first_at=now, calls=0, status="pending")
        s.add(p)
    old = json.loads(p.row_json) if p.row_json else {}
    old.update({k: v for k, v in row.items() if v})
    p.row_json = json.dumps(old, ensure_ascii=False)
    p.full_name = n.get("full_name") or p.full_name
    p.title = n.get("title") or p.title
    p.company_name = n.get("company_name") or p.company_name
    new_email = bool(n.get("email")) and n.get("email") != p.email
    p.email = n.get("email") or p.email
    p.profile_url = n.get("profile_url") or p.profile_url
    p.member_id = n.get("member_id") or p.member_id
    order = {"none": 0, "invited": 1, "connected": 2}
    moved_on = order.get(n.get("invite_status") or "none", 0) > order.get(p.invite_status or "none", 0)
    if order.get(n.get("invite_status") or "none", 0) >= order.get(p.invite_status or "none", 0):
        p.invite_status = n.get("invite_status") or p.invite_status
    p.calls = (p.calls or 0) + 1
    p.last_at = now
    # P4a (review): a dismissed person stays dismissed when Linked Helper sends them again with nothing new (each campaign step may
    # resend the same person); a call that brings a new email or a later invite state shows them again.
    if p.status == "dismissed" and (new_email or moved_on):
        p.status = "pending"
    return p


def _kyiv_day() -> str:
    from datetime import datetime
    from zoneinfo import ZoneInfo
    return datetime.now(ZoneInfo("Europe/Kyiv")).strftime("%Y-%m-%d")


def _bump_stats(s: Session, line: str, *, test: bool = False) -> None:
    st = get_setting(s, STATS_KEY, None) or {}
    day = _kyiv_day()
    if st.get("day") != day:
        st["day"], st["today"] = day, 0
    now = utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
    if test:
        st["test_at"] = now
    else:
        st["today"] = int(st.get("today") or 0) + 1
        st["total"] = int(st.get("total") or 0) + 1
        st["last_at"] = now
        st["last"] = line[:200]
    put_setting(s, STATS_KEY, st)


def _keep_sample(raw: bytes, content_type: str | None) -> None:
    """The first MAX_SAMPLES bodies as they arrived (lead data: the file is git-ignored)."""
    try:
        with _lock:
            items = json.loads(SAMPLES_FILE.read_text(encoding="utf-8")) if SAMPLES_FILE.exists() else []
            if not isinstance(items, list) or len(items) >= MAX_SAMPLES:
                return
            text = raw.decode("utf-8-sig", errors="replace")
            try:
                body = json.loads(text)
            except ValueError:
                body = text[:20000]
            items.append({"at": utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"), "content_type": content_type, "body": body})
            SAMPLES_FILE.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception:
        pass


def receive(s: Session, raw: bytes, content_type: str | None = None, *, keep_sample: bool = True) -> dict:
    """One webhook call (the secret was checked by the route). Returns what happened, person by person."""
    payload = parse_body(raw, content_type)
    if isinstance(payload, dict) and payload.get("metro_test"):
        _bump_stats(s, "test", test=True)
        s.commit()
        return {"ok": True, "test": True, "persons": 0}
    if keep_sample:
        _keep_sample(raw, content_type)
    out = {"ok": True, "persons": 0, "matched": 0, "changed": 0, "pending": 0, "no_identity": 0, "results": []}
    new_addr: list[int] = []
    for person in persons_of(payload):
        out["persons"] += 1
        row, cols, n, enr = map_person(person)
        lead = find_lead(s, n)
        if lead is not None:
            had = lead.email
            changed = apply_to_lead(s, lead, row, n, enr)
            out["matched"] += 1
            if changed:
                out["changed"] += 1
            if lead.email and lead.email != had and lead.email_status in (None, "unverified"):
                new_addr.append(lead.id)
            out["results"].append({"lead_id": lead.id, "campaign_id": lead.campaign_id, "changed": changed})
            continue
        p = _store_pending(s, row, n)
        if p is None:
            out["no_identity"] += 1
            out["results"].append({"pending": False, "why": "nothing to identify the person by (no member id, profile URL, email or name)"})
            continue
        out["pending"] += 1
        out["results"].append({"pending": True})
    line = (f"{out['persons']} person(s): {out['matched']} matched ({out['changed']} changed), {out['pending']} not in any campaign"
            + (f", {out['no_identity']} without an identity" if out["no_identity"] else ""))
    _bump_stats(s, line)
    s.commit()
    if new_addr:
        _check_new_addresses_later(new_addr)
    out["line"] = line
    return out


# ───────────────────────── Settings and the Import card ─────────────────────────

def info(s: Session) -> dict:
    st = get_setting(s, STATS_KEY, None) or {}
    today = int(st.get("today") or 0) if st.get("day") == _kyiv_day() else 0
    return {"url": webhook_url(), "env_key": ENV_KEY, "last_at": st.get("last_at"), "calls_today": today, "calls_total": int(st.get("total") or 0),
            "last": st.get("last"), "test_at": st.get("test_at"), "samples_kept": _samples_count(), "samples_file": SAMPLES_FILE.name,
            "pending": s.query(MetroLhPending).filter_by(status="pending").count()}


def _samples_count() -> int:
    try:
        return len(json.loads(SAMPLES_FILE.read_text(encoding="utf-8"))) if SAMPLES_FILE.exists() else 0
    except Exception:
        return 0


def _post_default(url: str, body: bytes) -> tuple[int, str]:
    import urllib.request
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=15) as r:
        return r.status, r.read().decode("utf-8", errors="replace")


POST = _post_default     # tests replace it


def self_test() -> dict:
    """Settings > Test: post a fake person to our own webhook URL over HTTP, the way Linked Helper would."""
    body = json.dumps({"metro_test": True, "first_name": "Test", "last_name": "Person", "member_id": "0",
                       "profile_url": "https://www.linkedin.com/in/metro-webhook-test/"}).encode("utf-8")
    try:
        status, text = POST(webhook_url(), body)
    except Exception as e:
        return {"ok": False, "error": f"the webhook did not answer ({type(e).__name__}: {str(e)[:120]})"}
    try:
        ok = status == 200 and bool(json.loads(text or "{}").get("test"))
    except ValueError:
        ok = False
    return {"ok": ok, "status": status, "error": None if ok else f"unexpected answer {status}: {str(text)[:120]}"}


def match_pending(s: Session) -> int:
    """Pending people who now match a lead (a CSV import added them since): the webhook's data goes onto the lead, the row is
    marked matched. Returns how many."""
    n_matched = 0
    for p in s.query(MetroLhPending).filter_by(status="pending").all():
        row = json.loads(p.row_json or "{}")
        cols = ci.detect_cols(list(row.keys()))
        n = ci.normalize_row(row, cols)
        lead = find_lead(s, n)
        if lead is None:
            continue
        apply_to_lead(s, lead, row, n, lhenrich.row_enrichment(row, n, cols))
        p.status, p.lead_id = "matched", lead.id
        n_matched += 1
    if n_matched:
        s.commit()
    return n_matched


def pending_list(s: Session) -> dict:
    match_pending(s)
    rows = s.query(MetroLhPending).filter_by(status="pending").order_by(MetroLhPending.last_at.desc()).all()
    return {"pending": [{"id": p.id, "full_name": p.full_name, "title": p.title, "company_name": p.company_name, "email": p.email,
                         "profile_url": p.profile_url, "invite_status": p.invite_status, "calls": p.calls,
                         "last_at": p.last_at.strftime("%Y-%m-%dT%H:%M:%SZ") if p.last_at else None} for p in rows],
            "total": len(rows)}


def rows_csv(rows: list[dict]) -> bytes:
    heads: list[str] = []
    for r in rows:
        for k in r:
            if k not in heads:
                heads.append(k)
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=heads, lineterminator="\r\n")
    w.writeheader()
    for r in rows:
        w.writerow({k: r.get(k, "") for k in heads})
    return buf.getvalue().encode("utf-8")


def add_pending(s: Session, campaign: MetroCampaign, ids: list[int]) -> dict:
    """Oleh's click: these pending people go into this campaign through the CSV import itself (same dedup, suppression and
    persona rules; someone already in another campaign is skipped and the summary says so)."""
    from . import importer, leads as leadsmod
    ps = s.query(MetroLhPending).filter(MetroLhPending.id.in_(ids), MetroLhPending.status == "pending").all()
    if not ps:
        return {"added": 0, "summary": {"headline": "Nobody to add.", "lines": []}}
    raw = rows_csv([json.loads(p.row_json or "{}") for p in ps])
    r = leadsmod.run_import(s, campaign, raw, filename="linked-helper-webhook.csv", list_source="Linked Helper webhook", dry_run=False)
    for p in ps:
        row = json.loads(p.row_json or "{}")
        n = ci.normalize_row(row, ci.detect_cols(list(row.keys())))
        lead = find_lead(s, n)
        if lead is not None:
            p.status, p.lead_id = ("added" if lead.campaign_id == campaign.id else "matched"), lead.id
    s.commit()
    return {"added": r.get("added", 0), "result": r, "summary": importer.plain_summary("leads", r, "the Linked Helper webhook people")}


def dismiss_pending(s: Session, ids: list[int]) -> int:
    n = 0
    for p in s.query(MetroLhPending).filter(MetroLhPending.id.in_(ids), MetroLhPending.status == "pending").all():
        p.status = "dismissed"
        n += 1
    s.commit()
    return n
