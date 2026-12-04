"""Mailboxes: metro_senders rows of kind "email" (several allowed). Settings in `config_json`; the PASSWORD only in .env.

The password is typed by Oleh in Metro Settings and written by the backend to the .env file as METRO_MAILBOX_<id>_PASSWORD
(lhwebhook.env_path(): METRO_ENV_FILE points a test or a scratch run at its own file). It is never stored in the database, never
returned by a route (only "has_password"), never logged, never committed (.env is git-ignored).

Daily cap: the mailbox's own setting; when it has none, the warm-up default (METRO_TASK P5 A1, the "Email" decision row): a NEW
mailbox sends WARMUP_CAP a day for its first WARMUP_DAYS days, then STEADY_CAP. No setting can pass HARD_MAX.
"""
from __future__ import annotations

import json
import os
import re
from datetime import date

from sqlalchemy.orm import Session

from ..db import MetroSender, utcnow
from ..lhwebhook import _read_env_value, env_path
from . import render

WARMUP_DAYS = 14
WARMUP_CAP = 8            # "5-10 a day for two weeks"
STEADY_CAP = 25           # "then 20-30"
HARD_MAX = 50
ROLES = ("messenger", "check")     # P7 Part B: "check" = Oleh's own inbox that Metro only READS for the spam test (never sends from)
SECURITIES = ("ssl", "starttls", "none")
FIELDS = ("address", "from_name", "username", "smtp_host", "smtp_port", "smtp_security", "imap_host", "imap_port", "imap_security",
          "sent_folder", "test_addresses", "daily_cap", "signature", "warmup_started")


def env_name(sender_id: int) -> str:
    return f"METRO_MAILBOX_{int(sender_id)}_PASSWORD"


def password(sender_id: int) -> str | None:
    name = env_name(sender_id)
    return (os.getenv(name) or "").strip() or _read_env_value(env_path(), name)


def set_password(sender_id: int, value: str) -> None:
    """Write (or replace) the mailbox password line in .env. The value never reaches a log or a response."""
    name, value = env_name(sender_id), str(value or "")
    if not value or "\n" in value or "\r" in value:
        raise ValueError("the password is empty or holds a line break")
    p = env_path()
    try:
        lines = p.read_text(encoding="utf-8-sig").splitlines() if p.exists() else []
    except OSError:
        lines = []
    quoted = '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"' if re.search(r"[\s#'\"\\]", value) else value
    out, done = [], False
    for ln in lines:
        if ln.strip().startswith(name + "="):
            if not done:
                out.append(f"{name}={quoted}")
                done = True
            continue
        out.append(ln)
    if not done:
        out += [f"# Metro: the password of mailbox {sender_id} (typed by Oleh in Metro Settings)", f"{name}={quoted}"]
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
    os.replace(tmp, p)
    os.environ[name] = value


def config(m: MetroSender) -> dict:
    try:
        c = json.loads(m.config_json) if m.config_json else {}
    except ValueError:
        c = {}
    c.setdefault("address", m.account_ref or "")
    return c


def test_addresses(cfg: dict) -> list[str]:
    return [a.strip().lower() for a in (cfg.get("test_addresses") or []) if render.valid_address(a)]


def cap_today(cfg: dict, today: str) -> dict:
    """{"cap", "source": "setting" | "warm-up" | "steady", "warmup_day"}"""
    try:
        start = date.fromisoformat(str(cfg.get("warmup_started") or "")[:10])
        day_n = (date.fromisoformat(today) - start).days + 1
    except ValueError:
        day_n = 1
    if cfg.get("daily_cap") not in (None, ""):
        return {"cap": max(0, min(HARD_MAX, int(cfg["daily_cap"]))), "source": "setting", "warmup_day": day_n}
    if day_n <= WARMUP_DAYS:
        return {"cap": WARMUP_CAP, "source": "warm-up", "warmup_day": day_n}
    return {"cap": STEADY_CAP, "source": "steady", "warmup_day": day_n}


