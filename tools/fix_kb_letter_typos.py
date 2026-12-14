"""Task 16.2 (owner, 2026-12-10): correct the deliberate typos in the KB copies of sent letters.

Why: the generator learns from past letters. Up to 2026-12-10 its prompt asked for 1-2 deliberate typos per
letter ("alot", "the the", "some thing") and, since June, an "occasional missing apostrophe" (Sonnet 5.5 obeyed
from late November). The KB `sent_proposal` copies of those letters are injected into the prompt as examples, so
they keep teaching the old habit. This tool corrects ONLY the typo tokens in them:

    thats -> that's, whats -> what's, its (before a / the / not / been, and since 17.2 all / usually / hard / more /
    one / that / where / ...) -> it's, ..., alot -> a lot,
    "the the" -> "the", "some thing" -> "something", "any thing" -> "anything" (not "any thing that")

Only the "## Cover Letter" section of an entry is corrected: the same entry also carries the client's posting
("## Job Posting"), the message thread ("## Messages") and client info, which are the client's own words or the
chat history and stay as they are. An entry with no "## Cover Letter" heading is taken as a letter as a whole.
Nothing else in the text changes. `proposals.sent_text` is NEVER touched: it is the record of what was sent.
`updated_at` is NOT changed either: GET /kb?type=sent_proposal&limit=8 picks examples by updated_at, so bumping it
would push old letters into the prompt.

The patterns mirror frontend/src/lib/lettersV2.js findDeliberateTypos (incl. findMissingApostrophes).

Usage (dry run by default; --apply writes, and is refused on the live DB unless --backup-ok names a backup file):
  .venv\\Scripts\\python tools\\fix_kb_letter_typos.py --db <copy.db>
  .venv\\Scripts\\python tools\\fix_kb_letter_typos.py --db upwork_jobs.db --apply --backup-ok <backup path>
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
LIVE_DB = ROOT / "upwork_jobs.db"

# KB entry types that hold copies of sent letters used as prompt examples
# (JobDetail.jsx: /kb?type=sent_proposal and /kb?type=feedback&tag=proposal_liked).
EXAMPLE_TYPES = ("sent_proposal", "feedback")

CONTRACTIONS = {
    "theres": "there's", "whats": "what's", "thats": "that's", "dont": "don't", "doesnt": "doesn't",
    "didnt": "didn't", "cant": "can't", "wont": "won't", "isnt": "isn't", "arent": "aren't", "wasnt": "wasn't",
    "werent": "weren't", "youre": "you're", "youll": "you'll", "youd": "you'd", "youve": "you've", "im": "I'm",
    "ive": "I've", "its": "it's",
}
# 17.2 (owner, 2026-12-14): "its" is also "it's" before the words that read as "it is / it has" ("its usually",
# "its all", "its hard"), the list in lettersV2.js ITS_CONTRACTION_NEXT; "at its best" stays (the possessive).
ITS_CONTRACTION_NEXT = ("a", "the", "not", "been", "all", "usually", "still", "worth", "hard", "more", "one", "that",
                        "where", "likely", "easy", "just", "also", "often", "really", "important", "possible", "better",
                        "best", "why", "how", "what", "when")
MISSING_APOSTROPHE_RE = re.compile(
    r"\b(theres|whats|thats|dont|doesnt|didnt|cant|wont|isnt|arent|wasnt|werent|youre|youll|youd|youve|im|ive"
    r"|(?<!\bat\s)its(?=\s+(?:" + "|".join(ITS_CONTRACTION_NEXT) + r")\b))\b", re.I)
ALOT_RE = re.compile(r"\balot\b", re.I)
DOUBLE_RE = re.compile(r"\b([A-Za-z]+)([ \t]+)(\1)\b", re.I)
DOUBLE_OK = {"that", "had"}
SPLIT_RE = re.compile(r"\b(some|any)[ \t]+(thing)\b(?![ \t]+that\b)", re.I)
# "its" before a word that usually means "it is" but is outside the safe list: reported, never changed
ITS_AMBIGUOUS_RE = re.compile(
    r"\bits\s+(?:worth|still|usually|often|where|what|also|only|just|fine|easy|likely|going|how|why|because|more|less"
    r"|very|too|all|about|clear|possible|important|always|never|exactly|already|probably|mostly|really|in|on|at|for"
    r"|when|why|that|time|hard|easier|better|worse|common|normal|rare|one)\b", re.I)


def _case_like(src: str, repl: str) -> str:
    """Keep the source token's leading capital ("Thats" -> "That's"). "im"/"ive" always take a capital I."""
    if repl.startswith("I'"):
        return repl
    return repl[0].upper() + repl[1:] if src[:1].isupper() else repl


def _apostrophe(text: str) -> str:
    """The apostrophe this letter already uses most (curly or straight); straight when it has none."""
    return "’" if text.count("’") > text.count("'") else "'"


