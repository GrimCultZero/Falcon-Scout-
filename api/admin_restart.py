"""Restart button, backend side (Task 13.3, owner 2026-12-09).

The header's "Restart" button does what closing the Falcon Scout windows and pressing the Stream Deck button
does: it stops the backend watchdog + uvicorn and the frontend watchdog + vite preview, then starts them again
through tools/launcher/falconscout-streamdeck.cmd. The CLI bridge and the other project's port are never
touched. The work is done by tools/launcher/restart_falcon.py, a DETACHED helper this module spawns: the backend
cannot restart itself from inside, because stopping it is part of the job.

Security (the October audit found the CLI bridge open to any website):
  * POST /admin/restart and POST /admin/shutdown need TOKEN, a secret made when this backend process starts. It is
    written to a gitignored local file (admin_token.<port>.local.json, `*.local.json` in .gitignore) and handed
    to the page ONLY through GET /health, and only when that request is not from a foreign origin.
  * A foreign Origin header (anything but the app's own page on :5180) or Sec-Fetch-Site: cross-site gets 403
    before the token is even looked at.
  * No CORS for /admin: api/main.py answers an /admin preflight with 403 and strips the CORS allow-origin header
    from /admin responses, so even the upwork.com origin the extension needs elsewhere gets nothing here.
  * Only the LIVE backend (run_backend.py on port 8000, which sets FALCON_BACKEND_PORT) may spawn the helper: a
    scratch backend (tools/scratch_check.py, port 8001) answers 409, so a check on a DB copy can never restart
    the owner's real app.

The database is never touched by any of this.
"""
from __future__ import annotations

import hmac
import json
import os
import secrets
import subprocess
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP_ORIGINS = frozenset({"http://localhost:5180", "http://127.0.0.1:5180"})
LIVE_PORT = "8000"
TOKEN_HEADER = "x-falcon-admin-token"
HELPER = ROOT / "tools" / "launcher" / "restart_falcon.py"
RESTART_LOG = Path(os.environ.get("FALCON_RESTART_LOG") or r"C:\Users\syzov\Scripts\falconscout-logs\restart.log")

TOKEN = secrets.token_urlsafe(32)
BOOT_ID = uuid.uuid4().hex[:12]          # the page reloads only once /health reports a DIFFERENT boot id
STARTED_AT = time.time()
_restart = {"at": 0.0, "pid": None}      # the last restart this process started (Task 25.6)
in_flight = {"claude": 0}               # /claude calls running now (letters, analyses, scan steps), for the dialog


def backend_port() -> str | None:
    return os.environ.get("FALCON_BACKEND_PORT") or None


def is_live() -> bool:
    return backend_port() == LIVE_PORT


def token_file(port: str | None = None) -> Path | None:
    port = port or backend_port()
    return ROOT / f"admin_token.{port}.local.json" if port else None


def write_token_file() -> Path | None:
    """Record this process's token (gitignored). Only under run_backend.py, which names the port, so a scratch or
    test backend never overwrites the live one's file."""
    path = token_file()
    if not path:
        return None
    path.write_text(json.dumps({"token": TOKEN, "boot_id": BOOT_ID, "pid": os.getpid(), "port": backend_port(),
                                "started_at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(STARTED_AT))}),
                    encoding="utf-8")
    return path


def _h(headers, name: str) -> str:
    if headers is None:
        return ""
    return (headers.get(name) or headers.get(name.title()) or "") if hasattr(headers, "get") else ""


def origin_ok(headers) -> bool:
    """The app's own page (or a local tool sending no Origin at all). Never another website."""
    origin = _h(headers, "origin")
    if origin and origin not in APP_ORIGINS:
        return False
    if _h(headers, "sec-fetch-site").lower() == "cross-site":
        return False
    return True


def check(headers) -> tuple[bool, str]:
    if not origin_ok(headers):
        return False, "refused: this request did not come from the Falcon Scout page"
    given = _h(headers, TOKEN_HEADER)
    if not given:
        return False, "refused: no admin token"
    if not hmac.compare_digest(given.encode("utf-8"), TOKEN.encode("utf-8")):
        return False, "refused: wrong admin token (the backend restarted since the page read it? reload the page)"
    return True, ""


def health_block(headers) -> dict | None:
    """What GET /health hands the page: the token and this process's boot id. None for a foreign origin."""
    if not origin_ok(headers):
        return None
    return {"token": TOKEN, "boot_id": BOOT_ID, "restart_log": str(RESTART_LOG), "live": is_live(), "restart_last": last_log_line()}


def last_log_line(max_bytes: int = 4000) -> str:
    """The last line of restart.log (read only), so the page can say WHY a restart did not finish. '' when unreadable."""
    try:
        with open(RESTART_LOG, "rb") as fh:
            fh.seek(0, os.SEEK_END)
            fh.seek(max(0, fh.tell() - max_bytes))
            lines = [ln.strip() for ln in fh.read().decode("utf-8", "replace").splitlines() if ln.strip()]
        return lines[-1][:300] if lines else ""
    except OSError:
        return ""


def note_restart(pid) -> None:
    _restart.update(at=time.time(), pid=pid)


def recent_restart(within: float = 60.0):
    """The helper's pid when this process already started a restart less than `within` seconds ago, else None."""
    return _restart["pid"] if _restart["pid"] and time.time() - _restart["at"] < within else None


def busy() -> dict:
    return {"claude_calls": max(0, int(in_flight.get("claude", 0)))}


def spawn_helper() -> int:
    """Start restart_falcon.py fully detached (own process group, no console, broken away from any job object) so
    it survives this backend's shutdown. It re-launches itself once more (--stage run) and the first copy exits at
    once: the worker then has no living parent, so stopping the backend's process tree can never include it.
    The token goes through the environment (not the command line, which any process listing shows)."""
    env = {**os.environ, "FALCON_ADMIN_TOKEN": TOKEN, "FALCON_RESTART_LOG": str(RESTART_LOG)}
    args = [sys.executable, str(HELPER), "--stage", "spawn", "--port", backend_port() or LIVE_PORT]
    flags = 0
    if sys.platform == "win32":
        flags = (subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
                 | getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0x01000000))
    kw = dict(cwd=str(ROOT), env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
              stderr=subprocess.DEVNULL, close_fds=True)
    try:
        proc = subprocess.Popen(args, creationflags=flags, **kw)
    except OSError:
        # Breakaway is refused when the job does not allow it; detached + new group still outlives the backend.
        proc = subprocess.Popen(args, creationflags=flags & ~0x01000000, **kw)
    return proc.pid
