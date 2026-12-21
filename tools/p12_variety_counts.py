"""P12 Part E 1: the campaign-level sameness counts over every stored chain of a DATABASE COPY (read only).

The planning chat's scan of 21 Dec (48 chains, 147 messages) found the same few phrases across the campaign. This prints the same
counts, so a rewrite can be measured before / after. It opens the file READ ONLY and refuses the live database (METRO_PLAN hard
rule "Live database": checks run on a copy).

Usage:  .venv\\Scripts\\python tools\\p12_variety_counts.py --db <copy.db> [--campaign 1] [--json]
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "api"))

# (label, regex over the message text, scope) - scope "msg" counts messages, "chain" counts chains with a hit in a subject
PATTERNS = [
    ("behind-the-scenes", re.compile(r"behind[- ]the[- ]scenes", re.I), "msg"),
    ("under your name", re.compile(r"\bunder your (?:name|brand)\b", re.I), "msg"),
    ("when your team is full", re.compile(r"\b(?:when|if) your team is (?:full|stretched|at capacity)\b|\bteam is full\b", re.I), "msg"),
    ("Send us one account / Pick one client", re.compile(r"\bsend (?:us|me|over) one\b|\bpick one (?:client|account)\b", re.I), "msg"),
    ("Read that / Was reading opener", None, "msg"),
    ("Last note / one from me / Closing the loop", re.compile(r"\blast note\b|\bone (?:more|last) (?:note )?from me\b|\bclosing the loop\b|"
                                                             r"\bthat's my last\b", re.I), "msg"),
    ("subject 'Google Ads and SEO for <X> clients'", re.compile(r"^google ads and seo for .+ clients?$", re.I), "chain"),
]
OPENER = re.compile(r"^(?:read that|was reading|i read that|reading (?:about|that)|i was reading)\b", re.I)


def _is_copy(p: Path) -> bool:
    live = (ROOT / "upwork_jobs.db").resolve()
    try:
        if p.resolve() == live or p.resolve().is_relative_to(ROOT.resolve()):
            return False
        if live.exists() and p.exists() and p.stat().st_ino == live.stat().st_ino and p.stat().st_dev == live.stat().st_dev:
            return False
    except OSError:
        return False
    return True


def first_sentence(body: str) -> str:
    lines = [x.strip() for x in (body or "").splitlines() if x.strip()]
    if lines and re.match(r"^(hi|hello|hey)\b", lines[0], re.I):
        lines = lines[1:]
    return lines[0] if lines else ""


def counts(rows: list[dict]) -> dict:
    """rows: {lead_id, step, channel, subject, body, job}. Model-written messages only (the built intro and pointer are left out)."""
    msgs = [r for r in rows if r.get("job") not in ("intro", "pointer")]
    chains = sorted({r["lead_id"] for r in rows})
    out = {"chains": len(chains), "messages": len(msgs), "counts": {}, "subjects": Counter(), "openers": Counter()}
    for label, rx, scope in PATTERNS:
        if label.startswith("Read that"):
            out["counts"][label] = sum(1 for r in msgs if OPENER.search(first_sentence(r["body"])))
            continue
        if scope == "chain":
            hit = {r["lead_id"] for r in rows if r.get("subject") and rx.search(r["subject"].strip())}
            out["counts"][label] = len(hit)
            continue
        out["counts"][label] = sum(1 for r in msgs if rx.search((r.get("subject") or "") + "\n" + (r["body"] or "")))
    for r in msgs:
        if r.get("subject"):
            out["subjects"][re.sub(r"\bfor .+$", "for <X>", r["subject"].strip())] += 1
        out["openers"][" ".join(first_sentence(r["body"]).split()[:3])] += 1
    return out


def read_rows(db: Path, campaign: int | None) -> list[dict]:
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    q = ("SELECT t.lead_id, t.cycle, t.step, t.channel, t.subject, t.body, l.chain_json FROM metro_touches t "
         "JOIN metro_leads l ON l.id = t.lead_id WHERE t.status IN ('draft', 'scheduled', 'sent', 'unconfirmed') "
         "AND t.cycle = COALESCE(l.current_cycle, 1)" + (" AND l.campaign_id = ?" if campaign else ""))
    out = []
    for r in con.execute(q, (campaign,) if campaign else ()):
        try:
            steps = {int(s["step"]): s.get("job") for s in (json.loads(r["chain_json"] or "{}").get("plan") or {}).get("steps", [])}
        except (ValueError, TypeError, AttributeError):
            steps = {}
        out.append({"lead_id": r["lead_id"], "step": r["step"], "channel": r["channel"], "subject": r["subject"], "body": r["body"] or "",
                    "job": steps.get(int(r["step"]))})
    con.close()
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--campaign", type=int)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    db = Path(a.db)
    if not db.exists() or not _is_copy(db):
        print("refused: give a COPY of the database outside the repo (tools/scratch_check.py --copy-live makes one)")
        return 2
    res = counts(read_rows(db, a.campaign))
    if a.json:
        print(json.dumps({**res, "subjects": res["subjects"].most_common(12), "openers": res["openers"].most_common(12)}, indent=1))
        return 0
    print(f"{res['chains']} chains, {res['messages']} model-written messages")
    for k, v in res["counts"].items():
        print(f"  {v:4d}  {k}")
    print("most common subjects:", res["subjects"].most_common(6))
    print("most common openers :", res["openers"].most_common(8))
    return 0


if __name__ == "__main__":
    sys.exit(main())