def mailboxes(s: Session, *, active_only: bool = False, include_check: bool = False) -> list[MetroSender]:
    """The sending mailboxes. A "check" mailbox (P7 Part B) is left out unless asked: it is never a sender, never swept."""
    q = s.query(MetroSender).filter(MetroSender.kind == "email")
    if not include_check:
        q = q.filter(MetroSender.role != "check")
    if active_only:
        q = q.filter(MetroSender.active.is_(True))
    return q.order_by(MetroSender.id).all()


def view(m: MetroSender, today: str) -> dict:
    c = config(m)
    return {"id": m.id, "label": m.label, "active": bool(m.active), "role": m.role if m.role in ROLES else "messenger",
            **{k: c.get(k) for k in FIELDS},
            "test_addresses": test_addresses(c), "has_password": bool(password(m.id)), "cap_today": cap_today(c, today),
            "last_sweep": c.get("last_sweep"), "last_sweep_result": c.get("last_sweep_result")}


def validate(body: dict) -> dict:
    out = {}
    for k in FIELDS:
        if k not in body:
            continue
        v = body[k]
        if k in ("smtp_port", "imap_port"):
            v = int(v) if v not in (None, "") else None
            if v is not None and not 0 < v < 65536:
                raise ValueError(f"{k} must be a port number")
        elif k in ("smtp_security", "imap_security"):
            if v not in SECURITIES:
                raise ValueError(f"{k} must be one of {', '.join(SECURITIES)}")
        elif k == "test_addresses":
            items = v if isinstance(v, list) else re.split(r"[\s,;]+", str(v or ""))
            bad = [a for a in items if a and not render.valid_address(a)]
            if bad:
                raise ValueError(f"not an email address: {bad[0]}")
            v = [a.strip() for a in items if a]
        elif k == "daily_cap":
            v = None if v in (None, "") else int(v)
            if v is not None and not 0 <= v <= HARD_MAX:
                raise ValueError(f"the daily cap is 0 to {HARD_MAX}")
        elif k == "address":
            if not render.valid_address(v):
                raise ValueError("the mailbox address is not an email address")
        elif k in ("from_name", "username", "smtp_host", "imap_host", "sent_folder"):
            v = str(v or "").strip() or None
            if v and not render.header_safe(v):
                raise ValueError(f"{k} holds a line break")
        elif k == "signature":
            v = str(v or "").replace("\r\n", "\n").strip()[:600]
        out[k] = v
    return out


def save(s: Session, sender_id: int | None, body: dict) -> MetroSender:
    upd = validate(body)
    role = body.get("role")
    if role is not None and role not in ROLES:
        raise ValueError(f"the role is one of {', '.join(ROLES)}")
    if sender_id is None:
        if not upd.get("address"):
            raise ValueError("a mailbox needs its address")
        m = MetroSender(kind="email", label=str(body.get("label") or upd["address"])[:120], account_ref=upd["address"], role=role or "messenger")
        s.add(m)
        upd.setdefault("warmup_started", date.today().isoformat())
        upd.setdefault("smtp_security", "ssl")
        upd.setdefault("imap_security", "ssl")
        upd.setdefault("smtp_port", 465)
        upd.setdefault("imap_port", 993)
    else:
        m = s.get(MetroSender, sender_id)
        if m is None or m.kind != "email":
            raise LookupError("no such mailbox")
    c = config(m)
    c.update(upd)
    m.config_json = json.dumps(c, ensure_ascii=False)
    if "address" in upd:
        m.account_ref = upd["address"]
    if "label" in body and str(body["label"] or "").strip():
        m.label = str(body["label"]).strip()[:120]
    if "active" in body:
        m.active = bool(body["active"])
    if role is not None:
        m.role = role
    m.updated_at = utcnow()
    s.flush()
    return m


def put_state(m: MetroSender, **kw) -> None:
    """Sweep position and last results (no secrets)."""
    c = config(m)
    c.update(kw)
    m.config_json = json.dumps(c, ensure_ascii=False)
