"""The send journal: a second, append-only record of every email attempt, OUTSIDE the database. Fails CLOSED.

Why (DevScout, docs/gmail-sender.md "Damaged send log", 18 Nov 2026): a power cut left DevScout's send log as zero bytes, the old
reader took it for an empty log, and every email would have gone out again. Metro's send log is the `metro_send_log` table (SQLite
with WAL survives a power cut), so the danger here is different but just as real: a database restored from an older backup or copy
(tools/backup_db.py exists) would "forget" emails that went out and send them again. The journal catches that:

  * BEFORE each SMTP send an "attempt" line is appended and fsync'ed; after it, a "result" line. Each line carries a checksum.
  * Every send run reads it first. It REFUSES to send when the journal cannot be read (a torn or edited line), when it is missing
    while the database already holds email attempts, or when the two disagree (an attempt in one and not in the other).
  * Nothing ever rewrites or shortens it. Repair is by hand (METRO_HANDOFF P5, "A damaged send journal").
The file sits next to the database (`<db file>.sendlog.jsonl`; a test or a scratch run has its own), git-ignored: it holds addresses.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
from pathlib import Path

from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from ..db import MetroSendLog, get_engine, utcnow

_lock = threading.Lock()
DAMAGED = "The send journal is damaged or does not match the send log; email sending is blocked until it is repaired (see METRO_HANDOFF, P5)."


def path_for(eng: Engine | None = None) -> Path:
    override = os.getenv("METRO_SEND_JOURNAL")
    if override:
        return Path(override)
    eng = eng or get_engine()
    db = eng.url.database
    if not db or db == ":memory:":
        return Path(os.getenv("TEMP", ".")) / "metro-memory.sendlog.jsonl"
    return Path(db + ".sendlog.jsonl")


def _sum(d: dict) -> str:
    return hashlib.sha256(json.dumps(d, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def append(event: dict, eng: Engine | None = None) -> None:
    """One line, flushed and fsync'ed before this returns. Raises when it cannot be written (the caller then does not send)."""
    rec = {**event, "at": utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")}
    rec["sum"] = _sum(rec)
    line = json.dumps(rec, ensure_ascii=False) + "\n"
    p = path_for(eng)
    with _lock:
        p.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(p), os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_BINARY", 0), 0o600)
        try:
            os.write(fd, line.encode("utf-8"))
            os.fsync(fd)
        finally:
            os.close(fd)


def read(eng: Engine | None = None) -> dict:
    """{"state": "missing" | "ok" | "damaged", "events": [...], "error": str}. A damaged journal is never read as empty."""
    p = path_for(eng)
    if not p.exists():
        return {"state": "missing", "events": [], "error": ""}
    try:
        raw = p.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as e:
        return {"state": "damaged", "events": [], "error": f"cannot read it ({type(e).__name__})"}
    events = []
    for n, line in enumerate(raw.split("\n"), 1):
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
            want = rec.pop("sum")
        except (ValueError, KeyError, AttributeError):
            return {"state": "damaged", "events": [], "error": f"line {n} is not a journal line (torn or edited)"}
        if _sum(rec) != want:
            return {"state": "damaged", "events": [], "error": f"line {n} was changed after it was written"}
        events.append(rec)
    if raw and not raw.endswith("\n"):
        return {"state": "damaged", "events": [], "error": "the last line is incomplete (a crash while writing)"}
    return {"state": "ok", "events": events, "error": ""}


def health(s: Session, eng: Engine | None = None) -> dict:
    """{"ok": bool, "reason": str}: may email be sent at all? Compares the journal with the email rows of metro_send_log."""
    j = read(eng)
    rows = s.query(MetroSendLog.idempotency_key, MetroSendLog.outcome).filter(MetroSendLog.channel == "email").all()
    db_keys = {k for k, o in rows if o in ("pending", "sent", "unconfirmed", "failed")}
    if j["state"] == "damaged":
        return {"ok": False, "reason": f"{DAMAGED} The journal: {j['error']}.", "state": "damaged"}
    attempts = {e["key"] for e in j["events"] if e.get("ev") == "attempt"}
    if j["state"] == "missing" and db_keys:
        return {"ok": False, "reason": f"{DAMAGED} The journal file is missing while the send log holds {len(db_keys)} email attempts.",
                "state": "missing"}
    lost = attempts - db_keys
    if lost:
        return {"ok": False, "reason": f"{DAMAGED} The journal holds {len(lost)} email attempts the database does not (an older copy of the "
                                       "database restored?): those emails may have gone out.", "state": "mismatch", "keys": sorted(lost)[:20]}
    extra = db_keys - attempts
    if extra:
        return {"ok": False, "reason": f"{DAMAGED} The database holds {len(extra)} email attempts the journal does not (lines lost from the journal).",
                "state": "mismatch", "keys": sorted(extra)[:20]}
    return {"ok": True, "reason": "", "state": j["state"], "attempts": len(attempts)}
