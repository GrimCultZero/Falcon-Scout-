# -*- coding: utf-8 -*-
"""Task 23.8 (owner, 2026-12-21): the /chat KB scrub drops the unverified "Map Pack in 70+ cities" claim, exactly like
caseLedger.js scrubStaleFacts. The functions are cut out of api/main.py by AST, so the app and the live DB never load.

Run: python tests/test_letter_cleanup.py
"""
import ast
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
SRC = (Path(__file__).resolve().parent.parent / "api" / "main.py").read_text(encoding="utf-8")
ns = {"_re_mod": re, "re": re, "_scrub_retired_cases": lambda t: t}
WANT = {"_scrub_stale_facts", "_audit300_to_150", "GST_LOCAL_FACT", "_MAP_PACK_CLAIM_RES", "_DERMA_MISQUOTE_RE",
        "DERMA_REAL_USERS_LINE", "_CHRONO_STALE_RES", "_NOT_FEE_AFTER",
        "DERMA_REAL_USERS_SHORT", "_DERMA_ROUNDED_RE", "_scrub_derma_rounded"}
for node in ast.parse(SRC).body:
    names = [node.name] if isinstance(node, ast.FunctionDef) else [t.id for t in node.targets if isinstance(t, ast.Name)] if isinstance(node, ast.Assign) else []
    if WANT & set(names):
        exec(compile(ast.Module([node], []), "main.py", "exec"), ns)

bad = 0


def check(ok, msg):
    global bad
    bad += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + msg)


scrub = ns["_scrub_stale_facts"]
for t in ("Programmatic local SEO: Top Map Pack in 70+ cities.", "City-Silo / Map Pack ranking across 70+ cities",
          "I ran a programmatic local SEO rollout that pushed a multi-location brand into the top of the map pack across 70+ US cities - GBP"):
    o = scrub(t)
    check("70+" not in o and "72 state/city landing pages" in o and scrub(o) == o, o[:110])
# Task 25.4: the rounded Derma figure, same cases as tests/fit-and-spend.test.js
for t in ("Recent YMYL project: 357\u219226,000 monthly users (+1,861%), +14,342% conversions.", "from 357 to 26,000 monthly users by fixing Core Web Vitals",
          "(YMYL, +1,861% traffic, 350\u219225,989 monthly users, +14,342% conversions)", "+1,861% (357 \u2192 26k monthly users)",
          "(357 monthly users \u2192 25,989), +14,342%", "Derma Solution now gets about 26,000 users a month."):
    o = scrub(t)
    check("7,001" in o and not re.search(r"26,?000|26k|25,989", o) and scrub(o) == o, "25.4: " + o[:110])
import time as _time
_t0 = _time.time()
_long = scrub("Derma Solution " + "word " * 12000 + "about 26,000 users a month")
check(_time.time() - _t0 < 5 and _long.endswith("7,001 organic search users"), f"25.4: 60,000 characters without a full stop are scrubbed quickly ({_time.time() - _t0:.1f} s)")
for t in ("Total spent: $26K", "Another client reached 26,000 monthly users.", "Derma Solution: 25,989 organic users in total across Aug 2022-Oct 2023."):
    check(scrub(t) == t, "25.4 left alone: " + t)
c = "Maintain Google Business Profiles in the local map pack across multiple US markets"
check(scrub(c) == c, "a client's own map-pack text stays")
check(ns["GST_LOCAL_FACT"] in (Path(__file__).resolve().parent.parent / "frontend" / "src" / "lib" / "caseLedger.js").read_text(encoding="utf-8"), "the same replacement text as caseLedger.js")
sys.exit(1 if bad else 0)