def fix_text(text: str) -> tuple[str, Counter, list[str]]:
    """Return (fixed text, Counter of fixes per pattern, list of ambiguous snippets left unchanged)."""
    fixes: Counter = Counter()
    ap = _apostrophe(text)

    def _contr(m: re.Match) -> str:
        tok = m.group(1)
        if tok == "IM":  # an identifier ("IM channels"), as in findMissingApostrophes
            return tok
        fixes[f"missingApostrophe:{tok.lower()}"] += 1
        return _case_like(tok, CONTRACTIONS[tok.lower()]).replace("'", ap)

    def _alot(m: re.Match) -> str:
        fixes["alot"] += 1
        return "A lot" if m.group(0)[0].isupper() else "a lot"

    def _double(m: re.Match) -> str:
        if m.group(1).lower() != m.group(3).lower() or m.group(1).lower() in DOUBLE_OK:
            return m.group(0)
        fixes[f"doubledWord:{m.group(1).lower()}"] += 1
        return m.group(1)

    def _split(m: re.Match) -> str:
        fixes[f"{m.group(1).lower()}Thing"] += 1
        return m.group(1) + m.group(2).lower()

    out = MISSING_APOSTROPHE_RE.sub(_contr, text)
    out = ALOT_RE.sub(_alot, out)
    out = DOUBLE_RE.sub(_double, out)
    out = SPLIT_RE.sub(_split, out)
    ambiguous = [out[max(0, m.start() - 50): m.end() + 30].replace("\n", " ") for m in ITS_AMBIGUOUS_RE.finditer(out)]
    return out, fixes, ambiguous


_SECTION_RE = re.compile(r"^##\s+Cover Letter\s*$", re.M)
_NEXT_SECTION_RE = re.compile(r"^##\s+\S", re.M)


def letter_span(content: str) -> tuple[int, int]:
    """(start, end) of the cover-letter text inside a KB entry; the whole entry when it has no section headings."""
    m = _SECTION_RE.search(content)
    if not m:
        return (0, len(content)) if not _NEXT_SECTION_RE.search(content) else (0, 0)
    n = _NEXT_SECTION_RE.search(content, m.end())
    return m.end(), n.start() if n else len(content)


def fix_entry(content: str) -> tuple[str, Counter, list[str]]:
    """fix_text applied to the cover-letter section only."""
    a, b = letter_span(content)
    if a == b:
        return content, Counter(), []
    new, fixes, amb = fix_text(content[a:b])
    return content[:a] + new + content[b:], fixes, amb


def _is_live(db: Path) -> bool:
    try:
        return db.resolve() == LIVE_DB.resolve() or (db.exists() and LIVE_DB.exists() and db.samefile(LIVE_DB))
    except OSError:
        return False


def run(db: Path, apply: bool, backup_ok: str | None = None) -> dict:
    if apply and _is_live(db) and not (backup_ok and Path(backup_ok).is_file()):
        raise SystemExit("refused: --apply on the live DB needs --backup-ok <existing backup file> (tools/backup_db.py)")
    con = sqlite3.connect(str(db))
    try:
        rows = con.execute(
            f"SELECT id, type, title, content FROM kb_entries WHERE type IN ({','.join('?' * len(EXAMPLE_TYPES))})",
            EXAMPLE_TYPES).fetchall()
        total: Counter = Counter()
        changed, examples, ambiguous = [], [], []
        for kid, ktype, title, content in rows:
            new, fixes, amb = fix_entry(content or "")
            ambiguous += [{"kb_id": kid, "snippet": a} for a in amb]
            if new == (content or ""):
                continue
            total.update(fixes)
            changed.append({"kb_id": kid, "type": ktype, "title": title, "fixes": dict(fixes)})
            if len(examples) < 12:
                # a before/after window around the first change
                i = next((k for k, (a, b) in enumerate(zip(content, new)) if a != b), 0)
                examples.append({"kb_id": kid, "before": content[max(0, i - 70): i + 50].replace("\n", " "),
                                 "after": new[max(0, i - 70): i + 52].replace("\n", " ")})
            if apply:
                # content only: updated_at stays (it orders the prompt's example picks)
                con.execute("UPDATE kb_entries SET content = ? WHERE id = ?", (new, kid))
        if apply:
            con.commit()
        return {"db": str(db), "applied": apply, "entries_scanned": len(rows), "entries_changed": len(changed),
                "tokens_fixed": dict(sorted(total.items())), "changed": changed, "examples": examples,
                "ambiguous_not_changed": ambiguous}
    finally:
        con.close()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", required=True)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--backup-ok", help="path of the backup made by tools/backup_db.py (required with --apply on the live DB)")
    ap.add_argument("--json", help="write the full result to this file")
    a = ap.parse_args(argv)
    res = run(Path(a.db), a.apply, a.backup_ok)
    if a.json:
        Path(a.json).write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k not in ("changed", "examples", "ambiguous_not_changed")}, indent=1))
    print(f"ambiguous (not changed): {len(res['ambiguous_not_changed'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
