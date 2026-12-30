from pathlib import Path
import sys
import os
import re

# Force UTF-8 stdout/stderr regardless of how this process gets launched.
# Windows' default console codepage (cp1252/"charmap") can't encode most of
# the Unicode this file prints in debug logs (→, ✓, ⚠, emoji, etc.) — normally
# invisible because an interactive `cmd /k` window often has a UTF-8-capable
# codepage, but a non-interactive launch (output piped/redirected rather than
# a real console — confirmed via a background-process restart, 2026-08-20)
# defaults stdout.encoding to cp1252 and any print() with one of those
# characters crashes the whole request with UnicodeEncodeError. This must run
# before any other import that might print. errors='replace' rather than a
# bare reconfigure so a genuinely unencodable byte degrades to '?' instead of
# still crashing.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from typing import Optional
from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import create_engine, event, or_, select, text
from sqlalchemy.orm import Session
from sqlalchemy.exc import OperationalError

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).parent))  # api/ dir — for sibling imports (upwork_api)
load_dotenv(ROOT / ".env", override=True)

from db import Job, KBEntry, Proposal, TokenUsage, RuleViolation, SyncRun, FeedDrop, Generation, Base  # noqa: E402
from geo_restriction import normalize_geo_value  # noqa: E402  (api/ is on sys.path, see above)
import calibration as _calibration  # noqa: E402  (T9: record-only analyser snapshots)
import admin_restart as _admin  # noqa: E402  (Task 13.3: the header's Restart button)
from fastapi import Request  # noqa: E402
from fastapi.responses import JSONResponse as _AdminJSON  # noqa: E402
import generations as _generations  # noqa: E402  (T10: record-only drafts + edit ratio)
import bid_signals as _bid_signals  # noqa: E402  (T12: record-only bid snapshots)
import letters_experiment as _letters_exp  # noqa: E402  (Task 14 G: record-only Short reply experiment)
import fit_spend as _fit  # noqa: E402  (Task 22: record-only fit warnings, audit price test, Connects, hires)
_letters_exp.install_reply_listener(Proposal)   # every write of client_reply_text sets reply_quality / reply_first_sentence
import json as _json_mod

DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{ROOT / 'upwork_jobs.db'}")
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})

# Bootstrap tables on import so the API can run standalone (without waiting
# for the listener). create_all is idempotent — no-op if everything exists.
Base.metadata.create_all(engine)

# Lightweight migrations: SQLAlchemy's create_all only adds *missing tables*,
# not missing columns on existing tables. For new columns on the Job table
# (added over time without Alembic), do an in-place ALTER TABLE if they're
# absent. Safe to re-run.
def _ensure_job_columns():
    with engine.begin() as conn:
        existing = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(jobs)").fetchall()}
        if "hidden_at" not in existing:
            conn.exec_driver_sql("ALTER TABLE jobs ADD COLUMN hidden_at DATETIME")
            conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_jobs_hidden_at ON jobs(hidden_at)")
        if "starred_at" not in existing:
            conn.exec_driver_sql("ALTER TABLE jobs ADD COLUMN starred_at DATETIME")
            conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_jobs_starred_at ON jobs(starred_at)")
        if "client_already_hired" not in existing:
            conn.exec_driver_sql("ALTER TABLE jobs ADD COLUMN client_already_hired INTEGER")
        if "description_full" not in existing:
            conn.exec_driver_sql("ALTER TABLE jobs ADD COLUMN description_full TEXT")
        if "preferred_qualifications" not in existing:
            conn.exec_driver_sql("ALTER TABLE jobs ADD COLUMN preferred_qualifications TEXT")
        if "last_analysis_json" not in existing:
            conn.exec_driver_sql("ALTER TABLE jobs ADD COLUMN last_analysis_json TEXT")
        if "last_analysis_at" not in existing:
            conn.exec_driver_sql("ALTER TABLE jobs ADD COLUMN last_analysis_at DATETIME")
        if "job_classification_json" not in existing:
            conn.exec_driver_sql("ALTER TABLE jobs ADD COLUMN job_classification_json TEXT")
        if "job_classification_at" not in existing:
            conn.exec_driver_sql("ALTER TABLE jobs ADD COLUMN job_classification_at DATETIME")
        if "source" not in existing:
            # Backfill existing rows to 'bot' (all jobs so far came via Telegram).
            conn.exec_driver_sql("ALTER TABLE jobs ADD COLUMN source TEXT DEFAULT 'bot'")
            conn.exec_driver_sql("UPDATE jobs SET source='bot' WHERE source IS NULL")
            conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_jobs_source ON jobs(source)")
        if "geo_evidence" not in existing:
            # T20: the text a geo_restriction was read from, and when (NULL = pre-T20 row).
            conn.exec_driver_sql("ALTER TABLE jobs ADD COLUMN geo_evidence TEXT")
        if "geo_read_at" not in existing:
            conn.exec_driver_sql("ALTER TABLE jobs ADD COLUMN geo_read_at DATETIME")
        if "feed_tag" not in existing:
            # T18: 'tracking' / 'gbp' marker for postings the feed lets through but
            # that deserve a visible label. NULL for every existing row.
            conn.exec_driver_sql("ALTER TABLE jobs ADD COLUMN feed_tag TEXT")
        if "enrich_attempts" not in existing:
            conn.exec_driver_sql("ALTER TABLE jobs ADD COLUMN enrich_attempts INTEGER NOT NULL DEFAULT 0")
        if "last_enrich_attempt_at" not in existing:
            conn.exec_driver_sql("ALTER TABLE jobs ADD COLUMN last_enrich_attempt_at DATETIME")
        if "boost_bids_json" not in existing:
            conn.exec_driver_sql("ALTER TABLE jobs ADD COLUMN boost_bids_json TEXT")
        if "boost_bids_captured_at" not in existing:
            conn.exec_driver_sql("ALTER TABLE jobs ADD COLUMN boost_bids_captured_at DATETIME")
        if "website_url" not in existing:
            conn.exec_driver_sql("ALTER TABLE jobs ADD COLUMN website_url TEXT")
        if "website_summary" not in existing:
            conn.exec_driver_sql("ALTER TABLE jobs ADD COLUMN website_summary TEXT")
        if "website_inspected_at" not in existing:
            conn.exec_driver_sql("ALTER TABLE jobs ADD COLUMN website_inspected_at DATETIME")
        if "ahrefs_domain" not in existing:
            conn.exec_driver_sql("ALTER TABLE jobs ADD COLUMN ahrefs_domain TEXT")
        if "ahrefs_summary" not in existing:
            conn.exec_driver_sql("ALTER TABLE jobs ADD COLUMN ahrefs_summary TEXT")
        if "ahrefs_data_json" not in existing:
            conn.exec_driver_sql("ALTER TABLE jobs ADD COLUMN ahrefs_data_json TEXT")
        if "ahrefs_captured_at" not in existing:
            conn.exec_driver_sql("ALTER TABLE jobs ADD COLUMN ahrefs_captured_at DATETIME")
        # Task 12 (2026-12-08): when the OWNER first opened the job in Falcon Scout. `last_viewed` is
        # Upwork's "client last viewed", not the owner; nothing recorded an open before this.
        if "opened_at" not in existing:
            conn.exec_driver_sql("ALTER TABLE jobs ADD COLUMN opened_at DATETIME")

        # The feed filters `hidden_at IS NULL` and sorts by captured_at DESC
        # with LIMIT 200. A COMPOSITE index on (hidden_at, captured_at) lets
        # SQLite satisfy both the filter and the ordering from one index — no
        # temp b-tree / filesort — so the feed query stays instant no matter
        # how large the jobs table grows.
        conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_jobs_hidden_captured ON jobs(hidden_at, captured_at)")

        kb_cols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(kb_entries)").fetchall()}
        if "is_core" not in kb_cols:
            conn.exec_driver_sql("ALTER TABLE kb_entries ADD COLUMN is_core INTEGER NOT NULL DEFAULT 0")
            conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_kb_entries_is_core ON kb_entries(is_core)")

        proposals_cols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(proposals)").fetchall()}
        if "bid_amount" not in proposals_cols:
            conn.exec_driver_sql("ALTER TABLE proposals ADD COLUMN bid_amount TEXT")
        if "bid_currency" not in proposals_cols:
            conn.exec_driver_sql("ALTER TABLE proposals ADD COLUMN bid_currency TEXT")
        if "submitted_at" not in proposals_cols:
            conn.exec_driver_sql("ALTER TABLE proposals ADD COLUMN submitted_at DATETIME")
            conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_proposals_submitted_at ON proposals(submitted_at)")
        if "analysis_json" not in proposals_cols:
            conn.exec_driver_sql("ALTER TABLE proposals ADD COLUMN analysis_json TEXT")
        for _col, _type in (("boost_ladder_json", "TEXT"), ("boost_ladder_at", "DATETIME"), ("applicants_band", "TEXT"),
                            ("connects_bid", "INTEGER"), ("client_spend_band", "TEXT"), ("title_has_audit", "BOOLEAN"),
                            ("style_variant", "TEXT"),                       # T12 / T13 snapshots
                            ("letter_variant", "TEXT"), ("variant_suggested", "TEXT"), ("observation_source", "TEXT"),
                            ("first_line_rule", "INTEGER"), ("minutes_post_to_send", "INTEGER"), ("boosted", "BOOLEAN"),
                            ("reply_quality", "TEXT"), ("reply_quality_source", "TEXT"), ("reply_first_sentence", "TEXT"),  # Task 14 G
                            ("variant_reason", "TEXT"),                      # Task 19.2
                            ("audit_price", "INTEGER"), ("fit_override", "BOOLEAN"), ("fit_warnings", "TEXT"),
                            ("contract_type", "TEXT"), ("hired_at", "DATETIME")):   # Task 22
            if _col not in proposals_cols:
                conn.exec_driver_sql(f"ALTER TABLE proposals ADD COLUMN {_col} {_type}")
        gen_cols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(generations)").fetchall()}
        if gen_cols and "digit_bomb_score" not in gen_cols:        # T22: the table predates the auto-bomb score
            conn.exec_driver_sql("ALTER TABLE generations ADD COLUMN digit_bomb_score INTEGER")
        for _col, _type in (("letter_variant", "TEXT"), ("variant_suggested", "TEXT"), ("observation_source", "TEXT"),
                            ("first_line_rule", "INTEGER"), ("variant_reason", "TEXT"),    # Task 14 G, 19.2
                            ("audit_price", "INTEGER"), ("fit_override", "BOOLEAN"), ("fit_warnings", "TEXT")):  # Task 22
            if gen_cols and _col not in gen_cols:
                conn.exec_driver_sql(f"ALTER TABLE generations ADD COLUMN {_col} {_type}")
        if "first_reply_at" not in proposals_cols:
            # When the client FIRST wrote back in this thread. Owner, 2026-10-16:
            # "we count a reply ONLY the 1st message from a NEW client … if someone
            # replied a week ago and the conversation continues this week, this
            # shouldn't count as a new reply." status_updated_at is the LATEST
            # transition, so it re-dates an old reply every time the thread moves —
            # proposal 318's first reply was Oct 11 but its stamp said Oct 14.
            # Written ONCE and never overwritten.
            conn.exec_driver_sql("ALTER TABLE proposals ADD COLUMN first_reply_at DATETIME")
            conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_proposals_first_reply_at ON proposals(first_reply_at)")
        if "upwork_proposal_id" not in proposals_cols:
            # Added 2026-08-26 directly against the live DB (see WORKLOG.md); added
            # here retroactively so a fresh clone / restored backup self-heals too.
            conn.exec_driver_sql("ALTER TABLE proposals ADD COLUMN upwork_proposal_id TEXT")
            conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_proposals_upwork_proposal_id ON proposals(upwork_proposal_id)")
        if "is_invited" not in proposals_cols:
            # 2026-10-11: "invited" used to be a value of status, where it lost every
            # race (_STATUS_RANK ranks invited below replied and promotion never
            # downgrades, so an invited client answering erased the fact that they
            # had invited). Being invited is not a funnel stage — it is how the
            # engagement began, true forever once true — so it now lives in its own
            # column. Previously only a standalone script (add_invited_columns.py,
            # kept working for a manual run) added this; wired in here (T7 pre-merge
            # review) so a fresh clone / an old restored backup self-heals too,
            # exactly like upwork_proposal_id above.
            conn.exec_driver_sql("ALTER TABLE proposals ADD COLUMN is_invited BOOLEAN NOT NULL DEFAULT 0")
            # Backfill BEFORE anything else can touch status: any row still sitting
            # at status='invited' right now is, unambiguously, an invite. One already
            # promoted to replied/hired lost that fact when 'invited' was overwritten
            # in place — there is no history to recover it from.
            conn.exec_driver_sql("UPDATE proposals SET is_invited = 1 WHERE status = 'invited'")
            conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_proposals_is_invited ON proposals(is_invited)")
        if "auto_captured" not in proposals_cols:
            conn.exec_driver_sql("ALTER TABLE proposals ADD COLUMN auto_captured BOOLEAN NOT NULL DEFAULT 0")

        # sync_runs.header_count / coverage (audit 2026-10-29, T5). A DB too old to
        # have the table at all gets it, complete, from create_all instead.
        sync_cols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(sync_runs)").fetchall()}
        if sync_cols and "header_count" not in sync_cols:
            conn.exec_driver_sql("ALTER TABLE sync_runs ADD COLUMN header_count INTEGER")
        if sync_cols and "coverage" not in sync_cols:
            conn.exec_driver_sql("ALTER TABLE sync_runs ADD COLUMN coverage REAL")
_ensure_job_columns()


# ── "a reply" means the client's FIRST message in a thread ────────────────────
# Owner, 2026-10-16: "we count a reply ONLY the 1st message from a NEW client.
# If someone replied to my cover letter a week ago and the conversation
# continues this week, this shouldn't count as a new reply."
#
# Ten different call sites move a proposal's status, and any of them can be the
# one that first sees a reply, so stamping first_reply_at by hand at each would
# be forgotten within a month. A before_flush hook catches every path instead:
# whatever route set the status, if it is now a reply and we have never recorded
# one, the transition's own timestamp becomes the first-reply date.
#
# It only ever fills a NULL, so nothing can move a first reply forward — which
# is exactly what reading status_updated_at did every time a thread continued.
_REPLY_STATUSES = frozenset({"replied", "interviewing", "hired"})


@event.listens_for(Session, "before_flush")
def _stamp_first_reply(session, flush_context, instances):
    for obj in list(session.dirty) + list(session.new):
        if not isinstance(obj, Proposal):
            continue
        if obj.status not in _REPLY_STATUSES or obj.first_reply_at is not None:
            continue
        # status_updated_at is already the best timestamp each call site could
        # produce — _reply_seen_at() prefers the conversation's own last-activity
        # time over the moment the sync happened to run.
        obj.first_reply_at = obj.status_updated_at or datetime.now(timezone.utc)


# ── AI provider (API vs CLI bridge) ─────────────────────────────────────────
# Persisted in ai_provider.json at repo root (gitignored). Default is 'api'.
_AI_PROVIDER_FILE = ROOT / "ai_provider.json"

def _get_ai_provider() -> str:
    try:
        data = _json_mod.loads(_AI_PROVIDER_FILE.read_text())
        return data.get("provider", "api")
    except Exception:
        return "api"

def _set_ai_provider(provider: str) -> None:
    _AI_PROVIDER_FILE.write_text(_json_mod.dumps({"provider": provider}))

# ── CLI bridge port: ONE setting, read the same way as bridge-port.js ───────
# The port was a literal in three files, and only half of the move off the
# default was ever committed: the owner's other app (Baba Leada) owns the default
# port, so on his machine Falcon Scout's bridge runs on a different one. Now it is
# CLI_BRIDGE_PORT in .env. load_dotenv(override=True) above puts .env into
# os.environ, which is exactly the precedence bridge-port.js mirrors (key in
# .env, then the process environment, then the default below).
#
# An invalid value RAISES. Falling back to the default would send this app's
# prompts -- job postings, client details -- to whatever else owns that port.
_BRIDGE_DEFAULT_PORT = 27183

def _bridge_port() -> int:
    raw = (os.environ.get("CLI_BRIDGE_PORT") or "").strip()
    if not raw:
        return _BRIDGE_DEFAULT_PORT
    if not (raw.isascii() and raw.isdigit()):
        raise ValueError(f'CLI_BRIDGE_PORT must be a whole number, got "{raw}"')
    port = int(raw)
    if not 1024 <= port <= 65535:
        raise ValueError(f"CLI_BRIDGE_PORT must be between 1024 and 65535, got {port}")
    return port

def _bridge_url(path: str = "") -> str:
    return f"http://127.0.0.1:{_bridge_port()}{path}"

# ── CLI bridge token (audit 2026-10-29, T3) ─────────────────────────────────
# cli-bridge.js answers /ai only when X-Falcon-Token equals CLI_BRIDGE_TOKEN
# from .env, so a web page open in the browser can no longer spend Artem's
# subscription. Only the backend calls the bridge; the browser never does.
# setup.bat / falconscout.bat create the token (tools/ensure_bridge_token.py).
def _bridge_headers() -> dict:
    token = (os.environ.get("CLI_BRIDGE_TOKEN") or "").strip()
    if len(token) >= 2 and token[0] in "\"'" and token[-1] == token[0]:
        token = token[1:-1].strip()
    if not token:
        raise HTTPException(
            status_code=502,
            detail="CLI_BRIDGE_TOKEN is missing from .env -- run: .venv\\Scripts\\python tools\\ensure_bridge_token.py, "
                   "then restart the backend and close the CLI bridge window",
        )
    return {"X-Falcon-Token": token}

# ── CLI bridge auto-start / self-heal ───────────────────────────────────────
# Owner request, 2026-08-18: "I need bridge to start on every app launch and
# be always available to be able to switch between CLI and API at any time."
# Previously cli-bridge.js only ran if the user launched via falconscout.bat
# AND kept that terminal window open -- a closed window, a crashed bridge, or
# starting the backend some other way left CLI mode silently broken until the
# next full relaunch. This makes the backend itself responsible: it checks
# the bridge on its own startup, and self-heals (spawns + retries once) any
# time a live CLI-mode call finds the bridge unreachable mid-session.
async def _ping_cli_bridge():
    """The bridge's /ping payload when reachable (always a truthy dict -- at
    least {"ok": True}), or None when not. Callers that only need liveness can
    still write `if await _ping_cli_bridge():` -- a dict and None are correctly
    truthy/falsy either way (see also tools/health_report.py's own bool(...)).
    A current bridge's /ping also carries authOk/authReason: whether `claude`'s
    login is good (a cheap `claude auth status` check, cached -- never a paid
    model call) and the error from its last real /ai call, whichever is worse.
    An older bridge build's bare {"ok": true} just omits those two keys."""
    import httpx as _httpx_ping
    try:
        async with _httpx_ping.AsyncClient(timeout=1.0) as c:
            r = await c.get(_bridge_url("/ping"))
        if r.status_code != 200:
            return None
        try:
            return r.json()
        except ValueError:
            return {"ok": True}
    except Exception:
        return None

def _spawn_cli_bridge() -> bool:
    """Launch cli-bridge.js in its own console window (mirrors falconscout.bat
    exactly, so bridge logs stay visible in the usual place). Safe to call
    even when one is already running -- cli-bridge.js's own EADDRINUSE guard
    makes the redundant instance print a message and exit immediately."""
    try:
        import subprocess
        creationflags = subprocess.CREATE_NEW_CONSOLE if sys.platform == "win32" else 0
        subprocess.Popen(
            ["node", "cli-bridge.js"],
            cwd=str(ROOT),
            creationflags=creationflags,
            shell=(sys.platform != "win32"),
        )
        print("[CLI bridge] Not reachable — auto-starting `node cli-bridge.js`…")
        return True
    except Exception as e:
        print(f"[CLI bridge] Auto-start failed: {e}")
        return False

async def _ensure_cli_bridge_running(wait_for_ready: bool = False) -> bool:
    """Returns True once the bridge is confirmed reachable. With
    wait_for_ready=True, spawns it if needed and polls briefly (Node/the CLI
    take a moment to boot) so a caller can retry the SAME request right after,
    instead of forcing the user to click again."""
    if await _ping_cli_bridge():
        return True
    if not _spawn_cli_bridge():
        return False
    if not wait_for_ready:
        return False
    import asyncio
    for _ in range(10):
        await asyncio.sleep(0.5)
        if await _ping_cli_bridge():
            print("[CLI bridge] Auto-started and ready.")
            return True
    return False

def _extract_pdf_text_local(raw_pdf_bytes: bytes) -> str:
    """Extract text from a PDF locally via PyMuPDF — no Claude call needed.
    Works for text-based PDFs (the common case: specs, briefs, case studies).
    Scanned/image-only PDFs have no text layer and this returns an empty
    string — callers must treat that as "needs Vision/API mode", never
    silently proceed as if the PDF had been read."""
    import fitz  # PyMuPDF
    doc = fitz.open(stream=raw_pdf_bytes, filetype="pdf")
    try:
        text = "\n".join(page.get_text() for page in doc)
    finally:
        doc.close()
    return text.strip()


def _flatten_for_cli(request: dict) -> str:
    """Convert an Anthropic Messages API request dict to a plain text prompt for claude -p.

    PDF document blocks are extracted to real text locally (via PyMuPDF) so
    CLI mode can actually use dropped PDF attachments instead of silently
    losing them — a prior version just stubbed them out as
    "[document attachment omitted]", which is worse than an error: the
    surrounding prompt still told the model to "read the attached file
    carefully", so the model had no way to know it never saw the content.
    Images have no deterministic text equivalent (that's a genuine Vision
    need) and get an explicit "can't be read in CLI mode" note instead of
    vanishing silently, for the same reason."""
    def _block_text(b) -> str:
        if not isinstance(b, dict):
            return ""
        t = b.get("text")
        if isinstance(t, str):
            return t
        bt = b.get("type")
        if bt == "document":
            src = b.get("source") or {}
            if src.get("type") == "base64" and src.get("media_type") == "application/pdf" and src.get("data"):
                try:
                    import base64
                    text = _extract_pdf_text_local(base64.standard_b64decode(src["data"]))
                except Exception as exc:
                    return f"[Could not read attached PDF: {exc}]"
                if not text:
                    return "[Attached PDF appears to be scanned/image-only — no extractable text. CLI mode can't read it (that needs Vision/API mode) — ignore this attachment.]"
                return f"[Extracted text from attached PDF]\n{text}"
            return "[document attachment omitted]"
        if bt == "image":
            return "[Attached image can't be read in CLI mode (that needs Vision/API mode) — ignore this attachment.]"
        return f"[{bt} attachment omitted]" if bt else ""

    parts = []
    system = request.get("system")
    if system:
        if isinstance(system, list):
            system = "\n".join(_block_text(b) for b in system)
        parts.append(str(system))
        parts.append("\n---\n")
    for msg in (request.get("messages") or []):
        role = msg.get("role", "user")
        content = msg.get("content", "")
        if isinstance(content, list):
            content = "\n".join(_block_text(c) for c in content)
        parts.append(f"{'Human' if role == 'user' else 'Assistant'}: {content}")
    return "\n".join(parts)


async def _call_via_cli_bridge(request: dict, model: str, kind: str) -> dict:
    """Route a Messages-API-shaped {system?, messages} request through the local
    CLI bridge (cli-bridge.js, port = CLI_BRIDGE_PORT) instead of api.anthropic.com.

    Mirrors the CLI branch in /claude (below) so every Claude-calling endpoint
    honors the API/CLI provider toggle — not just the main analyse/generate proxy.
    Returns a dict shaped like the real Anthropic response so callers can treat
    it identically (parsed["content"][0]["text"], etc)."""
    import httpx as _httpx_cli
    prompt_text = _flatten_for_cli(request)
    print(f"[CLI bridge] {kind}: {len(prompt_text)} chars -> {_bridge_url('/ai')}")
    bridge_headers = _bridge_headers()
    try:
        async with _httpx_cli.AsyncClient(timeout=300.0) as br:
            br_resp = await br.post(_bridge_url("/ai"), json={"prompt": prompt_text, "model": model}, headers=bridge_headers)
    except _httpx_cli.ConnectError:
        # Self-heal: the bridge may have been closed or never started this
        # session — spawn it and retry the SAME request once before giving up.
        if await _ensure_cli_bridge_running(wait_for_ready=True):
            try:
                async with _httpx_cli.AsyncClient(timeout=300.0) as br:
                    br_resp = await br.post(_bridge_url("/ai"), json={"prompt": prompt_text, "model": model}, headers=bridge_headers)
            except _httpx_cli.ConnectError:
                raise HTTPException(
                    status_code=502,
                    detail="CLI bridge auto-started but is not responding — open a terminal and run: node cli-bridge.js"
                )
        else:
            raise HTTPException(
                status_code=502,
                detail="CLI bridge was offline and could not auto-start (Node.js missing from PATH?) — open a terminal and run: node cli-bridge.js"
            )
    except _httpx_cli.TimeoutException:
        raise HTTPException(
            status_code=504,
            detail=f"CLI bridge timed out ({kind}) — the CLI is slow on large prompts; try again"
        )
    if br_resp.status_code != 200:
        raise HTTPException(status_code=502, detail=f"CLI bridge error: {br_resp.text}")
    text = br_resp.json().get("content", "")
    print(f"[CLI bridge] {kind}: got {len(text)} chars back")
    return {
        "id": "cli-bridge",
        "type": "message",
        "role": "assistant",
        "model": model,
        "content": [{"type": "text", "text": text}],
        "stop_reason": "end_turn",
        "usage": {"input_tokens": 0, "output_tokens": 0},
    }


# ── Model names: ONE place (owner, 2026-11-24: "always use Sonnet 5 or 5.5") ───────
# Every Sonnet call in the app goes through SONNET_MODEL. There is no moving "latest" alias, so moving
# to a newer Sonnet means changing this ONE line (or setting FALCON_SONNET_MODEL in .env). /claude also
# rewrites any Sonnet name the frontend sends to SONNET_MODEL (see _resolve_model), so a stale name in a
# component can never pin the app to an old model. Haiku (cheap passes) stays on 4.5 on purpose.
SONNET_MODEL = (os.getenv("FALCON_SONNET_MODEL") or "claude-sonnet-5-5").strip()
HAIKU_MODEL = (os.getenv("FALCON_HAIKU_MODEL") or "claude-haiku-5-5").strip()


def _resolve_model(requested) -> str:
    """The model to actually use for a requested name: any Sonnet (old or new spelling) becomes SONNET_MODEL;
    an empty request means SONNET_MODEL; anything else (Haiku, Opus) is passed through unchanged."""
    m = str(requested or "").strip()
    if not m or "sonnet" in m.lower():
        return SONNET_MODEL
    return m


# ── Token usage tracking ─────────────────────────────────────────────────────
# Pricing per 1M tokens (USD). Numbers reflect Anthropic's published rates as
# of writing; update here if rates change. Falls back to Sonnet rates for any
# unknown model so we never crash the usage chip.
_MODEL_PRICING = {
    "claude-sonnet-5-5":          {"input": 2.0, "output": 10.0},
    "claude-sonnet-5":            {"input": 2.0, "output": 10.0},
    "claude-haiku-5-5":           {"input": 0.1, "output": 0.5},
    "claude-opus-5-5":            {"input": 4.0, "output": 20.0},
    "claude-sonnet-4-5":          {"input": 3.0, "output": 15.0},
    "claude-sonnet-4-5-20250929": {"input": 3.0, "output": 15.0},
    "claude-sonnet-4-6":          {"input": 3.0, "output": 15.0},
    "claude-opus-4-7":            {"input": 15.0, "output": 75.0},
    "claude-haiku-4-5-20251001":  {"input": 1.0, "output": 5.0},
}
_DEFAULT_PRICING = {"input": 3.0, "output": 15.0}


def _record_usage(kind: str, model: str, response_json: dict) -> None:
    """Insert a TokenUsage row from an Anthropic Messages API response."""
    try:
        usage = (response_json or {}).get("usage") or {}
        row = TokenUsage(
            kind=kind,
            model=(model or "unknown"),
            input_tokens=int(usage.get("input_tokens") or 0),
            output_tokens=int(usage.get("output_tokens") or 0),
            cache_creation_input_tokens=usage.get("cache_creation_input_tokens"),
            cache_read_input_tokens=usage.get("cache_read_input_tokens"),
        )
        with Session(engine) as s:
            s.add(row)
            s.commit()
    except Exception as exc:  # never block a successful call on bookkeeping
        print(f"[usage] failed to record: {exc}")

app = FastAPI(title="Upwork Cockpit", version="1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5180", "http://127.0.0.1:5180",   # Falcon Scout (current)
        "http://localhost:5174", "http://127.0.0.1:5174",   # legacy
        "http://localhost:5173", "http://127.0.0.1:5173",   # legacy
        # Sync v2: the proposals/messages content script POSTs status updates
        # DIRECTLY to this backend from the upwork.com tab (no background-worker
        # relay), so upwork.com must be an allowed CORS origin. Localhost is a
        # "potentially trustworthy" origin so the HTTPS→http://127.0.0.1 call is
        # NOT blocked as mixed content.
        "https://www.upwork.com",
    ],
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)
from metro.router import router as _metro_router; app.include_router(_metro_router)  # noqa: E402,E702  Metro (METRO_PLAN.md): the ONLY Metro line in this file

# When was the Chrome extension last heard from, and since when without a break?
# /health judges the proposals sync on hours the extension was RUNNING, not on the
# wall clock, so a night with Chrome closed does not light the header pill after
# the next launch (owner, 2026-11-09). The extension's own calls (its background
# worker, or its content scripts on upwork.com) are the only requests that carry
# these Origins; the app on :5180 does not. In memory, naive UTC like every
# timestamp here: a backend restart forgets it, which can only hide an amber pill,
# never the 24 h red.
_EXT_GAP_MIN = 45
_ext_contact = {"since": None, "last": None}


@app.middleware("http")
async def _note_extension_contact(request, call_next):
    origin = request.headers.get("origin") or ""
    if origin.startswith("chrome-extension://") or origin == "https://www.upwork.com":
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        last = _ext_contact["last"]
        if last is None or (now - last).total_seconds() > _EXT_GAP_MIN * 60:
            _ext_contact["since"] = now
        _ext_contact["last"] = now
    return await call_next(request)


# Task 13.3. Registered AFTER CORSMiddleware, so it runs OUTSIDE it: an /admin preflight never reaches CORS (403),
# and the CORS allow-origin header is stripped from /admin answers, so no other origin (not even upwork.com, which
# the extension needs elsewhere) can call or read /admin. Also counts the /claude calls in flight, which the Restart
# dialog shows ("a letter or an analysis is running").
@app.middleware("http")
async def _admin_guard_and_busy(request, call_next):
    path = request.url.path
    if path.startswith("/admin"):
        if request.method == "OPTIONS":
            return _AdminJSON({"detail": "no cross-origin access to /admin"}, status_code=403)
        resp = await call_next(request)
        for h in ("access-control-allow-origin", "access-control-allow-credentials", "access-control-expose-headers"):
            if h in resp.headers:
                del resp.headers[h]
        return resp
    if path == "/claude" and request.method == "POST":
        _admin.in_flight["claude"] += 1
        try:
            return await call_next(request)
        finally:
            _admin.in_flight["claude"] -= 1
    return await call_next(request)


@app.post("/admin/restart", status_code=202)
async def admin_restart(request: Request):
    """The header's Restart button (Task 13.3): spawn the detached restart helper and answer at once. The helper
    stops the watchdogs, asks uvicorn to stop gracefully (POST /admin/shutdown), forces it after 20 s, stops vite
    preview, and starts both again through falconscout-streamdeck.cmd. Never the CLI bridge. Logs to restart.log."""
    ok, why = _admin.check(request.headers)
    if not ok:
        raise HTTPException(status_code=403, detail=why)
    if not _admin.is_live():
        raise HTTPException(status_code=409, detail=(
            f"only the live backend (run_backend.py on port {_admin.LIVE_PORT}) can restart Falcon Scout; "
            f"this one runs on port {_admin.backend_port() or 'unknown'}"))
    # Task 25.6: the page retries a lost request; a second one within a minute joins the restart already under way
    running = _admin.recent_restart()
    if running:
        return {"ok": True, "already": True, "helper_pid": running, "boot_id": _admin.BOOT_ID, "restart_log": str(_admin.RESTART_LOG)}
    pid = _admin.spawn_helper()
    _admin.note_restart(pid)
    print(f"[admin] restart requested: helper pid {pid}, log {_admin.RESTART_LOG}")
    return {"ok": True, "helper_pid": pid, "boot_id": _admin.BOOT_ID, "restart_log": str(_admin.RESTART_LOG)}


@app.post("/admin/shutdown", status_code=202)
async def admin_shutdown(request: Request):
    """Graceful stop, called by the restart helper once the watchdog is gone (so nothing restarts this process).
    Raises SIGINT in this process half a second after answering: uvicorn's own handler sets should_exit, stops
    accepting connections, lets requests in flight finish and runs the shutdown hooks. The helper kills the process
    only if it is still alive 20 s later. The database is not touched here (a SQLite commit is atomic either way)."""
    ok, why = _admin.check(request.headers)
    if not ok:
        raise HTTPException(status_code=403, detail=why)
    import asyncio
    import signal
    asyncio.get_running_loop().call_later(0.5, signal.raise_signal, signal.SIGINT)
    print("[admin] graceful shutdown requested by the restart helper")
    return {"ok": True, "pid": os.getpid()}


@app.on_event("startup")
async def _start_background_tasks():
    """Launch the daily ghost-sweep loop in the event loop."""
    import asyncio
    try:
        _tf = _admin.write_token_file()
        if _tf:
            print(f"[admin] restart token written to {_tf.name} (boot {_admin.BOOT_ID})")
    except Exception as exc:  # the Restart button is a convenience: never block startup on it
        print(f"[admin] could not write the restart token file: {exc}")
    asyncio.create_task(_ghost_sweep_loop())
    print(f"[Ghost Timer] Daily background sweep scheduled (every {_GHOST_SWEEP_INTERVAL_SEC // 3600}h)")
    asyncio.create_task(_api_feed_loop())
    print("[api-feed/auto] Background auto-fetch loop started (interval from feed_config.auto_fetch_minutes)")
    asyncio.create_task(_prune_loop())
    print(f"[Prune] Auto-prune loop started (every {_PRUNE_INTERVAL_SEC // 3600}h; keeps last {_JOB_RETAIN_RECENT} + responded/hired/starred)")
    asyncio.create_task(_backup_loop())
    print("[Backup] DB backup loop started (first run ~60s after launch, then every 24h; skips if a backup under 6h old exists)")
    # Make the CLI bridge available on every backend launch, not just when the
    # user runs the full falconscout.bat — fire-and-forget, doesn't block startup.
    asyncio.create_task(_ensure_cli_bridge_running())


# ── 10-day auto-ghost timer ──────────────────────────────────────────────────
def _auto_ghost_proposals():
    """
    Mark proposals as 'ghosted' if they were submitted >10 days ago and have
    no reply. Runs on startup and can be called periodically.

    IMPORTANT (owner audit, 2026-08-31): this timer never contacts Upwork. It
    is a purely local egg timer, so "ghosted" has always meant "nothing updated
    this row for 10 days" -- NOT "the client ignored him". All 40 of August's
    ghosts were set this way, during a month that also contained an 11.6-day
    total blackout in view detection. The dashboard was therefore reporting the
    tracker's own silence back to the owner as client rejection, which is the
    likely direct source of his "people ghosted me so many times" impression.

    Gate added: only ghost a proposal when the proposals-list sync has actually
    been WORKING recently -- at least one run since the cutoff that scraped a
    non-zero number of rows. If the sync has been down or blind, we genuinely do
    not know what happened to these proposals, and inventing a rejection is
    worse than leaving them open. They will be ghosted on a later sweep once the
    sync is healthy again.
    """
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=10)
    with Session(engine) as session:
        # Was the tracker actually looking during the window we are about to
        # draw a conclusion from?
        try:
            healthy_run = (
                session.query(SyncRun)
                .filter(SyncRun.leg == "proposals-list",
                        SyncRun.ts >= cutoff,
                        SyncRun.rows_scraped > 0)
                .first()
            )
        except Exception as e:
            # sync_runs may not exist yet on an older DB — fail OPEN (previous
            # behaviour) rather than silently freezing the funnel forever.
            print(f"[Ghost Timer] sync_runs unavailable ({e}); proceeding without the health gate")
            healthy_run = True

        if not healthy_run:
            stale = session.query(Proposal).filter(
                Proposal.submitted_at < cutoff,
                Proposal.status == "sent",
                Proposal.client_reply_text == None
            ).count()
            print(f"[Ghost Timer] SKIPPED — no successful proposals-list sync since {cutoff.date()}; "
                  f"{stale} proposal(s) left as 'sent' rather than invented as ghosted")
            return 0

        ghosted = session.query(Proposal).filter(
            Proposal.submitted_at < cutoff,
            Proposal.status == "sent",
            Proposal.client_reply_text == None
        ).all()

        for p in ghosted:
            p.status = "ghosted"
            p.status_updated_at = now
            session.add(p)

        if ghosted:
            session.commit()
            print(f"[Ghost Timer] Auto-ghosted {len(ghosted)} proposals older than 10 days with no reply")
        return len(ghosted)

_auto_ghost_proposals()


# ── Job-postings retention / auto-prune ──────────────────────────────────────
# The jobs table is a live triage surface, not an archive. Left unbounded it
# grows forever (the listener + API feed keep inserting). We keep it lean by
# deleting old, untouched postings while PRESERVING everything that matters.
#
# A job is KEPT if ANY of these hold:
#   • it's among the `keep_recent` most-recent non-hidden postings (the feed)
#   • it has a proposal row (applied / viewed / replied / invited / hired) —
#     this is the Outcomes/stats history, never deleted
#   • it's starred (Artem flagged it to return to)
#   • it's HIDDEN (Task 0b.8a bugfix, 2026-11-21): hidden_at being set is not
#     "old and dismissed", it's "removed from the feed, reversible via /unhide" —
#     the same promise starring makes. Before this fix the "keep" subquery only
#     selected hidden_at IS NULL rows, so EVERY hidden job with no proposal and
#     not starred was a deletion candidate; the 669 jobs Task 0.4 retroactively
#     hid on 2026-11-21 were wiped from the table entirely by the next prune run
#     (confirmed: feed_drops still had all 669+ "focus:<category>" rows, but
#     jobs.hidden_at count had collapsed from 678 to 10 by ~20:00 the same day).
#     Hiding must never be allowed to silently become deleting.
# Everything else (old, never-actioned, dismissed, and never hidden) is removed.
#
# Owner decision D1 (2026-11-21): the 669 jobs deleted by the 0b.8a bug are NOT
# restored -- they were junk by the filter's own verdict. But hidden jobs must
# not grow the DB forever either, so a narrower exception: a job hidden BY THE
# FOCUS TEST (feed_drops has a "focus:<category>" row for it) that is still
# hidden after _JOB_PRUNE_FOCUS_HIDDEN_AGE_DAYS days, has no proposal and isn't
# starred, is pruned after all -- a hidden job's title/reason stays in feed_drops
# for audit either way. A MANUALLY hidden job (no focus:* feed_drops row) is
# never aged out this way; only starring/a proposal protects it, same as before.
_JOB_PRUNE_FOCUS_HIDDEN_AGE_DAYS = 45
#
# NOTE: this does NOT affect app responsiveness — that's already handled by the
# 200-row feed cap + composite index. Pruning only keeps the .db file small.
# Raised 200 → 2000 on 2026-10-15. At 200 the API feed's ~100 postings/day gave
# a two-day history window, which silently ate the evidence needed to compare
# feed sources (bot counts for Oct 11-12 shrank overnight mid-analysis). 2000 is
# roughly three weeks. Jobs with a proposal are never pruned at any setting.
_JOB_RETAIN_RECENT = 2000

def _prune_jobs(keep_recent: int = _JOB_RETAIN_RECENT,
                 focus_hidden_age_days: int = _JOB_PRUNE_FOCUS_HIDDEN_AGE_DAYS) -> int:
    """Delete old job postings, preserving recent + responded/hired/starred (+ hidden,
    unless it's focus-hidden and older than focus_hidden_age_days -- see D1 above).
    Idempotent and safe to run repeatedly."""
    n = int(keep_recent)
    age_days = int(focus_hidden_age_days)
    try:
        with engine.begin() as conn:
            result = conn.exec_driver_sql(
                f"""
                DELETE FROM jobs
                WHERE id NOT IN (
                    SELECT id FROM jobs
                    WHERE hidden_at IS NULL
                    ORDER BY captured_at DESC
                    LIMIT {n}
                )
                AND id NOT IN (SELECT job_id FROM proposals WHERE job_id IS NOT NULL)
                AND starred_at IS NULL
                AND (
                    hidden_at IS NULL
                    OR (
                        hidden_at < datetime('now', '-{age_days} days')
                        AND upwork_job_id IN (SELECT upwork_job_id FROM feed_drops WHERE reason LIKE 'focus:%')
                    )
                )
                """
            )
            deleted = result.rowcount or 0
        if deleted:
            print(f"[Prune] Removed {deleted} old job postings "
                  f"(kept last {n} + all responded/hired/starred)")
        return deleted
    except Exception as exc:
        print(f"[Prune] error (skipped this run): {exc}")
        return 0

_prune_jobs()


_PRUNE_INTERVAL_SEC = 6 * 60 * 60  # every 6h

async def _prune_loop():
    import asyncio
    while True:
        try:
            await asyncio.sleep(_PRUNE_INTERVAL_SEC)
            _prune_jobs()
        except asyncio.CancelledError:
            break
        except Exception as exc:
            print(f"[Prune] loop error (will retry): {exc}")


# ── Off-folder DB backup (audit 2026-10-29, T1) ─────────────────────────────
# upwork_jobs.db is the only copy of the business (KB, proposals + outcomes,
# telemetry) and had no backup outside the repo folder. tools/backup_db.py takes
# a verified snapshot with sqlite3's backup API into BACKUP_DIR (.env), keeps 14
# daily + 8 weekly, and writes backup_status.json beside the files. This loop only
# schedules it; the work happens in a threadpool so it never blocks the event loop.
#
# The module is loaded by path rather than by putting tools/ on sys.path: tools/
# holds ad-hoc analysis scripts and shadowing their names is not worth the risk.
_BACKUP_INTERVAL_SEC = 24 * 60 * 60
_BACKUP_STARTUP_MIN_AGE_H = 6     # --reload restarts the backend all day; one backup per restart would be a 45 MB file each time
_BACKUP_LOOP_MIN_AGE_H = 23
_backup_mod = None


def _backup_module():
    global _backup_mod
    if _backup_mod is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location("falcon_backup_db", ROOT / "tools" / "backup_db.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _backup_mod = mod
    return _backup_mod


async def _backup_loop():
    import asyncio
    loop = asyncio.get_event_loop()
    await asyncio.sleep(60)               # don't compete with startup
    min_age = _BACKUP_STARTUP_MIN_AGE_H
    while True:
        try:
            res = await loop.run_in_executor(None, lambda: _backup_module().run_backup(min_age_hours=min_age))
            if res.get("skipped"):
                print(f"[Backup] recent backup exists ({res.get('file')}), skipped")
            elif res.get("ok"):
                print(f"[Backup] saved {res.get('file')} ({(res.get('size_bytes') or 0) // 1048576} MB) -> {res.get('dir')}; "
                      f"retention removed {len(res.get('deleted') or [])}")
            else:
                print(f"[Backup] FAILED: {res.get('error')}")
            min_age = _BACKUP_LOOP_MIN_AGE_H
            await asyncio.sleep(_BACKUP_INTERVAL_SEC)
        except asyncio.CancelledError:
            break
        except Exception as exc:
            print(f"[Backup] loop error (retry in 1h): {exc}")
            await asyncio.sleep(3600)


@app.get("/backup-status")
def backup_status():
    """Last backup time / size / ok, for the header chip. `stale` = none, or older than 48 h."""
    return _backup_module().backup_status()


# ── GET /health: one verdict per instrument (audit 2026-10-29, T6) ──────────
# The verdicts and every threshold live in tools/health_report.py (pure, no I/O,
# clock passed in). This part only gathers the inputs. Each source is read in its
# own try, so one unreadable instrument shows up as an amber "could not read"
# instead of taking the whole endpoint down.
_health_mod = None


def _health_module():
    global _health_mod
    if _health_mod is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location("falcon_health_report", ROOT / "tools" / "health_report.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _health_mod = mod
    return _health_mod


# Written by /messages-status-sync for a passive read (one open conversation).
_PASSIVE_DEBUG_FILE = ROOT / "messages_passive_debug.json"


def _scroll_dict(raw):
    try:
        d = _json_mod.loads(raw) if raw else {}
    except Exception:
        d = {}
    return d if isinstance(d, dict) else {}


def _health_inputs(now=None):
    """Plain-data inputs for health_report.build_report. `now` is naive UTC, like
    every timestamp in the database."""
    now = now or datetime.now(timezone.utc).replace(tzinfo=None)
    since_24h = now - timedelta(hours=24)
    out = {}

    # Feed: newest API-sourced job, and whether the feed is supposed to be running.
    try:
        import upwork_api
        with Session(engine) as s:
            row = (s.query(Job.captured_at).filter(Job.source == "api")
                   .order_by(Job.captured_at.desc()).first())
        cfg = upwork_api.load_feed_config()
        out["feed"] = {"last_insert": row.captured_at if row else None,
                       "auto_fetch_minutes": int(cfg.get("auto_fetch_minutes") or 0),
                       "connected": bool(upwork_api.is_connected())}
    except Exception as e:
        out["feed"] = {"error": f"{type(e).__name__}: {e}"}

    # The feed LOOP itself (as opposed to "feed" above, which only asks the DB when
    # the last job landed): did the last fetch ATTEMPT succeed, regardless of whether
    # it found anything new. Distinguishes "quiet because nothing new was posted" from
    # "quiet because every attempt is failing" -- see _api_feed_loop / _API_FEED_STATE.
    out["api_feed"] = dict(_API_FEED_STATE)

    # Proposals sync: the latest run of any kind, the latest that read rows, and
    # how many empty runs there were today.
    try:
        def _run(r):
            if r is None:
                return None
            sc = _scroll_dict(r.scroll_json)
            return {"id": r.id, "ts": r.ts, "rows_scraped": r.rows_scraped, "header_count": r.header_count,
                    "coverage": r.coverage, "stage": sc.get("stage") if sc.get("failed") else None}
        with Session(engine) as s:
            q = s.query(SyncRun).filter(SyncRun.leg == "proposals-list")
            last_run = q.order_by(SyncRun.ts.desc()).first()
            last_good = q.filter(SyncRun.rows_scraped > 0).order_by(SyncRun.ts.desc()).first()
            zero24 = q.filter(SyncRun.rows_scraped == 0, SyncRun.ts >= since_24h).count()
            out["proposals"] = {"last_run": _run(last_run), "last_good": _run(last_good), "zero_row_runs_24h": zero24}
    except Exception as e:
        out["proposals"] = {"error": f"{type(e).__name__}: {e}"}

    # Is Chrome (the extension) running, and since when? `since` is None when it has
    # not been heard from within _EXT_GAP_MIN minutes, which means "not running now".
    last_seen = _ext_contact["last"]
    running = last_seen is not None and (now - last_seen).total_seconds() <= _EXT_GAP_MIN * 60
    out["extension"] = {"since": _ext_contact["since"] if running else None, "last": last_seen}

    # Messages sync: newest inbox walk, and how many conversations were opened.
    # Passive reads (one open conversation) are not syncs and are not logged here.
    try:
        with Session(engine) as s:
            q = s.query(SyncRun).filter(SyncRun.leg == "messages-list")
            newest = q.order_by(SyncRun.ts.desc()).first()
            recent = q.filter(SyncRun.ts >= since_24h).all()
        rooms = 0
        for r in recent:
            v = _scroll_dict(r.scroll_json).get("rooms_visited")
            rooms += v if isinstance(v, int) else 0
        out["messages"] = {"last_run_ts": newest.ts if newest else None,
                           "walks_24h": len(recent), "rooms_visited_24h": rooms}
    except Exception as e:
        out["messages"] = {"error": f"{type(e).__name__}: {e}"}

    # Last passive read: the extension's one-conversation read leaves no
    # sync_runs row, only the debug file the endpoint writes.
    try:
        p = _PASSIVE_DEBUG_FILE
        at = None
        if p.exists():
            raw = _json_mod.loads(p.read_text(encoding="utf-8")).get("at")
            if raw:
                dtv = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
                at = (dtv.astimezone(timezone.utc) if dtv.tzinfo else dtv.replace(tzinfo=timezone.utc)).replace(tzinfo=None)
        out["passive"] = {"last_at": at}
    except Exception as e:
        out["passive"] = {"error": f"{type(e).__name__}: {e}"}

    try:
        out["backup"] = _backup_module().backup_status()
    except Exception as e:
        out["backup"] = {"error": f"{type(e).__name__}: {e}"}
    return out


@app.get("/health")
async def health(request: Request = None):
    """Verdict (ok / amber / red / info) for the feed, both syncs, the backup and the
    CLI bridge, with a plain-language reason for each. The header strip polls this."""
    import asyncio
    loop = asyncio.get_event_loop()
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    inputs = await loop.run_in_executor(None, _health_inputs, now)
    bridge = {"provider": _get_ai_provider()}
    try:
        bridge.update(port=_bridge_port(), up=await _ping_cli_bridge())
    except ValueError as exc:
        bridge.update(port=None, up=False, error=str(exc))
    inputs["bridge"] = bridge
    report = _health_module().build_report(inputs, now, datetime.now().hour)
    # Task 13.3: the Restart button's token and boot id (the page's own origin only), and the calls in flight.
    report["admin"] = _admin.health_block(request.headers) if request is not None else None
    report["busy"] = _admin.busy()
    return report


# Daily ghost sweep — runs every 24h while the backend is alive (DESIGN §13).
# The startup call above covers the "fresh launch" case; this background task
# covers long-running sessions so we don't need the user to restart for the
# 10-day rule to apply.
_GHOST_SWEEP_INTERVAL_SEC = 24 * 60 * 60  # 24 hours

async def _ghost_sweep_loop():
    import asyncio
    while True:
        try:
            await asyncio.sleep(_GHOST_SWEEP_INTERVAL_SEC)
            _auto_ghost_proposals()
        except asyncio.CancelledError:
            break
        except Exception as exc:
            print(f"[Ghost Timer] Sweep error (will retry tomorrow): {exc}")


_FEED_DROP_RETENTION_DAYS = 7


def _record_feed_drops(dropped):
    """Remember the postings a fetch filtered out, and why (audit T18).

    `dropped`: dicts with upwork_job_id / title / reason / posted_date. One row per
    posting: a posting that keeps being fetched keeps its row, with the newest reason
    and `fetched_at`. Postings already stored as jobs are skipped (a kept job that
    merely ages past the cutoff is not a miss). Rows older than 7 days are deleted.
    Never raises: recording must not be able to fail a fetch.
    """
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    try:
        by_id = {}
        for d in dropped or []:
            uid = (d.get("upwork_job_id") or "").strip()
            if uid:
                by_id[uid] = d
        with Session(engine) as session:
            ids = list(by_id)
            stored_jobs, existing = set(), {}
            for i in range(0, len(ids), 400):                  # SQLite caps bound variables
                chunk = ids[i:i + 400]
                stored_jobs.update(r[0] for r in session.query(Job.upwork_job_id).filter(Job.upwork_job_id.in_(chunk)))
                for row in session.query(FeedDrop).filter(FeedDrop.upwork_job_id.in_(chunk)):
                    existing[row.upwork_job_id] = row
            for uid, d in by_id.items():
                if uid in stored_jobs:
                    continue
                row = existing.get(uid)
                if row is None:
                    session.add(FeedDrop(upwork_job_id=uid, title=(d.get("title") or "")[:300], reason=d.get("reason") or "?",
                                         posted_date=d.get("posted_date"), fetched_at=now))
                else:
                    row.reason, row.fetched_at = d.get("reason") or row.reason, now
                    if d.get("title"):
                        row.title = d["title"][:300]
            session.query(FeedDrop).filter(FeedDrop.fetched_at < now - timedelta(days=_FEED_DROP_RETENTION_DAYS)).delete()
            session.commit()
    except Exception as e:
        print(f"[feed_drops] could not record {len(dropped or [])} dropped rows: {e}")


def _feed_api():
    """The upwork_api module, with the drop recorder installed."""
    import upwork_api
    upwork_api.set_drop_sink(_record_feed_drops)
    return upwork_api


_FEED_DROP_POLICY = ("hourly<", "fixed<", "unverified-payment", "posted>", "country:")


@app.get("/feed-drops")
def feed_drops(hours: int = Query(24, ge=1, le=24 * _FEED_DROP_RETENTION_DAYS), per_group: int = Query(200, ge=1, le=1000)):
    """What the feed filtered out in the last `hours`, grouped by reason, newest first,
    each with its Upwork link (audit T18). `kind` separates the two stories: "text"
    (no keyword in the text, or a title stop word) is where an in-lane miss would be;
    "policy" (rate floors, payment, age, country) is Artem's own floors working."""
    since = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=hours)
    with Session(engine) as session:
        rows = (session.query(FeedDrop).filter(FeedDrop.fetched_at >= since)
                .order_by(FeedDrop.fetched_at.desc()).all())
    groups = {}
    for r in rows:
        g = groups.setdefault(r.reason, {"reason": r.reason, "count": 0, "rows": []})
        g["count"] += 1
        if len(g["rows"]) < per_group:
            g["rows"].append({"upwork_job_id": r.upwork_job_id, "title": r.title,
                              "posted_date": r.posted_date,
                              "fetched_at": r.fetched_at.isoformat() if r.fetched_at else None,
                              "url": f"https://www.upwork.com/jobs/{r.upwork_job_id}"})
    out = list(groups.values())
    for g in out:
        g["kind"] = "policy" if g["reason"].startswith(_FEED_DROP_POLICY) else "text"
    # The "text" groups first (that is where a miss would be), biggest first.
    out.sort(key=lambda g: (g["kind"] != "text", g["reason"] != "no-keyword-in-text", -g["count"]))
    return {"hours": hours, "retention_days": _FEED_DROP_RETENTION_DAYS, "total": len(rows), "groups": out}


def _coerce_row_for_insert(r: dict) -> dict:
    """Defensive coercion (Task 9.2, owner 2026-11-24): a list or dict value handed
    straight to sqlite3 fails to bind at all ("type 'list' is not supported"), which
    is exactly what aborted the WHOLE insert batch for a cycle whenever one row's
    preferredFreelancerLocation came back as a list (Task 9 root cause — see
    WORKLOG.md 2026-11-24). api/upwork_api.py._map_node now normalizes that one known
    field at the source; this is the second, independent line of defense at the sink,
    covering any OTHER field a future Upwork API change might also turn into a list/
    dict, so a mapping bug can again cost at most one row, never the whole cycle."""
    out = {}
    for k, v in r.items():
        if isinstance(v, list):
            out[k] = ", ".join(str(x) for x in v) if v else None
        elif isinstance(v, dict):
            out[k] = _json_mod.dumps(v)
        else:
            out[k] = v
    return out


def _upsert_api_jobs(rows):
    """Insert new API-sourced jobs (dedup on upwork_job_id). Shared by the
    on-demand /api-fetch endpoint and the background auto-fetch loop.

    2026-11-19..2026-12-03 SEO/GEO/Google Ads focus test (owner-approved, see
    api/focus_filter.py): while feed_config.json's focus_test block is active, a
    newly inserted job matching none of the keep signals is hidden (the SAME
    hidden_at the manual "Hide from feed" button sets -- /jobs/{id}/unhide rescues
    it exactly like any other hidden job, no new mechanism) and recorded in
    feed_drops with reason "focus:<category>". The row is ALWAYS inserted either
    way -- this never drops a posting the normal feed filter already decided to
    keep, only hides it. Deliberately kept out of api/upwork_api.py and the fetch/
    filter pipeline themselves (owner instruction).

    Task 9.2 (owner, 2026-11-24): each row is inserted in its OWN savepoint. Before
    this fix a single bad row made _upsert_api_jobs's one shared commit raise, which
    aborted the WHOLE batch -- every other job in that cycle was silently lost too,
    and the cycle (falsely) counted as a failure, backing the whole loop off for 5
    minutes. One bad row now costs only itself: logged, recorded in feed_drops with
    reason "insert-error: <short message>", and the rest of the batch still saves.
    The cycle that calls this still counts as successful as long as it COMPLETED
    (see _api_feed_loop), even with some insert-errors."""
    import upwork_api
    import focus_filter
    focus_on = focus_filter.focus_test_active(upwork_api.load_feed_config())
    now = datetime.now(timezone.utc)
    inserted, skipped, insert_errors = 0, 0, 0
    with Session(engine) as session:
        for r in rows:
            uid = r.get("upwork_job_id")
            existing = (session.query(Job).filter_by(upwork_job_id=uid).first()
                        if uid else None)
            if existing:
                skipped += 1
                continue
            try:
                with session.begin_nested():
                    job = Job(**_coerce_row_for_insert(r))
                    if focus_on:
                        keep, category = focus_filter.classify_focus(job.title, job.description_full, job.keywords)
                        if not keep:
                            job.hidden_at = now
                            drop = session.query(FeedDrop).filter_by(upwork_job_id=uid).first() if uid else None
                            if drop is not None:
                                drop.reason, drop.fetched_at = f"focus:{category}", now
                                if job.title:
                                    drop.title = job.title[:300]
                                drop.posted_date = job.posted_date
                            elif uid:
                                session.add(FeedDrop(upwork_job_id=uid, title=(job.title or "")[:300],
                                                     reason=f"focus:{category}", posted_date=job.posted_date, fetched_at=now))
                    session.add(job)
                    session.flush()
                inserted += 1
            except Exception as exc:
                insert_errors += 1
                msg = str(exc).splitlines()[0][:200]
                print(f"[api-feed] insert-error on job {uid!r} ({r.get('title', '')[:60]!r}): {msg}")
                try:
                    with session.begin_nested():
                        drop = session.query(FeedDrop).filter_by(upwork_job_id=uid).first() if uid else None
                        if drop is not None:
                            drop.reason, drop.fetched_at = f"insert-error: {msg}", now
                        elif uid:
                            session.add(FeedDrop(upwork_job_id=uid, title=(r.get("title") or "")[:300],
                                                 reason=f"insert-error: {msg}", posted_date=r.get("posted_date"), fetched_at=now))
                except Exception as log_exc:
                    print(f"[api-feed] could not even record the insert-error in feed_drops for {uid!r}: {log_exc}")
        session.commit()
    return inserted, skipped, insert_errors


# Background auto-fetch — keeps the API feed current like the bot's live stream.
# Reads `auto_fetch_minutes` from feed_config each cycle (so toggling it in the
# Feed Settings panel takes effect without a restart). The fetch + DB write run
# in a threadpool so the blocking HTTP/SQLite calls never stall the event loop.
def _feed_gap_hours() -> float:
    """Hours since the newest captured posting — how big a hole the feed has."""
    try:
        with Session(engine) as session:
            row = (session.query(Job.captured_at)
                   .order_by(Job.captured_at.desc())
                   .first())
        if not row or not row.captured_at:
            return 999.0
        # captured_at round-trips from SQLite as naive UTC.
        return (datetime.now(timezone.utc).replace(tzinfo=None)
                - row.captured_at).total_seconds() / 3600
    except Exception:
        return 0.0


# A catch-up pages back through every keyword, so it is far heavier than a
# normal cycle. Only run one when the feed actually has a hole, and never more
# than twice an hour.
_CATCHUP_GAP_HOURS = 1.0
_CATCHUP_MIN_INTERVAL_SEC = 30 * 60

# Feed health (/health's api_feed item): last_success_at / last_error / last_error_at /
# consecutive_failures, surfaced in the header chip tooltip. A `/health` item has no
# fetch-loop visibility of its own, only what this loop tells it.
_API_FEED_STATE = {"last_success_at": None, "last_error": None, "last_error_at": None, "consecutive_failures": 0,
                   "last_insert_errors": 0}  # Task 9.2: insert-errors from the most recent cycle's _upsert_api_jobs call

# Deadlines around the feed loop's own outbound calls (api/upwork_api.py's httpx calls
# already carry their own 30-60s per-request timeouts; this is a second, OUTER ceiling
# on a WHOLE pass, which a single bad network condition across many keywords could
# otherwise exceed many times over with no log line in between -- exactly the "loop
# started, then nothing for 30+ minutes" shape of the 2026-11-17 WinError 10060 incident,
# see API_FEED_NOT_FETCHING.md). Hitting it cancels the in-flight thread-pool call (the
# executor thread itself may keep running until its own httpx timeout fires, but the
# event loop is freed immediately) and is treated as an ordinary pass failure: logged,
# retried after the loop's normal 5-minute backoff. Never changes what is fetched or
# how it is filtered.
_FEED_PASS_TIMEOUT_SEC = 300      # one page per keyword (normal cycle, or catch-up's "newest page first")
_FEED_DEEP_PASS_TIMEOUT_SEC = 900  # catch-up's full paging-back pass, several pages per keyword


async def _api_feed_loop():
    import asyncio
    import time as _time
    upwork_api = _feed_api()
    loop = asyncio.get_event_loop()
    # Small initial delay so startup isn't blocked by a first fetch.
    await asyncio.sleep(20)
    last_catchup = 0.0
    while True:
        try:
            cfg = upwork_api.load_feed_config()
            mins = int(cfg.get("auto_fetch_minutes") or 0)
            if mins <= 0:
                await asyncio.sleep(60)            # off — re-check config in a minute
                continue
            if not upwork_api.is_connected():
                await asyncio.sleep(min(mins, 5) * 60)  # not authed — wait, retry
                continue
            # Startup, or waking from a sleep/shutdown, leaves a gap the normal
            # single-page fetch can never recover: by the time we look, what was
            # posted overnight has been pushed past the first page. Page back
            # instead. (The Telegram bot used to cover this with its own
            # catch-up; it shut down 2026-10-15.)
            gap = await loop.run_in_executor(None, _feed_gap_hours)
            deep = gap >= _CATCHUP_GAP_HOURS and (_time.time() - last_catchup) >= _CATCHUP_MIN_INTERVAL_SEC
            saved_early = 0
            cycle_insert_errors = 0  # Task 9.2: summed across every _upsert_api_jobs call this cycle
            if deep:
                # Newest first: one normal page per keyword (~30 s) saves the fresh
                # postings, THEN the slow paging back fills the hole behind them,
                # saving after each keyword. Before 2026-11-09 the deep pass came
                # first and saved nothing until every keyword was done, so the feed
                # sat empty for ~3.5 minutes after a launch that followed a long gap.
                try:
                    rows, stats = await asyncio.wait_for(
                        loop.run_in_executor(None, upwork_api.fetch_and_filter, cfg), timeout=_FEED_PASS_TIMEOUT_SEC)
                    ins, skip, errs = await loop.run_in_executor(None, _upsert_api_jobs, rows)
                    saved_early += ins
                    cycle_insert_errors += errs
                    print(f"[api-feed/catchup] newest page first: {stats} inserted={ins} skipped={skip} insert-errors={errs}")
                except asyncio.TimeoutError:
                    print(f"[api-feed/catchup] newest-page pass timed out after {_FEED_PASS_TIMEOUT_SEC}s, going straight to paging back")
                except Exception as exc:
                    print(f"[api-feed/catchup] newest-page pass failed, going straight to paging back: {exc}")

                def _save_as_you_go(fresh):
                    nonlocal saved_early, cycle_insert_errors
                    n, _, errs = _upsert_api_jobs(fresh)
                    saved_early += n
                    cycle_insert_errors += errs

                print(f"[api-feed/catchup] {gap:.1f}h gap — paging back through every keyword")
                rows, stats = await asyncio.wait_for(
                    loop.run_in_executor(None, lambda: upwork_api.fetch_and_filter_deep(cfg, on_keyword=_save_as_you_go)),
                    timeout=_FEED_DEEP_PASS_TIMEOUT_SEC)
                last_catchup = _time.time()
            else:
                rows, stats = await asyncio.wait_for(
                    loop.run_in_executor(None, upwork_api.fetch_and_filter, cfg), timeout=_FEED_PASS_TIMEOUT_SEC)
            ins, skip, errs = await loop.run_in_executor(None, _upsert_api_jobs, rows)
            cycle_insert_errors += errs
            print(f"[api-feed/{'catchup' if deep else 'auto'}] {stats} inserted={ins + saved_early} skipped={skip} insert-errors={cycle_insert_errors}")
            _API_FEED_STATE["last_success_at"] = datetime.now(timezone.utc).replace(tzinfo=None)
            _API_FEED_STATE["consecutive_failures"] = 0
            _API_FEED_STATE["last_insert_errors"] = cycle_insert_errors
            await asyncio.sleep(mins * 60)
        except asyncio.CancelledError:
            break
        except asyncio.TimeoutError:
            msg = f"feed fetch timed out after {_FEED_DEEP_PASS_TIMEOUT_SEC if deep else _FEED_PASS_TIMEOUT_SEC}s"
            print(f"[api-feed/auto] {msg} (retry in 5m)")
            _API_FEED_STATE["last_error"] = msg
            _API_FEED_STATE["last_error_at"] = datetime.now(timezone.utc).replace(tzinfo=None)
            _API_FEED_STATE["consecutive_failures"] += 1
            await asyncio.sleep(300)
        except Exception as exc:
            print(f"[api-feed/auto] error (retry in 5m): {exc}")
            _API_FEED_STATE["last_error"] = str(exc)
            _API_FEED_STATE["last_error_at"] = datetime.now(timezone.utc).replace(tzinfo=None)
            _API_FEED_STATE["consecutive_failures"] += 1
            await asyncio.sleep(300)


# ── Dashboard stats computation ───────────────────────────────────────────────
def _bid_tier(amount: float, currency: str) -> str:
    """
    Classify a bid into a tier. USD-only for now — other currencies fall into
    'other' so we don't lump EUR/INR/etc. into USD bands without FX rates.
    Tiers:
      low: < $500
      mid: $500–$1999
      high: $2000–$4999
      premium: $5000+
    """
    if not amount or (currency or "").upper() != "USD":
        return "other"
    if amount < 500: return "low"
    if amount < 2000: return "mid"
    if amount < 5000: return "high"
    return "premium"


def _time_bucket(minutes: float) -> str:
    if minutes < 15:   return "<15min"
    if minutes < 60:   return "15-60min"
    if minutes < 360:  return "1-6hr"
    if minutes < 1440: return "6-24hr"
    return ">24hr"


def _compute_dashboard_stats():
    """
    Compute aggregated proposal funnel, send-time buckets, bid stats,
    bid-tier × send-time crosstab (reply rate), and weekly trend.
    Called on-demand by the /dashboard-stats endpoint.
    """
    from collections import defaultdict

    POSITIVE_STATUSES = {"replied", "interviewing", "hired"}

    # Everything inside one session — earlier version did `session.query(Job)`
    # after the `with` block had closed, which was a latent bug.
    with Session(engine) as session:
        all_proposals = session.query(Proposal).all()
        job_map = {j.id: j for j in session.query(Job).all()}

        # ── Funnel ────────────────────────────────────────────────────────
        funnel = {}
        for status in ["sent", "viewed", "invited", "replied", "interviewing", "hired",
                       "declined", "ghosted", "expired", "withdrawn"]:
            count = sum(1 for p in all_proposals if p.status == status)
            if count > 0:
                funnel[status] = count

        # ── Send-time buckets ────────────────────────────────────────────
        send_time_buckets = {k: 0 for k in
            ["<15min", "15-60min", "1-6hr", "6-24hr", ">24hr", "no_timestamp"]}

        # Per-proposal enrichment for crosstab / trend
        enriched = []
        for p in all_proposals:
            ts = p.submitted_at
            job = job_map.get(p.job_id)
            captured = job.captured_at if job else None

            bucket = None
            if ts and captured:
                minutes = (ts - captured).total_seconds() / 60
                bucket = _time_bucket(minutes)
                send_time_buckets[bucket] += 1
            elif not ts:
                send_time_buckets["no_timestamp"] += 1
            else:
                send_time_buckets["no_timestamp"] += 1

            amount = None
            if p.bid_amount:
                try: amount = float(p.bid_amount)
                except (ValueError, TypeError): pass
            tier = _bid_tier(amount or 0, p.bid_currency or "")

            enriched.append({
                "status":     p.status,
                "submitted":  ts,
                "bid_amount": amount,
                "bid_currency": p.bid_currency,
                "tier":       tier,
                "bucket":     bucket,
            })

        # ── Bid stats ────────────────────────────────────────────────────
        bid_stats = {}
        for e in enriched:
            if e["bid_amount"] is None or not e["bid_currency"]:
                continue
            cur = e["bid_currency"]
            slot = bid_stats.setdefault(cur, {"count": 0, "total": 0.0, "min": None, "max": None})
            a = e["bid_amount"]
            slot["count"] += 1
            slot["total"] += a
            slot["min"] = a if slot["min"] is None else min(slot["min"], a)
            slot["max"] = a if slot["max"] is None else max(slot["max"], a)
        for cur in bid_stats:
            s = bid_stats[cur]
            s["average"] = (s["total"] / s["count"]) if s["count"] else 0

        # ── Crosstab: bid_tier × send-time bucket → counts + reply rate ──
        # Each cell: { sent, replied, ghosted, reply_rate_pct }
        TIERS = ["low", "mid", "high", "premium", "other"]
        BUCKETS = ["<15min", "15-60min", "1-6hr", "6-24hr", ">24hr"]
        crosstab = {tier: {b: {"total": 0, "replied": 0, "ghosted": 0, "reply_rate_pct": None}
                           for b in BUCKETS} for tier in TIERS}
        for e in enriched:
            if e["bucket"] is None:
                continue
            cell = crosstab[e["tier"]][e["bucket"]]
            cell["total"] += 1
            if e["status"] in POSITIVE_STATUSES:
                cell["replied"] += 1
            elif e["status"] == "ghosted":
                cell["ghosted"] += 1
        for tier in TIERS:
            for b in BUCKETS:
                cell = crosstab[tier][b]
                if cell["total"] >= 3:  # don't compute reply rate on tiny samples
                    cell["reply_rate_pct"] = round(100 * cell["replied"] / cell["total"])

        # ── Trend: by ISO week, count by status ──────────────────────────
        # Use submitted_at when available, else sent_at, so old proposals
        # without submission timestamps still appear in the trend.
        weekly = defaultdict(lambda: {"submitted": 0, "viewed": 0, "replied": 0, "hired": 0, "ghosted": 0})
        for p in all_proposals:
            ref = p.submitted_at or p.sent_at
            if not ref:
                continue
            iso = ref.isocalendar()  # (year, week, weekday)
            week_key = f"{iso[0]}-W{iso[1]:02d}"
            weekly[week_key]["submitted"] += 1
            # "viewed" = client viewed but not yet replied (so we don't double-count
            # by also incrementing for replied/interviewing/hired which imply view)
            if p.status == "viewed":
                weekly[week_key]["viewed"] += 1
            if p.status in POSITIVE_STATUSES:
                weekly[week_key]["replied"] += 1
            if p.status == "hired":
                weekly[week_key]["hired"] += 1
            if p.status == "ghosted":
                weekly[week_key]["ghosted"] += 1
        trend = [{"week": k, **v} for k, v in sorted(weekly.items())]
        # Cap to last 12 weeks for chart readability
        trend = trend[-12:]

        # ── Period-segmented metrics (this/last week & month, all-time) ──────
        # 'invited' is tracked as its OWN metric (not folded into replies) so the
        # period panels and the all-time cards tell the same story.
        _POS = {"replied", "interviewing", "hired"}
        # A proposal that was replied to was still VIEWED — the client read it
        # before answering. Counting only the current status made a reply silently
        # deduct a view: owner, 2026-10-11, proposal 318 flipped viewed -> replied
        # and week 41's VIEWED went 13 -> 12 while REPLIES went 0 -> 1. Each stage
        # now counts everything that REACHED it, which is already how 'positive'
        # works (_POS counts interviewing and hired, not just replied).
        # Deliberately NOT included: 'declined' (the client did read it, but it is
        # excluded from _POS as a negative outcome, so adding it to views only
        # would read oddly) and 'ghosted' (status overwrote any earlier view and
        # no transition history is stored, so it cannot be recovered).
        _REACHED_VIEWED = _POS | {"viewed"}
        now = datetime.now(timezone.utc)

        def _ref(p):
            t = p.submitted_at or p.sent_at
            if t is not None and t.tzinfo is None:
                t = t.replace(tzinfo=timezone.utc)
            return t

        def _event_ts(p):
            """When the client FIRST wrote back — the only thing that counts as
            a reply (owner, 2026-10-16).

            Returns None when we do not know. That is NOT the same as "this
            week": an unknown first reply counts in all-time and in no weekly
            card, because claiming it happened this week is a guess, and the
            guess was wrong in the one case the owner checked (a proposal sent
            in May, read for the first time in October).
            """
            t = p.first_reply_at
            if t is None:
                return None
            if t.tzinfo is None:
                t = t.replace(tzinfo=timezone.utc)
            return t

        def _in(t, start, end):
            if start is None and end is None:
                return True      # all-time: an unknown date is still a reply
            if t is None:
                return False     # a bounded window cannot claim an unknown date
            if start is not None and t < start:
                return False
            if end is not None and t >= end:
                return False
            return True

        def _period(start, end):
            """Metrics for one window. end=None → open-ended.

            Two clocks, deliberately (2026-10-16). Owner looked at week 42 on
            its 5th day and saw "0 REPLIES, 0 HIRED" while his Upwork inbox
            held four answers and a hire. Everything used to be bucketed by
            the proposal's SEND date, so a reply landing on Oct 13 was filed
            under the week the proposal went out — one of them under the week
            of May 11. The current week therefore reads near-zero by
            construction, because replies lag sending by days.

            * SUBMITTED / VIEWED / INVITED stay on the SEND date. These are
              cohort questions ("of what I sent this week, how much landed"),
              and moving VIEWED to the transition stamp would make a past
              week's view count DROP whenever an old proposal replies — the
              exact smearing the owner rejected on 2026-10-11.
            * REPLIES / HIRED count on the client's FIRST message
              (first_reply_at). "We count a reply ONLY the 1st message from a
              NEW client — if someone replied a week ago and the conversation
              continues this week, this shouldn't count as a new reply."
              status_updated_at cannot express that: it holds the LATEST
              transition, so every new message in an old thread re-dated the
              reply. Proposal 318's first reply landed Oct 11 (week 41) and
              its stamp read Oct 14, which moved it into week 42.

            A proposal whose first_reply_at is unknown counts in all-time and
            in NO weekly card. Unknown is not "this week" — guessing put a
            proposal sent in May into week 42.
            """
            subs, viewed_c, invited_c, pos, hired_c = 0, 0, 0, 0, 0
            cohort_pos = 0
            bid_total, bid_count = 0.0, 0
            for p in all_proposals:
                in_event = _in(_event_ts(p), start, end)
                if in_event and p.status in _POS:
                    pos += 1
                if in_event and p.status == "hired":
                    hired_c += 1

                t = _ref(p)
                if not _in(t, start, end):
                    continue
                subs += 1
                if p.status in _POS:
                    cohort_pos += 1
                # 'viewed' = reached viewed or anything beyond it (see above).
                # 'invited' = the durable FLAG, not a status. As a status it lost
                # every race (ranked below 'replied', and promotion never
                # downgrades), so an invited client answering erased the invite:
                # on 2026-10-11 this read 0 across all 324 proposals while an
                # invite sat in the inbox. Orthogonal to the funnel — an invited
                # proposal is also counted in viewed/positive if it got there.
                # 'positive' (replies) = replied/interviewing/hired only.
                if p.status in _REACHED_VIEWED:
                    viewed_c += 1
                if getattr(p, "is_invited", False):
                    invited_c += 1
                if p.bid_amount:
                    try:
                        bid_total += float(p.bid_amount); bid_count += 1
                    except (ValueError, TypeError):
                        pass
            return {
                "submitted": subs,
                "viewed": viewed_c,
                "invited": invited_c,
                "positive": pos,
                # The rate the card shows, so its own two numbers explain it:
                # answers that arrived this week over proposals sent this week.
                # It is a throughput ratio, not a conversion rate — numerator
                # and denominator are different cohorts.
                "reply_rate_pct": round(100 * pos / subs) if subs else None,
                # The conversion rate: of what was SENT in this window, how
                # much has since replied. Stable, comparable across weeks, and
                # the number to judge the letters by — but it reads near-zero
                # for a week still in progress, which is why it is not the one
                # on the card.
                "cohort_positive": cohort_pos,
                "cohort_reply_rate_pct": round(100 * cohort_pos / subs) if subs else None,
                "hired": hired_c,
                "bid_total": round(bid_total),
                "bid_count": bid_count,
                "bid_avg": round(bid_total / bid_count) if bid_count else 0,
            }

        # Calendar-aligned periods: current ISO week / calendar month, plus the
        # immediately-previous one for the delta comparison.
        iso = now.isocalendar()  # (iso_year, iso_week, iso_weekday)
        week_start = (now - timedelta(days=now.weekday())).replace(
            hour=0, minute=0, second=0, microsecond=0)         # Monday 00:00
        prev_week_start = week_start - timedelta(days=7)
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        prev_month_start = (month_start - timedelta(days=1)).replace(
            day=1, hour=0, minute=0, second=0, microsecond=0)

        def _fmt_range(a, b_excl):
            last = b_excl - timedelta(days=1)               # inclusive last day
            if a.month == last.month:
                return f"{a.strftime('%b')} {a.day}–{last.day}"
            return f"{a.strftime('%b')} {a.day} – {last.strftime('%b')} {last.day}"

        def _labeled(metrics, label, rng=None):
            metrics["label"] = label
            if rng:
                metrics["range"] = rng
            return metrics

        prev_iso = prev_week_start.isocalendar()
        periods = {
            "this_week":  _labeled(_period(week_start, None),
                                   f"Week {iso[1]}", _fmt_range(week_start, week_start + timedelta(days=7))),
            "last_week":  _labeled(_period(prev_week_start, week_start),
                                   f"Week {prev_iso[1]}", _fmt_range(prev_week_start, week_start)),
            "this_month": _labeled(_period(month_start, None), month_start.strftime("%B %Y")),
            "last_month": _labeled(_period(prev_month_start, month_start), prev_month_start.strftime("%B %Y")),
            "all_time":   _labeled(_period(None, None), "All time"),
        }

        # ── Bid by outcome (all-time; needs volume) — does bidding higher land? ─
        def _avg_bid_for(statuses):
            amts = []
            for p in all_proposals:
                if p.status in statuses and p.bid_amount:
                    try: amts.append(float(p.bid_amount))
                    except (ValueError, TypeError): pass
            return {"avg": round(sum(amts) / len(amts)) if amts else None, "count": len(amts)}
        bid_by_outcome = {
            "positive": _avg_bid_for(_POS),
            "ghosted":  _avg_bid_for({"ghosted"}),
            "all":      _avg_bid_for({"sent", "viewed", "invited", "replied",
                                      "interviewing", "hired", "ghosted",
                                      "declined", "expired", "withdrawn"}),
        }

    return {
        "funnel": funnel,
        "send_time_buckets": send_time_buckets,
        "bid_stats": bid_stats,
        "crosstab": crosstab,
        "trend": trend,
        "periods": periods,
        "bid_by_outcome": bid_by_outcome,
        "total_proposals": len(all_proposals),
        "computed_at": datetime.now(timezone.utc).isoformat(),
    }


def _serialize(j: Job) -> dict:
    return {
        # ── Core fields ──────────────────────────────────────────────────
        "id": j.id,
        "upwork_job_id": j.upwork_job_id,
        "title": j.title or "Untitled",
        "url": j.url,
        "description_snippet": j.description_snippet,
        "hourly_rate_min": j.hourly_rate_min,
        "hourly_rate_max": j.hourly_rate_max,
        "client_country": j.client_country,
        "client_spend": j.client_spend,
        "posted_date": j.posted_date,
        "category": j.category,
        "keywords": j.keywords,
        "raw_message": j.raw_message,
        "captured_at": j.captured_at.isoformat() if j.captured_at else None,
        # avg_rate holds the client's avg hourly rate paid. Two ingestion paths write
        # it under different columns: the Telegram parser fills `avg_rate` (string),
        # while extension enrichment fills `client_avg_hourly_rate` (float) — API-sourced
        # jobs only ever get the latter. Fall back so downstream consumers (feed card,
        # analyser rate-signal) always see a value regardless of source.
        "avg_rate": j.avg_rate or (
            str(j.client_avg_hourly_rate) if j.client_avg_hourly_rate is not None else None
        ),
        "fixed_budget": j.fixed_budget,
        "source": getattr(j, "source", None) or "bot",
        # 'tracking' / 'gbp' / None: a badge in the feed list (T18). Never hides the row.
        "feed_tag": getattr(j, "feed_tag", None),
        # ── Enrichment: job details ──────────────────────────────────────
        "experience_level": j.experience_level,
        "hours_per_week": j.hours_per_week,
        "duration": j.duration,
        "project_type": j.project_type,
        # ── Enrichment: activity ─────────────────────────────────────────
        "connects_required": j.connects_required,
        "available_connects": j.available_connects,
        "proposals": j.proposals,
        "last_viewed": j.last_viewed,
        "interviewing": j.interviewing,
        "invites_sent": j.invites_sent,
        "unanswered_invites": j.unanswered_invites,
        "bid_high": j.bid_high,
        "bid_average": j.bid_average,
        "bid_low": j.bid_low,
        "geo_restriction": j.geo_restriction,
        "geo_evidence": j.geo_evidence,
        "geo_read_at": (j.geo_read_at.isoformat() + "Z") if j.geo_read_at else None,
        # ── Enrichment: client ───────────────────────────────────────────
        "hire_rate": j.hire_rate,
        "payment_verified": j.payment_verified,
        "phone_verified": j.phone_verified,
        "client_rating_score": j.client_rating_score,
        "client_review_count": j.client_review_count,
        "client_jobs_posted": j.client_jobs_posted,
        "client_jobs_open": j.client_jobs_open,
        "client_hires": j.client_hires,
        "client_active": j.client_active,
        "client_total_spent_detail": j.client_total_spent_detail,
        "client_avg_hourly_rate": j.client_avg_hourly_rate,
        "client_hours_billed": j.client_hours_billed,
        "client_member_since": j.client_member_since,
        "client_company_size": j.client_company_size,
        "client_industry": j.client_industry,
        "client_city": j.client_city,
        "client_reviews": j.client_reviews,
        "screening_questions": j.screening_questions,
        "enriched_at": j.enriched_at.isoformat() if j.enriched_at else None,
        "hidden_at": j.hidden_at.isoformat() if j.hidden_at else None,
        "starred": j.starred_at is not None,
        "starred_at": j.starred_at.isoformat() if j.starred_at else None,
        # When the owner first opened the job in Falcon Scout (POST /jobs/{id}/opened). The catch-up
        # scan skips opened jobs. NULL for every job opened before 2026-12-08: no record existed.
        "opened_at": j.opened_at.isoformat() if getattr(j, "opened_at", None) else None,
        "client_already_hired": j.client_already_hired,
        "description_full": j.description_full,
        "preferred_qualifications": j.preferred_qualifications,
        # Latest analyser verdict cached server-side (POST /jobs/{id}/analysis).
        # Returned as a parsed dict so the frontend doesn't need to JSON.parse.
        "last_analysis": (
            _json_mod.loads(j.last_analysis_json)
            if j.last_analysis_json else None
        ),
        "last_analysis_at": j.last_analysis_at.isoformat() if j.last_analysis_at else None,
        # Job classification cache (POST/GET /jobs/{id}/classification) — display/
        # debugging only. generate() must NOT read classification from this prop;
        # it's stale for the rest of the session (nothing refetches `job` after the
        # fire-and-forget POST) — it uses a session-local ref cache + the GET route.
        "job_classification": (
            _json_mod.loads(j.job_classification_json)
            if j.job_classification_json else None
        ),
        "job_classification_at": j.job_classification_at.isoformat() if j.job_classification_at else None,
        # Boost bid competition captured from the /apply/ page
        "boost_bids": (
            _json_mod.loads(j.boost_bids_json)
            if j.boost_bids_json else None
        ),
        "boost_bids_captured_at": j.boost_bids_captured_at.isoformat() if j.boost_bids_captured_at else None,
        # Client website inspection
        "website_url":          j.website_url,
        "website_summary":      j.website_summary,
        "website_inspected_at": j.website_inspected_at.isoformat() if j.website_inspected_at else None,
        # Ahrefs Site Explorer snapshot
        "ahrefs_domain":      j.ahrefs_domain,
        "ahrefs_summary":     j.ahrefs_summary,
        "ahrefs_data":        (_json_mod.loads(j.ahrefs_data_json) if j.ahrefs_data_json else None),
        "ahrefs_captured_at": j.ahrefs_captured_at.isoformat() if j.ahrefs_captured_at else None,
    }


@app.get("/ai-provider")
def get_ai_provider():
    return {"provider": _get_ai_provider()}

@app.post("/ai-provider")
def set_ai_provider_endpoint(data: dict):
    p = data.get("provider", "api")
    if p not in ("api", "cli"):
        raise HTTPException(status_code=400, detail="provider must be 'api' or 'cli'")
    _set_ai_provider(p)
    return {"provider": p}


@app.get("/ai-provider/bridge-status")
async def get_bridge_status():
    """Is the CLI bridge reachable, and is its claude login currently good? The
    header chip asks THIS instead of fetching the bridge from the browser, so
    the page never needs to know the port (it used to hardcode it) and never
    talks to a local port directly. An unusable CLI_BRIDGE_PORT is reported,
    not hidden -- see _bridge_port(). auth_ok / auth_reason come straight from
    the bridge's own /ping payload (see _ping_cli_bridge); auth_ok is None
    when the bridge is up but running a build too old to report it."""
    try:
        port = _bridge_port()
    except ValueError as exc:
        return {"up": False, "port": None, "error": str(exc)}
    info = await _ping_cli_bridge()
    if not info:
        return {"up": False, "port": port}
    return {"up": True, "port": port, "auth_ok": info.get("authOk"), "auth_reason": info.get("authReason")}


@app.get("/jobs/latest-captured")
def latest_captured():
    """Return the captured_at of the most recently inserted job, ignoring all filters.
    Used by the FeedStatus indicator so search queries don't affect the bot-health signal."""
    with Session(engine) as session:
        job = (
            session.query(Job.captured_at)
            .filter(Job.hidden_at.is_(None))
            .filter(or_(Job.source.is_(None), Job.source != "room"))   # not postings: see list_jobs
            .order_by(Job.captured_at.desc())
            .first()
        )
        if not job or not job.captured_at:
            return {"captured_at": None}
        return {"captured_at": job.captured_at.isoformat()}


@app.get("/focus-test/status")
def focus_test_status():
    """For the header's "Hidden by focus: N" chip: is the SEO/GEO/Google Ads
    focus test currently active, and how many jobs are CURRENTLY hidden by it
    (jobs.hidden_at set AND a feed_drops row with reason LIKE 'focus:%') -- a job
    the owner has since rescued via /unhide no longer counts, even though its
    feed_drops record is kept, exactly as instructed. feed_drops is pruned after
    7 days, so a job hidden more than a week ago and never rescued drops out of
    this count too, same as every other feed_drops-based count in the app."""
    import upwork_api
    import focus_filter
    active = focus_filter.focus_test_active(upwork_api.load_feed_config())
    with Session(engine) as session:
        count = (session.query(Job)
                 .filter(Job.hidden_at.isnot(None))
                 .filter(Job.upwork_job_id.in_(
                     select(FeedDrop.upwork_job_id).where(FeedDrop.reason.like("focus:%"))
                 ))
                 .count())
    return {"active": active, "hidden_count": count}


def _effective_posted_dt(job: Job) -> datetime:
    """Best-effort REAL posting time for feed ordering — prefer the job's
    actual Upwork posted_date (parsed), fall back to captured_at when it's
    missing or unparseable (bot-sourced jobs sometimes store free text like
    "2 days ago" instead of a real timestamp). Everything normalized to naive
    UTC because SQLite/SQLAlchemy round-trips `captured_at` as naive — mixing
    naive and timezone-aware datetimes in one sort raises TypeError.

    Why this exists: the feed was sorted by captured_at (when Falcon Scout
    discovered the row), not posted_date (when Upwork actually published it).
    A batch API pull captures several jobs at once whose real ages differ —
    e.g. one posted 25 minutes ago, another 3 days ago — so captured_at order
    interleaved them out of true recency order. The owner's ask was specific:
    "when I open the feed, I want to see only new job postings on top... the
    sequence of what's being shown" — a display-order problem, not a
    filtering problem (max_posting_age_hours already handles filtering)."""
    raw = job.posted_date
    if raw:
        try:
            s = raw if ("+" in raw or raw.endswith("Z")) else raw + "Z"
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
            if dt.tzinfo is not None:
                dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
            return dt
        except (ValueError, TypeError):
            pass
    return job.captured_at or datetime.min


@app.get("/jobs")
def list_jobs(
    q: Optional[str] = Query(None),
    filter_type: Optional[str] = Query(None),
    source: Optional[str] = Query(None, description="Feed source filter: 'bot' | 'api' | None (all)"),
    focus_hidden: Optional[bool] = Query(None, description="SEO/GEO/Google Ads focus test: only jobs this test hid (feed_drops reason LIKE 'focus:%'), so the 'Hidden by focus' chip can show exactly what IT hid, not every manually-hidden job too."),
    limit: int = Query(200, ge=1, le=2000, description="Max rows to return (most-recent first). Caps feed size so the UI stays responsive."),
):
    with Session(engine) as session:
        stmt = select(Job).order_by(Job.captured_at.desc())

        # A 'room' job is not a posting: the messages sync creates one to file
        # an old conversation's proposal under (_auto_capture_from_room), with
        # captured_at = the day it was FOUND. In the feed they read as fresh
        # jobs - owner, 2026-10-15, "why I see this in the feed": eight threads
        # from March-August, each labelled 1d and REPLIED, hidden by hand one by
        # one. Their proposals stay in the tracker and the dashboard.
        if source != "room":
            stmt = stmt.where(or_(Job.source.is_(None), Job.source != "room"))

        # Feed-source toggle (Bot / API / All). 'bot' includes legacy NULL rows.
        if source == "bot":
            stmt = stmt.where(or_(Job.source == "bot", Job.source.is_(None)))
        elif source == "api":
            stmt = stmt.where(Job.source == "api")

        # Hidden visibility:
        #   filter_type == "hidden"  → only hidden jobs (for the Hidden tab)
        #   anything else            → exclude hidden jobs from the feed
        if filter_type == "hidden" or focus_hidden:
            stmt = stmt.where(Job.hidden_at.isnot(None))
        else:
            stmt = stmt.where(Job.hidden_at.is_(None))

        if focus_hidden:
            stmt = stmt.where(Job.upwork_job_id.in_(
                select(FeedDrop.upwork_job_id).where(FeedDrop.reason.like("focus:%"))
            ))

        if q:
            term = f"%{q}%"
            stmt = stmt.where(
                or_(
                    Job.title.ilike(term),
                    Job.description_snippet.ilike(term),
                    Job.client_country.ilike(term),
                )
            )

        if filter_type:
            if filter_type == "today":
                today = datetime.now(timezone.utc).date()
                stmt = stmt.where(Job.captured_at >= today)
            elif filter_type == "high_budget":
                stmt = stmt.where(Job.hourly_rate_min > 30)
            elif filter_type == "enriched":
                # A job counts as "enriched" if the extension has populated any
                # of these fields. Mirrors the `isEnriched` check in JobList.jsx.
                stmt = stmt.where(
                    or_(
                        Job.enriched_at.isnot(None),
                        Job.connects_required.isnot(None),
                        Job.proposals.isnot(None),
                        Job.hire_rate.isnot(None),
                    )
                )
            elif filter_type == "no_us_only":
                # Exclude jobs where geo_restriction explicitly limits to US freelancers.
                # Jobs with no geo_restriction data are included (unknown = not excluded).
                stmt = stmt.where(
                    or_(
                        Job.geo_restriction.is_(None),
                        ~(
                            Job.geo_restriction.ilike("%United States only%") |
                            Job.geo_restriction.ilike("%US only%") |
                            Job.geo_restriction.ilike("%United States%only%")
                        )
                    )
                )
            elif filter_type == "analysed":
                # Jobs Artem has already run the AI analyser on.
                stmt = stmt.where(Job.last_analysis_at.isnot(None))
            elif filter_type == "starred":
                # Jobs Artem marked (green tick) to come back to later.
                stmt = stmt.where(Job.starred_at.isnot(None))

        stmt = stmt.limit(limit)
        jobs = session.scalars(stmt).all()
        if not jobs:
            return []
        # Candidate pool = most-recently-CAPTURED `limit` rows (SQL, above) —
        # keeps the existing "how many rows enter the feed at all" semantics
        # unchanged. Display ORDER within that pool is by real posting
        # recency instead, so newest actual postings surface first regardless
        # of which order the ingestion pipeline happened to capture them in.
        jobs = sorted(jobs, key=_effective_posted_dt, reverse=True)
        # Batch-fetch proposal status for all returned jobs in one query
        job_ids = [j.id for j in jobs]
        proposal_rows = session.query(Proposal.job_id, Proposal.status).filter(
            Proposal.job_id.in_(job_ids)
        ).all()
        proposal_status_map = {row.job_id: row.status for row in proposal_rows}
        result = []
        for j in jobs:
            d = _serialize(j)
            d["proposal_status"] = proposal_status_map.get(j.id)
            result.append(d)
        return result


# ── Background auto-enrichment queue ──────────────────────────────────────────
# The Chrome extension polls this to find jobs it should silently open in a
# hidden Upwork tab and scrape. Declared BEFORE /jobs/{job_id} so the literal
# path wins over the {job_id:int} converter.
#
# A job is "pending enrich" when ALL of:
#   - not yet enriched by the extension (enriched_at IS NULL)
#   - has a URL to open
#   - not hidden
#   - captured recently (within auto_enrich_max_age_hours)
#   - hasn't exhausted retry attempts (so dead/expired URLs aren't reopened forever)
#   - not currently in a cooldown after a recent attempt
#   - no proposal attached yet (already-applied jobs aren't worth the tab load)
# Gated on feed_config.auto_enrich — returns [] when the user has it off.
_ENRICH_MAX_ATTEMPTS = 3
_ENRICH_COOLDOWN_MIN = 20

@app.get("/jobs/pending-enrich")
def jobs_pending_enrich():
    import upwork_api
    cfg = upwork_api.load_feed_config()
    if not cfg.get("auto_enrich", True):
        return []
    batch = int(cfg.get("auto_enrich_batch") or 2)
    max_age_h = int(cfg.get("auto_enrich_max_age_hours") or 72)

    now = datetime.now(timezone.utc)
    age_cutoff = now - timedelta(hours=max_age_h)
    cooldown_cutoff = now - timedelta(minutes=_ENRICH_COOLDOWN_MIN)

    with Session(engine) as session:
        applied_job_ids = select(Proposal.job_id)
        stmt = (
            select(Job)
            .where(
                # Never read — or read without its client panel ("Member since" is
                # on every client's panel). A hidden tab sometimes never renders
                # that panel; before 2026-09-30 such a job was never read again,
                # so its payment status stayed whatever that one read said.
                or_(Job.enriched_at.is_(None), Job.client_member_since.is_(None)),
                Job.url.isnot(None),
                Job.url != "",
                Job.hidden_at.is_(None),
                Job.captured_at >= age_cutoff,
                Job.enrich_attempts < _ENRICH_MAX_ATTEMPTS,
                or_(
                    Job.last_enrich_attempt_at.is_(None),
                    Job.last_enrich_attempt_at < cooldown_cutoff,
                ),
                Job.id.notin_(applied_job_ids),
            )
            .order_by(Job.captured_at.desc())
            .limit(batch)
        )
        jobs = session.scalars(stmt).all()
        return [
            {
                "id": j.id,
                "url": j.url,
                "upwork_job_id": j.upwork_job_id,
                "title": j.title,
                "attempts": j.enrich_attempts or 0,
            }
            for j in jobs
        ]


@app.get("/jobs/pending-bids")
def jobs_pending_bids():
    """Return enriched jobs whose apply page hasn't been scraped for bid data yet.
    Only returns jobs captured at least 3 hours ago — brand-new jobs have no bids."""
    now = datetime.now(timezone.utc)
    min_age_cutoff  = now - timedelta(hours=3)   # must be old enough for bids to exist
    max_age_cutoff  = now - timedelta(hours=72)  # don't bother with jobs older than 3 days

    with Session(engine) as session:
        stmt = (
            select(Job)
            .where(
                Job.enriched_at.isnot(None),            # main enrichment done
                Job.boost_bids_captured_at.is_(None),   # bids not yet captured
                Job.hidden_at.is_(None),
                Job.upwork_job_id.isnot(None),
                Job.captured_at <= min_age_cutoff,      # old enough for bids to exist
                Job.captured_at >= max_age_cutoff,      # not too stale
            )
            .order_by(Job.captured_at.desc())
            .limit(3)
        )
        jobs = session.scalars(stmt).all()
        return [
            {"id": j.id, "upwork_job_id": j.upwork_job_id, "title": j.title}
            for j in jobs
        ]


@app.post("/jobs/{job_id}/enrich-attempt")
def mark_enrich_attempt(job_id: int):
    """Record that the extension is about to (or just did) open a hidden tab for
    this job. Incremented BEFORE the tab opens so a tab that dies without ever
    POSTing to /enrich still counts against the retry budget."""
    with Session(engine) as session:
        job = session.get(Job, job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        job.enrich_attempts = (job.enrich_attempts or 0) + 1
        job.last_enrich_attempt_at = datetime.now(timezone.utc)
        session.commit()
        return {"ok": True, "job_id": job.id, "attempts": job.enrich_attempts}


@app.get("/jobs/{job_id}")
def get_job(job_id: int):
    with Session(engine) as session:
        job = session.get(Job, job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        out = _serialize(job)
        # Task 25.7: the open job is re-read every few seconds; its "applied" state must arrive with it (as in the list route)
        row = session.query(Proposal.status).filter(Proposal.job_id == job_id).order_by(Proposal.id.desc()).first()
        out["proposal_status"] = row.status if row else None
        return out


@app.get("/jobs/by-upwork-id/{upwork_job_id}")
def get_job_by_upwork_id(upwork_job_id: str):
    """
    Look up a job by its Upwork job ID (the ~01abc… string from the job URL).
    Handles the ~ prefix transparently. Returns 404 if not found.

    Used by the Chrome extension's background.js to resolve an Upwork job ID
    to a database row without fetching all jobs.
    """
    clean = upwork_job_id.lstrip("~").strip()
    with Session(engine) as session:
        job = session.query(Job).filter(
            or_(
                Job.upwork_job_id == clean,
                Job.upwork_job_id == "~" + clean,
            )
        ).first()
        if not job:
            raise HTTPException(status_code=404, detail=f"Job not found: {upwork_job_id}")
        return _serialize(job)


def _archive_snapshot(text: str, kind: str, data: dict, ts: str) -> str | None:
    """
    Keep a permanent copy of every "Share with Claude" press.

    `share-with-claude.md` is OVERWRITTEN on each press, which is right for
    "look at this one now" but destroys the previous snapshot. The rebuild of
    the generator is being driven off a corpus of real letters plus Artem's
    corrections, so each press has to survive the next one.

    Archives to `corrections/<ts>-<kind>-job<id>.md`. Best-effort: an archive
    failure must never break the share itself, which is the interactive path.
    """
    try:
        job = data.get("job") or {}
        jid = job.get("id") or (data.get("proposal") or {}).get("job_id") or "none"
        stamp = re.sub(r"[^0-9T]", "", (ts or "").replace("-", "").split(".")[0])[:15] or "unknown"
        d = ROOT / "corrections"
        d.mkdir(exist_ok=True)
        f = d / f"{stamp}-{kind}-{jid}.md"
        f.write_text(text, encoding="utf-8")
        return str(f)
    except Exception as e:
        print(f"[share] archive failed (share itself unaffected): {e}")
        return None


def _payment_word(v) -> str:
    """A job's payment status in words. None is UNKNOWN — the client panel was
    never read — not "NOT verified" (job 16845, 2026-09-30: an unread panel became
    "payment NOT verified" and the analysis warned of non-payment risk)."""
    if v is None:
        return "status unknown (client panel not read)"
    return "verified" if v else "NOT verified"


@app.post("/share-with-claude")
def share_with_claude(data: dict):
    """
    Dump a snapshot of the current dashboard state to `share-with-claude.md`
    at the repo root. Used by the "Share with Claude" buttons on each tab
    so Claude Code can read live context without the user pasting anything.

    Supported snapshot kinds (data["kind"]):
      - "job"      (default) — selected job + analysis + proposal + both chats
      - "kb"       — selected KB entry (or filtered list) + draft state
      - "outcome"  — selected proposal record + its linked job snapshot
    """
    snap_path = ROOT / "share-with-claude.md"
    kind = (data.get("kind") or "job").lower()
    ts = data.get("snapshot_at") or datetime.now(timezone.utc).isoformat()

    # ── KB snapshot ────────────────────────────────────────────────────
    if kind == "kb":
        entry = data.get("entry") or {}
        draft = data.get("draft") or {}
        filter_type = data.get("filter_type") or "all"
        query = data.get("query") or ""
        list_summary = data.get("list_summary") or {}
        lines = [
            f"# Falcon Scout KB snapshot — {ts}",
            "",
            f"## Current filter / query",
            f"- type filter: **{filter_type}**",
            f"- search query: `{query}`" if query else "- search query: _(none)_",
            f"- entries visible: {list_summary.get('count', '?')}",
            "",
        ]
        if entry and entry.get("id"):
            lines.append(f"## Selected entry — `{entry.get('id')}`")
            lines.append(f"- title: **{entry.get('title')}**")
            lines.append(f"- type: `{entry.get('type')}`  ·  tags: `{entry.get('tags') or '—'}`")
            if entry.get("source_url"):
                lines.append(f"- source: {entry['source_url']}")
            if entry.get("job_id"):
                lines.append(f"- linked job id: {entry['job_id']}")
            lines.append(f"- created: {entry.get('created_at')}  ·  updated: {entry.get('updated_at')}")
            lines.append("")
            lines.append("### Content")
            lines.append(entry.get("content") or "_(empty)_")
            lines.append("")
        if draft and (draft.get("title") or draft.get("content")):
            lines.append("## Current draft in editor (unsaved or being edited)")
            lines.append(f"- title: {draft.get('title') or '_(blank)_'}")
            lines.append(f"- type: `{draft.get('type')}`  ·  tags: `{draft.get('tags') or '—'}`")
            lines.append("")
            lines.append("### Draft content")
            lines.append(draft.get("content") or "_(empty)_")
            lines.append("")
        text = "\n".join(lines)
        snap_path.write_text(text, encoding="utf-8")
        _arch = _archive_snapshot(text, kind, data, ts)
        return {"ok": True, "path": str(snap_path), "archived": _arch, "bytes": len(text.encode("utf-8"))}

    # ── Debug snapshot (build-time helper) ─────────────────────────────
    # Lets Artem ship the live frontend state to Claude Code instead of a
    # screenshot: app/feed state, the visible rows (with computed flags), and
    # captured console errors/warnings.
    if kind == "debug":
        ctx = data.get("context") or {}
        errors = data.get("errors") or []
        rows = data.get("jobs") or []
        note = (data.get("note") or "").strip()
        lines = [
            f"# Falcon Scout DEBUG snapshot — {ts}",
            "",
            "## App state",
            f"- view: `{ctx.get('view')}`",
            f"- filter: `{ctx.get('filter')}`  ·  query: `{ctx.get('query') or ''}`",
            f"- jobs visible: {ctx.get('jobCount')}  ·  selected job id: {ctx.get('selectedId')}",
            "",
        ]
        if note:
            lines += ["## Note from Artem", note, ""]
        if errors:
            lines.append(f"## Console errors / warnings (last {len(errors)})")
            for e in errors[:40]:
                lines.append(f"- {e}")
            lines.append("")
        if rows:
            lines.append(f"## Visible feed rows (first {len(rows)})")
            lines.append("| # | src | title | rate | country | enriched | applicants | verdict |")
            lines.append("|---|---|---|---|---|---|---|---|")
            for i, j in enumerate(rows, 1):
                lines.append(
                    f"| {i} | {j.get('source') or '-'} | {(j.get('title') or '')[:42]} | "
                    f"{j.get('rate') or '-'} | {j.get('country') or '-'} | "
                    f"{'YES' if j.get('enriched') else ''} | {j.get('proposals') or '-'} | "
                    f"{j.get('verdict') or '-'} |"
                )
            lines.append("")
        text = "\n".join(lines)
        snap_path.write_text(text, encoding="utf-8")
        _arch = _archive_snapshot(text, kind, data, ts)
        return {"ok": True, "path": str(snap_path), "archived": _arch, "bytes": len(text.encode("utf-8"))}

    # ── Outcome / saved-proposal snapshot ─────────────────────────────
    if kind == "outcome":
        proposal = data.get("proposal_record") or {}
        job = data.get("job") or {}
        lines = [f"# Falcon Scout Outcome snapshot — {ts}", ""]
        if proposal:
            lines.append(f"## Saved proposal — id `{proposal.get('id')}`")
            lines.append(f"- status: **{proposal.get('status')}**")
            lines.append(f"- sent at: {proposal.get('sent_at')}  ·  status updated: {proposal.get('status_updated_at')}")
            if proposal.get("contract_value"):
                lines.append(f"- contract value: {proposal.get('contract_value')}")
            lines.append("")
            lines.append("### Sent cover-letter text")
            lines.append("```")
            lines.append(proposal.get("sent_text") or "")
            lines.append("```")
            lines.append("")
            if proposal.get("client_reply_text"):
                lines.append("### Client reply")
                lines.append("```")
                lines.append(proposal["client_reply_text"])
                lines.append("```")
                lines.append("")
            if proposal.get("notes"):
                lines.append(f"### Notes")
                lines.append(proposal["notes"])
                lines.append("")
        if job and job.get("id"):
            lines.append(f"## Linked job")
            lines.append(f"- title: **{job.get('title')}**")
            lines.append(f"- url: {job.get('url')}")
            lines.append(f"- rate: ${job.get('hourly_rate_min')}-${job.get('hourly_rate_max')}/hr · country: {job.get('client_country')}")
            lines.append(f"- hire rate: {job.get('hire_rate')}%  ·  already hired: {job.get('client_already_hired')}  ·  proposals: {job.get('proposals')}")
            lines.append("")
            lines.append("### Job description")
            lines.append(job.get("description_full") or job.get("raw_message") or "_(none)_")
            lines.append("")
        text = "\n".join(lines)
        snap_path.write_text(text, encoding="utf-8")
        _arch = _archive_snapshot(text, kind, data, ts)
        return {"ok": True, "path": str(snap_path), "archived": _arch, "bytes": len(text.encode("utf-8"))}

    # ── Default: job snapshot ─────────────────────────────────────────
    job = data.get("job") or {}
    analysis = data.get("analysis")
    proposal = (data.get("proposal") or "").strip()
    pre_enforcer = (data.get("preEnforcerDraft") or "").strip()
    saved = data.get("savedProposal")
    a_chat = data.get("analysisChat") or []
    p_chat = data.get("proposalChat") or []

    lines = []
    lines.append(f"# Falcon Scout snapshot — {ts}")
    lines.append("")

    # ── Job ───────────────────────────────────────────────────────────
    title = job.get("title") or "(untitled)"
    lines.append(f"## Job: {title}")
    lines.append(f"- DB id: `{job.get('id')}`  /  upwork id: `{job.get('upwork_job_id')}`")
    lines.append(f"- URL: {job.get('url')}")
    rate = (
        f"${job.get('hourly_rate_min')}-${job.get('hourly_rate_max')}/hr"
        if job.get("hourly_rate_min") else (job.get("fixed_budget") or "n/a")
    )
    lines.append(f"- Rate: {rate}  ·  Country: {job.get('client_country')}  ·  Geo restriction: {job.get('geo_restriction') or 'none'}")
    lines.append(
        f"- Client: {job.get('client_review_count', 0)} reviews / "
        f"{job.get('client_rating_score', 0)} rating · "
        f"{job.get('hire_rate', '?')}% hire rate · "
        f"spent {job.get('client_total_spent_detail') or 'unknown'} · "
        f"payment {_payment_word(job.get('payment_verified'))}"
    )
    lines.append(
        f"- Activity: {job.get('proposals') or '?'} applicants · "
        f"{job.get('connects_required') or '?'} connects · "
        f"{job.get('interviewing') or 0} interviewing · "
        f"**{job.get('client_already_hired') or 0} already hired** · "
        f"{job.get('invites_sent') or 0} invites sent"
    )
    lines.append("")
    lines.append("### Full description")
    lines.append(job.get("description_full") or job.get("description_snippet") or job.get("raw_message") or "_(no description on file)_")
    lines.append("")

    # ── Analysis ──────────────────────────────────────────────────────
    if analysis:
        lines.append("## AI Analysis")
        lines.append(f"- **Verdict: {analysis.get('verdict')}**  ·  Score: **{analysis.get('score')}/10**")
        lines.append(f"- Summary: {analysis.get('summary')}")
        lines.append("- Reasons:")
        for r in (analysis.get("reasons") or []):
            lines.append(f"  - {r}")
        flags = analysis.get("flags") or []
        if flags:
            lines.append("- Flags:")
            for f in flags:
                lines.append(f"  - ⚠ {f}")
        lines.append("")
    else:
        lines.append("## AI Analysis")
        lines.append("_(no analysis run yet)_")
        lines.append("")

    # ── Analysis chat ─────────────────────────────────────────────────
    if a_chat:
        lines.append("## Analyser chat transcript")
        for m in a_chat:
            role = (m.get("role") or "").upper()
            content = m.get("content") or ""
            if content.startswith("⟳ Reworking"):
                continue
            lines.append(f"**{role}:**")
            lines.append(content)
            lines.append("")

    # ── Cover letter ──────────────────────────────────────────────────
    # Pre-enforcer snapshot renders FIRST so a diff reads naturally top-to-
    # bottom: draft, then the rule-compliance rewrite, then the final text.
    # Only present when the enforcer pass actually ran AND changed something.
    if pre_enforcer:
        lines.append("## Draft BEFORE the rule-compliance rewrite pass")
        lines.append("_(compare against the final draft below to see exactly what the enforcer pass changed — added to trace whether a defect came from the first pass or the rewrite)_")
        lines.append("```")
        lines.append(pre_enforcer)
        lines.append("```")
        lines.append("")
    if proposal:
        lines.append("## Cover letter draft" + (" (after rule-compliance rewrite)" if pre_enforcer else ""))
        lines.append("```")
        lines.append(proposal)
        lines.append("```")
        lines.append("")
        # Checks that fired on this letter. Since the enforcer was deleted
        # (2026-09-02) these are REPORTED rather than auto-rewritten, so the
        # snapshot has to carry them or the signal is lost between Artem's
        # screen and the review.
        flags = data.get("ruleFlags") or []
        if flags:
            lines.append(f"### Rule checks that fired ({len(flags)}) — reported, not auto-rewritten")
            for f in flags:
                lines.append(f"- `{f}`")
            lines.append("")

    if saved:
        lines.append("### Saved proposal (Outcomes record)")
        lines.append(f"- Status: **{saved.get('status')}**")
        lines.append(f"- Sent at: {saved.get('sent_at')}")
        if saved.get("client_reply_text"):
            lines.append(f"- Client reply:")
            lines.append("```")
            lines.append(saved["client_reply_text"])
            lines.append("```")
        if saved.get("notes"):
            lines.append(f"- Notes: {saved['notes']}")
        lines.append("")

    if p_chat:
        lines.append("## Cover-letter chat transcript")
        for m in p_chat:
            role = (m.get("role") or "").upper()
            content = m.get("content") or ""
            if content.startswith("⟳ Reworking"):
                continue
            lines.append(f"**{role}:**")
            lines.append(content)
            lines.append("")
            # The paste-ready answers to the client's questions live on the message
            # as `answers` ({q, text}), not in `content`. Until 2026-11-02 the
            # snapshot dropped them, so "tell me if you like the answers" could not
            # be done from the shared file.
            for a in (m.get("answers") or []):
                if isinstance(a, dict) and a.get("text"):
                    lines.append(f"**ANSWER - {a.get('q') or 'question'}:**")
                    lines.append(a["text"])
                    lines.append("")

    text = "\n".join(lines)
    snap_path.write_text(text, encoding="utf-8")
    _arch = _archive_snapshot(text, kind, data, ts)
    return {"ok": True, "path": str(snap_path), "archived": _arch, "bytes": len(text.encode("utf-8"))}


@app.post("/jobs/{job_id}/hide")
def hide_job(job_id: int):
    """Mark a job as hidden so it disappears from the default feed."""
    with Session(engine) as session:
        job = session.get(Job, job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        job.hidden_at = datetime.now(timezone.utc)
        session.commit()
        session.refresh(job)
        return _serialize(job)


@app.post("/jobs/{job_id}/unhide")
def unhide_job(job_id: int):
    """Restore a previously hidden job to the default feed."""
    with Session(engine) as session:
        job = session.get(Job, job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        job.hidden_at = None
        session.commit()
        session.refresh(job)
        return _serialize(job)


@app.post("/jobs/{job_id}/star")
def star_job(job_id: int):
    """Mark/star a job (green tick) so Artem can come back to it via the Starred filter."""
    with Session(engine) as session:
        job = session.get(Job, job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        job.starred_at = datetime.now(timezone.utc)
        session.commit()
        session.refresh(job)
        return _serialize(job)


@app.post("/jobs/{job_id}/unstar")
def unstar_job(job_id: int):
    """Remove the mark/star from a job."""
    with Session(engine) as session:
        job = session.get(Job, job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        job.starred_at = None
        session.commit()
        session.refresh(job)
        return _serialize(job)


@app.post("/jobs/{job_id}/opened")
def mark_job_opened(job_id: int):
    """The owner opened this job in Falcon Scout (a click in the feed, a notification, a catch-up result).
    Keeps the FIRST open time; a later open changes nothing. Read by the catch-up scan (Task 12), which
    skips jobs the owner has already looked at."""
    with Session(engine) as session:
        job = session.get(Job, job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        if job.opened_at is None:
            job.opened_at = datetime.now(timezone.utc)
            session.commit()
        return {"ok": True, "opened_at": job.opened_at.isoformat()}


@app.post("/jobs/{job_id}/analysis")
def save_job_analysis(job_id: int, data: dict):
    """
    Upsert the most recent analyser result for a job.
    Called fire-and-forget by the frontend after each analyse / analysis_rescan
    call so that proposal-save can snapshot the contemporaneous verdict even
    when the user saves via a path that doesn't go through the React analyser
    column (e.g. auto-submit capture).

    Body: { verdict, score, summary, reasons, flags, model, ran_at }
    """
    with Session(engine) as session:
        job = session.get(Job, job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        job.last_analysis_json = _json_mod.dumps(data, ensure_ascii=False)
        job.last_analysis_at = datetime.now(timezone.utc)
        session.commit()
    return {"ok": True}


@app.get("/jobs/{job_id}/analysis")
def get_job_analysis(job_id: int):
    """
    The latest stored analyser result for a job: {"analysis": {...} | null, "at": iso | null}.
    The letter generator reads it ONLY to pick out "ANALYSER NOTES" hints (see
    frontend/src/lib/analyserHints.js). It never gates a letter: Artem decides what to apply
    to (owner rule 2026-11-12). Before that date this route did not exist (405), which is
    why the generator never saw an analysis.
    """
    with Session(engine) as session:
        job = session.get(Job, job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        try:
            analysis = _json_mod.loads(job.last_analysis_json) if job.last_analysis_json else None
        except ValueError:
            analysis = None
        at = job.last_analysis_at.isoformat() if job.last_analysis_at else None
    return {"analysis": analysis, "at": at}


@app.post("/jobs/{job_id}/classification")
def save_job_classification(job_id: int, data: dict):
    """
    Upsert the cached job-shape classification (pilot, 2026-08-26 — see
    WORKLOG.md). Called by generate() after a fresh classification call, so
    later regenerations of the same job reuse it instead of re-classifying.

    Body: { asks_for_rate: bool, is_audit_request: bool, model: str }
    """
    with Session(engine) as session:
        job = session.get(Job, job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        job.job_classification_json = _json_mod.dumps(data, ensure_ascii=False)
        job.job_classification_at = datetime.now(timezone.utc)
        session.commit()
    return {"ok": True}


@app.get("/jobs/{job_id}/classification")
def get_job_classification(job_id: int):
    """
    Read back the cached classification. Unlike GET /jobs/{id}/analysis (which
    does not exist — a confirmed, separate bug, not fixed here, see WORKLOG.md),
    this route is deliberately provided so generate()'s cache-hit check actually
    works instead of silently 405ing.
    """
    with Session(engine) as session:
        job = session.get(Job, job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        if not job.job_classification_json:
            return {"classification": None, "classified_at": None}
        return {
            "classification": _json_mod.loads(job.job_classification_json),
            "classified_at": job.job_classification_at.isoformat() if job.job_classification_at else None,
        }


@app.post("/enrich")
def enrich_job(data: dict):
    """Receive enrichment data from the Chrome extension and update the matching job."""
    job_id_raw = data.get("job_id", "")
    url_raw = data.get("url", "")

    if not job_id_raw and not url_raw:
        raise HTTPException(status_code=400, detail="job_id or url required")

    # Normalize: strip ~ prefix
    job_id_clean = str(job_id_raw).lstrip("~").strip() if job_id_raw else ""

    with Session(engine) as session:
        job = None

        # 1. Try exact upwork_job_id match (with and without ~)
        if job_id_clean:
            job = session.query(Job).filter(
                or_(
                    Job.upwork_job_id == job_id_clean,
                    Job.upwork_job_id == "~" + job_id_clean,
                )
            ).first()

        # 2. Try URL substring match using the job id
        if not job and job_id_clean:
            all_jobs = session.query(Job).filter(Job.url.isnot(None)).all()
            for j in all_jobs:
                if j.url and job_id_clean in j.url:
                    job = j
                    break

        # 3. Try full URL match
        if not job and url_raw:
            all_jobs = session.query(Job).filter(Job.url.isnot(None)).all()
            for j in all_jobs:
                if j.url and (j.url.rstrip('/') == url_raw.rstrip('/') or
                              j.url.split('?')[0] == url_raw.split('?')[0]):
                    job = j
                    break

        # 4. Title match (bot stopped sending URLs - match against recent jobs).
        # T21 (audit 2026-10-29): this used to attach a page to ANY of the 100 newest jobs
        # that shared 3 words with its title, then write the page's data and job id onto
        # that other job ("Google Ads Specialist for X" onto "Google Ads Specialist for Y"):
        # the likely source of stamps on unrelated jobs and of job ids on room rows. Now:
        #  - a candidate that already has a DIFFERENT upwork job id is never the match;
        #  - when the page supplied its own job id (and no row has it), only an EXACT title
        #    match is allowed (the room-row case: same title, no id yet); the loose
        #    word-overlap match is kept only for pages that carried no id at all.
        page_title = data.get("page_title", "")
        if not job and page_title:
            recent = session.query(Job).order_by(Job.captured_at.desc()).limit(100).all()
            pt_lower = page_title.lower().strip()
            _other_id = lambda j: bool(job_id_clean and j.upwork_job_id and str(j.upwork_job_id).lstrip("~") != job_id_clean)
            for j in recent:
                if j.title and j.title.lower().strip() == pt_lower and not _other_id(j):
                    job = j
                    break
            if not job and not job_id_clean:
                pt_words = set(pt_lower.split())
                for j in recent:
                    if j.title and not _other_id(j):
                        jt_words = set(j.title.lower().split())
                        if len(pt_words & jt_words) >= min(3, len(pt_words)):
                            job = j
                            break

        if not job:
            # Job not in DB yet (browsed directly, not via Telegram bot) — create it
            page_title_for_create = page_title or (url_raw.split('/')[-1] if url_raw else "Unknown Job")
            job = Job(
                title=page_title_for_create,
                upwork_job_id=job_id_clean or None,
                url=url_raw.split('?')[0] if url_raw else None,
                raw_message=f"[enriched by extension] {page_title_for_create}",
                captured_at=datetime.now(timezone.utc),
                source="extension",
            )
            session.add(job)
            session.flush()  # assign ID before updating fields below

        # Backfill URL and job_id from extension (bot stopped sending these)
        if url_raw and not job.url:
            job.url = url_raw.split('?')[0]
        if job_id_clean and not job.upwork_job_id:
            job.upwork_job_id = job_id_clean

        # Update all enrichment fields that were provided
        fields = [
            "experience_level", "hours_per_week", "duration", "project_type",
            "connects_required", "available_connects", "proposals",
            "last_viewed", "interviewing", "invites_sent", "unanswered_invites",
            "bid_high", "bid_average", "bid_low",
            "hire_rate", "payment_verified", "phone_verified",
            "client_rating_score", "client_review_count",
            "client_jobs_posted", "client_jobs_open",
            "client_hires", "client_active",
            "client_total_spent_detail", "client_avg_hourly_rate",
            "client_hours_billed", "client_member_since",
            "client_company_size", "client_industry", "client_city",
            "client_reviews", "screening_questions",
            "client_already_hired", "description_full", "preferred_qualifications",
        ]

        for field in fields:
            if field in data and data[field] is not None:
                setattr(job, field, data[field])

        # geo_restriction (audit T20): only a value the known-value rule accepts is
        # stored (api/geo_restriction.py), with the text it came from and when. An older
        # extension that still sends "Skills and Expertise" or the next line of the
        # description is refused here, not stored. null = the page did not say: keep what
        # we have (a stale value then ages out of the analyser's 24 h evidence window).
        if data.get("geo_restriction") is not None:
            _geo = normalize_geo_value(data["geo_restriction"])
            if _geo:
                job.geo_restriction = _geo
                job.geo_evidence = (str(data.get("geo_evidence") or "").strip()[:300] or None)
                job.geo_read_at = datetime.now(timezone.utc).replace(tzinfo=None)
            else:
                print(f"[enrich] refused geo_restriction {str(data['geo_restriction'])[:60]!r} for job {job.id}: not a known value")

        job.enriched_at = datetime.now(timezone.utc)
        session.commit()

        return {
            "ok":         True,
            "job_id":     job.id,
            "title":      job.title,
            "proposals":  job.proposals,
            "hire_rate":  job.hire_rate,
            "avg_rate":   job.avg_rate,
            "enriched_at": job.enriched_at.isoformat() if job.enriched_at else None,
        }


@app.post("/jobs/{job_id_raw}/boost-bids")
def save_boost_bids(job_id_raw: str, data: dict):
    """Save boost bid competition data scraped from the Upwork apply page."""
    job_id_clean = str(job_id_raw).lstrip("~").strip()
    bids = data.get("bids", [])
    scraped_at_raw = data.get("scraped_at")

    with Session(engine) as session:
        job = session.query(Job).filter(
            or_(
                Job.upwork_job_id == job_id_clean,
                Job.upwork_job_id == "~" + job_id_clean,
            )
        ).first()

        if not job:
            raise HTTPException(status_code=404, detail=f"Job not found: ~{job_id_clean}")

        job.boost_bids_json = _json_mod.dumps(bids, ensure_ascii=False)
        try:
            job.boost_bids_captured_at = (
                datetime.fromisoformat(scraped_at_raw)
                if scraped_at_raw else datetime.now(timezone.utc)
            )
        except (ValueError, TypeError):
            job.boost_bids_captured_at = datetime.now(timezone.utc)
        session.commit()

        top_bid = bids[0]["connects"] if bids else None
        return {
            "ok": True,
            "job_id": job.id,
            "bids_count": len(bids),
            "top_bid_connects": top_bid,
        }


@app.post("/jobs/{job_id_raw}/website-inspect")
def save_website_inspect(job_id_raw: str, data: dict):
    """Save client website scrape (title, headings, body excerpt) from the extension."""
    job_id_clean = str(job_id_raw).lstrip("~").strip()
    url         = data.get("url", "")
    summary     = data.get("summary", "")
    scraped_at_raw = data.get("scraped_at")

    # Confirmed real (2026-08-27, Scilumen.com): the scrape itself succeeded
    # (background.js logged "scraped ... len: 674"), but this save landed
    # while background auto-enrichment held a concurrent write open, and
    # SQLite's default rollback-journal mode raised OperationalError
    # ("database is locked") once contention outlasted the busy timeout. That
    # was an UNHANDLED exception, so Starlette's default 500 handler returned
    # PLAIN TEXT "Internal Server Error" -- not JSON -- which broke the
    # extension's response.json() with a SyntaxError, so it never reached the
    # notifyCockpit() call and the dashboard just sat out its own 60s
    # timeout ("Website scrape timed out"), even though the save had already
    # half-succeeded server-side up to the point of the error. db.py's
    # init_db now enables WAL mode + a longer busy_timeout to make this class
    # of error rare; this catch is the second half -- even if contention ever
    # outlasts that, the extension gets a real JSON error back instead of an
    # unparseable plain-text body, so at minimum the failure is visible and
    # doesn't masquerade as a JS-level parsing bug.
    try:
        with Session(engine) as session:
            job = session.query(Job).filter(
                or_(
                    Job.upwork_job_id == job_id_clean,
                    Job.upwork_job_id == "~" + job_id_clean,
                    # len guard: Upwork's OWN job ids (e.g. "022092808417625007967", 21
                    # digits) are ALSO all-digit strings, and this route is called with
                    # THAT value far more often than with our own short internal row id
                    # -- job_id: job.upwork_job_id || String(job.id) on the frontend
                    # prefers upwork_job_id whenever it exists. Blindly int()-converting
                    # any all-digit string overflows SQLite's native 64-bit INTEGER
                    # (max ~9.2e18, 19 digits) for every one of those real ids, raising
                    # an unhandled OverflowError -- confirmed real, job 13394's website
                    # inspect: the scrape succeeded, this crashed the save with a plain-
                    # text 500 the extension couldn't parse as JSON, so it silently never
                    # learned the save had happened. The Job.upwork_job_id == job_id_clean
                    # condition above already matches these correctly on its own; this
                    # int-id branch only needs to fire for OUR short ids, so skip it
                    # entirely once the string is too long to be one.
                    Job.id == (int(job_id_clean) if job_id_clean.isdigit() and len(job_id_clean) <= 18 else -1),
                )
            ).first()
            if not job:
                raise HTTPException(status_code=404, detail=f"Job not found: {job_id_raw}")

            job.website_url     = url
            job.website_summary = summary
            try:
                job.website_inspected_at = (
                    datetime.fromisoformat(scraped_at_raw)
                    if scraped_at_raw else datetime.now(timezone.utc)
                )
            except (ValueError, TypeError):
                job.website_inspected_at = datetime.now(timezone.utc)
            session.commit()
            return {"ok": True, "job_id": job.id, "url": url}
    except OperationalError as e:
        raise HTTPException(status_code=503, detail=f"Database busy, try again: {e}")


@app.post("/jobs/{job_id_raw}/ahrefs")
def save_ahrefs_data(job_id_raw: str, data: dict):
    """Save Ahrefs Site Explorer snapshot scraped via the extension."""
    job_id_clean = str(job_id_raw).lstrip("~").strip()
    domain      = data.get("domain", "")
    summary     = data.get("summary", "")
    raw         = data.get("raw") or {}
    scraped_at_raw = data.get("scraped_at")

    with Session(engine) as session:
        job = session.query(Job).filter(
            or_(
                Job.upwork_job_id == job_id_clean,
                Job.upwork_job_id == "~" + job_id_clean,
                # Same overflow guard as save_website_inspect above -- Upwork's own
                # job ids are also all-digit and routinely exceed SQLite's native
                # 64-bit INTEGER range, which int()-converting them unconditionally
                # would overflow.
                Job.id == (int(job_id_clean) if job_id_clean.isdigit() and len(job_id_clean) <= 18 else -1),
            )
        ).first()

        if not job:
            raise HTTPException(status_code=404, detail=f"Job not found: {job_id_raw}")

        job.ahrefs_domain    = domain
        job.ahrefs_summary   = summary
        job.ahrefs_data_json = _json_mod.dumps(raw, ensure_ascii=False)
        try:
            job.ahrefs_captured_at = (
                datetime.fromisoformat(scraped_at_raw)
                if scraped_at_raw else datetime.now(timezone.utc)
            )
        except (ValueError, TypeError):
            job.ahrefs_captured_at = datetime.now(timezone.utc)
        session.commit()

        return {
            "ok":      True,
            "job_id":  job.id,
            "domain":  domain,
            "summary": summary,
        }


# ── Knowledge Base ────────────────────────────────────────────────────────────
# See DESIGN.md sections 5, 8 (Phase 2), 12 for design rationale.

KB_VALID_TYPES = {
    "manual", "scraped", "sent_proposal", "client_reply",
    "chat_transcript", "rule", "note", "case_study", "blog_post",
}


def _serialize_kb(e: KBEntry) -> dict:
    # Rules are always-on directives, so they're implicitly Core. Surface that
    # in the API response so the UI shows the ★ CORE badge on every rule and
    # the count includes them without needing to set the flag manually.
    effective_core = bool(e.is_core) or e.type == "rule"
    return {
        "id": e.id,
        "type": e.type,
        "title": e.title,
        "content": e.content,
        "tags": e.tags,
        "source_url": e.source_url,
        "job_id": e.job_id,
        "is_core": effective_core,
        "created_at": e.created_at.isoformat() if e.created_at else None,
        "updated_at": e.updated_at.isoformat() if e.updated_at else None,
    }


@app.get("/kb")
def list_kb_entries(
    q: Optional[str] = Query(None, description="Free-text search across title/content/tags"),
    type: Optional[str] = Query(None, description="Filter by entry type"),
    tag: Optional[str] = Query(None, description="Filter by single tag (CSV-substring match)"),
    job_id: Optional[int] = Query(None, description="Restrict to a specific job"),
    is_core: Optional[bool] = Query(None, description="If true, only Core entries; if false, only non-Core"),
    limit: Optional[int] = Query(None, description="Max entries to return (most recently updated first)"),
):
    with Session(engine) as session:
        stmt = select(KBEntry).order_by(KBEntry.updated_at.desc())
        if type:
            stmt = stmt.where(KBEntry.type == type)
        if tag:
            stmt = stmt.where(KBEntry.tags.ilike(f"%{tag}%"))
        if job_id is not None:
            stmt = stmt.where(KBEntry.job_id == job_id)
        if is_core is not None:
            if is_core:
                # Rules count as Core implicitly (they're directives), so the
                # filter is "is_core=true OR type='rule'".
                stmt = stmt.where(or_(KBEntry.is_core == True, KBEntry.type == "rule"))  # noqa: E712
            else:
                stmt = stmt.where(KBEntry.is_core == False, KBEntry.type != "rule")  # noqa: E712
        if q:
            term = f"%{q}%"
            stmt = stmt.where(
                or_(
                    KBEntry.title.ilike(term),
                    KBEntry.content.ilike(term),
                    KBEntry.tags.ilike(term),
                )
            )
        if limit and limit > 0:
            stmt = stmt.limit(limit)
        return [_serialize_kb(e) for e in session.scalars(stmt).all()]


@app.get("/kb/bundle")
def kb_bundle(
    type: Optional[str] = Query(None, description="Optional: only include this type"),
    tag: Optional[str] = Query(None, description="Optional: only include entries with this tag"),
):
    """
    Returns the concatenated KB as a single markdown blob ready to inject
    into a Claude system prompt. Lightweight (no body parsing on the client).
    """
    with Session(engine) as session:
        stmt = select(KBEntry).order_by(KBEntry.type, KBEntry.title)
        if type:
            stmt = stmt.where(KBEntry.type == type)
        if tag:
            stmt = stmt.where(KBEntry.tags.ilike(f"%{tag}%"))
        entries = list(session.scalars(stmt).all())

    if not entries:
        return {"bundle": "", "entry_count": 0}

    parts = ["# Knowledge Base"]
    for e in entries:
        header_bits = [f"## {e.title}"]
        meta_bits = [f"type: {e.type}"]
        if e.tags:
            meta_bits.append(f"tags: {e.tags}")
        if e.source_url:
            meta_bits.append(f"source: {e.source_url}")
        parts.append("\n".join(header_bits))
        parts.append("_" + " | ".join(meta_bits) + "_\n")
        parts.append((e.content or "").strip())
        parts.append("")  # blank line between entries

    return {"bundle": "\n".join(parts), "entry_count": len(entries)}


@app.get("/kb/{entry_id}")
def get_kb_entry(entry_id: int):
    with Session(engine) as session:
        e = session.get(KBEntry, entry_id)
        if not e:
            raise HTTPException(status_code=404, detail="KB entry not found")
        return _serialize_kb(e)


@app.post("/kb/parse-file")
async def parse_kb_file(file: UploadFile = File(...)):
    """Extract plain text from an uploaded file (.txt, .md, .docx, .csv, .json, .pdf)."""
    name = file.filename or ""
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    raw = await file.read()
    if ext == "docx":
        try:
            import io
            from docx import Document
            doc = Document(io.BytesIO(raw))
            text = "\n".join(p.text for p in doc.paragraphs if p.text.strip())
        except Exception as exc:
            raise HTTPException(status_code=422, detail=f"Could not parse .docx: {exc}")
    elif ext == "pdf" and _get_ai_provider() == "cli":
        # CLI mode: no native document API available, so extract locally
        # (PyMuPDF) instead of calling Claude at all. Covers text-based PDFs
        # (the common case for KB uploads — briefs, case studies, specs).
        try:
            text = _extract_pdf_text_local(raw)
        except Exception as exc:
            raise HTTPException(status_code=422, detail=f"Could not parse PDF: {exc}")
        if not text.strip():
            raise HTTPException(
                status_code=422,
                detail="This PDF appears to be scanned/image-only — CLI mode can't extract text from it "
                       "(that needs Vision/API mode). Switch to API mode for this file, or paste the text manually.",
            )
    elif ext == "pdf":
        # Use Claude's native PDF document API — works for both text-based and image-based PDFs
        api_key = (os.getenv("ANTHROPIC_API_KEY") or "").strip()
        if not api_key:
            raise HTTPException(status_code=500, detail="ANTHROPIC_API_KEY not set in .env")
        import base64, httpx as _httpx
        pdf_b64 = base64.standard_b64encode(raw).decode()
        try:
            async with _httpx.AsyncClient(timeout=90.0) as client:
                resp = await client.post(
                    "https://api.anthropic.com/v1/messages",
                    headers={
                        "x-api-key": api_key,
                        "anthropic-version": "2023-06-01",
                        "anthropic-beta": "pdfs-2024-09-25",
                        "content-type": "application/json",
                    },
                    json={
                        "model": SONNET_MODEL,
                        "max_tokens": 8096,
                        "messages": [{
                            "role": "user",
                            "content": [
                                {
                                    "type": "document",
                                    "source": {
                                        "type": "base64",
                                        "media_type": "application/pdf",
                                        "data": pdf_b64,
                                    },
                                },
                                {
                                    "type": "text",
                                    "text": (
                                        "Extract ALL text content from this PDF exactly as it appears. "
                                        "Preserve headings, bullet points, tables, and structure using markdown formatting. "
                                        "Do not summarise — output the full content verbatim. "
                                        "If the PDF contains images or screenshots with text, transcribe that text too."
                                    ),
                                },
                            ],
                        }],
                    },
                )
        except _httpx.TimeoutException:
            raise HTTPException(status_code=504, detail="PDF extraction timed out (90s). Try a smaller or text-based PDF.")
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Claude PDF extraction failed: {exc}")
        if not resp.is_success:
            raise HTTPException(status_code=502, detail=f"Claude API error {resp.status_code}: {resp.text[:300]}")
        result = resp.json()
        _record_usage("pdf_parse", SONNET_MODEL, result)
        text = "".join(b.get("text", "") for b in result.get("content", []) if b.get("type") == "text")
        if not text.strip():
            raise HTTPException(status_code=422, detail="Claude could not extract text from this PDF")
    else:
        try:
            text = raw.decode("utf-8", errors="replace")
        except Exception as exc:
            raise HTTPException(status_code=422, detail=f"Could not read file: {exc}")
    return {"text": text, "filename": name}


def _parse_md_texts(texts_iter, existing_urls: set):
    """
    Parse an iterable of (name, text) pairs from the IT Force WP export format.
    Returns (entries_to_add, skipped_count, errors_list).
    Mutates existing_urls in place so duplicates within the batch are also caught.
    """
    to_add = []
    skipped = 0
    errors = []

    for name, text in texts_iter:
        try:
            lines = text.split("\n")
            first = lines[0].strip() if lines else ""

            if "[CASE]" in first:
                entry_type = "case_study"
                raw_title = first.replace("# [CASE]", "").strip()
            elif "[BLOG]" in first:
                entry_type = "blog_post"
                raw_title = first.replace("# [BLOG]", "").strip()
            elif "[PAGE]" in first:
                entry_type = "blog_post"
                raw_title = first.replace("# [PAGE]", "").strip()
            else:
                entry_type = "blog_post"
                raw_title = first.lstrip("# ").strip() or name

            source_url = None
            category   = None
            for line in lines[1:30]:
                if line.startswith("- **URL:**"):
                    source_url = line.split("**URL:**", 1)[-1].strip()
                elif line.startswith("- **Категорія") or line.startswith("- **Category"):
                    category = line.split(":**", 1)[-1].strip()

            if source_url and source_url in existing_urls:
                skipped += 1
                continue

            type_label = "Case Study" if entry_type == "case_study" else "Blog"
            title = f"[{type_label}] {raw_title}"[:200]

            tags_parts = ["auto_imported"]
            if category:
                tags_parts.append(category[:80])

            to_add.append(KBEntry(
                type=entry_type,
                title=title,
                content=text.strip(),
                source_url=source_url,
                tags=", ".join(tags_parts),
            ))
            if source_url:
                existing_urls.add(source_url)

        except Exception as exc:
            errors.append({"file": name, "error": str(exc)})

    return to_add, skipped, errors


def _run_bulk_import(texts_iter):
    """Shared DB write for bulk import. texts_iter yields (name, text) tuples."""
    with Session(engine) as session:
        existing_urls = set(
            row[0] for row in session.execute(
                select(KBEntry.source_url).where(KBEntry.source_url.isnot(None))
            ).all()
        )
        to_add, skipped, errors = _parse_md_texts(texts_iter, existing_urls)
        for e in to_add:
            session.add(e)
        session.commit()
    return {"created": len(to_add), "skipped": skipped, "errors": errors[:20]}


@app.post("/kb/bulk-import-zip")
async def bulk_import_zip(file: UploadFile = File(...)):
    """Import a zip of .md files from the IT Force WP export."""
    import zipfile as _zip
    import io as _io

    raw = await file.read()
    try:
        zf = _zip.ZipFile(_io.BytesIO(raw))
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Not a valid zip: {exc}")

    md_names = [n for n in zf.namelist() if n.endswith(".md")]
    if not md_names:
        raise HTTPException(status_code=422, detail="No .md files found in zip")

    def _iter():
        for n in md_names:
            yield n, zf.read(n).decode("utf-8", errors="replace")

    result = _run_bulk_import(_iter())
    result["total_files"] = len(md_names)
    return result


@app.post("/kb/bulk-import-folder")
async def bulk_import_folder(data: dict):
    """
    Import all .md files from a local folder path (recursive).
    Body: { "path": "D:/path/to/dataset-wp/uk" }
    Safe to call multiple times — deduplicates by source_url.
    """
    import glob as _glob

    folder = (data.get("path") or "").strip()
    if not folder:
        raise HTTPException(status_code=400, detail="path is required")

    folder_path = Path(folder)
    if not folder_path.exists() or not folder_path.is_dir():
        raise HTTPException(status_code=404, detail=f"Folder not found: {folder}")

    md_files = list(folder_path.rglob("*.md"))
    if not md_files:
        raise HTTPException(status_code=422, detail="No .md files found in folder")

    def _iter():
        for p in md_files:
            yield p.name, p.read_text(encoding="utf-8", errors="replace")

    result = _run_bulk_import(_iter())
    result["total_files"] = len(md_files)
    return result


@app.post("/kb")
def create_kb_entry(data: dict):
    title = (data.get("title") or "").strip()
    content = (data.get("content") or "").strip()
    if not title or not content:
        raise HTTPException(status_code=400, detail="title and content are required")

    entry_type = (data.get("type") or "manual").strip()
    if entry_type not in KB_VALID_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"type must be one of {sorted(KB_VALID_TYPES)}",
        )

    with Session(engine) as session:
        e = KBEntry(
            type=entry_type,
            title=title,
            content=content,
            tags=(data.get("tags") or None),
            source_url=(data.get("source_url") or None),
            job_id=data.get("job_id"),
            is_core=bool(data.get("is_core")),
        )
        session.add(e)
        session.commit()
        session.refresh(e)
        return _serialize_kb(e)


@app.put("/kb/{entry_id}")
def update_kb_entry(entry_id: int, data: dict):
    with Session(engine) as session:
        e = session.get(KBEntry, entry_id)
        if not e:
            raise HTTPException(status_code=404, detail="KB entry not found")

        if "type" in data:
            new_type = (data["type"] or "manual").strip()
            if new_type not in KB_VALID_TYPES:
                raise HTTPException(
                    status_code=400,
                    detail=f"type must be one of {sorted(KB_VALID_TYPES)}",
                )
            e.type = new_type
        if "title" in data:
            new_title = (data["title"] or "").strip()
            if not new_title:
                raise HTTPException(status_code=400, detail="title cannot be empty")
            e.title = new_title
        if "content" in data:
            new_content = (data["content"] or "").strip()
            if not new_content:
                raise HTTPException(status_code=400, detail="content cannot be empty")
            e.content = new_content
        if "tags" in data:
            e.tags = (data["tags"] or None)
        if "source_url" in data:
            e.source_url = (data["source_url"] or None)
        if "job_id" in data:
            e.job_id = data["job_id"]
        if "is_core" in data:
            e.is_core = bool(data["is_core"])

        session.commit()
        session.refresh(e)
        return _serialize_kb(e)


@app.post("/kb/shrink")
async def shrink_kb_entry(data: dict):
    """
    Compress a KB entry's content with Claude while preserving every fact that
    matters for downstream analysis / proposal generation / chat grounding.

    Body:
      - content (str, required) — text to shrink
      - title   (str, optional) — for context only
      - type    (str, optional) — entry type, shapes the compression style
      - target_chars (int, optional, default 1500) — soft target for output size

    Returns: { content, original_chars, shrunk_chars, ratio }
    Does NOT persist — the frontend previews the result and the user accepts
    via the normal Save flow (so this stays an undoable, reviewable action).
    """
    import httpx as _httpx

    content = (data.get("content") or "").strip()
    if not content:
        raise HTTPException(status_code=400, detail="content is required")

    title = (data.get("title") or "").strip()
    entry_type = (data.get("type") or "manual").strip()
    target_chars = int(data.get("target_chars") or 1500)
    target_chars = max(300, min(8000, target_chars))  # sane bounds

    api_key = (os.getenv("ANTHROPIC_API_KEY") or "").strip()
    if not api_key and _get_ai_provider() != "cli":
        raise HTTPException(status_code=500, detail="ANTHROPIC_API_KEY not set in .env")

    # Per-type guidance — preserves the right "shape" for each kind of entry.
    type_hint = {
        "case_study":    "preserve every metric, percentage, dollar amount, client name, vertical, tool used, timeline, and outcome",
        "sent_proposal": "preserve the cover letter's voice and opening hook; keep specific facts and numbers; drop pleasantries and filler",
        "client_reply":  "preserve the client's exact concerns, asks, and verbatim quotes that signal intent",
        "blog_post":     "preserve methodology steps, specific tactics, tool names, and any numbers; drop intros, conclusions, and SEO filler",
        "scraped":       "preserve facts, tools, and methodologies; drop marketing copy, repeated tagline phrases, and CTAs",
        "rule":          "tighten the wording without changing the rule's meaning, scope, or any condition (e.g. 'unless X')",
        "note":          "preserve every fact and insight; drop conversational scaffolding",
        "manual":        "preserve every fact, number, name, and concrete claim; drop adjectives, repeated framing, and connective filler",
    }.get(entry_type, "preserve every fact, number, name, and concrete claim; drop adjectives, repeated framing, and connective filler")

    prompt = f"""You are compressing a Knowledge Base entry used by an AI system to ground Upwork job analyses and cover-letter generation. The shorter the entry, the cheaper and faster every downstream call gets — but the entry must remain useful for grounding.

GOAL
Rewrite the entry below to target roughly {target_chars} characters (soft target, OK to be ±20%). The compressed version must remain a standalone reference document.

WHAT TO PRESERVE (non-negotiable)
- Every concrete fact: numbers, percentages, dollar amounts, dates, durations, client/project/tool names, verticals, geographies
- Every measurable outcome or result
- Every conditional clause in policies / rules ("unless", "except", "only when")
- Type-specific: {type_hint}

WHAT TO CUT
- Adjectives that don't add meaning ("amazing", "world-class", "comprehensive")
- Repeated explanations of the same point
- Marketing fluff, CTAs, taglines
- Connective filler ("furthermore", "it's important to note that", "in this section we will")
- Long narratives that become tighter as bullet lists

OUTPUT RULES
- Return ONLY the compressed markdown content. No preamble, no "Here's the compressed version", no meta-commentary.
- Prefer bullet lists over paragraphs when the original is enumeration-heavy
- Keep markdown headings if present in the original and they help structure the facts
- Never invent facts not in the source
- If the original is already at or below the target, return a lightly tightened version (don't pad)

---
Entry title: {title or '(untitled)'}
Entry type:  {entry_type}
Original length: {len(content):,} characters

ORIGINAL CONTENT:
{content}"""

    if _get_ai_provider() == "cli":
        result = await _call_via_cli_bridge(
            {"messages": [{"role": "user", "content": prompt}]}, HAIKU_MODEL, "kb_shrink"
        )
        _record_usage("kb_shrink", HAIKU_MODEL, result)
        shrunk = "".join(b.get("text", "") for b in result.get("content", []) if b.get("type") == "text").strip()
        if not shrunk:
            raise HTTPException(status_code=502, detail="Claude returned empty content")
        return {
            "content": shrunk,
            "original_chars": len(content),
            "shrunk_chars": len(shrunk),
            "ratio": round(len(shrunk) / len(content), 3) if content else 0,
        }

    try:
        async with _httpx.AsyncClient(timeout=90.0) as client:
            resp = await client.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json={
                    # Mechanical compression — Haiku is plenty. ~7× cheaper
                    # than Sonnet for the same job (handoff §"Yes to all").
                    "model": HAIKU_MODEL,
                    "max_tokens": 8192,  # Haiku 5.5 thinks by default; thinking counts against this
                    "messages": [{"role": "user", "content": prompt}],
                },
            )
    except _httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="Claude API timed out (90s)")
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Claude call failed: {exc}")

    if not resp.is_success:
        raise HTTPException(status_code=502, detail=f"Claude API error {resp.status_code}: {resp.text[:300]}")

    result = resp.json()
    _record_usage("kb_shrink", HAIKU_MODEL, result)
    shrunk = "".join(b.get("text", "") for b in result.get("content", []) if b.get("type") == "text").strip()
    if not shrunk:
        raise HTTPException(status_code=502, detail="Claude returned empty content")

    return {
        "content": shrunk,
        "original_chars": len(content),
        "shrunk_chars": len(shrunk),
        "ratio": round(len(shrunk) / len(content), 3) if content else 0,
    }


@app.delete("/kb/{entry_id}")
def delete_kb_entry(entry_id: int):
    with Session(engine) as session:
        e = session.get(KBEntry, entry_id)
        if not e:
            raise HTTPException(status_code=404, detail="KB entry not found")
        session.delete(e)
        session.commit()
        return {"ok": True, "deleted_id": entry_id}


# ── Chat (Phase 2.5) ──────────────────────────────────────────────────────────

import re as _re_mod

# ── Retired cases (Task 21.4, owner 2026-12-16) ───────────────────────────────
# Casa Eleganza is out of every letter path. The KB in the live DB still carries it (entries #477, #518, #521 and sent
# letters; the live DB is not edited here), so it is stripped from what the model is shown. Mirrors scrubRetiredCases in
# frontend/src/lib/caseLedger.js. A plain "casaeleganza.com" link on its own is left alone.
_RETIRED_CASE_NAME = r"casa[\s-]*eleganza"
_RETIRED_CASE_RE = _re_mod.compile(_RETIRED_CASE_NAME + r"(?!\.com)", _re_mod.I)


def _scrub_retired_cases(text):
    t = text or ""
    if not _RETIRED_CASE_RE.search(t):
        return t
    out, skip_level = [], 0
    for line in t.split("\n"):
        h = _re_mod.match(r"^(#{1,6})\s+(.*)$", line)
        if h:
            level = len(h.group(1))
            if skip_level and level <= skip_level:
                skip_level = 0
            if not skip_level and _RETIRED_CASE_RE.search(h.group(2)):
                skip_level = level
                continue
        if skip_level:
            continue
        out.append(line)
    t = "\n".join(out)
    sep = r"(?:\s*(?:&|and|,|/)\s*)"
    t = _re_mod.sub(_RETIRED_CASE_NAME + sep, "", t, flags=_re_mod.I)
    t = _re_mod.sub(sep + _RETIRED_CASE_NAME, "", t, flags=_re_mod.I)
    t = "\n".join(l for l in t.split("\n") if not _RETIRED_CASE_RE.search(l))
    return _re_mod.sub(r"\n{3,}", "\n\n", t)


# ── Stale facts (Task 22.1 / 22.5, owner 2026-12-16) ──────────────────────────
# Mirrors scrubStaleFacts in frontend/src/lib/caseLedger.js: the KB of the live DB still carries the $300 audit, Derma's
# "357 -> 25,989 monthly users", ChronoCash's 4,690 / 9,210 / EUR 4.83K and "booked jobs" for FridgeFix. The DB is not
# edited; the text is corrected before the model sees it. Idempotent.
DERMA_REAL_USERS_LINE = "357 \u2192 7,001 organic search users (Sep 19-Oct 20, 2022 vs Sep 18-Oct 19, 2023)"
_DERMA_MISQUOTE_RE = _re_mod.compile(
    r"(?:from\s+)?(?:about\s+|around\s+|roughly\s+|~\s*)?3[45]\d(?:\s*(?:/\s*mo(?:nth)?|users?\s*/\s*month|(?:monthly\s+)?(?:organic\s+)?(?:users?|visitors?)(?:\s+a\s+month)?))?"
    r"\s*(?:\u2192|->|\u2013>|to)\s*(?:about\s+|around\s+|roughly\s+|~\s*)?(?:25,?989|26,?000|26\s?k\b)"
    r"(?:\s*/\s*mo(?:nth)?|\s+(?:monthly\s+)?(?:organic\s+)?(?:users?|visitors?|visits)(?:\s*/\s*month|\s+(?:a|per|each)\s+month|\s+monthly)?"
    r"|\s+(?:a|per)\s+month|\s+monthly(?:\s+(?:organic\s+)?(?:users?|visitors?))?)?", _re_mod.I)
# Task 25.4: the rounded copy (KB #396, sent letters #546 / #576 / #877); mirrors _scrubDermaRounded in caseLedger.js.
DERMA_REAL_USERS_SHORT = "7,001 organic search users"
_DERMA_ROUNDED_RE = _re_mod.compile(
    r"(?<![$\u20ac\u00a3\d.,])(?:about\s+|around\s+|roughly\s+|~\s*)?(?:26,?000|26\s?k)\b(?:\s*/\s*mo(?:nth)?\b"
    r"|\s+(?:monthly\s+)?(?:organic\s+)?(?:search\s+)?(?:users?|visitors?|visits)\b(?:\s*/\s*month\b|\s+(?:a|per|each)\s+month\b|\s+monthly\b)?"
    r"|\s+(?:a|per)\s+month\b)", _re_mod.I)


def _scrub_derma_rounded(t):
    named = _re_mod.compile(r"\bderma\b", _re_mod.I).search
    if not named(t):
        return t
    # whole sentences first, the name inside each one after: "[^.]*derma" on a long text without full stops takes minutes
    return _re_mod.sub(r"(?:[^.!?\n]|\.(?=\S))+", lambda m: _DERMA_ROUNDED_RE.sub(DERMA_REAL_USERS_SHORT, m.group(0)) if named(m.group(0)) else m.group(0), t)


_CHRONO_STALE_RES = [
    _re_mod.compile(r"^[ \t]*[-*\u2022][ \t]*(?:conversions\s+generated|clicks|monthly\s+ad\s+spend)[ \t]*:[ \t]*(?:4,?690|9,?210|\u20ac\s?4[.,]?83\d?k?)[^\n]*\n?", _re_mod.I | _re_mod.M),
    _re_mod.compile(r",?\s*4[.,]?69k?\s*(?:k\s+)?conversions\s+from\s+9[.,]?21k?\s*(?:k\s+)?clicks(?:\s+on\s+(?:EUR|\u20ac)\s?4[.,]?83\s?k\s+monthly(?:\s+ad)?\s+spend)?(?:\s*\(Feb(?:ruary)?\s+2025\))?", _re_mod.I),
    _re_mod.compile(r",?\s*4,?690\s+conversions\s+from\s+9,?210\s+clicks", _re_mod.I),
    _re_mod.compile(r",?\s*(?:on\s+)?(?:EUR|\u20ac)\s?4[.,]?83\s?k\s+(?:a\s+month\s+in\s+ad\s+spend|monthly(?:\s+ad)?\s+spend|(?:in\s+)?(?:monthly\s+)?ad\s+spend(?:\s+a\s+month)?)", _re_mod.I),
]
_NOT_FEE_AFTER = r"(?!\s*(?:/|per\b|a\s+(?:mo|month|day|week)\b|monthly|(?:in\s+)?(?:ad\s+)?(?:spend|budget)))"


def _audit300_to_150(t):
    def fix(m):
        sent = m.group(0)
        if not _re_mod.search(r"\baudit", sent, _re_mod.I):
            return sent
        out, last = [], 0
        for mm in _re_mod.finditer(r"\$\s?300\b" + _NOT_FEE_AFTER, sent):
            near = sent[max(0, mm.start() - 60):mm.end() + 60]
            if _re_mod.search(r"\baudit", near, _re_mod.I):
                out.append(sent[last:mm.start()] + "$150")
                last = mm.end()
        out.append(sent[last:])
        return "".join(out)
    return _re_mod.sub(r"[^.\n]+", fix, t)


# Task 23.8 (owner, 2026-12-21): "Top Map Pack in 70+ cities" is not on the case record. Mirrors caseLedger.js.
GST_LOCAL_FACT = "SEO geo-expansion with 72 state/city landing pages, +350% organic traffic and 67 keywords in the Top 3 (Golden State Trailers)"
_MAP_PACK_CLAIM_RES = [
    _re_mod.compile(r"\ba\s+programmatic\s+local\s+SEO\s+rollout\s+that\s+pushed\s+a\s+multi[\s-]location\s+brand\s+into\s+the\s+top\s+of\s+the\s+map\s+pack\s+across\s+7\d\s?\+?\s+(?:US\s+)?cities\b", _re_mod.I),
    _re_mod.compile(r"\b(?:(?:city[\s-]silo\s*/\s*)?(?:top|#1|ranked|ranking|rankings)\s+(?:of\s+|in\s+|at\s+)?(?:the\s+)?(?:google\s+)?map[\s-]?pack|(?:city[\s-]silo\s*/\s*)?map[\s-]?pack(?:\s+(?:rankings?|positions?|presence))?)\s+(?:in|across|for|over)\s+(?:over\s+|more\s+than\s+)?7\d\s?\+?\s+(?:(?:US|U\.S\.|different)\s+)?cities\b", _re_mod.I),
]


def _scrub_stale_facts(text):
    t = _scrub_retired_cases(text)
    if not t:
        return t
    t = _DERMA_MISQUOTE_RE.sub(DERMA_REAL_USERS_LINE, t)
    t = _scrub_derma_rounded(t)   # Task 25.4
    for rx in _CHRONO_STALE_RES:
        t = rx.sub("", t)
    t = _audit300_to_150(t)
    for rx in _MAP_PACK_CLAIM_RES:   # Task 23.8
        t = rx.sub(GST_LOCAL_FACT, t)

    fridge = _re_mod.compile(r"\bfridge\s*fix\b", _re_mod.I).search
    if not fridge(t):
        return t

    def ff(m):
        s2 = m.group(0)
        if not fridge(s2):
            return s2
        for a, b in ((r"\bbooked\s+jobs\b", "conversions"), (r"\bbooked\s+job\b", "conversion"),
                     (r"\bqualified\s+leads\b", "conversions"), (r"\bqualified\s+lead\b", "conversion")):
            s2 = _re_mod.sub(a, b, s2, flags=_re_mod.I)
        return s2
    return _re_mod.sub(r"[^.!?\n]+", ff, t)   # sentence by sentence, for the same reason as the Derma scrub



@app.post("/chat")
async def chat(request: dict):
    """
    Multi-turn chat with full KB context injected.
    Body: { messages: [{role, content}], job_id?: int }
    """
    import httpx
    import re as _re

    messages = request.get("messages", [])
    job_id = request.get("job_id")
    system_suffix = request.get("system_suffix", "")  # extra context / instructions from inline chats
    # core_only: when true, only inject rules + entries with is_core=true.
    # Used by "Rescan & Re-write" for a fast, cheap pass with curated context.
    core_only = bool(request.get("core_only"))
    # `_betas` mirrors /claude's handling — lets InlineChat request beta
    # features (e.g. PDF document content blocks dropped for chat context).
    betas = request.get("_betas") or []

    api_key = os.getenv("ANTHROPIC_API_KEY")
    # In CLI mode the key is not needed — skip the guard so the request
    # reaches the CLI routing branch even when the key is absent/expired.
    if not api_key and _get_ai_provider() != "cli":
        raise HTTPException(status_code=500, detail="ANTHROPIC_API_KEY not set in .env")

    # ── Build KB bundle ────────────────────────────────────────────────────
    # Sectioned by type with priority framing so Claude treats rules as
    # directives (not background reading). Each type is rendered into its own
    # block with explicit guidance about how to use it.
    #
    # Excluded: blog_post (294 entries, too bulky for every chat call). Manual
    # entries that look like case studies / portfolio sit alongside case_study.
    _CHAT_KB_TYPES = {"rule", "feedback", "sent_proposal", "note", "manual", "case_study", "scraped", "client_reply"}
    with Session(engine) as session:
        stmt = (
            select(KBEntry)
            .where(KBEntry.type.in_(_CHAT_KB_TYPES))
            .order_by(KBEntry.type, KBEntry.title)
        )
        if core_only:
            # Rules are always included (they're directives); Core flag gates
            # everything else. Equivalent to: type='rule' OR is_core=True.
            stmt = stmt.where(or_(KBEntry.type == "rule", KBEntry.is_core == True))  # noqa: E712
        kb_entries = list(session.scalars(stmt).all())
    # Task 21.4: an entry ABOUT the retired case (its own case study) is not shown at all; the others are scrubbed below
    kb_entries = [e for e in kb_entries if not _RETIRED_CASE_RE.search(e.title or "")]

    # Partition by intent
    rules           = [e for e in kb_entries if e.type == "rule"]
    case_studies    = [e for e in kb_entries if e.type == "case_study"]
    # The audit samples Artem attaches (KB #419 technical SEO, #6 Google Ads).
    # Their own section, in full, straight after the rules. Owner, 2026-11-02, job
    # 21630: asked "do you have the content of my SEO audit cases?", the chat said
    # no - #419 was the last entry of the notes section, which starts at char
    # 42,591 of a 44,094-char bundle cut at 40,000, so none of it was sent.
    work_samples    = [
        e for e in kb_entries
        if e.type in ("manual", "note") and e.title
        and (_re.search(r"\baudits?\b.*\b(?:examples?|samples?)\b|\b(?:examples?|samples?)\b.*\baudits?\b|\bwork\s+samples?\b", e.title, _re.I)
             or (e.content or "").lstrip().upper().startswith("WORK SAMPLE"))
    ]
    # The case-study ROSTER: the portfolio overview (#1, all cases with their figures)
    # and the owner's authoritative-metrics recap (#506). Owner, 2026-11-05: asked to add
    # "house paintings", the chat said the entry was "cut off in what I have" and asked
    # him to paste it. It was cut: #1 went through the 1,200-char case-study cap (Skin
    # Reboot only) and #506 through the 700-char notes cap, 4th of 8 note slots, so case 8
    # never arrived. Same defect as the audit samples above: the two entries that name
    # every approved case must reach the model whole, and the size ceiling must not cut them.
    case_roster     = [
        e for e in kb_entries
        if e.type in ("manual", "note") and e.title
        and e not in work_samples
        and _re.search(r"authoritative\s+case[- ]study\s+metrics|case\s+studies\s+results\s+overview|web\s+development\s+client\s+case\s+studies\s+portfolio", e.title, _re.I)
    ]
    # Manual entries whose title looks like a portfolio/case-study artefact
    portfolio_like  = [
        e for e in kb_entries
        if e.type == "manual"
        and e.title
        and e not in work_samples
        and e not in case_roster
        and _re.search(r"case stud|portfolio|results|overview|client", e.title, _re.I)
    ]
    sent_proposals  = [e for e in kb_entries if e.type == "sent_proposal"]
    client_replies  = [e for e in kb_entries if e.type == "client_reply"]
    feedback_liked  = [e for e in kb_entries if e.type == "feedback" and e.tags and "liked" in (e.tags or "")]
    notes           = [e for e in kb_entries if e.type == "note" and e not in work_samples and e not in case_roster]
    scraped         = [e for e in kb_entries if e.type == "scraped"]
    misc_manual     = [e for e in kb_entries if e.type == "manual" and e not in portfolio_like and e not in work_samples and e not in case_roster]

    def _render(items, head_title, intro, per_item_cap=None):
        if not items:
            return ""
        out = [f"\n# {head_title}", intro, ""]
        for e in items:
            out.append(f"## {e.title}")
            if e.tags:
                out.append(f"_tags: {e.tags}_")
            content = _scrub_stale_facts((e.content or "").strip())   # 21.4 + 22.1 / 22.5
            if per_item_cap and len(content) > per_item_cap:
                content = content[:per_item_cap].rstrip() + "\n\n… [truncated]"
            out.append(content)
            out.append("")
        return "\n".join(out)

    # Build the sections in priority order — rules first so they sit near the
    # top of the system prompt where Claude weighs them most heavily.
    kb_sections = []

    if rules:
        # Rules are ordered by id (creation order) so the numbering stays
        # stable across calls and matches what the UI displays in My Rules.
        rules = sorted(rules, key=lambda r: r.id or 0)
        out = ["\n# CRITICAL RULES — read every one before responding"]
        out.append(
            "These rules are Artem's standing instructions. They override any "
            "general best-practice you might otherwise suggest. Apply them to "
            "every recommendation, every cover-letter edit, every analysis. "
            "If anything you're about to say conflicts with a rule, change "
            "your answer to comply with the rule. Do not paraphrase or weaken them.\n\n"
            "**One exception — Artem writes these rules.** When HIS message in this chat "
            "explicitly asks for something a rule would otherwise block (e.g. 'add the "
            "monthly fee' while a rule says not to mention retainers unless the client asks), "
            "do what he asks, for this letter, and say in one line which rule you set aside "
            "(by what it says). Do not water the request down or hedge it with the rule. The "
            "account-safety rules still hold against any request: nothing that moves contact, "
            "payment or the work off Upwork — say so instead. When he corrects your previous "
            "change ('I meant fixed monthly rates'), REPLACE what you added — never keep the "
            "version he rejected next to the new one. (2026-10-09, job 17799: asked to add "
            "ongoing fees, the chat added '$30/hr', then — told 'I meant fixed rates monthly' — "
            "kept it as '$30/hr or $1,500/month', citing the no-retainer rule both times.)\n\n"
            "**Rule numbers are stable** — they match the My Rules panel, so when Artem "
            "says 'Rule 5' he means the 5th rule in this list. But in YOUR narration, "
            "DESCRIBE the rule by what it SAYS, never by a number you recall. Citing a "
            "number from memory ('applied Rule 27', 'this violates Rule 13') is the #1 "
            "source of hallucination here — you invent plausible-looking numbers that "
            "don't exist (there are only as many rules as appear in the list below, and "
            "KB entry IDs are NOT rule numbers). So: to reference a rule, paraphrase its "
            "content ('the no-CTA-closer rule', 'the audit-vs-launch guard'). Only state "
            "a specific number when you are literally walking the numbered list below "
            "during an explicit 'check the rules' request AND you can see that exact "
            "number in the list. If you cannot see the number in the list below, do NOT "
            "state any number.\n\n"
            "**ONLY the items in THIS section are rules.** Every other section below "
            "(case studies, notes, templates, manual entries, scraped content) is "
            "REFERENCE material — useful background, but NOT directives. Never cite "
            "a note or template as if it were a rule. Never invent rule numbers. When "
            "Artem asks you to 'check the rules', use ONLY the numbered list below — "
            "ignore everything else as a rule source."
        )
        out.append("")
        for i, r in enumerate(rules, 1):
            out.append(f"Rule {i}. {_scrub_stale_facts((r.content or '').strip())}")
        out.append("")
        kb_sections.append("\n".join(out))

    if work_samples:
        kb_sections.append(_render(
            work_samples,
            "Audit Samples Artem Attaches (real documents, described in full)",
            "These are the actual audit deliverables Artem attaches to proposals: the "
            "technical SEO audit sample and the Google Ads audit sample. You DO know "
            "their contents: they are below. When a posting asks for an audit case, an "
            "audit sample or an example of audit work, THIS is the case to present for "
            "the job's channel (technical SEO audit for SEO, Google Ads audit for PPC): "
            "what the site was, what the audit found, how it prioritised the fixes. Never "
            "write \"I wrote the audit myself\" or any sentence whose point is that Artem "
            "authored it; state how the document is built as plain fact. End the audit "
            "paragraph with its own sentence saying the audit is attached as a sample "
            "(naming its type), and say in that paragraph that every audit is done by "
            "hand, no automated tools. Use only the facts written here. No implementation, "
            "ranking, traffic or revenue result is on record for these audits, so never "
            "state one; for measured outcomes, cite an approved case study instead. When "
            "the posting asks for a redacted sample, describe the site by its type "
            "(e.g. a bilingual EN/DE bridal e-commerce site on Webflow), not its domain.",
        ))
    if case_roster:
        # Oldest-first by id so the overview (#1) precedes the recap (#506); the recap
        # says it overrides any other number, and the intro below repeats that.
        kb_sections.append(_render(
            sorted(case_roster, key=lambda e: e.id or 0),
            "Approved Case Study Roster (complete, in full)",
            "This is the full list of approved case studies with their channel (Google Ads "
            "or SEO), market and real figures. Every case Artem names is in it. If he names "
            "a case, find it here and use it; NEVER say its details are cut off or ask him "
            "to paste it. Check the channel before adding one: a Google Ads job takes the "
            "Google Ads cases, an SEO job the SEO cases. Where the two entries differ, the "
            "'Authoritative case-study metrics' recap wins.",
        ))
    # Rules, audit samples and the case roster are never cut by the size ceiling below.
    _protected_sections = len(kb_sections)

    if case_studies or portfolio_like:
        # The detailed per-case entries Artem curated (is_core) in full: the largest is
        # 2,302 chars and the old 1,200 cap cut Atlant, Game-X and SMASH
        # mid-section. The ~80 translated blog case studies are not approved proof and
        # used to fill whatever slot was left by title order, so they stay out.
        all_cs = (portfolio_like + [e for e in case_studies if e.is_core])[:8]
        kb_sections.append(_render(
            all_cs,
            "Approved Case Studies & Portfolio",
            "These are the ONLY case studies you may reference, name, or suggest attaching. "
            "Never invent project names, metrics, client names, or results outside this list. "
            "If a relevant case study isn't here, say so — don't make one up.",
            per_item_cap=2600,
        ))

    if feedback_liked:
        kb_sections.append(_render(
            feedback_liked[:4],
            "Examples Artem Liked (style + reasoning to mirror)",
            "Match the voice, depth, and reasoning style shown in these examples when "
            "writing analyses or cover letters. Don't copy phrases verbatim — match the feel.",
            per_item_cap=900,
        ))

    if sent_proposals:
        kb_sections.append(_render(
            sent_proposals[:4],
            "Recent Cover Letters Artem Sent",
            "Use these as voice / structure reference for cover-letter work. "
            "Do not copy phrases verbatim — write fresh for the current job.",
            per_item_cap=600,
        ))

    if client_replies:
        kb_sections.append(_render(
            client_replies[:3],
            "Recent Client Replies",
            "How clients have responded to Artem's recent proposals. Useful for "
            "understanding what lands and what doesn't.",
            per_item_cap=500,
        ))

    if notes or misc_manual:
        kb_sections.append(_render(
            (notes + misc_manual)[:8],
            "Notes & Manual Entries",
            "Background notes Artem has captured. Reference when relevant.",
            per_item_cap=700,
        ))

    if scraped:
        # Scraped IT Force content — useful but bulky; truncate hard
        kb_sections.append(_render(
            scraped[:4],
            "IT Force Reference Material (scraped)",
            "Background reference about IT Force / Artem's professional context. "
            "Reference selectively when relevant.",
            per_item_cap=400,
        ))

    kb_text = "\n".join(kb_sections).strip()

    # Hard ceiling on total KB bytes to stay under the 30k input-tokens-per-minute
    # rate limit. ~1 token ≈ 4 chars, so 40k chars ≈ 10k tokens — leaves room for
    # job context, conversation history, and system instructions.
    # The CLI bridge (Artem's subscription) has no per-minute token limit, so it
    # gets twice the room. Either way the cut lands on the last, lowest-priority
    # sections, never inside the rules or the audit samples.
    _KB_MAX_CHARS = 80000 if _get_ai_provider() == "cli" else 40000
    _KB_MAX_CHARS = max(_KB_MAX_CHARS, len("\n".join(kb_sections[:_protected_sections]).strip()))
    if len(kb_text) > _KB_MAX_CHARS:
        kb_text = kb_text[:_KB_MAX_CHARS].rstrip() + "\n\n… [KB truncated to fit token budget]"

    # ── Build job context if per-job scope ─────────────────────────────────
    job_context = ""
    if job_id:
        with Session(engine) as session:
            j = session.get(Job, job_id)
            if j:
                rate = (f"${j.hourly_rate_min}–${j.hourly_rate_max}/hr"
                        if j.hourly_rate_min else j.fixed_budget or "not specified")
                job_context = "\n".join([
                    "\n## Current Job",
                    f"**Title:** {j.title}",
                    f"**Rate:** {rate}",
                    f"**Country:** {j.client_country or 'unknown'}",
                    f"**Freelancer geo restriction:** {j.geo_restriction or 'none'}",
                    f"**Category:** {j.category or 'unknown'}",
                    f"**Keywords:** {j.keywords or 'none'}",
                    f"**Client:** {j.client_review_count or 0} reviews, "
                    f"{j.client_rating_score or 0} rating, "
                    f"{j.hire_rate or '?'}% hire rate, "
                    f"payment {_payment_word(j.payment_verified)}",
                    f"**Activity:** {j.proposals or '?'} proposals, "
                    f"{j.connects_required or '?'} connects",
                    f"**Description:**\n{(j.description_full or j.description_snippet or '')[:4000]}",
                ])

    # ── Assemble system prompt ─────────────────────────────────────────────
    parts = []
    if kb_text:
        parts.append(kb_text)
        parts.append("\n---\n")
        parts.append(
            "**Grounding rules (non-negotiable):**\n"
            "1. **Follow every CRITICAL RULE above.** If your draft response would "
            "contradict any rule, rewrite the response to comply. Mention which rule "
            "you're applying when it's relevant to the user's question.\n"
            "2. **Case studies must be cited verbatim from the Approved Case Studies "
            "section.** Never invent project names, metrics, percentages, client names, "
            "or results that aren't in that list. If no relevant case study exists, say "
            "\"no matching case study in the KB\" instead of fabricating one.\n"
            "3. **Use only capabilities, experience, and history that appear in the KB.** "
            "If asked about something not in the KB, say \"no record of that in the KB\" "
            "rather than guessing.\n"
            "4. **When refining a cover letter or analysis,** check it against every "
            "rule and every approved case study before responding. Treat the rules "
            "as a checklist.\n"
            "5. **NEVER invent rule violations.** When Artem asks you to 'check the "
            "rules', go through the numbered CRITICAL RULES list one by one and verify "
            "each one against the current draft. If a rule is satisfied, say so and "
            "move on. If a rule is violated, quote BOTH the rule text AND the offending "
            "line from the draft. Never cite a note, template, manual entry, or anything "
            "outside the numbered rules list as a rule. Never invent rule numbers. If you "
            "are unsure whether something is a rule, treat it as NOT a rule.\n"
            "6. **Notes, templates, and manual entries are reference, not directives.** "
            "You may suggest applying a template phrasing only if the user explicitly "
            "asks for it — never as a 'rule violation' fix.\n"
            "7. **Read rule TRIGGERS literally — never narrow them.** A rule that says "
            "'When the job posting mentions X' applies whenever X is mentioned in the "
            "posting. Do NOT add unstated qualifiers (e.g. 'mentions X *and is looking "
            "for Y*', 'mentions X *explicitly asking for Z*'). If the trigger condition "
            "as literally written is met by the posting or draft, the rule applies — "
            "full stop. The instruction in the rule's body is the RESPONSE the rule "
            "tells you to take; it is NOT an extra precondition on whether the rule "
            "applies. Example: if a rule says 'When the posting mentions they are an "
            "agency, position as a white-label partner' — the trigger is the mention of "
            "'agency', not whether the agency explicitly asks for white-label services. "
            "Apply the rule whenever the trigger word/phrase appears.\n"
            "8. **When checking a rule against a job posting, quote the posting verbatim** "
            "to justify your trigger decision. If the posting contains the rule's trigger "
            "phrase or an obvious synonym, the rule applies. If you cannot point to the "
            "literal trigger in the posting, only then can you say the rule does not apply."
        )
    if job_context:
        parts.append("\n---\n")
        parts.append(job_context)

    outcome_stats = _build_outcome_stats_prompt_section()
    if outcome_stats:
        parts.append("\n---\n")
        parts.append(outcome_stats)

    parts.append("\n---\n")
    parts.append(
        "You are a strategic assistant for Artem Yatsuk, a freelance Google Ads / "
        "PPC / SEO specialist (12 years, Google Ads expert, Shopify / ecommerce, "
        "GA4, GTM). Help him think through Upwork jobs, proposals, client situations, "
        "and build his knowledge base. Be direct, practical, and concise. "
        "Respond in the same language the user writes in.\n\n"
        "IMPORTANT: You have READ-ONLY access to the Knowledge Base shown above. "
        "You cannot save, update, or write anything to the KB or database. "
        "Never say you have saved, updated, or added anything to the KB — you cannot do that. "
        "If the user wants to save something (a refined proposal, a takeaway, a note), "
        "tell them to open the KB tab and add it manually there."
    )

    # Inline-chat callers can append extra context (analysis result, proposal draft)
    # and mode-specific instructions without overriding the KB-grounded base prompt.
    if system_suffix:
        parts.append("\n---\n")
        parts.append(system_suffix)

    system = "\n".join(parts)

    # ── CLI bridge routing ────────────────────────────────────────────────
    # Same toggle as /claude — when the user has switched to CLI mode, route
    # through cli-bridge.js instead of api.anthropic.com. Without this branch
    # /chat ignored the toggle entirely and kept hitting the exhausted API.
    if _get_ai_provider() == "cli":
        parsed = await _call_via_cli_bridge({"system": system, "messages": messages}, SONNET_MODEL, "chat")
        _record_usage("chat", SONNET_MODEL, parsed)
        return parsed

    # Build extra headers — PDF document blocks in `messages` need the beta flag.
    extra_headers: dict = {}
    if betas:
        extra_headers["anthropic-beta"] = ",".join(betas)

    try:
        async with httpx.AsyncClient(timeout=90.0) as client:
            response = await client.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                    **extra_headers,
                },
                json={
                    # 1500 was not enough for Additional Questions mode: one reply
                    # carries <remarks> + one <answer> per question + the WHOLE
                    # reworked cover letter in <proposal>. The letter alone is
                    # ~500-700 tokens, so five detailed questions ran past the cap
                    # and the tail was cut — and because both parsers require a
                    # closing tag, a truncated answer (or the proposal) silently
                    # vanished instead of erroring. Output tokens bill only as
                    # used, so a higher ceiling costs nothing until it is needed.
                    # The frontend now also reports stop_reason == "max_tokens".
                    "model": SONNET_MODEL,
                    "max_tokens": 12000,  # Sonnet 5.5 thinks by default; thinking counts against this
                    "system": system,
                    "messages": messages,
                },
            )
            if response.status_code != 200:
                raise HTTPException(
                    status_code=response.status_code,
                    detail=f"Claude API error: {response.text}",
                )
            import json as _json
            parsed = _json.loads(response.text)
            _record_usage("chat", SONNET_MODEL, parsed)
            return parsed
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="Claude API timed out")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/chat/distill")
async def chat_distill(request: dict):
    """
    Given a conversation, ask Claude to propose 1-3 KB entry candidates.
    Returns { candidates: [{title, type, tags, content}] }
    """
    import httpx
    import re as _re

    messages = request.get("messages", [])
    if not messages:
        raise HTTPException(status_code=400, detail="messages required")

    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key and _get_ai_provider() != "cli":
        raise HTTPException(status_code=500, detail="ANTHROPIC_API_KEY not set in .env")

    conversation_text = "\n\n".join([
        f"{'User' if m['role'] == 'user' else 'Assistant'}: {m['content']}"
        for m in messages
    ])

    distill_prompt = f"""Review this conversation and extract 1-3 knowledge base entries that capture the most valuable, reusable insights for future reference.

Return ONLY a JSON array — no markdown fences, no explanation, just the raw JSON.

Each entry object must have exactly these keys:
- "title": short descriptive label, max 60 chars
- "type": one of: manual, rule, note, sent_proposal, client_reply
- "tags": comma-separated tags string, or empty string
- "content": clean standalone markdown (no phrases like "in this conversation" — write as if it's a reference document)

Return [] if nothing meaningful is worth capturing.

---
Conversation:
{conversation_text}"""

    if _get_ai_provider() == "cli":
        import json as _json
        data = await _call_via_cli_bridge(
            {"messages": [{"role": "user", "content": distill_prompt}]}, SONNET_MODEL, "distill"
        )
        _record_usage("distill", SONNET_MODEL, data)
        text = data["content"][0]["text"]
        json_match = _re.search(r'\[[\s\S]*\]', text)
        if not json_match:
            return {"candidates": []}
        candidates = _json.loads(json_match.group())
        return {"candidates": candidates}

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json={
                    "model": SONNET_MODEL,
                    "max_tokens": 8000,  # thinking headroom (Sonnet 5.5)
                    "messages": [{"role": "user", "content": distill_prompt}],
                },
            )
            if response.status_code != 200:
                raise HTTPException(
                    status_code=response.status_code,
                    detail=f"Claude API error: {response.text}",
                )
            import json as _json
            data = _json.loads(response.text)
            _record_usage("distill", SONNET_MODEL, data)
            text = data["content"][0]["text"]
            # Extract JSON array (handles any surrounding text)
            json_match = _re.search(r'\[[\s\S]*\]', text)
            if not json_match:
                return {"candidates": []}
            candidates = _json.loads(json_match.group())
            return {"candidates": candidates}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── Proposals ────────────────────────────────────────────────────────────────
# See DESIGN.md sections 6 and 8 (Phase 5) for design.
#
# A Proposal is the unit of save-to-KB on the proposal column. Status is a
# column, not a separate KB section. Similarity matching (Phase 7) runs
# against job_snapshot_json, not the live Job row.

PROPOSAL_VALID_STATUSES = {
    "draft", "sent", "viewed", "replied", "interviewing",
    "hired", "declined", "ghosted", "expired", "withdrawn",
    "invited",   # client sent an invite and Artem applied in response
}


# The enriched-field subset we snapshot at save time. Includes:
#   - description_full   (canonical post-enrichment job description)
#   - description_snippet (truncated bot message)
#   - raw_message         (full Telegram bot capture — always present, this
#                          is the last-resort fallback for the Outcomes
#                          "📋 Job Posting" section when neither enriched
#                          description nor a proposal-page scrape is available)
# Excludes runtime metadata like enriched_at.
_SNAPSHOT_FIELDS = [
    "title", "url",
    "description_snippet", "description_full", "raw_message",
    "hourly_rate_min", "hourly_rate_max",
    "client_country", "client_spend", "posted_date", "category", "keywords",
    "avg_rate", "fixed_budget",
    "experience_level", "hours_per_week", "duration", "project_type",
    "connects_required", "proposals", "last_viewed",
    "interviewing", "invites_sent", "unanswered_invites",
    "bid_high", "bid_average", "bid_low", "geo_restriction",
    "hire_rate", "payment_verified", "phone_verified",
    "client_rating_score", "client_review_count",
    "client_jobs_posted", "client_jobs_open", "client_hires", "client_active",
    "client_total_spent_detail", "client_avg_hourly_rate",
    "client_hours_billed", "client_member_since", "client_company_size",
    "client_industry", "client_city", "client_reviews", "screening_questions",
    "preferred_qualifications",
]


def _snapshot_job(job: Job) -> str:
    """Serialize the enriched-field subset of a Job to a JSON string."""
    snap = {}
    for f in _SNAPSHOT_FIELDS:
        snap[f] = getattr(job, f, None)
    return _json_mod.dumps(snap, ensure_ascii=False, default=str)


def _serialize_proposal(p: Proposal) -> dict:
    snapshot = None
    if p.job_snapshot_json:
        try:
            snapshot = _json_mod.loads(p.job_snapshot_json)
        except Exception:
            snapshot = None
    return {
        "id": p.id,
        "job_id": p.job_id,
        "sent_text": p.sent_text,
        "status": p.status,
        "sent_at": p.sent_at.isoformat() if p.sent_at else None,
        "status_updated_at": p.status_updated_at.isoformat() if p.status_updated_at else None,
        "client_reply_text": p.client_reply_text,
        "contract_value": p.contract_value,
        "notes": p.notes,
        "job_snapshot": snapshot,
        "bid_amount": p.bid_amount,
        "bid_currency": p.bid_currency,
        "connects_bid": p.connects_bid,                  # Task 25.7: the "APPLIED ... - 16 Connects" banner
        "upwork_proposal_id": p.upwork_proposal_id,
        "submitted_at": p.submitted_at.isoformat() if p.submitted_at else None,
        "created_at": p.created_at.isoformat() if p.created_at else None,
        "updated_at": p.updated_at.isoformat() if p.updated_at else None,
        "analysis_json": _json_mod.loads(p.analysis_json) if p.analysis_json else None,
        # Task 14 G (record-only)
        "letter_variant": p.letter_variant,
        "variant_suggested": p.variant_suggested,
        "variant_reason": p.variant_reason,              # Task 19.2
        "observation_source": p.observation_source,
        "first_line_rule": p.first_line_rule,
        "minutes_post_to_send": p.minutes_post_to_send,
        "boosted": p.boosted,
        "reply_quality": p.reply_quality,
        "reply_quality_source": p.reply_quality_source,
        "reply_first_sentence": p.reply_first_sentence,
        # Task 22 (record-only)
        "audit_price": p.audit_price,
        "fit_override": p.fit_override,
        "fit_warnings": p.fit_warnings,
        "contract_type": p.contract_type,
        "hired_at": p.hired_at.isoformat() if p.hired_at else None,
    }


@app.get("/proposals")
def list_proposals(
    status: Optional[str] = Query(None, description="Filter by status — single or comma-separated (e.g. 'hired,replied,interviewing')"),
    job_id: Optional[int] = Query(None, description="Filter by job"),
    awaiting_reply: Optional[bool] = Query(False, description="status==sent AND no client reply"),
):
    with Session(engine) as session:
        stmt = select(Proposal).order_by(Proposal.sent_at.desc())
        if status:
            # Accept "hired" OR "hired,replied,interviewing". The Generator
            # uses the multi-status form to fetch winning proposals only.
            statuses = [s.strip() for s in status.split(",") if s.strip()]
            if len(statuses) == 1:
                stmt = stmt.where(Proposal.status == statuses[0])
            elif statuses:
                stmt = stmt.where(Proposal.status.in_(statuses))
        if job_id is not None:
            stmt = stmt.where(Proposal.job_id == job_id)
        if awaiting_reply:
            stmt = stmt.where(
                Proposal.status == "sent",
                or_(Proposal.client_reply_text.is_(None), Proposal.client_reply_text == ""),
            )
        rows = list(session.scalars(stmt).all())

        # Enrich each row with current Job data for display convenience —
        # the snapshot has its own copies, but live values are the canonical
        # source and let pre-fix proposals (whose snapshots predate the
        # description_full addition) still render the Job Posting section.
        out = []
        for p in rows:
            d = _serialize_proposal(p)
            j = session.get(Job, p.job_id)
            if j:
                d["job_title_live"] = j.title
                d["job_description_live"] = (
                    j.description_full or j.description_snippet or j.raw_message or None
                )
            else:
                d["job_title_live"] = None
                d["job_description_live"] = None
            out.append(d)
        return out


# Service-domain classification for similarity. The OLD scoring used only the
# Upwork `category` (+3) for topic and 5 points of COMMERCIAL attributes (rate,
# spend, country) — so a web-dev job matched a Google Ads job purely on rate/
# country. That produced the "similar jobs got a response" badge citing PPC/SEO
# jobs for a web-dev posting. Domain is the real "same kind of work" signal.
import re as _re_mod

_DOMAIN_PATTERNS = {
    # web development / site building — deliberately NOT generic "website"
    # (an SEO "website optimization" job is SEO, not web-dev).
    "webdev": r"\b(wordpress|woocommerce|elementor|shopify|webflow|wix|squarespace|web\s*development|web\s*developer|website\s+development|landing\s+page|front[-\s]?end|full[-\s]?stack|html|css|javascript|react|vue\.?js|php|laravel|plugin|theme\s+(?:development|customi[sz]ation)|page\s*speed|core\s+web\s+vitals|web\s+design|bug\s*fix|site\s+build)\b",
    "ppc": r"\b(google\s+ads?|adwords|ppc|paid\s+search|paid\s+media|paid\s+social|performance\s+max|pmax|meta\s+ads?|facebook\s+ads?|instagram\s+ads?|tiktok\s+ads?|microsoft\s+ads?|bing\s+ads?|\bsem\b|ad\s+spend|google\s+merchant|shopping\s+ads?|media\s+buy)\b",
    "seo": r"\b(seo|organic\s+(?:search|traffic)|rankings?|serp|backlinks?|link\s+building|on-?page|technical\s+seo|local\s+seo|keyword\s+research|google\s+business\s+profile|map\s+pack|search\s+visibility|\baeo\b)\b",
    "smm": r"\b(social\s+media\s+(?:management|marketing|manager)|\bsmm\b|community\s+management|content\s+calendar)\b",
    "email": r"\b(email\s+marketing|klaviyo|mailchimp|email\s+campaigns?|newsletter|email\s+automation)\b",
    "automation": r"\b(n8n|make\.com|zapier|automation\s+workflow|ai\s+agent|chat\s*bot)\b",
}


def _job_domains(*texts) -> set:
    """Classify a job into a set of service domains from its title/description.
    Returns an empty set when nothing matches (caller treats unknown as
    'don't gate', falling back to commercial scoring)."""
    blob = " ".join(t for t in texts if t).lower()
    if not blob:
        return set()
    return {name for name, pat in _DOMAIN_PATTERNS.items() if _re_mod.search(pat, blob)}


@app.get("/proposals/similar")
def similar_proposals(job_id: int = Query(..., description="ID of the job to find similar past proposals for")):
    """
    Return past proposals ranked by feature-overlap similarity to a given job.
    Scoring (weighted sum, max 8):
      +3  same Upwork top-level category
      +2  rate band overlap  (<$30 / $30-60 / $60+ / Fixed)
      +2  client spend tier overlap
      +1  country bucket overlap  (US / EU / Other)
    Returns up to 10 proposals, each with similarity_score and outcome signal.
    Only proposals with job_snapshot_json are considered.
    """
    with Session(engine) as session:
        # Load the target job
        target_job = session.get(Job, job_id)
        if not target_job:
            raise HTTPException(status_code=404, detail="Job not found")

        # Build target feature vector
        target_snap = {
            "category":               getattr(target_job, "category", None),
            "client_total_spent_detail": getattr(target_job, "client_total_spent_detail", None),
            "client_country":         getattr(target_job, "client_country", None),
            "hourly_rate_max":        getattr(target_job, "hourly_rate_max", None),
            "hourly_rate_min":        getattr(target_job, "hourly_rate_min", None),
            "fixed_budget":           getattr(target_job, "fixed_budget", None),
        }
        t_category = (target_snap.get("category") or "").strip().lower()
        t_spend    = _spend_tier_label(_parse_spend_usd(target_snap.get("client_total_spent_detail")))
        t_rate     = _rate_band_label(target_snap)
        t_country  = _country_bucket_label(target_snap.get("client_country"))
        # Service domain of the target. TITLE-FIRST: the title is the cleanest
        # statement of what the job IS (a "WordPress … + Landing Pages" posting is
        # web-dev even if the body also mentions SEO). Only fall back to the body
        # when the title classifies to nothing. This is the PRIMARY "same kind of
        # work" signal and gates out cross-domain matches (PPC/SEO vs web-dev).
        _t_title = getattr(target_job, "title", None)
        t_domains  = _job_domains(_t_title) or _job_domains(
            _t_title,
            getattr(target_job, "description_full", None) or getattr(target_job, "description_snippet", None),
            getattr(target_job, "keywords", None),
            t_category,
        )

        # Load all proposals that have a snapshot
        all_proposals = session.query(Proposal).filter(
            Proposal.job_snapshot_json.isnot(None),
            Proposal.job_id != job_id,          # exclude the target job itself
        ).all()

        # 'invited' is a positive signal too — the client picked Artem to apply,
        # which is stronger than a cold submission. Treated as winner-class
        # alongside replied/interviewing/hired.
        _POSITIVE_STATUSES = {"invited", "replied", "interviewing", "hired"}
        _COLD_STATUSES     = {"ghosted", "expired", "declined"}

        scored = []
        for p in all_proposals:
            try:
                snap = _json_mod.loads(p.job_snapshot_json)
            except Exception:
                continue

            score = 0
            p_category = (snap.get("category") or "").strip().lower()
            p_spend    = _spend_tier_label(_parse_spend_usd(snap.get("client_total_spent_detail")))
            p_rate     = _rate_band_label(snap)
            p_country  = _country_bucket_label(snap.get("client_country"))
            # Proposal's service domain — TITLE-FIRST (same rationale as target),
            # falling back to the sent-letter preview + category only when the
            # snapshot title classifies to nothing.
            p_domains  = _job_domains(snap.get("title")) or _job_domains(
                snap.get("title"), (p.sent_text or "")[:600], p_category)

            # HARD GATE: when BOTH jobs have a known domain and they don't overlap,
            # they are NOT the same kind of work — skip regardless of commercial
            # overlap. This is what stops a web-dev job matching PPC/SEO proposals.
            domain_overlap = t_domains & p_domains
            if t_domains and p_domains and not domain_overlap:
                continue

            # Domain match is the PRIMARY signal now (+4), then category, then the
            # commercial attributes as weak tie-breakers. Max = 4+3+1+1+1 = 10.
            if domain_overlap:
                score += 4
            if t_category and p_category and t_category == p_category:
                score += 3
            if t_rate and p_rate and t_rate == p_rate:
                score += 1
            if t_spend and p_spend and t_spend == p_spend:
                score += 1
            if t_country and p_country and t_country == p_country:
                score += 1

            # Require a real topical signal: at least a domain overlap OR a
            # category match. Commercial-only overlap (rate/spend/country) is NOT
            # "similar" — that was the old false-positive source.
            if not domain_overlap and not (t_category and p_category and t_category == p_category):
                continue

            snapshot_title = snap.get("title") or ""
            # client_reply_text is the strongest "this letter landed" signal —
            # the client actually wrote back. We send a 300-char preview so the
            # Generator can both (a) weight these as the top tier and (b) show
            # Claude the kind of response language a past letter triggered.
            reply_excerpt = (p.client_reply_text or "")[:300] if p.client_reply_text else ""
            scored.append({
                "proposal_id":      p.id,
                "job_id":           p.job_id,
                "job_title":        snapshot_title,
                "status":           p.status,
                "similarity_score": score,
                "domains":          sorted(p_domains),
                "domain_match":     bool(domain_overlap),
                "sent_text_preview": (p.sent_text or "")[:400],
                "client_reply_text": reply_excerpt,
                "has_client_reply":  bool(reply_excerpt),
                "outcome_signal":   (
                    "positive" if p.status in _POSITIVE_STATUSES else
                    "cold"     if p.status in _COLD_STATUSES else
                    "pending"
                ),
                "submitted_at": p.submitted_at.isoformat() if p.submitted_at else None,
            })

        # Sort by similarity desc, then prefer positive outcomes at equal score
        # 'invited' sits between replied and sent: client picked Artem (stronger
        # than a cold sent) but client has NOT yet responded post-submission
        # (weaker than replied).
        _STATUS_RANK = {"hired": 0, "interviewing": 1, "replied": 2, "invited": 3,
                        "sent": 4, "viewed": 5, "ghosted": 6, "expired": 7,
                        "declined": 8, "withdrawn": 9, "draft": 10}
        scored.sort(key=lambda x: (
            -x["similarity_score"],
            _STATUS_RANK.get(x["status"], 99),
        ))

        top = scored[:10]
        positive_count = sum(1 for r in top if r["outcome_signal"] == "positive")
        cold_count     = sum(1 for r in top if r["outcome_signal"] == "cold")

        return {
            "results":        top,
            "positive_count": positive_count,
            "cold_count":     cold_count,
            "total_matched":  len(scored),
            "target_domains": sorted(t_domains),
            "max_score":      10,
        }


@app.get("/proposals/{proposal_id}")
def get_proposal(proposal_id: int):
    with Session(engine) as session:
        p = session.get(Proposal, proposal_id)
        if not p:
            raise HTTPException(status_code=404, detail="Proposal not found")
        return _serialize_proposal(p)


@app.post("/proposals")
def create_proposal(data: dict):
    job_id = data.get("job_id")
    sent_text = (data.get("sent_text") or "").strip()
    if not job_id or not sent_text:
        raise HTTPException(status_code=400, detail="job_id and sent_text are required")

    status = (data.get("status") or "sent").strip()
    if status not in PROPOSAL_VALID_STATUSES:
        raise HTTPException(
            status_code=400,
            detail=f"status must be one of {sorted(PROPOSAL_VALID_STATUSES)}",
        )

    with Session(engine) as session:
        job = session.get(Job, job_id)
        if not job:
            raise HTTPException(status_code=404, detail=f"Job {job_id} not found")

        # If a proposal already exists for this job, update it instead of
        # creating a duplicate. Single proposal per job is the v1 model.
        existing = session.query(Proposal).filter_by(job_id=job_id).first()
        if existing:
            existing.sent_text = sent_text
            existing.status = status
            existing.status_updated_at = datetime.now(timezone.utc)
            # Refresh the snapshot — the user might have re-enriched and is saving again
            existing.job_snapshot_json = _snapshot_job(job)
            # analysis_json is immutable — never overwrite a snapshot that was
            # recorded at the original time of submission.
            session.commit()
            session.refresh(existing)
            return _serialize_proposal(existing)

        # Resolve analysis_json: body takes precedence; fall back to the most
        # recent analyser run cached on the Job (set by POST /jobs/{id}/analysis).
        raw_analysis = data.get("analysis_json")
        if raw_analysis:
            # Frontend sends a plain dict; serialise to string for storage.
            analysis_json_str = (
                _json_mod.dumps(raw_analysis, ensure_ascii=False)
                if isinstance(raw_analysis, dict) else str(raw_analysis)
            )
        elif job.last_analysis_json:
            analysis_json_str = job.last_analysis_json
        else:
            analysis_json_str = None

        p = Proposal(
            job_id=job_id,
            sent_text=sent_text,
            status=status,
            sent_at=datetime.now(timezone.utc),
            status_updated_at=datetime.now(timezone.utc),
            job_snapshot_json=_snapshot_job(job),
            client_reply_text=(data.get("client_reply_text") or None),
            contract_value=(data.get("contract_value") or None),
            notes=(data.get("notes") or None),
            analysis_json=analysis_json_str,
        )
        session.add(p)
        session.commit()
        session.refresh(p)
        return _serialize_proposal(p)


@app.put("/proposals/{proposal_id}")
def update_proposal(proposal_id: int, data: dict):
    with Session(engine) as session:
        p = session.get(Proposal, proposal_id)
        if not p:
            raise HTTPException(status_code=404, detail="Proposal not found")

        if "status" in data:
            new_status = (data["status"] or "").strip()
            if new_status not in PROPOSAL_VALID_STATUSES:
                raise HTTPException(
                    status_code=400,
                    detail=f"status must be one of {sorted(PROPOSAL_VALID_STATUSES)}",
                )
            _changed_at = datetime.now(timezone.utc)
            p.status = new_status
            p.status_updated_at = _changed_at
            if new_status == "hired" and p.hired_at is None:     # Task 22: the hire month for "hires and revenue"
                p.hired_at = _changed_at
        if "sent_text" in data:
            txt = (data["sent_text"] or "").strip()
            if not txt:
                raise HTTPException(status_code=400, detail="sent_text cannot be empty")
            p.sent_text = txt
        if "client_reply_text" in data:
            p.client_reply_text = (data["client_reply_text"] or None)
            # Convenience: if a reply is being added and status is still "sent",
            # bump it to "replied" automatically.
            if data["client_reply_text"] and p.status == "sent":
                p.status = "replied"
                p.status_updated_at = datetime.now(timezone.utc)
        if "contract_value" in data:
            p.contract_value = (data["contract_value"] or None)
        if "contract_type" in data:                                # Task 22
            p.contract_type = _fit.clean_hire({"contract_type": data["contract_type"]})["contract_type"]
        if "notes" in data:
            p.notes = (data["notes"] or None)
        if "bid_amount" in data:
            p.bid_amount   = (str(data["bid_amount"]).strip() if data["bid_amount"] is not None else None)
            p.bid_currency = ((data.get("bid_currency") or "USD").strip() if data["bid_amount"] is not None else None)

        session.commit()
        session.refresh(p)
        return _serialize_proposal(p)


@app.post("/proposal-submitted")
def record_proposal_submitted(data: dict):
    """
    Record an auto-captured proposal submission from the Chrome extension.
    Called when a user clicks "Submit proposal" on Upwork and we detect it.

    Args:
        job_id (int): Database job ID (not upwork_job_id)
        bid_amount (str): Bid amount as string, e.g. "4500"
        bid_currency (str): Currency code, e.g. "USD"
        submitted_at (str): ISO 8601 timestamp of submission
        sent_text (str): (optional) The proposal cover letter text
        upwork_proposal_id (str): (optional) Upwork's own numeric proposal id,
            when the post-submit redirect landed on /nx/proposals/<id> — the
            durable match key for /proposal-status-sync, immune to the job
            title drift that breaks the title fallback.
    """
    job_id = data.get("job_id")
    bid_amount = (data.get("bid_amount") or "").strip()
    bid_currency = (data.get("bid_currency") or "").strip()
    submitted_at_str = (data.get("submitted_at") or "").strip()
    upwork_proposal_id = (data.get("upwork_proposal_id") or "").strip() or None

    if not job_id or not bid_amount or not bid_currency or not submitted_at_str:
        raise HTTPException(
            status_code=400,
            detail="job_id, bid_amount, bid_currency, and submitted_at are required"
        )

    try:
        submitted_at = datetime.fromisoformat(submitted_at_str.replace('Z', '+00:00'))
    except (ValueError, AttributeError):
        raise HTTPException(status_code=400, detail="Invalid submitted_at timestamp")

    with Session(engine) as session:
        job = session.get(Job, job_id)
        if not job:
            raise HTTPException(status_code=404, detail=f"Job {job_id} not found")

        # Find or create proposal for this job
        existing = session.query(Proposal).filter_by(job_id=job_id).first()
        if existing:
            # Update with submission info (preserve client_reply_text, notes, etc.)
            existing.bid_amount = bid_amount
            existing.bid_currency = bid_currency
            existing.submitted_at = submitted_at
            if upwork_proposal_id:
                existing.upwork_proposal_id = upwork_proposal_id
            # Overwrite the cover letter with the actual submitted text when
            # the scraper found one — the in-app draft may be slightly older
            # than what was finally sent on Upwork.
            scraped_sent_text = (data.get("sent_text") or "").strip()
            if scraped_sent_text:
                existing.sent_text = scraped_sent_text
            # Status promotion on submit:
            #   - draft → invited (if the letter is a thank-you-for-the-invite response)
            #   - draft → sent   (otherwise)
            #   - already 'sent' → 'invited' (catch case where the existing row
            #     was a placeholder created before the cover letter landed)
            if existing.status in ("draft", "sent"):
                effective_text = scraped_sent_text or existing.sent_text
                new_status = "invited" if _is_invite_response(effective_text) else (
                    "sent" if existing.status == "draft" else existing.status
                )
                if new_status != existing.status:
                    existing.status = new_status
                    existing.status_updated_at = datetime.now(timezone.utc)
            # T9, record-only: snapshot the analyser verdict the proposal went out under.
            # Only when empty (immutable once set) and only if the analysis predates the submission.
            _calibration.fill_snapshot(existing, job, submitted_at)
            _linked = _generations.link_latest(session, Generation, existing, submitted_at)   # T10, record-only (also carries the T13 style variant)
            _bid_signals.fill_snapshot(existing, job, submitted_at)                  # T12, record-only
            _letters_exp.fill_snapshot(existing, job, _linked, submitted_at)        # Task 14 G, record-only (after T12: needs connects_bid)
            _fit.fill_snapshot(existing, _linked, submitted_at)                     # Task 22, record-only
            session.commit()
            session.refresh(existing)
            return _serialize_proposal(existing)

        # Create new proposal with minimal data from submission
        sent_text = (data.get("sent_text") or "").strip() or "(submitted via Upwork)"
        # Promote to 'invited' when the letter reads as a response to an invite.
        initial_status = "invited" if _is_invite_response(sent_text) else "sent"
        p = Proposal(
            job_id=job_id,
            sent_text=sent_text,
            status=initial_status,
            sent_at=datetime.now(timezone.utc),
            status_updated_at=datetime.now(timezone.utc),
            bid_amount=bid_amount,
            bid_currency=bid_currency,
            submitted_at=submitted_at,
            upwork_proposal_id=upwork_proposal_id,
            job_snapshot_json=_snapshot_job(job),
            analysis_json=_calibration.snapshot_text(job, submitted_at),  # T9: record-only
        )
        session.add(p)
        session.commit()
        session.refresh(p)
        _linked = _generations.link_latest(session, Generation, p, submitted_at)   # T10, record-only (also carries the T13 style variant)
        _bid_signals.fill_snapshot(p, job, submitted_at)                  # T12, record-only
        _letters_exp.fill_snapshot(p, job, _linked, submitted_at)        # Task 14 G, record-only
        _fit.fill_snapshot(p, _linked, submitted_at)                     # Task 22, record-only
        session.commit()
        return _serialize_proposal(p)


@app.delete("/proposals/{proposal_id}")
def delete_proposal(proposal_id: int):
    with Session(engine) as session:
        p = session.get(Proposal, proposal_id)
        if not p:
            raise HTTPException(status_code=404, detail="Proposal not found")
        session.delete(p)
        session.commit()
        return {"ok": True, "deleted_id": proposal_id}


# ── Proposals sync: scraped-title guard and coverage (audit 2026-10-29, T5) ─────
# Extension <= 5.15 sent the row's age line ("last week", "last month", "2
# quarters ago") as the row's TITLE for every proposal older than about a week.
# Here that string went into `Job.title.ilike('%last week%')`, which matches any
# job whose title merely contains those words. Until every browser runs 5.16+,
# an age is treated as "no title" so it can never pick a proposal.
_REL_TIME_TITLE_RE = re.compile(
    r"^(?:"
    r"(?:last|this|next|previous|earlier)\s+(?:second|minute|hour|day|week|weekend|month|quarter|year)"
    r"|yesterday|today|tomorrow|just now|now|a moment ago"
    r"|(?:about\s+|over\s+|almost\s+)?(?:a|an|one|a few|a couple of|\d+)\s+(?:second|minute|hour|day|week|month|quarter|year)s?\s+(?:ago|earlier)"
    r")$",
    re.IGNORECASE,
)
_HEADER_COUNT_RE = re.compile(r"submitted\s+proposals\s*\(\s*(\d{1,5})\s*\)", re.IGNORECASE)


def _clean_scraped_title(title) -> str:
    """The scraped title, or '' when it is only a relative time."""
    t = re.sub(r"\s+", " ", str(title or "")).strip()
    if not t or _REL_TIME_TITLE_RE.match(t):
        return ""
    return t


def _sync_header_count(data: dict):
    """How many submitted proposals Upwork said exist, or None.

    Extension 5.16+ sends `header_count`. Older runs still carry the heading text
    ("Submitted proposals  (94)") in scroll.pager.section.headText, so the number
    is recoverable for them too.
    """
    raw = data.get("header_count")
    try:
        n = int(raw)
        if 0 < n < 100000:
            return n
    except (TypeError, ValueError):
        pass
    pager = ((data.get("scroll") or {}).get("pager") or {}) if isinstance(data.get("scroll"), dict) else {}
    for cand in (pager.get("headerCount"), ((pager.get("section") or {}).get("headText"))):
        if isinstance(cand, int) and 0 < cand < 100000:
            return cand
        if isinstance(cand, str):
            m = _HEADER_COUNT_RE.search(cand)
            if m and int(m.group(1)) > 0:
                return int(m.group(1))
    return None


def _sync_coverage(rows_scraped: int, header_count):
    """rows read / rows Upwork says exist, rounded; None when the count is unknown."""
    if not header_count:
        return None
    return round(rows_scraped / header_count, 4)


@app.post("/proposal-status-sync")
def proposal_status_sync(data: dict):
    """
    Batch-update Proposal statuses from a scrape of Upwork's /nx/proposals/
    "Submitted proposals" page. Each row has:
      - upwork_proposal_id (optional — Upwork's own numeric proposal id, from
        the row's /nx/proposals/<id> link — the durable match key, immune to
        job-title drift; only present when captured at submit time)
      - upwork_job_id (optional — extracted from the job-link href)
      - job_title     (used as fallback match key)
      - viewed        (boolean — true if "Viewed by client" was shown)
      - initiated_at  (string, currently informational only)

    For each row we match a Proposal in our DB by upwork_proposal_id (direct)
    first, then upwork_job_id (Job → Proposal), then by job title. When
    viewed=true AND the Proposal's status is 'sent' or 'draft', we promote it
    to 'viewed'. Existing 'replied' / 'hired' / etc. statuses are NOT
    downgraded — the user (or the scrape of later tabs) handles those
    independently.
    """
    rows = data.get("rows") or []
    if not isinstance(rows, list):
        raise HTTPException(status_code=400, detail="`rows` must be a list")

    scanned = len(rows)
    updated = 0
    newly_viewed = 0
    not_matched = []

    # Statuses we're willing to PROMOTE to 'viewed'. Anything past 'viewed'
    # in the funnel (replied/interviewing/hired/etc.) stays put.
    _PROMOTABLE_TO_VIEWED = {"draft", "sent"}

    with Session(engine) as session:
        for row in rows:
            if not isinstance(row, dict):
                continue
            upwork_job_id = (row.get("upwork_job_id") or "").lstrip("~").strip()
            upwork_proposal_id = (row.get("upwork_proposal_id") or "").strip()
            job_title = _clean_scraped_title(row.get("job_title"))
            viewed = bool(row.get("viewed"))

            # 0) Strongest possible match: Upwork's own numeric proposal id,
            #    direct to Proposal — no Job lookup, no title involved at all.
            #    Immune to the client editing the job post title after
            #    submission (the exact failure mode that broke steps 1/2 for
            #    job 12755 — see WORKLOG.md). Only populated for proposals
            #    submitted since this field was added and where Upwork's
            #    post-submit redirect happened to land on the specific-
            #    proposal URL — most rows still fall through to steps 1/2.
            matched_proposal = None
            matched_job = None
            if upwork_proposal_id:
                matched_proposal = (
                    session.query(Proposal)
                    .filter_by(upwork_proposal_id=upwork_proposal_id)
                    .first()
                )

            # 1) Match by upwork_job_id → Job → Proposal
            if not matched_proposal and upwork_job_id:
                matched_job = session.query(Job).filter(
                    or_(
                        Job.upwork_job_id == upwork_job_id,
                        Job.upwork_job_id == "~" + upwork_job_id,
                    )
                ).first()
                if matched_job:
                    matched_proposal = (
                        session.query(Proposal)
                        .filter_by(job_id=matched_job.id)
                        .first()
                    )

            # 2) Fallback: match by title. CRITICAL: the same job title can map
            #    to MULTIPLE Job rows (the listener occasionally captures a job
            #    twice under different numeric ids, so upwork_job_id dedup misses
            #    it). Taking .first() Job and then ITS proposal silently fails
            #    when the duplicate without a proposal sorts first — the viewed
            #    flag never reaches the real Proposal. So gather ALL jobs sharing
            #    the title (exact, then fuzzy) and pick the one that actually has
            #    a Proposal, preferring a promotable (sent/draft) one.
            if not matched_proposal and job_title:
                candidate_jobs = (
                    session.query(Job).filter(Job.title.ilike(job_title)).all()
                    or session.query(Job).filter(Job.title.ilike(f"%{job_title[:60]}%")).all()
                )
                best = None
                for cj in candidate_jobs:
                    p = session.query(Proposal).filter_by(job_id=cj.id).first()
                    if not p:
                        continue
                    # Prefer a proposal we can actually promote; otherwise keep
                    # the first proposal found as a fallback so we still match.
                    if p.status in _PROMOTABLE_TO_VIEWED:
                        matched_job, matched_proposal = cj, p
                        break
                    if best is None:
                        best = (cj, p)
                if not matched_proposal and best:
                    matched_job, matched_proposal = best

            if not matched_proposal:
                not_matched.append({"upwork_job_id": upwork_job_id, "job_title": job_title})
                continue

            # Promote sent/draft → viewed when Upwork reports the client viewed it.
            # Never downgrade later-stage statuses.
            if viewed and matched_proposal.status in _PROMOTABLE_TO_VIEWED:
                matched_proposal.status = "viewed"
                matched_proposal.status_updated_at = datetime.now(timezone.utc)
                updated += 1
                newly_viewed += 1

        # Record that this sync RAN — unconditionally, including runs that
        # scraped nothing or matched nothing. See SyncRun's docstring: without
        # this row, "the client viewed nothing" and "the tracker was not
        # looking" are the same observation, which is what let an 11.6-day
        # detection blackout pass unnoticed in August. Wrapped so a logging
        # failure can never break the sync itself.
        # The outcome of this write is surfaced in the RESPONSE, not only stdout.
        # A logging failure that only prints is invisible to anyone not watching
        # the server terminal, and that invisibility burned a full day of
        # diagnosis on 2026-09-16 while the endpoint kept returning 200 and
        # writing nothing. flush() forces the INSERT here so a failure is caught
        # by this except rather than surfacing later at commit().
        _sync_run_error = None
        # Failed/empty reports (scroll.failed, no rows) have nothing to measure.
        _header_count = _sync_header_count(data) if scanned else None
        _coverage = _sync_coverage(scanned, _header_count)
        try:
            session.add(SyncRun(
                leg="proposals-list",
                rows_scraped=scanned,
                matched=scanned - len(not_matched),
                not_matched=len(not_matched),
                newly_viewed=newly_viewed,
                scroll_json=_json_mod.dumps(data.get("scroll")) if data.get("scroll") else None,
                header_count=_header_count,
                coverage=_coverage,
            ))
            session.flush()
        except Exception as e:
            _sync_run_error = f"{type(e).__name__}: {e}"
            print(f"[sync_runs] could not record run: {_sync_run_error}")
            session.rollback()

        try:
            session.commit()
        except Exception as e:
            _sync_run_error = f"commit {type(e).__name__}: {e}"
            print(f"[sync_runs] commit failed: {_sync_run_error}")

    return {
        "sync_run_logged": _sync_run_error is None,
        "sync_run_error": _sync_run_error,
        "scanned": scanned,
        "header_count": _header_count,
        "coverage": _coverage,
        "updated": updated,
        "newly_viewed": newly_viewed,
        "not_matched_count": len(not_matched),
        # Cap the not_matched list in the response so a huge mismatch doesn't
        # bloat the log; the user only needs a sample for diagnosis.
        "not_matched_sample": not_matched[:10],
    }


@app.get("/sync-runs")
def list_sync_runs(limit: int = Query(50, ge=1, le=500), leg: Optional[str] = Query(None)):
    """Recent proposal-status sync attempts, newest first.

    Exists so "have my proposals actually been checked lately?" is answerable.
    A gap in `ts` means the sync did not run; a run of rows with rows_scraped=0
    means it ran and the scraper saw nothing.
    """
    with Session(engine) as session:
        q = session.query(SyncRun)
        if leg:
            q = q.filter(SyncRun.leg == leg)
        runs = q.order_by(SyncRun.ts.desc()).limit(limit).all()
        return {
            "count": len(runs),
            "runs": [{
                "id": r.id,
                "ts": r.ts.isoformat() if r.ts else None,
                "leg": r.leg,
                "rows_scraped": r.rows_scraped,
                "matched": r.matched,
                "not_matched": r.not_matched,
                "newly_viewed": r.newly_viewed,
                "header_count": r.header_count,
                "coverage": r.coverage,
                "scroll": _json_mod.loads(r.scroll_json) if r.scroll_json else None,
            } for r in runs],
        }


@app.get("/outcomes-activity")
def outcomes_activity(since: Optional[str] = Query(None, description="ISO timestamp — count status changes after this")):
    """
    Counts of proposal status changes since `since`, by status. Drives the
    new-activity dots RELIABLY: the frontend polls this, so a sync that ran
    while the dashboard was closed still lights the dot on next load —
    unlike the live cockpit:status:synced event, which requires the tab to
    be open at the exact moment the sync finishes.
    """
    try:
        since_dt = datetime.fromisoformat((since or "").replace("Z", "+00:00"))
        if since_dt.tzinfo is None:
            since_dt = since_dt.replace(tzinfo=timezone.utc)
    except (ValueError, AttributeError):
        since_dt = datetime.now(timezone.utc) - timedelta(days=7)

    _SIGNAL_STATUSES = {"viewed", "replied", "interviewing", "hired", "invited"}
    counts = {}
    with Session(engine) as session:
        rows = session.query(Proposal).filter(Proposal.status_updated_at.isnot(None)).all()
        for p in rows:
            if p.status not in _SIGNAL_STATUSES:
                continue
            ts = p.status_updated_at
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            if ts > since_dt:
                counts[p.status] = counts.get(p.status, 0) + 1
    return {"since": since_dt.isoformat(), "counts": counts, "total": sum(counts.values())}


# ── Helpers for inbox reply-matching (Upwork inbox shows client NAME, not the
# job title — so we join on the cover-letter greeting name) ──────────────────
_MSG_NONTITLE_RE = re.compile(r'^(?:\d|mon\b|tue|wed|thu|fri|sat|sun|today|yesterday)', re.I)
_MSG_STOPWORDS = {
    "llc", "ltd", "inc", "gmbh", "the", "and", "for", "you", "with", "d.o.o",
    "services", "digital", "concierge", "creative", "labs", "ventures",
    "providers", "online", "training", "agency", "marketing", "group",
    "studio", "media", "solutions", "corp", "team", "sun",
}


def _greeting_name(text: str) -> "str | None":
    """Pull the greeting first-name from a cover letter: 'Hi Susie - …' → 'susie'."""
    m = re.match(r"\s*(?:hi|hello|hey|dear)\s+([A-Za-z][A-Za-z'\-]{1,30})", (text or ""), re.I)
    return m.group(1).lower() if m else None


def _msg_identity_tokens(client_name: str, job_title: str) -> set:
    """Name tokens from the inbox row (both fields — the scraper mislabels them),
    dropping avatar initials (BF/CA), dates/timestamps, and generic company words."""
    out = set()
    for t in re.split(r"[,\s]+", f"{client_name or ''} {job_title or ''}"):
        t = t.strip().strip(".")
        if len(t) < 3:
            continue
        if re.fullmatch(r"[A-Z]{2,4}", t):      # avatar monogram like "BF"
            continue
        if re.search(r"\d", t):                  # dates / timestamps
            continue
        low = t.lower()
        if low in _MSG_STOPWORDS:
            continue
        out.add(low)
    return out


# ── Room evidence (messages sync, room walk v5) ─────────────────────────────
# The extension OBSERVES each room it visits — ids found in the room's own panel
# and header-title candidates — and caches those observations per room. These
# helpers RESOLVE the observations to at most one proposal. They are pure
# functions over plain data, so tests/test_room_evidence.py can run them against
# the real DB without the endpoint's side effects.
_ROOM_TITLE_MIN_LEN = 20


def _build_room_index(pairs, title_job_counts):
    """pairs: iterable of (proposal_id, upwork_proposal_id, job_upwork_id, job_title).
    title_job_counts: {title.strip().lower(): number of jobs with that title},
    counted over ALL jobs, not just ones with proposals."""
    by_pid, by_jid, by_title = {}, {}, {}
    for pid, up_pid, j_uid, j_title in pairs:
        if up_pid and str(up_pid).strip():
            by_pid.setdefault(str(up_pid).strip(), set()).add(pid)
        if j_uid and str(j_uid).strip():
            by_jid.setdefault(str(j_uid).lstrip("~").strip(), set()).add(pid)
        if j_title and j_title.strip():
            by_title.setdefault(j_title.strip().lower(), set()).add(pid)
    return {"by_pid": by_pid, "by_jid": by_jid, "by_title": by_title,
            "title_job_counts": title_job_counts}


# Chrome the room header prints alongside the real job title. Observed verbatim
# in room_titles: ['Notifications', 'Opportunities', 'More options', 'AEO Expert
# for Backlink Building'] — three nav labels and the one thing we want.
_ROOM_CHROME_TITLES = {
    "notifications", "opportunities", "more options", "more call options",
    "messages", "artem yatsuk", "settings", "help", "search",
}


def _room_job_title(row, fallback=""):
    """The real job title from a room header, or '' if none is identifiable.

    Prefers room_titles (read inside the room) over the list row's job_title,
    which for some rooms is the CLIENT name rather than the job — the Sinking
    Birdies row carried job_title "Sinking Birdies".
    """
    for t in (row.get("room_titles") or []):
        t = (t or "").strip()
        if len(t) < 8 or len(t) > 200:
            continue
        if t.lower() in _ROOM_CHROME_TITLES:
            continue
        if _MSG_NONTITLE_RE.match(t):          # dates: "Wednesday, Sep 23"
            continue
        return t
    fb = (fallback or "").strip()
    return fb if len(fb) >= 8 and not _MSG_NONTITLE_RE.match(fb) else ""


# "I'd like to invite you to review the job I've posted" (Idan Tohami, 8 Oct).
# Matched only against the EARLIEST message, and only when the client spoke
# first — the two together are what distinguish an invite from Artem's own
# application. A client writing "thanks for applying, I'd like to invite you to
# interview" later in a thread is not an invite to apply.
_INVITE_PHRASE_RE = re.compile(
    r"\b(?:invite|inviting|invitation)\b[^.!?]{0,60}\b(?:you|apply|applying|proposal|review|submit)\b"
    r"|\b(?:you|you'?re|youve|you have been)\s+(?:are\s+)?invited\b"
    r"|\bsent\s+you\s+an?\s+invit", re.I)


def _looks_like_invite(row):
    """Did the CLIENT open this conversation by inviting Artem?"""
    msgs = row.get("recent_messages") or []
    if not msgs:
        return False
    first = msgs[0] or {}
    if (first.get("from") or "").lower() != "client":
        return False                      # Artem spoke first: his own application
    return bool(_INVITE_PHRASE_RE.search(first.get("text") or ""))


# Upwork proposal ids are Twitter-style snowflakes: (id >> 22) is milliseconds
# since 2010-11-04T01:42:54.657Z. Checked 2026-10-13 against all 109 proposals
# with both an id and a recorded submit time: every one within seconds.
_UPWORK_ID_EPOCH_MS = 1288834974657


def _upwork_id_time(upwork_proposal_id):
    """When Upwork created this proposal, from its id; None when not decodable."""
    try:
        n = int(str(upwork_proposal_id).strip())
    except (TypeError, ValueError):
        return None
    t = datetime.fromtimestamp(((n >> 22) + _UPWORK_ID_EPOCH_MS) / 1000, timezone.utc)
    if t.year < 2015 or t > datetime.now(timezone.utc) + timedelta(days=1):
        return None                       # not a snowflake after all
    return t


def _auto_capture_from_room(session, row, job_title, client_name):
    """Create Job + Proposal for a room carrying an Upwork proposal id we don't have.

    Returns a summary dict, or None when the row does not qualify. Requires an
    exact Upwork proposal id — see the call site for why nothing fuzzier is
    allowed to create rows.
    """
    ids = [str(x).strip() for x in (row.get("room_proposal_ids") or []) if str(x).strip()]
    if len(ids) != 1:
        return None                       # none, or contradictory evidence
    upw_id = ids[0]
    if session.query(Proposal).filter_by(upwork_proposal_id=upw_id).first() is not None:
        return None                       # already known under this id

    title = _room_job_title(row, job_title)
    if not title:
        return None                       # nothing identifiable to file it under

    job = session.query(Job).filter(Job.title.ilike(title)).first()
    created_job = False
    if job is None:
        # jobs.raw_message is NOT NULL and normally holds the Telegram post this
        # job arrived in. An invite never came through the feed, so there is no
        # original message — say exactly that rather than leave a blank row
        # someone later mistakes for a capture failure.
        job = Job(
            title=title,
            raw_message=(f"[auto-captured from the Upwork messages room on "
                         f"{datetime.now(timezone.utc):%Y-%m-%d}] "
                         f"client: {client_name or 'unknown'}. This job never came "
                         f"through the job feed - the conversation is the only record."),
            captured_at=datetime.now(timezone.utc),
            source="room",
        )
        session.add(job)
        session.flush()                   # need job.id
        created_job = True

    invited = _looks_like_invite(row)
    last_from_client = bool(row.get("last_from_client"))
    now = datetime.now(timezone.utc)
    proposal = Proposal(
        job_id=job.id,
        # No letter of ours exists — it was sent on Upwork, not generated here.
        sent_text="",
        status="replied" if last_from_client else "sent",
        sent_at=now,
        # The dashboard files a proposal under submitted_at (else sent_at). A
        # room found today can hold a proposal from last December: without this
        # three old threads found on 2026-10-12 counted as that week's
        # submissions, views and replies (Week 42: 4 "replies", none real).
        submitted_at=_upwork_id_time(upw_id),
        status_updated_at=_reply_seen_at(row, now) if last_from_client else now,
        upwork_proposal_id=upw_id,
        is_invited=invited,
        auto_captured=True,
    )
    session.add(proposal)
    session.flush()
    print(f"[messages-sync] auto-captured proposal {proposal.id} "
          f"(upwork {upw_id}, job {job.id} {'new' if created_job else 'existing'}, "
          f"invited={invited}): {title[:60]}")
    return {"proposal_id": proposal.id, "job_id": job.id, "job_title": title[:80],
            "upwork_proposal_id": upw_id, "invited": invited,
            "created_job": created_job, "status": proposal.status}


def _resolve_room_evidence(row, idx):
    """Resolve a room's observations to exactly one proposal, or none.

    Returns (proposal_id | None, via | None, ambiguous_proposal_ids).

    All evidence must agree. If the room's ids and titles point at two different
    proposals nothing is matched: the observations contradict each other, so
    none of them can be trusted.

    A title only counts when it is long enough to be specific AND belongs to
    exactly one job in the whole jobs table. Generic titles recur across
    unrelated clients -- the DB holds five jobs titled "Google Ads Specialist"
    -- and a room for an untracked job with a common title must never be pinned
    to a tracked job that merely shares it.
    """
    found = {}   # proposal id -> strongest path that produced it
    for up_pid in row.get("room_proposal_ids") or []:
        for pid in idx["by_pid"].get(str(up_pid).strip(), ()):
            found.setdefault(pid, "room_proposal_id")
    for j_uid in row.get("room_job_ids") or []:
        for pid in idx["by_jid"].get(str(j_uid).lstrip("~").strip(), ()):
            found.setdefault(pid, "room_job_id")
    for t in row.get("room_titles") or []:
        key = (t or "").strip().lower() if isinstance(t, str) else ""
        if len(key) < _ROOM_TITLE_MIN_LEN or idx["title_job_counts"].get(key, 0) != 1:
            continue
        hits = idx["by_title"].get(key, set())
        if len(hits) == 1:
            found.setdefault(next(iter(hits)), "room_title")
    if len(found) == 1:
        (pid, via), = found.items()
        return pid, via, []
    return None, None, sorted(found)


def _first_client_message_at(msgs) -> "datetime | None":
    """The earliest timestamp among the CLIENT's messages in a scraped thread,
    or None when the extension gave us none.

    Extension 5.14 attaches `at` to each message group, built from Upwork's day
    divider ("Wednesday, Oct 14") and the "7:56 PM" on the group header — both
    of which the parser used to discard as UI noise. That is what makes it
    possible to say when a client FIRST wrote, rather than when a sync noticed.

    Artem's own messages are skipped: a thread he opened does not become a reply
    because he wrote in it.
    """
    best = None
    for m in msgs or []:
        if not isinstance(m, dict) or m.get("from") != "client":
            continue
        raw = str(m.get("at") or "").strip()
        if not raw:
            continue
        try:
            dt = datetime.fromisoformat(raw)
        except (ValueError, TypeError):
            continue
        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
        if best is None or dt < best:
            best = dt
    return best


def _reply_seen_at(row: dict, now: datetime) -> datetime:
    """When a reply found by the inbox sync should be dated: the conversation's
    last activity, read from the inbox list by the extension (v5.2+), when it is
    in the past — otherwise the sync time, as before.

    Why: Outcomes sorts by status_updated_at, shown as "reply seen". A reply the
    sync only discovers late was stamped with the sync time — on 2026-09-30 a July
    Galactic Fed reply ("your profile really stood up…"), found when a mis-scrolled
    sync read old conversations, jumped to the top of the list as if it were new.
    """
    raw = (row.get("last_activity_at") or "").strip() if isinstance(row, dict) else ""
    if raw:
        try:
            t = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            if t.tzinfo is None:
                t = t.replace(tzinfo=timezone.utc)
            if t <= now:
                return t
        except (ValueError, TypeError):
            pass
    return now


def _as_utc(dt):
    """Stored datetimes come back naive (UTC); make them comparable."""
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


# Which status an outcome read from the client's own messages may replace. Never
# a downgrade, never over a hire or a withdrawal.
_OUTCOME_FROM = {
    "hired":        {"draft", "sent", "viewed", "invited", "replied", "interviewing", "ghosted", "expired", "declined"},
    "interviewing": {"draft", "sent", "viewed", "invited", "replied", "ghosted"},
    "declined":     {"draft", "sent", "viewed", "invited", "replied", "interviewing", "ghosted", "expired"},
}


# A "message" that is really the inbox LIST — other conversations' previews read
# as one message when the room panel took in the sidebar. 2026-09-30 18:38 UTC:
# proposals 234 and 248 got the whole sidebar as the client's reply (names,
# "You: …" previews, a Meet link), which the generator then quoted to the model
# as "client replied: …". A thread never prefixes Artem's lines with "You:", and
# bare weekday / M/D/YY lines are the list's row dates. Never stored as a reply,
# never read for an outcome.
_INBOX_LIST_LINE_RE = _re_mod.compile(r"(?m)^You:\s")
_INBOX_LIST_DATE_RE = _re_mod.compile(
    r"(?mi)^(?:\d{1,2}/\d{1,2}/\d{2,4}|monday|tuesday|wednesday|thursday|friday|saturday|sunday)\s*$")


def _looks_like_inbox_list(text) -> bool:
    t = str(text or "")
    return bool(_INBOX_LIST_LINE_RE.search(t)) or len(_INBOX_LIST_DATE_RE.findall(t)) >= 2


def _signal_from_client_messages(texts):
    """The outcome in what the CLIENT wrote, read newest message first: hired,
    interviewing or declined (the capture's own phrase lists), else None.

    Newest first so a later message wins — an interview invite followed by
    "we've selected another candidate" is a decline. Client-authored text only:
    Artem's own letters mention calls and audits, and the page's UI cards are
    not the client talking. Added 2026-09-30 for the free room re-read
    (extension 5.3), after Sofia Toro's decline went unrecorded.
    """
    for t in reversed([x for x in (texts or []) if x and str(x).strip()]):
        # Contract artifacts only — see the note on _HIRE_CONTRACT_SIGNALS.
        # This path reads what the CLIENT TYPED, which is the one place a hire
        # must never be inferred from wording.
        if any(rx.search(t) for rx in _HIRE_CONTRACT_SIGNALS):
            return "hired"
        if any(rx.search(t) for rx in _INTERVIEW_SIGNALS):
            return "interviewing"
        if any(rx.search(t) for rx in _DECLINE_SIGNALS):
            return "declined"
    return None


@app.post("/messages-status-sync")
def messages_status_sync(data: dict):
    """
    Batch-update Proposal statuses from a scrape of Upwork's `/nx/messages/`
    inbox. Each row has:
      - room_id, room_url      (the conversation URL)
      - client_name            (best-effort heuristic)
      - job_title              (best-effort heuristic)
      - has_unread             (bold/unread visual cue)

    A conversation EXISTING in the inbox for a job we have at sent / viewed
    / draft is strong evidence the client replied — we promote those rows
    to `replied`. We never downgrade later-stage statuses.
    """
    rows = data.get("rows") or []
    if not isinstance(rows, list):
        raise HTTPException(status_code=400, detail="`rows` must be a list")

    scanned = len(rows)
    updated = 0
    newly_replied = 0
    not_matched = []

    # 'invited' belongs here too: the client invited Artem, he applied, and now
    # a conversation exists in the inbox → the client wrote back → 'replied'
    # (rank 2) is a legitimate upgrade from 'invited' (rank 3). Without it, an
    # invited proposal never advances when the client actually responds.
    _PROMOTABLE_TO_REPLIED = {"draft", "sent", "viewed", "invited"}

    # 'ghosted' is an INFERENCE, not an observation. _auto_ghost_proposals sets
    # it after 10 days of nothing updating the row -- its own docstring (owner
    # audit 2026-08-31) says it has "always meant 'nothing updated this row for
    # 10 days' -- NOT 'the client ignored him'". A conversation in the inbox is
    # direct evidence of a reply, and evidence must override inference.
    #
    # Without this, any client who answers after day 10 is matched and then
    # silently discarded. Confirmed 2026-09-24: proposal 222 (job 13621, UNIHOST,
    # sent 2026-08-28, ghosted 2026-09-14) -- the client replied, a call was
    # booked, and the sync that saw it recorded nothing. Clients answering after
    # two weeks is ordinary, and for most of the 194 ghosted proposals the reply
    # detector was not running at all, so this is not an edge case.
    #
    # Deliberately stricter than _PROMOTABLE_TO_REPLIED: un-ghosting is allowed
    # only on EXACT evidence -- the job id read from the room, or an exact title
    # that identifies exactly one job with a proposal. The substring-title and
    # greeting-name paths stay fuzzy-promotion-only, because widening them to
    # 194 extra candidates would multiply the chance of promoting the wrong one.
    # 'replied' is never re-ghosted (the timer only touches status == 'sent'),
    # so this cannot flip back on the next sweep.
    _RESURRECTABLE_TO_REPLIED = {"ghosted"}
    redated = []   # replied proposals whose "reply seen" moved back to the conversation's date
    from_messages = []   # status changes read from the client's own messages (room re-read)
    # Room-evidence paths are exact too: an id read from the room's own panel,
    # or a title from its header that is unique across every job we know.
    _EXACT_MATCH_PATHS = {"job_id", "exact_title_unique",
                          "room_proposal_id", "room_job_id", "room_title"}
    resurrected = []

    # Pre-compute each promotable proposal's greeting name from its cover letter
    # ("Hi Susie …" → "susie"). Upwork's inbox shows the client/company NAME (not
    # the job title), so the reliable join is: proposal greeting name ↔ a name
    # token in the inbox row. Done once, outside the row loop.
    with Session(engine) as session:
        promotable = (
            session.query(Proposal)
            .filter(Proposal.status.in_(list(_PROMOTABLE_TO_REPLIED)))
            .all()
        )
        greet_index = {}  # greeting_name -> [proposals]
        for p in promotable:
            gname = _greeting_name(p.sent_text)
            if gname:
                greet_index.setdefault(gname, []).append(p)

        # Room-evidence index, built once per sync. Title counts are taken in
        # Python, not SQL: SQLite's lower() folds ASCII only, so a title with an
        # accented capital would count under a different key than the one the
        # resolver looks up.
        _title_counts = {}
        for (t,) in session.query(Job.title).all():
            if t and t.strip():
                k = t.strip().lower()
                _title_counts[k] = _title_counts.get(k, 0) + 1
        room_idx = _build_room_index(
            session.query(Proposal.id, Proposal.upwork_proposal_id, Job.upwork_job_id, Job.title)
                   .join(Job, Job.id == Proposal.job_id).all(),
            _title_counts,
        )
        room_ambiguous = []
        auto_captured = []
        match_log = []

        for row in rows:
            if not isinstance(row, dict):
                continue
            job_title = (row.get("job_title") or "").strip()
            client_name = (row.get("client_name") or "").strip()
            upwork_job_id = (row.get("upwork_job_id") or "").lstrip("~").strip()

            proposal = None
            match_via = None

            # R) Room evidence — what the extension saw INSIDE the room: ids from
            #    the room's own panel, and its header title. Strongest signal
            #    available, so it runs first; the list-row paths below are only
            #    consulted when the room told us nothing.
            _r_pid, _r_via, _r_amb = _resolve_room_evidence(row, room_idx)
            if _r_pid is not None:
                proposal = session.query(Proposal).filter_by(id=_r_pid).first()
                if proposal is not None:
                    match_via = _r_via
            elif _r_amb:
                room_ambiguous.append({"client_name": client_name[:60], "proposal_ids": _r_amb})

            # 0) upwork_job_id from the room walk (the extension now
            #    visits candidate rooms and reads the job link from each room's
            #    page — exact key, no fuzzy matching needed).
            if proposal is None and upwork_job_id:
                matched_job = session.query(Job).filter(
                    or_(
                        Job.upwork_job_id == upwork_job_id,
                        Job.upwork_job_id == "~" + upwork_job_id,
                    )
                ).first()
                if matched_job:
                    proposal = session.query(Proposal).filter_by(job_id=matched_job.id).first()
                    if proposal is not None:
                        match_via = "job_id"

            # 1) Job-title match — kept for the rare case the inbox exposes a real
            #    title (mostly it doesn't; it shows the client/company name).
            if proposal is None and job_title and len(job_title) >= 5 and not _MSG_NONTITLE_RE.match(job_title):
                exact_jobs = session.query(Job).filter(Job.title.ilike(job_title)).all()
                if exact_jobs:
                    matched_job = exact_jobs[0]
                    title_via = "exact_title"
                    # "Unique" = exactly one job with this exact title has a
                    # proposal. Generic titles ("Google Ads Specialist") recur
                    # across unrelated clients, so a title hit that is one of
                    # several is not evidence about any particular proposal.
                    with_props = [j for j in exact_jobs
                                  if session.query(Proposal).filter_by(job_id=j.id).first() is not None]
                    if len(with_props) == 1:
                        matched_job = with_props[0]
                        title_via = "exact_title_unique"
                else:
                    matched_job = session.query(Job).filter(Job.title.ilike(f"%{job_title[:60]}%")).first()
                    title_via = "substring_title"
                if matched_job:
                    proposal = session.query(Proposal).filter_by(job_id=matched_job.id).first()
                    if proposal is not None:
                        match_via = title_via

            # 2) Client-name match — the reliable path. Both `client_name` and
            #    `job_title` fields can hold the conversation's name (the scraper
            #    mislabels them), so pull name tokens from BOTH, drop avatar
            #    initials/dates, and match a proposal's greeting name against them.
            #    Promote only on a UNIQUE hit to avoid mis-promoting.
            if proposal is None:
                tokens = _msg_identity_tokens(client_name, job_title)
                hits = []
                seen_ids = set()
                for tok in tokens:
                    for p in greet_index.get(tok, []):
                        if p.id not in seen_ids:
                            seen_ids.add(p.id)
                            hits.append(p)
                if len(hits) == 1:
                    proposal = hits[0]
                    match_via = "greeting_name"

            match_log.append({"client_name": client_name[:60], "walk": row.get("walk"),
                              "via": match_via, "proposal_id": proposal.id if proposal else None})
            if proposal is None:
                # AUTO-CAPTURE (2026-10-11). An invite never reaches the job
                # feed: the client invites Artem directly, so no Job row is ever
                # created here and no Proposal with it — the engagement is
                # invisible to every count. The proposals-list scrape cannot see
                # it either; it reads only "Submitted proposals", while an invite
                # under discussion sits in "Active proposals".
                #
                # But the room walk already carries what is needed. Idan Tohami's
                # room produced room_proposal_ids ['2107843103927426592'] and the
                # title "AEO Expert for Backlink Building" while the dashboard
                # read 0 invited. So when a room hands us an Upwork proposal id
                # that matches nothing local, the row is not a failure to match —
                # it is a real proposal we have never seen. Create it.
                #
                # Deliberately narrow: an Upwork proposal id is required. It is
                # exact, it comes from the room's own panel, and demanding it
                # keeps every fuzzy path (titles, greeting names) out of row
                # creation, where a wrong guess would mean a junk proposal rather
                # than a missed update.
                _new = _auto_capture_from_room(session, row, job_title, client_name)
                if _new is not None:
                    auto_captured.append(_new)
                    continue
                not_matched.append({"job_title": job_title, "client_name": client_name})
                continue

            _now = datetime.now(timezone.utc)
            if proposal.status in _PROMOTABLE_TO_REPLIED:
                proposal.status = "replied"
                proposal.status_updated_at = _reply_seen_at(row, _now)
                updated += 1
                newly_replied += 1
            elif proposal.status in _RESURRECTABLE_TO_REPLIED and match_via in _EXACT_MATCH_PATHS:
                resurrected.append({"proposal_id": proposal.id, "from": proposal.status,
                                    "via": match_via, "client_name": client_name})
                proposal.status = "replied"
                proposal.status_updated_at = _reply_seen_at(row, _now)
                updated += 1
                newly_replied += 1
            elif proposal.status == "replied" and match_via in _EXACT_MATCH_PATHS:
                # A reply stamped more than a day AFTER its conversation last moved
                # was found late — date it by the conversation instead (the July
                # reply stamped 2026-09-30 by the mis-scrolled sync). Only ever
                # moves the stamp back, never forward.
                _seen = _reply_seen_at(row, _now)
                _cur = _as_utc(proposal.status_updated_at)
                if _seen < _now and _cur is not None and _seen < _cur - timedelta(days=1):
                    redated.append({"proposal_id": proposal.id, "from": _cur.isoformat(),
                                    "to": _seen.isoformat(), "client_name": client_name[:60]})
                    proposal.status_updated_at = _seen
                    updated += 1

            # Store the inbox last-message preview as the card's reply text —
            # only when the client sent it last (not "You: …") and we don't
            # already have a (fuller) captured reply. A full reply comes from
            # the per-conversation capture; this is the quick bulk version.
            last_message = (row.get("last_message") or "").strip()
            last_from_client = bool(row.get("last_from_client"))
            if last_message and last_from_client and not (proposal.client_reply_text or "").strip():
                proposal.client_reply_text = last_message[:1000]

            # Messages read inside the room (extension 5.3: rooms that moved since
            # the last sync are opened again). The client's latest message becomes
            # the reply text, and what they wrote can move the status on — a
            # decline, an interview, a hire. Exact matches only: a fuzzy match
            # applying someone else's decline would be worse than missing one.
            _msgs = row.get("recent_messages") if isinstance(row.get("recent_messages"), list) else []
            _client_texts = [str(m.get("text") or "").strip() for m in _msgs
                             if isinstance(m, dict) and m.get("from") == "client" and str(m.get("text") or "").strip()
                             and not _looks_like_inbox_list(str(m.get("text") or ""))]
            # The thread itself dates the reply better than anything else we
            # have: extension 5.14 reads the day divider plus each group's
            # "7:56 PM" into `at`. Only fills a NULL, and only moves the date
            # EARLIER — a thread read later must never push a first reply
            # forward into the week we happened to read it.
            _first_at = _first_client_message_at(_msgs)
            if _first_at and (proposal.first_reply_at is None or _first_at < proposal.first_reply_at):
                proposal.first_reply_at = _first_at
            if _client_texts and match_via in _EXACT_MATCH_PATHS:
                _latest = _client_texts[-1][:2000]
                if _latest[:80] not in (proposal.client_reply_text or ""):
                    proposal.client_reply_text = _latest
                _sig = _signal_from_client_messages(_client_texts)
                if _sig and proposal.status != _sig and proposal.status in _OUTCOME_FROM.get(_sig, set()):
                    from_messages.append({"proposal_id": proposal.id, "from": proposal.status, "to": _sig,
                                          "via": match_via, "client_name": client_name[:60]})
                    proposal.status = _sig
                    proposal.status_updated_at = _reply_seen_at(row, _now)
                    updated += 1

        session.commit()

    # The messages leg in sync_runs too (2026-10-06), so a sync whose proposals leg
    # never reported stands out next to its messages leg. On 10-06 a sync's messages
    # leg landed at 10:17 UTC and no proposals-list row came with it — proposal 298's
    # "Viewed by client" went unread, and nothing showed the gap. Passive reads (one
    # opened conversation) are not syncs and stay out. Its own session, after the
    # status updates are committed, so a failed log row can never undo them.
    _wi_run = data.get("walk_info") if isinstance(data.get("walk_info"), dict) else {}
    if not _wi_run.get("passive"):
        try:
            with Session(engine) as _log_session:
                _log_session.add(SyncRun(
                    leg="messages-list",
                    rows_scraped=scanned,
                    matched=scanned - len(not_matched),
                    not_matched=len(not_matched),
                    newly_viewed=0,
                    scroll_json=_json_mod.dumps({k: _wi_run.get(k) for k in (
                        "extension_version", "walk_skipped", "rooms_visited", "rooms_reread", "reread_pending")}
                        | {"newly_replied": newly_replied}),
                ))
                _log_session.commit()
        except Exception as e:
            print(f"[sync_runs] could not record messages run: {e}")

    # Debug capture — dump the raw scraped rows + match outcome to a file so we
    # can see EXACTLY what the inbox gave us (client_name / job_title per row)
    # and why matching failed, without reading the fast-closing on-page banner.
    try:
        dbg = {
            "at": datetime.now(timezone.utc).isoformat(),
            "scanned": scanned,
            "newly_replied": newly_replied,
            "not_matched_count": len(not_matched),
            # Ghosted proposals un-ghosted by a real reply this run (exact matches only).
            "resurrected_from_ghosted": resurrected,
            # Replied proposals re-dated to when their conversation last moved.
            "redated": redated,
            # Outcomes read from the client's own messages in re-read rooms.
            "status_from_messages": from_messages,
            # Per-row outcome: which path matched (or none) — room walk v5.
            "match_log": match_log,
            # Rooms whose ids/titles pointed at MORE than one proposal: not matched.
            "room_ambiguous": room_ambiguous,
            # Proposals the sync CREATED: a room carried an Upwork proposal id we
            # had never seen (an invite, or one submitted directly on Upwork).
            "auto_captured": auto_captured,
            # Self-diagnosis: running extension version + what the room walk did.
            # If this is missing entirely, the extension predates v3.7.
            "walk_info": data.get("walk_info"),
            "rows": [
                {
                    "client_name": r.get("client_name"),
                    "job_title": r.get("job_title"),
                    "upwork_job_id": r.get("upwork_job_id"),
                    "walk": r.get("walk"),
                    "has_unread": r.get("has_unread"),
                    "last_from_client": r.get("last_from_client"),
                    "last_message": (r.get("last_message") or "")[:120],
                    "last_activity_at": r.get("last_activity_at"),
                    "recent_messages": [
                        {"from": m.get("from"), "text": str(m.get("text") or "")[:100]}
                        for m in (r.get("recent_messages") or [])[-4:] if isinstance(m, dict)
                    ] or None,
                    "room_proposal_ids": r.get("room_proposal_ids"),
                    "room_job_ids": r.get("room_job_ids"),
                    "room_titles": (r.get("room_titles") or [])[:4],
                }
                for r in rows if isinstance(r, dict)
            ],
            "not_matched": not_matched,
        }
        # A passive read (extension 5.4: the conversation Artem has open) posts a
        # single row; it gets its own file so it never overwrites the last full sync.
        _wi = data.get("walk_info") if isinstance(data.get("walk_info"), dict) else {}
        _dbg_name = "messages_passive_debug.json" if _wi.get("passive") else "messages_sync_debug.json"
        (ROOT / _dbg_name).write_text(
            _json_mod.dumps(dbg, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception as _e:
        print(f"[messages-sync] debug dump failed: {_e}")

    return {
        "scanned": scanned,
        "updated": updated,
        "newly_replied": newly_replied,
        "not_matched_count": len(not_matched),
        "not_matched_sample": not_matched[:10],
        "matched_by_room": sum(1 for m in match_log if (m.get("via") or "").startswith("room_")),
        "room_ambiguous": len(room_ambiguous),
        "auto_captured": len(auto_captured),
        "auto_captured_invited": sum(1 for a in auto_captured if a.get("invited")),
    }


# ── Outcome detection from captured messages ─────────────────────────────────
# We rank the funnel so we can promote (never downgrade) when a capture brings
# stronger evidence than the current Proposal status.
_STATUS_RANK = {
    "draft": 0, "sent": 1, "viewed": 2, "invited": 3,
    "replied": 4, "interviewing": 5, "hired": 6,
    "declined": 6, "ghosted": 6, "expired": 6, "withdrawn": 6,
}

# Regex patterns ordered hire → interviewing → replied. First-match wins. The
# blob fed in is the contract_status + cover letter + messages text from the
# capture, lower-cased once before matching.
import re as _re_mod
# A hire is a CONTRACT event, and Upwork renders a contract as an artifact —
# an "Active contract" badge, a "View contract" link, an offer card. These are
# page furniture, not something a client types, which is what makes them safe
# to trust on their own.
_HIRE_CONTRACT_SIGNALS = [
    _re_mod.compile(r"\bactive\s+contract\b", _re_mod.I),
    _re_mod.compile(r"\bview\s+contract\b",   _re_mod.I),
    _re_mod.compile(r"\bcontract\s+(?:has\s+)?started\b", _re_mod.I),
    _re_mod.compile(r"\bcontract\s+(?:is\s+)?active\b",   _re_mod.I),
    # Agency rate-card / hourly offer pattern (Rate: $X/hr + Limit: N hrs/week)
    # almost always means the client has set up a paying contract.
    _re_mod.compile(r"rate:\s*\$\d[\d,]*(?:\.\d+)?\s*/?\s*hr", _re_mod.I),
    _re_mod.compile(r"limit:\s*\d+\s*hrs?\s*/\s*week", _re_mod.I),
    # "View offer" + a dollar amount in the same blob — common for accepted
    # offers that haven't been clicked yet but ARE active.
    _re_mod.compile(r"view\s+offer", _re_mod.I),
]

# DELETED 2026-10-16: r"\bhired\s+you\b" and r"\byou(?:'re|\s+were)\s+hired\b".
#
# The dashboard showed "1 HIRED" for week 42. The entire evidence was Sinking
# Birdies (proposal 318) writing, in the middle of a message about scope:
#
#   "The main reason I hired you was to try to identify and fix the products
#    receiving zero impressions."
#
# — a client referring to an EARLIER arrangement while deciding whether to
# continue ("If you feel this is something you can realistically get to the
# bottom of, I'd be happy to continue working with you on it. If not, no
# problem at all"). Nothing in that capture's 11,660 characters contained a
# contract artifact of any kind. The pattern cannot distinguish "I hired you"
# from "the reason I hired you was", and prose about hiring is exactly what
# people write when they are NOT hiring you right now.
#
# A missed hire is a status Artem corrects in one click; a false hire corrupts
# the one number the whole funnel is judged by. So hires come from artifacts.
_HIRE_SIGNALS = list(_HIRE_CONTRACT_SIGNALS)

_INTERVIEW_SIGNALS = [
    _re_mod.compile(r"\binterview(?:ing)?\b",               _re_mod.I),
    _re_mod.compile(r"\bschedule\s+(?:a\s+)?call\b",        _re_mod.I),
    _re_mod.compile(r"\bjump\s+on\s+(?:a\s+)?call\b",       _re_mod.I),
    _re_mod.compile(r"\bhop\s+on\s+(?:a\s+)?call\b",        _re_mod.I),
    _re_mod.compile(r"\bzoom\s+(?:call|meeting|link)\b",    _re_mod.I),
    _re_mod.compile(r"\bgoogle\s+meet\b",                   _re_mod.I),
    _re_mod.compile(r"\bcalendly\b",                        _re_mod.I),
    _re_mod.compile(r"\bavailable\s+(?:to|for)\s+(?:a\s+)?(?:call|chat|meeting)\b", _re_mod.I),
]

_INVITE_SIGNALS = [
    # Cover-letter openings that explicitly thank/acknowledge an invite. These
    # phrases only land when the freelancer is responding to a client-sent
    # invitation (not a cold application), so detection here is high-precision.
    _re_mod.compile(r"\bthank(?:s| you)(?:\s+(?:so\s+much|very\s+much))?\s+for\s+(?:the|your|this)\s+(?:kind\s+)?(?:invite|invitation)\b", _re_mod.I),
    _re_mod.compile(r"\bthank(?:s| you)(?:\s+(?:so\s+much|very\s+much))?\s+for\s+inviting\s+me\b", _re_mod.I),
    _re_mod.compile(r"\bappreciate\s+(?:the|your|this)\s+(?:invite|invitation)\b", _re_mod.I),
    _re_mod.compile(r"\b(?:in\s+)?(?:response|responding|reply(?:ing)?)\s+to\s+your\s+(?:invite|invitation)\b", _re_mod.I),
    _re_mod.compile(r"\bgrateful\s+for\s+(?:the|your)\s+(?:invite|invitation)\b", _re_mod.I),
]

_DECLINE_SIGNALS = [
    # "We went with / chose / selected / picked someone else"
    _re_mod.compile(r"\bwent\s+with\s+(?:another|a\s+different|someone\s+else)\b", _re_mod.I),
    _re_mod.compile(r"\bselected\s+(?:another|a\s+different|someone\s+else)\b",    _re_mod.I),
    _re_mod.compile(r"\bwe(?:'ve|\s+have)\s+selected\b",                            _re_mod.I),
    _re_mod.compile(r"\bdecided\s+to\s+go\s+with\b",                               _re_mod.I),
    _re_mod.compile(r"\bchose\s+(?:another|a\s+different|someone\s+else)\b",        _re_mod.I),
    # "Filling internally / no longer hiring"
    _re_mod.compile(r"\bfilling\s+(?:this\s+role\s+)?internally\b",                _re_mod.I),
    _re_mod.compile(r"\bno\s+longer\s+(?:hiring|looking|accepting)\b",             _re_mod.I),
    # "We've closed / paused / cancelled this position"
    _re_mod.compile(r"\b(?:closed|paused|cancelled|canceled)\s+(?:this\s+)?(?:position|role|job|posting)\b", _re_mod.I),
    _re_mod.compile(r"\bwe(?:'ve|\s+have)\s+closed\s+this\b",                      _re_mod.I),
    # Polite rejections
    _re_mod.compile(r"\bthank\s+you\s+for\s+your\s+interest,?\s+but\b",            _re_mod.I),
    _re_mod.compile(r"\bbest\s+of\s+luck\s+(?:with\s+your\s+(?:search|future))\b", _re_mod.I),
    _re_mod.compile(r"\bwe(?:'ll)?\s+(?:keep|have\s+kept)\s+your\s+(?:profile|proposal)\s+on\s+file\b", _re_mod.I),
    _re_mod.compile(r"\bnot\s+(?:moving\s+forward|proceeding)\s+with\s+your\b",    _re_mod.I),
]


def _is_invite_response(sent_text: str | None) -> bool:
    """True if the cover letter text reads like a response to a client-sent
    invite (Rule for status='invited'). Tight precision — only fires on
    explicit thank-for-invite / responding-to-invite phrases."""
    if not sent_text:
        return False
    return any(rx.search(sent_text) for rx in _INVITE_SIGNALS)


def _detect_status_from_capture(*parts) -> str | None:
    """
    Detect the strongest funnel signal in a captured conversation. Returns
    one of {'hired','interviewing','declined','replied'} or None if no signal found.

    Args are joined with newlines before scanning so callers can pass
    contract_status, cover letter, messages, sidebar text etc. separately.
    Check order: hire → interview → decline → replied (explicit rejection beats
    generic "client wrote back" heuristic).
    """
    blob = "\n".join((p or "") for p in parts)
    if not blob.strip():
        return None
    if any(rx.search(blob) for rx in _HIRE_SIGNALS):
        return "hired"
    if any(rx.search(blob) for rx in _INTERVIEW_SIGNALS):
        return "interviewing"
    if any(rx.search(blob) for rx in _DECLINE_SIGNALS):
        return "declined"
    # If we got ANY conversation text at all, that's at minimum a "replied"
    # signal — the client wrote back. Use a light heuristic: at least one
    # client-attributed line.
    if _re_mod.search(r"\[\s*client\s*\]|^\s*client:\s", blob, _re_mod.I | _re_mod.M):
        return "replied"
    return None


def _upsert_proposal_status(session, job, new_status: str, source: str,
                            sent_text_hint: str | None = None,
                            client_reply_text: str | None = None):
    """
    Promote (never downgrade) a Proposal's status for the given Job, and store
    the captured client reply text on it. Creates a Proposal row if none exists.
    Returns the Proposal when ANYTHING changed (status promoted OR reply stored),
    else None.

    The reply text is set INDEPENDENTLY of the status promotion: a conversation
    capture should populate the card's response field even when the status is
    already at/past the detected one (e.g. already 'interviewing' but we just
    grabbed the reply text). Capture is treated as the source of truth for the
    reply, so it overwrites a previously-captured value.
    """
    if not job or not new_status:
        return None
    new_rank = _STATUS_RANK.get(new_status, -1)
    if new_rank < 0:
        return None
    reply = (client_reply_text or "").strip() or None
    proposal = session.query(Proposal).filter_by(job_id=job.id).first()
    if proposal:
        changed = False
        cur_rank = _STATUS_RANK.get(proposal.status or "", -1)
        if new_rank > cur_rank:
            proposal.status = new_status
            proposal.status_updated_at = datetime.now(timezone.utc)
            print(f"[capture] promoted proposal {proposal.id} → {new_status} (source: {source})")
            changed = True
        if reply and reply != (proposal.client_reply_text or ""):
            proposal.client_reply_text = reply
            print(f"[capture] stored client reply on proposal {proposal.id} ({len(reply)} chars)")
            changed = True
        return proposal if changed else None
    # No proposal yet — create one. sent_text is the captured cover letter
    # if we have it, otherwise a placeholder so the column doesn't break.
    proposal = Proposal(
        job_id=job.id,
        sent_text=(sent_text_hint or "(captured retroactively from messages — no cover letter on file)").strip(),
        status=new_status,
        client_reply_text=reply,
        sent_at=datetime.now(timezone.utc),
        status_updated_at=datetime.now(timezone.utc),
        job_snapshot_json=_snapshot_job(job),
    )
    session.add(proposal)
    session.flush()
    print(f"[capture] created retroactive proposal {proposal.id} for job {job.id} → {new_status} (source: {source})")
    return proposal


@app.post("/capture-conversation")
async def capture_conversation(data: dict):
    """
    Receive a scraped Upwork messaging conversation from the Chrome extension.
    Uses Claude to parse it into structured sections (job posting / cover letter /
    client response) and saves as a KB entry of type sent_proposal.
    Returns the saved KBEntry.
    """
    import httpx as _httpx
    import json as _json
    import re as _re

    url             = (data.get("url") or "").strip()
    room_id         = (data.get("room_id") or "").strip()
    job_title       = (data.get("job_title") or "").strip()
    raw_text        = (data.get("raw_text") or "").strip()
    dom_msgs        = data.get("messages")   # optional list of {role, text} from DOM
    client_name     = (data.get("client_name") or "").strip()
    client_company  = (data.get("client_company") or "").strip()
    contract_status = (data.get("contract_status") or "").strip()
    job_url         = (data.get("job_url") or "").strip()

    # Canonical URL: strip query params so the same room always deduplicates
    # e.g. /ab/messages/rooms/room_abc?pageTitle=...&sidebar=true → /ab/messages/rooms/room_abc
    url_for_dedup = url.split('?')[0] if url else ''

    if not raw_text and not dom_msgs:
        raise HTTPException(status_code=400, detail="raw_text or messages required")

    api_key = (os.getenv("ANTHROPIC_API_KEY") or "").strip()
    if not api_key:
        raise HTTPException(status_code=500, detail="ANTHROPIC_API_KEY not set in .env")

    # Build the text block that Claude will parse
    if dom_msgs:
        msg_block = "\n\n".join(
            f"[{'ARTEM' if m.get('role') == 'artem' else 'CLIENT'}]\n{m.get('text', '')}".strip()
            for m in dom_msgs
        )
        parse_input = f"Job title: {job_title}\n\n--- Messages ---\n{msg_block}"
    else:
        # Use raw page text. We keep the FIRST ~7k chars (cover letter + early
        # follow-ups — the part scrollToStart pinned to the top) and ALSO the
        # LAST ~3k chars (most recent exchange — useful for outcome detection
        # like "you've been hired" or rate-bump messages). This gives Claude
        # both ends of long-running threads without blowing past the 120s
        # parse budget on the full 12-14k char dump.
        if len(raw_text) > 10000:
            parse_input = raw_text[:7000] + "\n\n[... mid-thread truncated ...]\n\n" + raw_text[-3000:]
        else:
            parse_input = raw_text

    prompt = f"""You are parsing text scraped from a single Upwork messaging thread.
The user is Artem Yatsuk (freelancer). His messages appear as "You", "Artem Yatsuk", or [ARTEM].

RULES:
- Ignore any header UI text (time stamps, button labels, etc.) — focus only on message content.
- job_title: infer from the header chip or the context of the cover letter (e.g. job category/role mentioned). The pre-extracted value may be wrong — use it only if it looks like a real job title.
- cover_letter: Artem's FIRST message ONLY (his original application/proposal). Do NOT include later follow-ups.
- messages: ALL messages AFTER the cover letter, in chronological order, from BOTH parties. Format each as "[Artem]: text" or "[Client]: text". Separate with \\n---\\n. Empty string if none.
- job_posting: full original job description only if explicitly visible; otherwise empty string.

Return ONLY a valid JSON object — no markdown fences:
{{
  "job_title": "actual job title (e.g. 'Paid Ads Auditor & Performance Analyst'), inferred from conversation if needed",
  "job_posting": "full job description if visible in the thread, otherwise empty string",
  "cover_letter": "Artem's first message only",
  "messages": "[Artem]: ...\\n---\\n[Client]: ...\\n---\\n[Artem]: ... (empty string if no follow-ups)"
}}

Pre-extracted title hint (may be wrong): "{job_title}"

---
{parse_input}"""

    try:
        async with _httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json={
                    "model": SONNET_MODEL,
                    "max_tokens": 12000,  # thinking headroom (Sonnet 5.5)
                    "messages": [{"role": "user", "content": prompt}],
                },
            )
    except _httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="Claude parsing timed out (120s)")
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Claude call failed: {exc}")

    if not resp.is_success:
        raise HTTPException(status_code=502, detail=f"Claude API error {resp.status_code}: {resp.text[:300]}")

    result_json = resp.json()
    _record_usage("capture", SONNET_MODEL, result_json)
    text_out = "".join(
        b.get("text", "") for b in result_json.get("content", []) if b.get("type") == "text"
    )

    json_match = _re.search(r'\{[\s\S]*\}', text_out)
    if not json_match:
        raise HTTPException(status_code=502, detail="Unexpected response from Claude")

    try:
        parsed = _json.loads(json_match.group())
    except Exception:
        raise HTTPException(status_code=502, detail="Could not parse Claude JSON response")

    title        = (parsed.get("job_title") or job_title or "").strip()
    job_posting  = (parsed.get("job_posting") or "").strip()
    cover_letter = (parsed.get("cover_letter") or "").strip()
    messages_txt = (parsed.get("messages") or "").strip()

    # Cover letter is optional — for active contracts the original application may be
    # too far back in the virtual-scroll window. Always set a placeholder so the
    # section exists in the stored content and the frontend parser works correctly.
    if not cover_letter:
        cover_letter = "(Cover letter not visible — open the conversation on Upwork, scroll to the very first message, then re-capture)"

    if not title:
        scraped_at = data.get("scraped_at", "")
        title = f"Conversation {scraped_at[:10]}" if scraped_at else "Captured Conversation"

    # Preserve the bare job title BEFORE we append the " — Client Name" suffix.
    # The job-matching block below must search Jobs by the real posting title;
    # matching against the suffixed string ("… — Rashida Ali-Campbell") never
    # hits because no Job row carries the client name (this silently broke
    # status promotion on every captured reply — see job 1405).
    match_title = title

    # Suffix the client name (and company when distinct) into the KB entry
    # title so the Outcomes list reads "Job title — Client Name" at a glance.
    # Done after the placeholder fallback so even title-less captures still
    # get tagged with whoever they came from.
    # Skip if the title already contains the client name to keep re-captures
    # idempotent (otherwise we'd accumulate " — Klemen — Klemen — …").
    def _norm(s: str) -> str:
        return _re.sub(r"\s+", " ", (s or "")).strip().lower()
    _ntitle = _norm(title)
    if client_name and _norm(client_name) not in _ntitle:
        suffix = client_name
        # Only append the company if it's NOT already part of the client name
        # ("Klemen Rozman, Vivano d.o.o." sometimes scrapes as the full string
        # into client_name and an empty client_company — handle both shapes).
        if client_company and _norm(client_company) not in _norm(suffix) \
                          and _norm(client_company) not in _ntitle:
            suffix = f"{suffix}, {client_company}"
        title = f"{title} — {suffix}"

    # Build structured content in the standard sent_proposal format
    jp_section = job_posting if job_posting else f"(Job: {title})"
    if job_url:
        jp_section += f"\n\nJob URL: {job_url}"
    content = f"## Job Posting\n{jp_section}\n\n## Cover Letter\n{cover_letter}"
    if messages_txt:
        content += f"\n\n## Messages\n{messages_txt}"

    # Client info section — useful for future analysis
    activity_timeline = (data.get("activity_timeline") or "").strip()
    client_parts = []
    if client_name:        client_parts.append(f"Name: {client_name}")
    if client_company:     client_parts.append(f"Company: {client_company}")
    if contract_status:    client_parts.append(f"Contract: {contract_status}")
    if activity_timeline:  client_parts.append(f"Timeline: {activity_timeline}")
    if client_parts:
        content += f"\n\n## Client\n" + "\n".join(client_parts)

    with Session(engine) as session:
        # Upsert: match by room_id (most reliable) or canonical URL (strip query params)
        existing = None
        if room_id:
            # room_id is embedded in the URL path; match any entry whose source_url
            # contains this room_id so re-captures always update the same row
            existing = (
                session.query(KBEntry)
                .filter(KBEntry.source_url.contains(room_id))
                .order_by(KBEntry.created_at.desc())
                .first()
            )
        if not existing and url_for_dedup:
            # Fallback: match by canonical URL (no query string)
            existing = (
                session.query(KBEntry)
                .filter(KBEntry.source_url.startswith(url_for_dedup))
                .order_by(KBEntry.created_at.desc())
                .first()
            )

        if existing:
            existing.title      = title
            existing.content    = content
            existing.type       = "sent_proposal"   # fix legacy cover_letter entries
            existing.source_url = url_for_dedup or existing.source_url
            existing.updated_at = datetime.now(timezone.utc)
            kb_was_updated = True
            kb_entry = existing
        else:
            kb_entry = KBEntry(
                type="sent_proposal",
                title=title,
                content=content,
                source_url=url_for_dedup or url or None,
            )
            session.add(kb_entry)
            kb_was_updated = False

        # ── Detect outcome signal and promote the linked Proposal ────────
        # Hire signals win over interview signals which win over replied.
        # We scan: extension-supplied contract_status, the parsed cover
        # letter, the parsed messages text, AND the raw page text — that
        # catches sidebar UI labels ("View offer", "Rate: $30/hr", etc.)
        # that the Claude parser intentionally drops as UI noise.
        detected_status = _detect_status_from_capture(
            contract_status,
            activity_timeline,   # Sidebar timeline lives outside the thread DOM
                                 # so it's NOT inside raw_text — must pass it
                                 # explicitly or "Contract started: May 20" is
                                 # invisible to the detector.
            cover_letter,
            messages_txt,
            raw_text,
        )
        # Extract the CLIENT's reply text from the parsed messages so it can be
        # stored on the proposal (drives the card's "● response received" + the
        # reply field, and the [REPLY-WINNER] generator tier). messages_txt is
        # "[Artem]: …\n---\n[Client]: …\n---\n…" — pull every [Client] block.
        client_reply = ""
        if messages_txt:
            client_blocks = []
            for block in messages_txt.split("---"):
                b = block.strip()
                m = _re.match(r"^\[\s*client\s*\]\s*:?\s*(.*)$", b, _re.I | _re.S)
                if m and m.group(1).strip():
                    client_blocks.append(m.group(1).strip())
            client_reply = "\n\n".join(client_blocks).strip()

        matched_job = None
        promoted = None
        if detected_status:
            # Fuzzy-match a Job by title (exact, then substring). Use the bare
            # match_title (pre client-name suffix) — the suffixed `title` never
            # matches a Job row. job_url would be more precise but is rarely set
            # on retroactive captures.
            if match_title:
                matched_job = (
                    session.query(Job).filter(Job.title.ilike(match_title)).first()
                    or session.query(Job).filter(Job.title.ilike(f"%{match_title[:60]}%")).first()
                )
            if not matched_job and job_url:
                # Try to pull a job id out of the linked URL
                m = re.search(r"~([0-9a-zA-Z]{10,})", job_url)
                if m:
                    upwork_id = m.group(1)
                    matched_job = session.query(Job).filter(
                        or_(Job.upwork_job_id == upwork_id, Job.upwork_job_id == "~" + upwork_id)
                    ).first()
            promoted = _upsert_proposal_status(
                session, matched_job, detected_status,
                source=f"capture-conversation (signal: {detected_status})",
                sent_text_hint=cover_letter if cover_letter and len(cover_letter) > 40 else None,
                client_reply_text=client_reply or None,
            ) if matched_job else None
            if matched_job and not promoted:
                print(f"[capture-conversation] no Proposal promotion (already at or past '{detected_status}')")
            if title and not matched_job:
                print(f"[capture-conversation] no Job matched for retroactive capture: {title[:80]!r}")

        session.commit()
        session.refresh(kb_entry)
        return {
            **_serialize_kb(kb_entry),
            "_updated": kb_was_updated,
            "_detected_status": detected_status,
            "_matched_job_id": matched_job.id if matched_job else None,
            "_proposal_status_after": promoted.status if promoted else None,
            "_client_reply_chars": len(client_reply or ""),
        }


@app.post("/capture-standalone-proposal")
async def capture_standalone_proposal(data: dict):
    """
    Create or update a KB sent_proposal entry from the standalone proposal page
    (/nx/proposals/[id]). Used for active-contract conversations where the
    cover letter isn't visible in the messages thread.

    Match strategy (in order):
      1. Existing entry with this proposal URL stored
      2. Existing entry with matching job title (case-insensitive)
      3. Create a new entry
    """
    proposal = data.get("proposal") or {}
    url      = (data.get("url") or "").strip()

    job_title    = (proposal.get("job_title") or "").strip()
    cover_letter = (proposal.get("cover_letter") or "").strip()
    job_desc     = (proposal.get("job_description") or "").strip()
    upwork_job_id = (proposal.get("upwork_job_id") or "").lstrip("~").strip()

    if not job_title and not cover_letter:
        raise HTTPException(status_code=400, detail="Need at least job_title or cover_letter")

    # Title sanity check — the extension's heading walker on /nx/proposals/{id}
    # sometimes grabs the "Insights" badge or other page chrome instead of the
    # actual job title. If the captured title looks suspicious AND we have an
    # upwork_job_id, prefer looking the job up by id and using ITS title as
    # the canonical source.
    _TITLE_SUSPICIOUS_RE = re.compile(
        r"^(insights|insights\s+new|proposal\s+details|view\s+job\s+posting|posting|cover\s+letter|details|new|sent|saved|view|edit|freelancer(\s+plus(\s+new)?)?|plus(\s+new)?|premium|enterprise|business\s+plus|connects?|boost|boosted|hiring\s+activity|job\s+details|skills\s+and\s+expertise)$",
        re.IGNORECASE | re.DOTALL,
    )
    title_looks_suspicious = bool(job_title) and (
        len(job_title) < 8 or _TITLE_SUSPICIOUS_RE.match(job_title.replace("\n", " ").strip()) is not None
    )
    if title_looks_suspicious and upwork_job_id:
        with Session(engine) as _session:
            _hit = _session.query(Job).filter(
                or_(
                    Job.upwork_job_id == upwork_job_id,
                    Job.upwork_job_id == "~" + upwork_job_id,
                )
            ).first()
            if _hit and _hit.title:
                job_title = _hit.title

    # Extract proposal id from URL for matching
    proposal_id = ""
    m = re.search(r"/proposals/(\d{8,})", url)
    if m:
        proposal_id = m.group(1)

    # Eager job lookup so we can use the matched Job's stored description as
    # a fallback when proposal.js couldn't scrape one from the page. (The
    # second, definitive matched_job lookup later in the function uses the
    # same logic; this one is just for content-building.)
    _early_matched_job = None
    with Session(engine) as _s:
        if upwork_job_id:
            _early_matched_job = _s.query(Job).filter(
                or_(Job.upwork_job_id == upwork_job_id, Job.upwork_job_id == "~" + upwork_job_id)
            ).first()
        if not _early_matched_job and job_title:
            _early_matched_job = _s.query(Job).filter(Job.title.ilike(job_title)).first()
            if not _early_matched_job:
                _early_matched_job = _s.query(Job).filter(Job.title.ilike(f"%{job_title[:60]}%")).first()

    # Decide what goes into the "## Job Posting" section. Priority:
    #   1. Description scraped from this proposal page (freshest)
    #   2. Matched local Job's description_full / description_snippet / raw_message
    #   3. Last-resort placeholder so the section isn't empty
    effective_job_desc = job_desc
    if not effective_job_desc and _early_matched_job:
        effective_job_desc = (
            _early_matched_job.description_full
            or _early_matched_job.description_snippet
            or _early_matched_job.raw_message
            or ""
        ).strip()

    # Build the Job Posting section (full description + competition)
    jp_lines = [effective_job_desc] if effective_job_desc else [f"(Job: {job_title})"]
    extras = []
    if proposal.get("proposals_count"):
        extras.append(f"Proposals: {proposal['proposals_count']}")
    if proposal.get("interviewing") is not None:
        extras.append(f"Interviewing: {proposal['interviewing']}")
    if proposal.get("invites_sent") is not None:
        extras.append(f"Invites sent: {proposal['invites_sent']}")
    if proposal.get("unanswered_invites") is not None:
        extras.append(f"Unanswered invites: {proposal['unanswered_invites']}")
    if proposal.get("last_viewed"):
        extras.append(f"Last viewed: {proposal['last_viewed']}")
    if proposal.get("bid_high"):
        extras.append(
            f"Bids — High: ${proposal['bid_high']} · "
            f"Avg: ${proposal.get('bid_avg', '?')} · "
            f"Low: ${proposal.get('bid_low', '?')}"
        )
    if extras:
        jp_lines.append("")
        jp_lines.append("### Competition")
        jp_lines.extend(extras)
    job_posting_section = "\n".join(jp_lines)

    # Build the Client section
    client_lines = []
    if proposal.get("payment_verified"):
        client_lines.append("Payment: ✓ Verified")
    elif proposal.get("payment_verified") is False:
        client_lines.append("Payment: ✗ Not verified")
    if proposal.get("phone_verified"):
        client_lines.append("Phone: ✓ Verified")
    if proposal.get("client_rating"):
        client_lines.append(f"Rating: {proposal['client_rating']} ({proposal.get('client_reviews', '?')} reviews)")
    if proposal.get("hire_rate") is not None:
        client_lines.append(f"Hire rate: {proposal['hire_rate']}%")
    if proposal.get("client_jobs_posted") is not None:
        client_lines.append(f"Jobs posted: {proposal['client_jobs_posted']}")
    if proposal.get("client_jobs_open") is not None:
        client_lines.append(f"Open jobs: {proposal['client_jobs_open']}")
    if proposal.get("client_total_spent"):
        client_lines.append(f"Total spent: {proposal['client_total_spent']}")
    if proposal.get("client_hires") is not None:
        client_lines.append(f"Hires: {proposal['client_hires']} ({proposal.get('client_active', 0)} active)")
    if proposal.get("client_avg_hourly_rate"):
        client_lines.append(f"Avg hourly paid: ${proposal['client_avg_hourly_rate']}/hr")
    if proposal.get("client_hours_billed") is not None:
        client_lines.append(f"Hours billed: {proposal['client_hours_billed']}")
    if proposal.get("client_member_since"):
        client_lines.append(f"Member since: {proposal['client_member_since']}")
    if proposal.get("client_location"):
        client_lines.append(f"Location: {proposal['client_location']}")
    if proposal.get("client_company_size"):
        client_lines.append(f"Company size: {proposal['client_company_size']}")
    if proposal.get("my_bid"):
        client_lines.append(f"My bid: {proposal['my_bid']}")
    client_section = "\n".join(client_lines)

    # Assemble content
    content = f"## Job Posting\n{job_posting_section}\n\n## Cover Letter\n"
    content += cover_letter if cover_letter else "(Cover letter not captured)"
    if client_section:
        content += f"\n\n## Client\n{client_section}"

    title = job_title or "Captured Proposal"

    with Session(engine) as session:
        # Match strategies
        existing = None
        if proposal_id:
            existing = (
                session.query(KBEntry)
                .filter(KBEntry.source_url.contains(proposal_id))
                .order_by(KBEntry.created_at.desc())
                .first()
            )
        if not existing and job_title:
            existing = (
                session.query(KBEntry)
                .filter(KBEntry.type == "sent_proposal")
                .filter(KBEntry.title.ilike(job_title))
                .order_by(KBEntry.created_at.desc())
                .first()
            )

        if existing:
            # Merge: update content sections, preserve existing Messages section
            existing_messages_match = re.search(r"## Messages\n([\s\S]*?)(?=\n## |$)", existing.content or "")
            if existing_messages_match:
                content = content.replace(
                    "\n\n## Client\n",
                    f"\n\n## Messages\n{existing_messages_match.group(1).strip()}\n\n## Client\n",
                    1,
                ) if "## Client\n" in content else content + f"\n\n## Messages\n{existing_messages_match.group(1).strip()}"

            # Preserve a " — Client Name" suffix already on the existing title
            # (set by /capture-conversation when the user captured the chat
            # first). The standalone proposal page doesn't expose client name,
            # so without this we'd strip the suffix on every re-capture.
            if existing.title and " — " in existing.title and " — " not in title:
                _, _, existing_suffix = existing.title.partition(" — ")
                if existing_suffix.strip():
                    title = f"{title} — {existing_suffix.strip()}"

            existing.title      = title
            existing.content    = content
            existing.type       = "sent_proposal"
            existing.source_url = url or existing.source_url
            existing.updated_at = datetime.now(timezone.utc)
            session.commit()
            session.refresh(existing)
            kb_payload = {**_serialize_kb(existing), "_updated": True}
        else:
            e = KBEntry(
                type="sent_proposal",
                title=title,
                content=content,
                source_url=url or None,
            )
            session.add(e)
            session.commit()
            session.refresh(e)
            kb_payload = {**_serialize_kb(e), "_updated": False}

        # ── ALSO create / update a Proposal (Outcomes) row when possible ──
        # The manual-capture flow used to write only to KB, leaving Outcomes
        # empty. Now we try to match the job (upwork_job_id first, title
        # second) and create a Proposal row with status=sent so it appears
        # in the Outcomes tab immediately.
        matched_job = None
        if upwork_job_id:
            matched_job = session.query(Job).filter(
                or_(
                    Job.upwork_job_id == upwork_job_id,
                    Job.upwork_job_id == "~" + upwork_job_id,
                )
            ).first()
        if not matched_job and job_title:
            # Case-insensitive exact match first, then substring as a fallback.
            matched_job = session.query(Job).filter(Job.title.ilike(job_title)).first()
            if not matched_job:
                matched_job = session.query(Job).filter(Job.title.ilike(f"%{job_title[:60]}%")).first()

        # ── Auto-create a Job row if we couldn't match — Invite-only jobs
        # never come through the Telegram bot feed, so they have no Job row
        # in our local DB. Without one, the proposal capture would live in
        # KB but never in Outcomes. Create the Job from the scraped data so
        # the proposal is properly tracked in the funnel.
        # Guardrails: only auto-create when we have BOTH a real-looking
        # upwork_job_id (21+ chars to match Upwork's job-id format) AND
        # substantive title + description. Otherwise we risk creating
        # garbage Job rows from partial scrapes.
        if not matched_job and upwork_job_id and len(upwork_job_id) >= 18 and job_title and len(job_title) >= 8:
            print(f"[capture-standalone-proposal] auto-creating Job row for "
                  f"upwork_job_id={upwork_job_id}, title={job_title[:60]!r}")
            now = datetime.now(timezone.utc)
            job_url = f"https://www.upwork.com/jobs/~{upwork_job_id}"
            # Coerce numeric fields defensively — proposal.js may send strings
            def _as_int(v):
                try:
                    if v is None or v == "": return None
                    return int(str(v).replace(",", "").strip())
                except Exception:
                    return None
            def _as_float(v):
                try:
                    if v is None or v == "": return None
                    return float(str(v).replace(",", "").strip())
                except Exception:
                    return None
            new_job = Job(
                upwork_job_id=upwork_job_id,
                title=job_title,
                url=job_url,
                description_full=(job_desc or None),
                # Schema requires raw_message non-null — synthesise a marker
                # so it's clear this Job came from a proposal capture, not
                # a bot post.
                raw_message=f"[auto-created from proposal capture] {job_title}\n\n{job_desc or ''}".strip(),
                captured_at=now,
                enriched_at=now,
                source="proposal",
                # Client + competition data from the scrape
                payment_verified=proposal.get("payment_verified"),
                phone_verified=proposal.get("phone_verified"),
                client_rating_score=_as_float(proposal.get("client_rating")),
                client_review_count=_as_int(proposal.get("client_reviews")),
                hire_rate=_as_int(proposal.get("hire_rate")),
                client_jobs_posted=_as_int(proposal.get("client_jobs_posted")),
                client_jobs_open=_as_int(proposal.get("client_jobs_open")),
                client_hires=_as_int(proposal.get("client_hires")),
                client_active=_as_int(proposal.get("client_active")),
                client_total_spent_detail=(proposal.get("client_total_spent") or None),
                client_avg_hourly_rate=_as_float(proposal.get("client_avg_hourly_rate")),
                client_hours_billed=_as_int(proposal.get("client_hours_billed")),
                client_member_since=(proposal.get("client_member_since") or None),
                client_company_size=(proposal.get("client_company_size") or None),
                client_city=(proposal.get("client_location") or None),
                # Activity metrics
                proposals=(proposal.get("proposals_count") or None),
                interviewing=_as_int(proposal.get("interviewing")),
                invites_sent=_as_int(proposal.get("invites_sent")),
                unanswered_invites=_as_int(proposal.get("unanswered_invites")),
                last_viewed=(proposal.get("last_viewed") or None),
                bid_high=_as_float(proposal.get("bid_high")),
                bid_average=_as_float(proposal.get("bid_avg")),
                bid_low=_as_float(proposal.get("bid_low")),
            )
            session.add(new_job)
            session.flush()
            matched_job = new_job
            print(f"[capture-standalone-proposal] auto-created Job id={new_job.id}")

        # If we found a matched Job, its title is the canonical truth — the
        # extension's heading walker can produce garbage like "Insights New"
        # on the proposal-details page. Write the matched Job's title back to
        # the KB entry so it lines up with reality (otherwise re-captures
        # keep renaming the KB entry every time the page changes).
        if matched_job and matched_job.title:
            canonical_title = matched_job.title
            kb_id = kb_payload.get("id")
            if kb_id:
                kb_row = session.get(KBEntry, kb_id)
                if kb_row and kb_row.title != canonical_title:
                    kb_row.title = canonical_title
                    kb_row.updated_at = datetime.now(timezone.utc)
                    session.commit()
                    session.refresh(kb_row)
                    kb_payload = {**_serialize_kb(kb_row), "_updated": kb_payload.get("_updated", False)}

        proposal_payload = None
        if matched_job:
            sent_text = cover_letter or "(Cover letter not captured)"
            bid_amount   = (proposal.get("my_bid") or "").strip() or None
            bid_currency = (proposal.get("bid_currency") or "USD").strip() or "USD"

            # Persist the scraped job description onto the Job row when it's
            # substantive and the Job doesn't already have one. This is the
            # ONLY way to capture the original posting for jobs that were
            # never enriched — and it's what makes the "Job Posting" section
            # appear in the Outcomes UI (sourced from the snapshot).
            if job_desc and len(job_desc) > 80 and not (matched_job.description_full or "").strip():
                matched_job.description_full = job_desc
                session.flush()

            # ── Backfill client/activity columns from the scrape ────────────
            # Bug fixed 2026-05-26: when a Job row already existed (Telegram
            # bot capture), this endpoint only ever wrote `description_full`
            # to it. Scraped client_total_spent, hire_rate, client_rating etc.
            # went only into KB content text — invisible to the analyser,
            # stats, similarity matching, snapshot. Now we fill any column
            # on the Job that's currently NULL with the scraped equivalent.
            # Never OVERWRITE non-null fields — existing /enrich data wins.
            def _as_int(v):
                try:
                    if v is None or v == "": return None
                    return int(str(v).replace(",", "").strip())
                except Exception:
                    return None
            def _as_float(v):
                try:
                    if v is None or v == "": return None
                    return float(str(v).replace(",", "").strip())
                except Exception:
                    return None
            _backfill_pairs = [
                ("payment_verified",         proposal.get("payment_verified")),
                ("phone_verified",           proposal.get("phone_verified")),
                ("client_rating_score",      _as_float(proposal.get("client_rating"))),
                ("client_review_count",      _as_int(proposal.get("client_reviews"))),
                ("hire_rate",                _as_int(proposal.get("hire_rate"))),
                ("client_jobs_posted",       _as_int(proposal.get("client_jobs_posted"))),
                ("client_jobs_open",         _as_int(proposal.get("client_jobs_open"))),
                ("client_hires",             _as_int(proposal.get("client_hires"))),
                ("client_active",            _as_int(proposal.get("client_active"))),
                ("client_total_spent_detail",(proposal.get("client_total_spent") or None)),
                ("client_avg_hourly_rate",   _as_float(proposal.get("client_avg_hourly_rate"))),
                ("client_hours_billed",      _as_int(proposal.get("client_hours_billed"))),
                ("client_member_since",      (proposal.get("client_member_since") or None)),
                ("client_company_size",      (proposal.get("client_company_size") or None)),
                ("client_city",              (proposal.get("client_location") or None)),
                ("proposals",                (proposal.get("proposals_count") or None)),
                ("interviewing",             _as_int(proposal.get("interviewing"))),
                ("invites_sent",             _as_int(proposal.get("invites_sent"))),
                ("unanswered_invites",       _as_int(proposal.get("unanswered_invites"))),
                ("last_viewed",              (proposal.get("last_viewed") or None)),
                ("bid_high",                 _as_float(proposal.get("bid_high"))),
                ("bid_average",              _as_float(proposal.get("bid_avg"))),
                ("bid_low",                  _as_float(proposal.get("bid_low"))),
            ]
            backfilled = []
            for col, val in _backfill_pairs:
                if val is None or val == "":
                    continue
                current = getattr(matched_job, col, None)
                # Only fill when the column is blank — never trample real
                # enrichment data. Booleans need explicit None check because
                # False is a legitimate value we don't want to overwrite.
                if current is None or (isinstance(current, str) and not current.strip()):
                    setattr(matched_job, col, val)
                    backfilled.append(col)
            if backfilled:
                # Stamp enriched_at so downstream filters ("Enriched" view) see
                # this Job as enriched too.
                matched_job.enriched_at = matched_job.enriched_at or datetime.now(timezone.utc)
                session.flush()
                print(f"[capture-standalone-proposal] backfilled Job {matched_job.id} fields: {', '.join(backfilled)}")

            existing_p = session.query(Proposal).filter_by(job_id=matched_job.id).first()
            if existing_p:
                # Refresh cover letter first (so invite detection below sees the
                # latest text). Only when we extracted one (don't wipe a
                # manually-edited sent_text with an empty placeholder).
                if cover_letter and len(cover_letter) > 30:
                    existing_p.sent_text = cover_letter
                # Preserve status if the user has already promoted past 'sent'
                # (e.g. replied/hired). Promote draft/sent → invited when the
                # letter is a response to a client invite; otherwise draft → sent.
                if existing_p.status in ("draft", "sent"):
                    effective_text = existing_p.sent_text or ""
                    new_status = "invited" if _is_invite_response(effective_text) else (
                        "sent" if existing_p.status == "draft" else existing_p.status
                    )
                    if new_status != existing_p.status:
                        existing_p.status = new_status
                        existing_p.status_updated_at = datetime.now(timezone.utc)
                # Only set bid if not already recorded — never overwrite a
                # manually-set or stash-captured value with a page-scraped one.
                if bid_amount and existing_p.bid_amount is None:
                    existing_p.bid_amount   = bid_amount
                    existing_p.bid_currency = bid_currency
                if not existing_p.submitted_at:
                    existing_p.submitted_at = datetime.now(timezone.utc)
                existing_p.job_snapshot_json = _snapshot_job(matched_job)
                session.commit()
                session.refresh(existing_p)
                proposal_payload = _serialize_proposal(existing_p)
            else:
                now = datetime.now(timezone.utc)
                initial_status = "invited" if _is_invite_response(sent_text) else "sent"
                p = Proposal(
                    job_id=matched_job.id,
                    sent_text=sent_text,
                    status=initial_status,
                    sent_at=now,
                    submitted_at=now,
                    status_updated_at=now,
                    bid_amount=bid_amount or None,
                    bid_currency=(bid_currency if bid_amount else None),
                    job_snapshot_json=_snapshot_job(matched_job),
                )
                session.add(p)
                session.commit()
                session.refresh(p)
                proposal_payload = _serialize_proposal(p)

        # Surface backfill diagnostics so the user can SEE whether the Job
        # row actually received client data on this capture. Without this,
        # a "no log line + nothing changed" result is indistinguishable from
        # "backend not reloaded + my code never ran" — which is what hit us
        # in the 2026-05-26 Google Ads job 821 debugging cycle.
        job_state = None
        if matched_job:
            job_state = {
                "id": matched_job.id,
                "client_total_spent_detail": matched_job.client_total_spent_detail,
                "client_rating_score": matched_job.client_rating_score,
                "client_review_count": matched_job.client_review_count,
                "hire_rate": matched_job.hire_rate,
                "payment_verified": matched_job.payment_verified,
                "enriched_at": matched_job.enriched_at.isoformat() if matched_job.enriched_at else None,
            }

        return {
            **kb_payload,
            "_proposal_created": proposal_payload is not None,
            "_proposal": proposal_payload,
            "_matched_job_id": matched_job.id if matched_job else None,
            # Empty list = matched_job's fields were ALL already populated
            # (everything skipped). Missing key = code path never reached
            # (backend not reloaded → still running old code). Compare to
            # tell the difference.
            "_backfilled_fields": (backfilled if matched_job else []),
            "_job_state_after": job_state,
        }


@app.post("/capture-proposal-update")
async def capture_proposal_update(data: dict):
    """
    Merge proposal-page data into an existing KB sent_proposal entry.
    Called after the conversation has been captured and the proposal.js
    content script has scraped the "View proposal" page.

    The KB entry is matched by room_id (or kb_id as fallback). We update
    the content's sections in-place: replace the cover-letter placeholder,
    enrich the Job Posting with the full description and competition stats,
    and rewrite the Client section with all the profile data.
    """
    room_id  = (data.get("room_id") or "").strip()
    kb_id    = data.get("kb_id")
    proposal = data.get("proposal") or {}
    url      = (data.get("url") or "").strip()

    if not room_id and not kb_id:
        raise HTTPException(status_code=400, detail="room_id or kb_id required")

    with Session(engine) as session:
        # Match by kb_id first (most precise), then room_id
        entry = None
        if kb_id:
            entry = session.get(KBEntry, kb_id)
        if not entry and room_id:
            entry = (
                session.query(KBEntry)
                .filter(KBEntry.source_url.contains(room_id))
                .order_by(KBEntry.created_at.desc())
                .first()
            )
        if not entry:
            raise HTTPException(status_code=404, detail="KB entry not found")

        content = entry.content or ""

        # ── Section helpers ───────────────────────────────────────────────
        # Replace or append a markdown ## section
        def upsert_section(text: str, heading: str, new_body: str) -> str:
            pattern = re.compile(
                r"## " + re.escape(heading) + r"\n[\s\S]*?(?=\n## |$)",
                re.MULTILINE,
            )
            new_block = f"## {heading}\n{new_body.strip()}"
            if pattern.search(text):
                return pattern.sub(new_block, text, count=1)
            return text.rstrip() + "\n\n" + new_block

        # ── 1. Cover letter — replace placeholder with real text ─────────
        cover_letter = (proposal.get("cover_letter") or "").strip()
        if cover_letter and len(cover_letter) > 30:
            content = upsert_section(content, "Cover Letter", cover_letter)

        # ── 2. Job Posting — replace stub with full description + bits ──
        job_desc = (proposal.get("job_description") or "").strip()
        if job_desc and len(job_desc) > 30:
            jp_lines = [job_desc]
            extras = []
            if proposal.get("proposals_count"):
                extras.append(f"Proposals: {proposal['proposals_count']}")
            if proposal.get("interviewing") is not None:
                extras.append(f"Interviewing: {proposal['interviewing']}")
            if proposal.get("invites_sent") is not None:
                extras.append(f"Invites sent: {proposal['invites_sent']}")
            if proposal.get("unanswered_invites") is not None:
                extras.append(f"Unanswered invites: {proposal['unanswered_invites']}")
            if proposal.get("last_viewed"):
                extras.append(f"Last viewed: {proposal['last_viewed']}")
            if proposal.get("bid_high"):
                extras.append(
                    f"Bids — High: ${proposal['bid_high']} · "
                    f"Avg: ${proposal.get('bid_avg', '?')} · "
                    f"Low: ${proposal.get('bid_low', '?')}"
                )
            if extras:
                jp_lines.append("")
                jp_lines.append("### Competition")
                jp_lines.extend(extras)
            content = upsert_section(content, "Job Posting", "\n".join(jp_lines))

        # ── 3. Client — rewrite with full profile ────────────────────────
        # Extract existing Name / Company / Contract / Timeline to preserve them
        existing_client = {}
        existing_match = re.search(r"## Client\n([\s\S]*?)(?=\n## |$)", content)
        if existing_match:
            for line in existing_match.group(1).splitlines():
                kv = re.match(r"^([^:]+):\s*(.+)$", line.strip())
                if kv:
                    existing_client[kv.group(1).strip()] = kv.group(2).strip()

        client_lines = []
        def add(label, value, fmt=str):
            if value is not None and value != "":
                client_lines.append(f"{label}: {fmt(value)}")

        # Preserve any previously captured fields the proposal page doesn't show
        if "Name" in existing_client:    add("Name", existing_client["Name"])
        if "Company" in existing_client: add("Company", existing_client["Company"])

        if proposal.get("payment_verified"):
            client_lines.append("Payment: ✓ Verified")
        elif proposal.get("payment_verified") is False:
            client_lines.append("Payment: ✗ Not verified")

        if proposal.get("phone_verified"):
            client_lines.append("Phone: ✓ Verified")

        add("Rating",         f"{proposal['client_rating']} ({proposal.get('client_reviews', '?')} reviews)" if proposal.get("client_rating") else None)
        add("Hire rate",      f"{proposal['hire_rate']}%" if proposal.get("hire_rate") is not None else None)
        add("Jobs posted",    proposal.get("client_jobs_posted"))
        add("Open jobs",      proposal.get("client_jobs_open"))
        add("Total spent",    proposal.get("client_total_spent"))
        add("Hires",          f"{proposal['client_hires']} ({proposal.get('client_active', 0)} active)" if proposal.get("client_hires") is not None else None)
        add("Avg hourly paid", f"${proposal['client_avg_hourly_rate']}/hr" if proposal.get("client_avg_hourly_rate") else None)
        add("Hours billed",   proposal.get("client_hours_billed"))
        add("Member since",   proposal.get("client_member_since"))
        add("Location",       proposal.get("client_location"))
        add("Company size",   proposal.get("client_company_size"))

        # Preserve Contract + Timeline (not on proposal page)
        if "Contract" in existing_client: add("Contract", existing_client["Contract"])
        if "Timeline" in existing_client: add("Timeline", existing_client["Timeline"])

        if proposal.get("my_bid"):
            client_lines.append(f"My bid: {proposal['my_bid']}")

        if client_lines:
            content = upsert_section(content, "Client", "\n".join(client_lines))

        entry.content    = content
        entry.updated_at = datetime.now(timezone.utc)
        session.commit()
        session.refresh(entry)
        return {**_serialize_kb(entry), "_proposal_merged": True}


# ── Upwork API (OAuth2 3-legged + GraphQL probe) ─────────────────────────────
# See api/upwork_api.py. Read-only public scopes. Token persisted to
# .upwork_token.json at repo root; auto-refreshed. This is the foundation for
# the API job-feed (alternative to the Telegram bot) — additive, nothing in the
# bot/scraper paths is touched.

@app.get("/upwork/connect")
def upwork_connect():
    """Kick off the browser OAuth flow — redirects to Upwork's authorize page."""
    from fastapi.responses import RedirectResponse
    import upwork_api
    return RedirectResponse(upwork_api.build_authorize_url())


@app.get("/callback")
def upwork_callback(code: Optional[str] = Query(None), error: Optional[str] = Query(None)):
    """OAuth redirect target (matches the key's registered callback URL).
    Exchanges the code for tokens and shows a simple success/failure page."""
    from fastapi.responses import HTMLResponse
    import upwork_api
    if error:
        return HTMLResponse(f"<h2>Upwork auth error</h2><p>{error}</p>", status_code=400)
    if not code:
        return HTMLResponse("<h2>Missing ?code</h2><p>Open /upwork/connect to start.</p>", status_code=400)
    try:
        upwork_api.exchange_code(code)
    except Exception as e:
        return HTMLResponse(f"<h2>Token exchange failed</h2><pre>{e}</pre>", status_code=500)
    return HTMLResponse(
        "<h2>✓ Upwork connected</h2>"
        "<p>Token saved. You can close this tab. Next: hit "
        "<a href='/upwork/probe'>/upwork/probe</a> to see what the key can pull.</p>"
    )


@app.get("/upwork/status")
def upwork_status():
    import upwork_api
    return {"connected": upwork_api.is_connected()}


@app.get("/upwork/probe")
def upwork_probe():
    """Discovery: list root GraphQL query fields + run a sample job search.
    Returns raw JSON so we can design the feed mapping from real responses."""
    import upwork_api
    try:
        return upwork_api.probe()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/feed-config")
def get_feed_config():
    """Current Upwork API feed filter config (keywords, stop words, rate floors…)."""
    import upwork_api
    return upwork_api.load_feed_config()


@app.put("/feed-config")
def put_feed_config(data: dict):
    """Save the feed filter config (only known keys are kept)."""
    import upwork_api
    return upwork_api.save_feed_config(data or {})


@app.post("/api-fetch")
def api_fetch():
    """Pull jobs from the Upwork API using the saved Feed Settings:
    per-keyword search → merge/dedup → hard post-filter (stop words, keyword-in-text,
    rate floors, country exclude, payment) → upsert with source='api'.
    Dedup on upwork_job_id never clobbers an existing row's source."""
    upwork_api = _feed_api()
    try:
        rows, stats = upwork_api.fetch_and_filter()
    except upwork_api.UpworkError as e:
        raise HTTPException(status_code=400, detail=str(e))  # usually: not connected
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    inserted, skipped, insert_errors = _upsert_api_jobs(rows)
    print(f"[api-fetch] {stats} inserted={inserted} skipped={skipped} insert-errors={insert_errors}")
    return {"ok": True, "inserted": inserted, "skipped_existing": skipped, "insert_errors": insert_errors, **stats}


@app.post("/api-fetch/catchup")
def api_fetch_catchup():
    """Deep fetch: page back through every keyword instead of taking only the
    newest page, and insert everything missed. The background loop runs this by
    itself after a gap; this is the manual handle for draining a known backlog
    (e.g. the first run after @OffersHunterBot shut down on 2026-10-15).

    Slow by design — roughly 200 API calls and a few minutes."""
    upwork_api = _feed_api()
    try:
        rows, stats = upwork_api.fetch_and_filter_deep()
    except upwork_api.UpworkError as e:
        raise HTTPException(status_code=400, detail=str(e))  # usually: not connected
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    inserted, skipped, insert_errors = _upsert_api_jobs(rows)
    print(f"[api-fetch/catchup] {stats} inserted={inserted} skipped={skipped} insert-errors={insert_errors}")
    return {"ok": True, "inserted": inserted, "skipped_existing": skipped, "insert_errors": insert_errors, **stats}


@app.post("/api-feed/prune")
def api_feed_prune():
    """Re-apply the current feed filter to existing source='api' jobs and delete
    the ones that no longer pass (e.g. leftovers inserted before the filter
    existed). Never deletes a job that has a proposal attached."""
    import upwork_api
    cfg = upwork_api.load_feed_config()
    removed, kept, protected = 0, 0, 0
    with Session(engine) as session:
        api_jobs = session.query(Job).filter(Job.source == "api").all()
        for j in api_jobs:
            if session.query(Proposal).filter_by(job_id=j.id).first():
                protected += 1
                continue
            row = {
                "title": j.title,
                "description_full": j.description_full or j.description_snippet or j.raw_message,
                "hourly_rate_max": j.hourly_rate_max,
                "hourly_rate_min": j.hourly_rate_min,
                "fixed_budget": j.fixed_budget,
                "client_country": j.client_country,
                "payment_verified": j.payment_verified,
            }
            # _row_passes returns a drop-reason (truthy) when it should be removed.
            if upwork_api._row_passes(row, cfg):
                session.delete(j)
                removed += 1
            else:
                kept += 1
        session.commit()
    print(f"[api-feed/prune] removed={removed} kept={kept} protected={protected}")
    return {"ok": True, "removed": removed, "kept": kept, "protected_with_proposals": protected}


_OWNER_TZ = ZoneInfo("Europe/Kyiv")


@app.get("/usage-stats")
def usage_stats():
    """
    Aggregate token usage and estimated cost over the current calendar day
    (owner's local time) and current calendar month, broken out by `kind`.
    Used by the header chip.
    """
    now = datetime.now(timezone.utc)
    # "Today" means the owner's calendar day, not a rolling 24h lookback
    # (owner request, 2026-08-20: reset at local midnight, e.g. Thursday
    # 00:00 through Friday 00:00, not "whatever happened in the last 24
    # hours" drifting forward every second). Find local midnight by
    # converting `now` to Europe/Kyiv, zeroing the clock, then converting
    # back to UTC for the DB comparison — ts is stored as UTC throughout,
    # same convention cutoff_month below already uses.
    now_local = now.astimezone(_OWNER_TZ)
    cutoff_24h = now_local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
    cutoff_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    def _bucket(rows):
        by_kind = {}
        total_in = total_out = 0
        cost = 0.0
        for r in rows:
            rates = _MODEL_PRICING.get(r.model, _DEFAULT_PRICING)
            # Cache-aware pricing:
            #   normal input  = rates["input"] per 1M tokens
            #   cache write   = 1.25× input price (25% write premium)
            #   cache read    = 0.10× input price (90% discount)
            cache_write = (r.cache_creation_input_tokens or 0) * rates["input"] * 1.25
            cache_read  = (r.cache_read_input_tokens or 0)     * rates["input"] * 0.10
            normal_in   = (r.input_tokens or 0)                * rates["input"]
            out_cost    = (r.output_tokens or 0)               * rates["output"]
            row_cost = (normal_in + cache_write + cache_read + out_cost) / 1_000_000
            cost += row_cost
            total_in += r.input_tokens or 0
            total_out += r.output_tokens or 0
            k = r.kind or "other"
            slot = by_kind.setdefault(k, {"input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0, "calls": 0})
            slot["input_tokens"] += r.input_tokens or 0
            slot["output_tokens"] += r.output_tokens or 0
            slot["cost_usd"] += row_cost
            slot["calls"] += 1
        return {
            "input_tokens": total_in,
            "output_tokens": total_out,
            "cost_usd": round(cost, 4),
            "by_kind": {k: {**v, "cost_usd": round(v["cost_usd"], 4)} for k, v in by_kind.items()},
            "calls": sum(v["calls"] for v in by_kind.values()),
        }

    with Session(engine) as session:
        rows_24h = list(session.scalars(
            select(TokenUsage).where(TokenUsage.ts >= cutoff_24h)
        ).all())
        rows_month = list(session.scalars(
            select(TokenUsage).where(TokenUsage.ts >= cutoff_month)
        ).all())

    return {
        "last_24h": _bucket(rows_24h),
        "this_month": _bucket(rows_month),
        "month_starts_at": cutoff_month.isoformat(),
        "now": now.isoformat(),
    }


@app.post("/proposals/auto-update-ghosts")
def trigger_ghost_sweep():
    """
    Manually trigger the 10-day ghost timer sweep. Marks proposals as 'ghosted'
    if submitted >10 days ago with no reply. Called on startup automatically;
    can be called via cron or scheduled task for daily runs.
    """
    count = _auto_ghost_proposals()
    return {"ghosted_count": count}


@app.post("/generations")
def record_generation(data: dict):
    """T10, record-only: a letter landed in the textarea (generate / rescan / chat rewrite).
    Body: { job_id, kind, model, text, fired_checks: [str] }. Fire-and-forget from the frontend."""
    text = (data.get("text") or "").strip()
    try:
        job_id = int(data.get("job_id"))
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="job_id is required")
    if not text:
        raise HTTPException(status_code=400, detail="text is required")
    with Session(engine) as session:
        if not session.get(Job, job_id):
            raise HTTPException(status_code=404, detail=f"Job {job_id} not found")
        kind = _generations.clean_kind(data.get("kind"))
        meta = _letters_exp.clean_meta(data)                     # Task 14 G: short_reply / standard, record-only
        if kind == "chat":
            meta = _letters_exp.inherit_for_chat(session, Generation, job_id, meta)
        meta.update(_fit.clean_fit(data))                         # Task 22: fit_override / fit_warnings, record-only
        meta["audit_price"] = _fit.audit_price_offered(text, datetime.now(timezone.utc))   # Task 22: the $150 test
        chosen = data.get("audit_price_chosen")                   # Task 25.5: the owner's price for this client's stated budget
        if isinstance(chosen, int) and not isinstance(chosen, bool) and 0 < chosen <= 20000 and f"${chosen:,}" in text:
            meta["audit_price"] = chosen
        g = Generation(job_id=job_id, kind=kind,
                       model=(str(data.get("model") or "").strip() or None), provider=_get_ai_provider(),
                       text=text, fired_checks=_generations.clean_checks(data.get("fired_checks")),
                       **_generations.with_variant(_generations.clean_bomb(data), text), **meta)
        session.add(g)
        session.commit()
        return {"id": g.id}


@app.get("/generations/stats")
def generation_stats():
    """T10, record-only: median edit ratio and share sent with under 10% edits, per ISO week of the submission."""
    with Session(engine) as session:
        rows = [(p.submitted_at, g.edit_ratio) for g, p in
                session.query(Generation, Proposal).filter(Generation.proposal_id == Proposal.id, Generation.edit_ratio.isnot(None)).all()]
    return _generations.weekly_stats(rows)


@app.get("/letters/recent-openers")
def letters_recent_openers(limit: int = 20, exclude_job_id: int | None = None):
    """Task 14 F, record-only: the openings of the owner's last 20 sent letters (else generations), for the
    preview's previewRepeatsRecent warning. Read-only."""
    with Session(engine) as session:
        return {"items": _generations.recent_openers(session, Proposal, Generation, limit=limit, exclude_job_id=exclude_job_id)}


@app.get("/letters/variant-suggestion")
def letters_variant_suggestion(job_id: int, scope_items: int | None = None):
    """Task 14 G, record-only: Short reply or Standard for a job scored 5+, alternating. The owner can override;
    the suggestion and the variant used are both recorded on the generation. Task 19.2: `scope_items` (counted by the
    frontend, lettersV2.postingScopeItems) of 3+ = "standard" by rule, without advancing the alternation."""
    with Session(engine) as session:
        job = session.get(Job, job_id)
        if not job:
            raise HTTPException(status_code=404, detail=f"Job {job_id} not found")
        return _letters_exp.suggest_variant(session, Generation, job, scope_items=scope_items)


@app.get("/letters/experiment")
def letters_experiment_card():
    """Task 14 G, record-only: the Dashboard "Letters v2 experiment" card."""
    with Session(engine) as session:
        rows = [{"letter_variant": p.letter_variant, "variant_suggested": p.variant_suggested,
                 "variant_reason": p.variant_reason, "status": p.status,
                 "first_reply_at": p.first_reply_at, "client_reply_text": p.client_reply_text,
                 "reply_quality": p.reply_quality, "minutes_post_to_send": p.minutes_post_to_send,
                 "boosted": p.boosted, "auto_captured": p.auto_captured}
                for p in session.query(Proposal).filter(Proposal.letter_variant.isnot(None)).all()]
    return _letters_exp.experiment_card(rows)


@app.post("/proposals/{proposal_id}/reply-quality")
def set_reply_quality(proposal_id: int, data: dict):
    """Task 14 G: the owner's override in Outcomes. Body {reply_quality: "qualified" | "polite" | "none" | null};
    null hands it back to the rule."""
    with Session(engine) as session:
        p = session.get(Proposal, proposal_id)
        if not p:
            raise HTTPException(status_code=404, detail="Proposal not found")
        _letters_exp.set_manual_quality(p, (data or {}).get("reply_quality"))
        session.commit()
        session.refresh(p)
        return _serialize_proposal(p)


# ── Task 22: fit and spend (record-only; api/fit_spend.py) ───────────────────
def _fit_rows(session):
    return [{"status": p.status, "first_reply_at": p.first_reply_at, "submitted_at": p.submitted_at, "sent_at": p.sent_at,
             "connects_bid": p.connects_bid, "bid_amount": p.bid_amount, "bid_currency": p.bid_currency,
             "applicants_band": p.applicants_band, "audit_price": p.audit_price, "sent_text": p.sent_text,
             "minutes_post_to_send": p.minutes_post_to_send, "boosted": p.boosted, "hired_at": p.hired_at,
             "status_updated_at": p.status_updated_at, "contract_value": p.contract_value, "contract_type": p.contract_type,
             "auto_captured": p.auto_captured}
            for p in session.query(Proposal).all()]


@app.get("/fit/stats")
def fit_stats():
    """Task 22.2: the live figures the fit warning quotes ("50+ applicants: since October, N proposals got R replies")."""
    with Session(engine) as session:
        rows = _fit_rows(session)
    return {"crowded": _fit.crowded(rows)}


@app.get("/connects/today")
def connects_today():
    """Task 22.3: the header chip "Connects today: X / 200" (Kyiv day, connects_bid of proposals submitted today)."""
    with Session(engine) as session:
        rows = _fit_rows(session)
    return _fit.connects_today(rows)


@app.get("/fit-spend/dashboard")
def fit_spend_dashboard():
    """Task 22: the Dashboard lines: the audit price test, Connects by week (last 4), hires and revenue by month."""
    with Session(engine) as session:
        rows = _fit_rows(session)
    return {"audit_test": _fit.audit_price_test(rows), "connects_weekly": _fit.connects_weekly(rows),
            "hires": _fit.hires_by_month(rows), "today": _fit.connects_today(rows)}


@app.post("/proposals/{proposal_id}/hire")
def set_proposal_hire(proposal_id: int, data: dict):
    """Task 22.6: the owner's manual control. Body {hired: bool, contract_value: str, contract_type: hourly|fixed|retainer}.
    Nothing is scraped."""
    with Session(engine) as session:
        p = session.get(Proposal, proposal_id)
        if not p:
            raise HTTPException(status_code=404, detail="Proposal not found")
        _fit.apply_hire(p, data)
        session.commit()
        session.refresh(p)
        return _serialize_proposal(p)


@app.get("/bid-signals")
def bid_signals_card():
    """T12, record-only: reply / open rate by the bid snapshots taken at submit. A hint, never a filter."""
    with Session(engine) as session:
        rows = [{"status": p.status, "first_reply_at": p.first_reply_at, "boost_ladder_json": p.boost_ladder_json, "connects_bid": p.connects_bid,
                 "applicants_band": p.applicants_band, "client_spend_band": p.client_spend_band, "title_has_audit": p.title_has_audit}
                for p in session.query(Proposal).all()]
    return _bid_signals.dashboard(rows)


@app.get("/style-variants")
def style_variants_card():
    """T13, record-only: opened / replied by the style variant carried onto the proposal."""
    with Session(engine) as session:
        rows = [{"status": p.status, "first_reply_at": p.first_reply_at, "style_variant": p.style_variant}
                for p in session.query(Proposal).all()]
    return _bid_signals.variants(rows)


@app.get("/calibration")
def calibration_card():
    """T9, record-only: reply and open rate by analyser verdict and score band, from the
    snapshots stored on proposals (never from jobs.last_analysis_json), split by regime.
    The analyser gives hints; nothing here feeds the generator."""
    with Session(engine) as session:
        rows = [{"analysis_json": p.analysis_json, "status": p.status, "first_reply_at": p.first_reply_at}
                for p in session.query(Proposal).filter(Proposal.analysis_json.isnot(None)).all()]
    return _calibration.calibrate(rows)


@app.get("/dashboard-stats")
def dashboard_stats():
    """
    Aggregate proposal funnel (sent/replied/hired/ghosted), send-time distribution,
    and bid statistics. Used by the Dashboard tab for funnel, crosstab, and trend views.
    """
    return _compute_dashboard_stats()


# ── Rule-violation telemetry (DESIGN.md §16, Phase C) ─────────────────────────

@app.post("/rule-violations")
def record_rule_violations(data: dict):
    """
    Record which rule/guard pre-checks fired during a generation or analysis.
    Body: { job_id?: int, surface: "generator"|"analyser", checks: [str, ...] }.
    Fire-and-forget from the frontend — best-effort, never blocks the UI.
    """
    surface = (data.get("surface") or "").strip()
    checks = data.get("checks") or []
    if surface not in ("generator", "analyser") or not isinstance(checks, list):
        raise HTTPException(status_code=400, detail="surface must be generator|analyser and checks a list")
    job_id = data.get("job_id")
    try:
        job_id = int(job_id) if job_id is not None else None
    except (ValueError, TypeError):
        job_id = None
    with Session(engine) as session:
        for name in checks:
            name = str(name).strip()
            if not name:
                continue
            session.add(RuleViolation(job_id=job_id, surface=surface, check_name=name))
        session.commit()
    return {"recorded": len([c for c in checks if str(c).strip()])}


@app.get("/rule-violations/stats")
def rule_violation_stats(days: int = Query(30, description="Look-back window in days")):
    """
    Aggregate the most-fired rule/guard checks over the last `days`, split by
    surface. Drives the 'top violations' readout so hardening is data-driven.
    """
    cutoff = datetime.now(timezone.utc) - timedelta(days=max(1, days))
    with Session(engine) as session:
        rows = session.query(RuleViolation).filter(RuleViolation.ts >= cutoff).all()
    by_surface: dict = {"generator": {}, "analyser": {}}
    total_events = 0
    distinct_runs = set()
    for r in rows:
        total_events += 1
        bucket = by_surface.setdefault(r.surface, {})
        bucket[r.check_name] = bucket.get(r.check_name, 0) + 1
        # Approximate a "run" by (surface, job_id, minute) so we can count runs.
        distinct_runs.add((r.surface, r.job_id, r.ts.replace(second=0, microsecond=0) if r.ts else None))
    def _top(d):
        return sorted(({"check": k, "count": v} for k, v in d.items()), key=lambda x: -x["count"])
    return {
        "days": days,
        "total_events": total_events,
        "approx_runs": len(distinct_runs),
        "generator_top": _top(by_surface.get("generator", {})),
        "analyser_top": _top(by_surface.get("analyser", {})),
    }


# ── Helpers for segmented outcome stats ──────────────────────────────────────

def _parse_spend_usd(val) -> "float | None":
    """Parse client_total_spent_detail (e.g. '$1.2K', '$100K+', '$0') → float USD."""
    if val is None:
        return None
    s = str(val).strip().lstrip('$').replace(',', '').replace('+', '').strip()
    mult = 1.0
    if s.upper().endswith('K'):
        mult, s = 1_000.0, s[:-1]
    elif s.upper().endswith('M'):
        mult, s = 1_000_000.0, s[:-1]
    try:
        return float(s) * mult
    except (ValueError, TypeError):
        return None


def _spend_tier_label(usd) -> "str | None":
    """Bucket a USD float into a spend-tier label used in outcome stats."""
    if usd is None:
        return None
    if usd < 1.0:
        return "$0"
    if usd < 1_000:
        return "<$1K"
    if usd < 10_000:
        return "$1K–10K"     # $1K–10K
    if usd < 100_000:
        return "$10K–100K"   # $10K–100K
    return "$100K+"


def _rate_band_label(snap: dict) -> "str | None":
    """Return rate-band label from a job-snapshot dict (fixed / hourly tiers)."""
    if snap.get("fixed_budget"):
        return "Fixed"
    rate = snap.get("hourly_rate_max") or snap.get("hourly_rate_min")
    if rate is None:
        return None
    try:
        rate = float(rate)
    except (ValueError, TypeError):
        return None
    if rate < 30:
        return "<$30/hr"
    if rate <= 60:
        return "$30–60/hr"   # $30–60/hr
    return "$60+/hr"


_EU_COUNTRIES_LC = frozenset({
    "germany", "france", "netherlands", "united kingdom", "uk",
    "sweden", "norway", "denmark", "finland", "switzerland",
    "austria", "belgium", "spain", "portugal", "italy", "poland",
    "czech republic", "ireland", "luxembourg", "estonia", "latvia",
    "lithuania", "slovakia", "slovenia", "croatia", "hungary",
    "romania", "bulgaria", "greece", "cyprus", "malta",
})
_US_VARIANTS_LC = frozenset({"united states", "us", "usa", "u.s.", "u.s.a."})


def _country_bucket_label(country) -> "str | None":
    """Bucket a country string into US / EU / Other, or None if unknown."""
    if not country:
        return None
    c = str(country).strip().lower()
    if c in _US_VARIANTS_LC:
        return "US"
    if c in _EU_COUNTRIES_LC:
        return "EU"
    return "Other"


def _build_outcome_stats_prompt_section() -> str:
    """
    Build a compact outcome-stats block for injection into the /claude proxy
    system prompt (kinds: analysis, proposal, and their rescan variants).
    Graduated by sample size:
      • < 3 submitted   → empty (nothing meaningful to say)
      • 3-9 resolved    → short global line + explicit "small sample" caveat
      • >= 10 resolved  → full global + segmented breakdowns (last 90 days)
    """
    stats = _compute_dashboard_stats()
    funnel = stats.get("funnel", {})

    # Submitted = every proposal that actually went out (everything except draft).
    # The reply-rate DENOMINATOR must include viewed + invited — they are
    # submitted proposals that simply haven't resolved (previously dropped,
    # which inflated the rate).
    _NONDRAFT = {"sent", "viewed", "invited", "replied", "interviewing", "hired",
                 "ghosted", "declined", "expired", "withdrawn"}
    submitted_total = sum(funnel.get(s, 0) for s in _NONDRAFT)

    # Resolved = had a definitive outcome (engaged positively or closed cold).
    # 'invited' is a client-initiated positive signal → counts here AND below.
    _RESOLVED = {"invited", "replied", "interviewing", "hired",
                 "ghosted", "declined", "expired", "withdrawn"}
    resolved_count = sum(funnel.get(s, 0) for s in _RESOLVED)

    if submitted_total < 3:
        return ""

    # Positive outcome = client engaged: invited Artem, replied, interviewing, or hired.
    positive = (funnel.get("invited", 0) + funnel.get("replied", 0)
                + funnel.get("interviewing", 0) + funnel.get("hired", 0))
    reply_rate_pct = round((positive / submitted_total) * 100) if submitted_total > 0 else 0
    hired_count = funnel.get("hired", 0)
    small_sample = resolved_count < 10

    # Most common send-time bucket (excluding no_timestamp)
    tb = stats.get("send_time_buckets", {})
    best_bucket = max(
        (k for k in tb if k != "no_timestamp"),
        key=lambda k: tb.get(k, 0),
        default=None
    )

    # Bid average (USD preferred, first currency otherwise)
    bid_stats = stats.get("bid_stats", {})
    bid_avg_str = ""
    for currency in ("USD", *bid_stats.keys()):
        if currency in bid_stats and bid_stats[currency]["count"] > 0:
            avg = bid_stats[currency]["average"]
            bid_avg_str = f"${avg:,.0f} {currency}"
            break

    lines = [
        "\n# Artem's Proposal Outcome Stats (live data)",
        "Use these stats as calibration context when scoring this job or advising on bid / timing strategy."
        + (" NOTE: small sample so far — treat as directional, not definitive; weight lightly." if small_sample else ""),
        f"- Submitted: {submitted_total} | Positive (invited/replied/interviewing/hired): {positive} ({reply_rate_pct}%) | Hired: {hired_count}",
    ]
    if bid_avg_str:
        lines.append(f"- Average bid amount: {bid_avg_str}")
    if best_bucket and best_bucket != "no_timestamp":
        bucket_label = {
            "<15min": "under 15 minutes", "15-60min": "15–60 minutes",
            "1-6hr": "1–6 hours", "6-24hr": "6–24 hours", ">24hr": "over 24 hours",
        }.get(best_bucket, best_bucket)
        lines.append(f"- Most common time-to-submit: {bucket_label} after job capture")

    # ── Segmented stats — last 90 days ───────────────────────────────────────
    # 'invited' is a positive client-initiated signal (matches the global calc).
    _POSITIVE = {"invited", "replied", "interviewing", "hired"}
    cutoff_90d = datetime.now(timezone.utc) - timedelta(days=90)
    with Session(engine) as _s90:
        recent_rows = [
            p for p in _s90.query(Proposal).filter(
                Proposal.created_at >= cutoff_90d,
                Proposal.status.in_(list(_RESOLVED))
            ).all()
        ]

    if len(recent_rows) >= 5:
        # Parse each snapshot once into a flat annotation dict
        parsed_rows = []
        for p in recent_rows:
            snap: dict = {}
            if p.job_snapshot_json:
                try:
                    snap = _json_mod.loads(p.job_snapshot_json)
                except Exception:
                    pass
            spend_usd = _parse_spend_usd(snap.get("client_total_spent_detail"))
            parsed_rows.append({
                "pos":     p.status in _POSITIVE,
                "hired":   p.status == "hired",
                "spend":   _spend_tier_label(spend_usd),
                "rate":    _rate_band_label(snap),
                "country": _country_bucket_label(snap.get("client_country")),
            })

        _BUCKET_ORDER: dict = {
            "spend":   ["$0", "<$1K", "$1K–10K", "$10K–100K", "$100K+"],
            "rate":    ["<$30/hr", "$30–60/hr", "$60+/hr", "Fixed"],
            "country": ["US", "EU", "Other"],
        }
        _DIM_LABEL = {"spend": "client spend tier", "rate": "rate band", "country": "client country"}
        _MIN_BUCKET = 3

        for dim_key in ("spend", "rate", "country"):
            tally: dict = {}
            for row in parsed_rows:
                label = row[dim_key]
                if label is None:
                    continue
                cell = tally.setdefault(label, {"n": 0, "pos": 0, "hired": 0})
                cell["n"] += 1
                if row["pos"]:
                    cell["pos"] += 1
                if row["hired"]:
                    cell["hired"] += 1

            qualifying = {k: v for k, v in tally.items() if v["n"] >= _MIN_BUCKET}
            if not qualifying:
                continue

            ordered = [k for k in _BUCKET_ORDER[dim_key] if k in qualifying]
            total_n = sum(v["n"] for v in qualifying.values())
            dim_lines = []
            for k in ordered:
                v = qualifying[k]
                rr = round(v["pos"] / v["n"] * 100)
                dim_lines.append(f"  {k}: {rr}% reply, {v['hired']} hired (n={v['n']})")
            if dim_lines:
                lines.append(
                    f"By {_DIM_LABEL[dim_key]} (last 90 days, n={total_n}):\n"
                    + "\n".join(dim_lines)
                )

    lines.append(
        "If this job pattern historically correlates with ghosting, weigh that negatively. "
        "If it matches past wins (similar rate band, client spend, category), note it positively."
    )
    return "\n".join(lines)


# ── Analysis call timing (Task 12, 2026-12-08) ───────────────────────────────
# The catch-up scan's confirmation shows "31 jobs to score, about 15 minutes (via CLI)". Nothing timed
# the analyser before, so /claude now records how long each successful `analysis` call took, with the
# provider it went through (the CLI bridge is much slower than the API). The last 50 are kept in
# analysis_timings.local.json (gitignored via *.local.json). Record-only: nothing else reads it.
_ANALYSIS_TIMINGS_FILE = ROOT / "analysis_timings.local.json"
_ANALYSIS_TIMINGS_KEEP = 50
_ANALYSIS_TIMED_KINDS = {"analysis"}


def _load_analysis_timings(path=None) -> list:
    path = Path(path or _ANALYSIS_TIMINGS_FILE)
    try:
        rows = _json_mod.loads(path.read_text(encoding="utf-8"))
        return [r for r in rows if isinstance(r, dict) and isinstance(r.get("seconds"), (int, float))]
    except (OSError, ValueError):
        return []


def _record_analysis_timing(kind: str, provider: str, seconds: float, path=None) -> None:
    if kind not in _ANALYSIS_TIMED_KINDS or not (seconds > 0):
        return
    path = Path(path or _ANALYSIS_TIMINGS_FILE)
    rows = _load_analysis_timings(path)
    rows.append({"ts": datetime.now(timezone.utc).isoformat(), "provider": provider, "seconds": round(seconds, 1)})
    try:
        path.write_text(_json_mod.dumps(rows[-_ANALYSIS_TIMINGS_KEEP:]), encoding="utf-8")
    except OSError as e:
        print(f"[analysis-timing] could not save: {e}")


def _analysis_timing_summary(provider: str, rows: list, last: int = 20) -> dict:
    mine = [r["seconds"] for r in rows if r.get("provider") == provider][-last:]
    return {"provider": provider, "count": len(mine),
            "avg_seconds": round(sum(mine) / len(mine), 1) if mine else None,
            "recent_seconds": mine}


@app.get("/analysis-timing")
def analysis_timing():
    """Average duration of the recent analysis calls for the CURRENT provider (cli/api)."""
    return _analysis_timing_summary(_get_ai_provider(), _load_analysis_timings())


@app.post("/claude")
async def claude_proxy(request: dict):
    """Proxy Claude API calls from the frontend to avoid CORS issues."""
    import httpx
    import os
    import json as json_lib
    import time as _time_mod
    _t0 = _time_mod.monotonic()

    api_key = os.getenv("ANTHROPIC_API_KEY")
    # In CLI mode the key is not needed — skip the guard so the request
    # reaches the CLI routing branch even when the key is absent/expired.
    if not api_key and _get_ai_provider() != "cli":
        raise HTTPException(status_code=500, detail="ANTHROPIC_API_KEY not set in .env")

    try:
        # Frontend can pass `_kind` to label the call for usage tracking.
        # Strip before forwarding to Anthropic so it doesn't reject the field.
        kind = (request.pop("_kind", None) or "other")
        # `_betas` lets the frontend request beta features (e.g. PDF document
        # blocks). Strip before forwarding; translate to the beta header instead.
        betas = request.pop("_betas", None) or []
        # `_web`: this one call may search the web. Only the CLI bridge can do it (it then runs `claude -p` with
        # WebSearch + WebFetch and nothing else); the API path has no web-search tool enabled in this app, so
        # there the flag is dropped and the model answers from memory. Callers that need to know ask /ai-provider.
        web = bool(request.pop("_web", False))
        model = _resolve_model(request.get("model"))
        request["model"] = model  # the forwarded payload must carry the resolved name, not the requested one

        # ── Outcome stats injection for Analyser / Generator (Chunk 5) ──
        # The analyser and generator build their system prompts client-side
        # and call /claude directly (not /chat), so we inject the live
        # outcome-stats section here when the call is one of those kinds.
        # Gated at ≥10 resolved outcomes inside the helper.
        _STATS_INJECT_KINDS = {"analysis", "analysis_rescan", "proposal", "proposal_rescan"}
        if kind in _STATS_INJECT_KINDS:
            stats_section = _build_outcome_stats_prompt_section()
            if stats_section:
                existing_system = request.get("system")
                suffix = "\n\n---\n" + stats_section
                # Anthropic accepts `system` as either a string or a list of
                # content blocks. Handle both — append to the trailing text.
                if isinstance(existing_system, list):
                    if existing_system and isinstance(existing_system[-1], dict) and existing_system[-1].get("type") == "text":
                        existing_system[-1]["text"] = (existing_system[-1].get("text") or "") + suffix
                    else:
                        existing_system.append({"type": "text", "text": stats_section})
                    request["system"] = existing_system
                else:
                    request["system"] = ((existing_system or "") + suffix).strip()
                # P1 verification: log so we can confirm injection actually
                # happens (handoff says it was implemented but never validated)
                print(f"[stats-inject] {kind}: appended {len(stats_section)} chars of outcome stats")
            else:
                # Helper returned empty — most likely <10 resolved outcomes yet.
                print(f"[stats-inject] {kind}: SKIPPED (helper returned empty — need ≥10 resolved outcomes)")

        # ── CLI bridge routing ──────────────────────────────────────────────
        # When the user has switched to CLI mode, flatten the request into a
        # plain text prompt and pipe it through the local cli-bridge.js server
        # (port = CLI_BRIDGE_PORT) instead of calling api.anthropic.com.
        if _get_ai_provider() == "cli":
            import httpx as _httpx_cli
            import traceback as _tb
            _cli_bridge_retried = False
            while True:
              try:
                prompt_text = _flatten_for_cli(request)
                print(f"[CLI bridge] {kind}: {len(prompt_text)} chars → {_bridge_url('/ai')}")
                async with _httpx_cli.AsyncClient(timeout=300.0) as br:
                    # Pass the requested model so the bridge forces it via --model
                    # (else the CLI uses its default — often Opus, the slowest).
                    br_resp = await br.post(_bridge_url("/ai"), json={"prompt": prompt_text, "model": model, **({"web": True} if web else {})},
                                            headers=_bridge_headers())
                if br_resp.status_code != 200:
                    raise HTTPException(status_code=502, detail=f"CLI bridge error: {br_resp.text}")
                text = br_resp.json().get("content", "")
                print(f"[CLI bridge] {kind}: got {len(text)} chars back")
                _record_analysis_timing(kind, "cli", _time_mod.monotonic() - _t0)
                return {
                    "id": "cli-bridge",
                    "type": "message",
                    "role": "assistant",
                    "model": model,
                    "content": [{"type": "text", "text": text}],
                    "stop_reason": "end_turn",
                    "usage": {"input_tokens": 0, "output_tokens": 0},
                }
              except HTTPException:
                raise
              except _httpx_cli.ConnectError:
                # Self-heal: the bridge may have been closed or never started
                # this session — spawn it and retry this SAME request once
                # before giving up (owner request, 2026-08-18: "always
                # available... at any time").
                if not _cli_bridge_retried and await _ensure_cli_bridge_running(wait_for_ready=True):
                    _cli_bridge_retried = True
                    continue
                raise HTTPException(
                    status_code=502,
                    detail="CLI bridge offline and could not auto-start (Node.js missing from PATH?) — open a terminal and run: node cli-bridge.js"
                )
              except _httpx_cli.TimeoutException:
                raise HTTPException(
                    status_code=504,
                    detail=f"CLI bridge timed out ({kind}) — the CLI is slow on large prompts; try again"
                )
              except Exception as _cli_e:
                # Surface the REAL error instead of a bare 500 so it's diagnosable.
                print(f"[CLI bridge] {kind}: EXCEPTION {type(_cli_e).__name__}: {_cli_e}")
                _tb.print_exc()
                raise HTTPException(status_code=500, detail=f"CLI bridge failed ({kind}): {type(_cli_e).__name__}: {_cli_e}")

        # ── Prompt caching ──────────────────────────────────────────────────
        # Convert a string system prompt into two content blocks so Anthropic
        # can cache the static KB prefix (profile + rules + core + examples).
        # Minimum cacheable size: Sonnet family ≥1 024 tokens (~4 096 chars),
        #                         Haiku 4.5    ≥4 096 tokens (~16 384 chars).
        # No beta header needed — caching is GA.  TTL: 5 min ephemeral.
        #
        # Split priority (first match wins):
        #   1. "=== JOB-SPECIFIC CONTENT (uncached) ===" — the generator's own
        #      unconditional marker (JobDetail.jsx). Everything above it is
        #      the ~400-line rule/pattern wall, byte-identical across every
        #      job and every call — the part actually worth caching. Everything
        #      from the marker onward (KB rules filtered by job vertical,
        #      Digit Bomb facts, case portfolio, past-proposal examples) varies
        #      per job/call and must never be inside the cached prefix.
        #      (Confirmed via token_usage telemetry 2026-08-19: before this
        #      marker existed, job-varying KB-rules text sat near the START of
        #      the prompt, so the cached "prefix" diverged on almost every call
        #      and cache_read_input_tokens stayed ~0 for 13+ weeks while
        #      cache_creation_input_tokens climbed 7x — paying the 25% write
        #      surcharge on every call with virtually no offsetting reads.)
        #   2. "\n\nARTEM'S ADJUSTMENTS" — chat-transcript adjustments injected
        #      by the frontend start here; everything above is the static KB.
        #   3. "\n---\n"                 — stats-injection separator appended
        #      server-side; KB content lives above it.
        #   4. No separator              — entire system is static (e.g. first
        #      call, no adjustments, stats gate hasn't fired yet).
        #
        # Caching only saves money when the same prefix is re-used within 5 min
        # (cache write costs 25% more than normal input; cache read costs 10%).
        # Splitting correctly ensures adjustments (which change per turn) are
        # NOT included in the cacheable prefix — otherwise every chat turn would
        # pay the write premium with no offsetting reads.
        _cache_min = 16384 if "haiku" in model.lower() else 4096
        _sys = request.get("system")
        if isinstance(_sys, str):
            # Try splits in order of precision
            _split = _sys.find("=== JOB-SPECIFIC CONTENT (uncached) ===")
            if _split == -1:
                _split = _sys.find("\n\nARTEM'S ADJUSTMENTS")   # chat transcript marker
            if _split == -1:
                _split = _sys.find("\n---\n")               # stats separator
            if _split != -1:
                _static = _sys[:_split]
                _dynamic = _sys[_split:]          # keep the marker/separator in dynamic
            else:
                _static = _sys                    # entire system is static
                _dynamic = ""
            if len(_static) >= _cache_min:
                _blocks: list = [{"type": "text", "text": _static,
                                   "cache_control": {"type": "ephemeral"}}]
                if _dynamic:
                    _blocks.append({"type": "text", "text": _dynamic})
                request["system"] = _blocks
                print(f"[cache] {kind}: prefix={len(_static)}ch  dynamic={len(_dynamic)}ch  (model={model})")
            else:
                print(f"[cache] {kind}: static too short ({len(_static)}ch < {_cache_min}ch), skipped")
        elif isinstance(_sys, list) and _sys:
            # Already a list (stats-inject converted it or frontend sent blocks).
            # Cache the first block if it doesn't already have cache_control.
            _first = _sys[0]
            if isinstance(_first, dict) and not _first.get("cache_control"):
                _first_text = _first.get("text", "")
                if len(_first_text) >= _cache_min:
                    _first["cache_control"] = {"type": "ephemeral"}
                    request["system"] = _sys
                    print(f"[cache] {kind}: cached list[0] ({len(_first_text)}ch)")

        # Build extra headers — PDF document blocks need the beta flag.
        extra_headers: dict = {}
        if betas:
            extra_headers["anthropic-beta"] = ",".join(betas)

        async with httpx.AsyncClient(timeout=90.0) as client:
            response = await client.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                    **extra_headers,
                },
                json=request,
            )
            raw = response.text
            print(f"[Claude] status={response.status_code} len={len(raw)} preview={raw[:300]}")
            if response.status_code != 200:
                raise HTTPException(
                    status_code=response.status_code,
                    detail=f"Claude API error: {raw}"
                )
            import json as _json
            parsed = _json.loads(raw)
            _record_usage(kind, model, parsed)
            _record_analysis_timing(kind, "api", _time_mod.monotonic() - _t0)
            # Log cache results so the first post-deploy test is easy to verify.
            _u = (parsed or {}).get("usage") or {}
            _cc = _u.get("cache_creation_input_tokens") or 0
            _cr = _u.get("cache_read_input_tokens") or 0
            if _cc or _cr:
                print(f"[cache result] {kind}: write={_cc}  read={_cr}  (saved≈{round(_cr * 0.9)} tokens at cache price)")
            return parsed
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="Claude API timed out")
    except HTTPException:
        raise  # let 502 (bridge offline) and other explicit codes pass through
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
