# -*- coding: utf-8 -*-
"""Task 14 Part 2 G (2026-12-09): the Short reply experiment's tracking. RECORD-ONLY.

Pure derivations (minutes_post_to_send, boosted, reply quality, first sentence, the variant fields), the reply
listener (write once, manual override wins), the A/B suggestion (jobs scored 5+, alternating, stable per job), and
the REAL handlers lifted from api/main.py on a scratch DB: generate -> chat edit -> submit carries the variant onto
the proposal; the Dashboard card's math on fixtures. The live upwork_jobs.db is never opened.

Run: python tests/test_letters_experiment.py
"""
import ast
import json
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "api"))

from fastapi import HTTPException                               # noqa: E402
from sqlalchemy import create_engine                            # noqa: E402
from sqlalchemy.orm import Session                              # noqa: E402
import calibration as cal                                       # noqa: E402
import generations as gen                                       # noqa: E402
import bid_signals as bids                                      # noqa: E402
import letters_experiment as lx                                 # noqa: E402
from db import Base, Job, Proposal, Generation                  # noqa: E402

bad = 0
def check(ok, msg):
    global bad
    if not ok:
        bad += 1
    print(("PASS" if ok else "FAIL") + "  " + msg)

# ── derivations ──────────────────────────────────────────────────────────────
check(lx.minutes_post_to_send("2026-12-09T20:25:17+0000", datetime(2026, 12, 9, 22, 30, 17)) == 125, "minutes_post_to_send: Upwork's '+0000' posted_date to a naive-UTC submit = 125")
check(lx.minutes_post_to_send("2026-12-09T20:25:17Z", "2026-12-09T20:26:00+00:00") == 0, "minutes_post_to_send: under a minute is 0")
check(lx.minutes_post_to_send(None, datetime(2026, 12, 9)) is None and lx.minutes_post_to_send("2 hours ago", datetime(2026, 12, 9)) is None, "minutes_post_to_send: unknown or relative posted_date -> None")
check(lx.minutes_post_to_send("2026-12-09T20:00:00+0000", datetime(2026, 12, 9, 19, 0)) is None, "minutes_post_to_send: a submit before the posting time -> None, never negative")
check(lx.boosted(46, 15) is True and lx.boosted(15, 15) is False and lx.boosted(8, 15) is False, "boosted: connects bid above the job's base connects only")
check(lx.boosted(None, 15) is None and lx.boosted(20, None) is None and lx.boosted("x", 8) is None, "boosted: unknown bid or base -> None (not False)")

Q = [("Thanks for your proposal. Can you start this week?", "qualified"),
     ("Hi Artem, here is our site www.example.com, the budget is $2k per month.", "qualified"),
     ("Let's go ahead, I'll send you an offer.", "qualified"),
     ("What would you check first?", "qualified"),
     ("How much for the audit?", "qualified"),
     ("Thank you, we'll review and get back to you.", "polite"),
     ("Thanks, we went with another freelancer.", "polite"),
     ("Thanks!", "polite"),
     ("Hi, how are you?", "polite")]
for t, want in Q:
    check(lx.classify_reply(t) == want, f"reply quality {want}: \"{t}\"")
check(lx.classify_reply("") is None and lx.classify_reply(None) is None, "no reply text -> no quality")
check(lx.first_substantive_sentence("Hi Artem,\nThanks for your proposal.\nWe run 3 stores on Shopify. Can you start?") == "We run 3 stores on Shopify.", "first substantive sentence skips the greeting and the bare thanks")
check(lx.first_substantive_sentence("Thanks!") == "Thanks!", "a reply that is only thanks keeps it")

m = lx.clean_meta({"letter_variant": "short_reply", "variant_suggested": "standard", "observation_source": "owner", "first_line_rule": "2"})
check(m == {"letter_variant": "short_reply", "variant_suggested": "standard", "variant_reason": None, "observation_source": "owner", "first_line_rule": 2}, "clean_meta keeps a valid Short reply")
check(lx.clean_meta({"letter_variant": "standard", "variant_suggested": "standard", "variant_reason": "multi_part"})["variant_reason"] == "multi_part", "19.2 clean_meta keeps the suggestion's reason")
check(lx.clean_meta({"letter_variant": "standard", "variant_reason": "multi_part"})["variant_reason"] is None and lx.clean_meta({"letter_variant": "standard", "variant_suggested": "standard", "variant_reason": "x"})["variant_reason"] is None, "19.2 no reason without a suggestion, an unknown reason -> NULL")
m = lx.clean_meta({"letter_variant": "standard", "observation_source": "owner", "first_line_rule": 1})
check(m["observation_source"] is None and m["first_line_rule"] is None, "standard letters carry no observation source / first-line rule")
check(lx.clean_meta({"letter_variant": "weird", "first_line_rule": 9})["letter_variant"] is None, "an unknown variant -> NULL")

# ── the reply listener ───────────────────────────────────────────────────────
lx.install_reply_listener(Proposal)
lx.install_reply_listener(Proposal)          # idempotent
p = Proposal(job_id=1, sent_text="x")
p.client_reply_text = "Hi Artem,\nCan you start Monday? Our budget is $1,500."
check(p.reply_quality == "qualified" and p.reply_quality_source == "auto" and p.reply_first_sentence == "Can you start Monday?", "the first reply text sets quality (rule) and the first sentence")
p.client_reply_text = "Thanks, never mind."
check(p.reply_quality == "qualified" and p.reply_first_sentence == "Can you start Monday?", "a later message does not rewrite them (the FIRST reply counts)")
lx.set_manual_quality(p, "polite")
check(p.reply_quality == "polite" and p.reply_quality_source == "manual", "the owner's override in Outcomes")
lx.set_manual_quality(p, None)
check(p.reply_quality_source == "auto" and p.reply_quality == "polite", "clearing the override hands it back to the rule (on the current reply text)")
p2 = Proposal(job_id=1, sent_text="x", client_reply_text="Thank you!")
check(p2.reply_quality == "polite", "a reply given at creation runs the rule too")

# ── the real handlers on a scratch DB ────────────────────────────────────────
src = (ROOT / "api" / "main.py").read_text(encoding="utf-8")
body = ast.parse(src).body
def lift(name):
    f = [n for n in body if isinstance(n, ast.FunctionDef) and n.name == name][0]
    f.decorator_list = []
    return f
engine = create_engine(f"sqlite:///{Path(tempfile.mkdtemp(prefix='fs_lx_')) / 'scratch.db'}")
Base.metadata.create_all(engine)
ns = {"Session": Session, "engine": engine, "Job": Job, "Proposal": Proposal, "Generation": Generation, "HTTPException": HTTPException,
      "datetime": datetime, "timezone": timezone, "_calibration": cal, "_generations": gen, "_bid_signals": bids, "_fit": __import__("fit_spend"), "_letters_exp": lx,
      "_is_invite_response": lambda t: False, "_snapshot_job": lambda j: "{}", "_get_ai_provider": lambda: "cli"}
ns["_serialize_proposal"] = lambda p: {k: getattr(p, k) for k in ("id", "letter_variant", "variant_suggested", "variant_reason", "observation_source", "first_line_rule",
                                                                  "minutes_post_to_send", "boosted", "reply_quality", "reply_quality_source", "reply_first_sentence")}
exec(compile(ast.Module(body=[lift(n) for n in ("record_generation", "record_proposal_submitted", "letters_variant_suggestion",
                                                 "letters_experiment_card", "set_reply_quality")], type_ignores=[]), "main_lx", "exec"), ns)
record, submit, suggest, card, set_q = (ns[n] for n in ("record_generation", "record_proposal_submitted", "letters_variant_suggestion",
                                                        "letters_experiment_card", "set_reply_quality"))

def add_job(score=None, posted="2027-01-01T10:00:00+0000", base=15):
    with Session(engine) as s:
        j = Job(title="t", raw_message="x", source="api", posted_date=posted, connects_required=base,
                last_analysis_json=json.dumps({"score": score}) if score is not None else None)
        s.add(j); s.commit(); return j.id

J1 = add_job(score=7)
g1 = record({"job_id": J1, "kind": "generate", "text": "Short letter one. What would you check?\n\nArtem", "letter_variant": "short_reply",
             "variant_suggested": "short_reply", "observation_source": "owner", "first_line_rule": 3})["id"]
g2 = record({"job_id": J1, "kind": "chat", "text": "Short letter one, edited. What would you check?\n\nArtem"})["id"]
with Session(engine) as s:
    c = s.get(Generation, g2)
    check(c.letter_variant == "short_reply" and c.observation_source == "owner" and c.first_line_rule == 3 and c.variant_suggested == "short_reply",
          "a chat edit with no variant in its body inherits the Short reply fields of the job's latest generation")
out = submit({"job_id": J1, "bid_amount": "46", "bid_currency": "Connects", "submitted_at": "2027-01-01T11:30:00Z",
              "sent_text": "Short letter one, edited. What would you check?\n\nArtem"})
check(out["letter_variant"] == "short_reply" and out["observation_source"] == "owner" and out["first_line_rule"] == 3, "submit carries the linked generation's variant onto the proposal")
check(out["minutes_post_to_send"] == 90 and out["boosted"] is True, f"submit derives minutes_post_to_send (90) and boosted (46 > 15): {out['minutes_post_to_send']}, {out['boosted']}")

J2 = add_job(score=6, base=15)
s2 = suggest(job_id=J2)
check(s2["suggested"] == "standard", f"alternating: after a Short reply suggestion the next 5+ job gets Standard ({s2})")
record({"job_id": J2, "kind": "generate", "text": "A standard letter.", "letter_variant": "standard", "variant_suggested": s2["suggested"]})
check(suggest(job_id=J2)["suggested"] == "standard", "a job keeps the suggestion it was given")
J3 = add_job(score=9)
check(suggest(job_id=J3)["suggested"] == "short_reply", "and the next one alternates back")
J4 = add_job(score=4)
check(suggest(job_id=J4)["suggested"] is None, "jobs scored under 5 get no suggestion")
check(suggest(job_id=add_job(score=None))["suggested"] is None, "unscored jobs get no suggestion")
# ── Task 19.2: multi-part postings get Standard by rule and do not advance the alternation ──
# J3 takes its alternation turn (Short reply); then a multi-part job gets Standard by rule; the next simple job must get
# Standard (the alternation continues from J3), not Short reply (which it would if the multi-part job had advanced it).
record({"job_id": J3, "kind": "generate", "text": "Short letter three. What would you check?\n\nArtem", "letter_variant": "short_reply",
        "variant_suggested": "short_reply", "variant_reason": "alternation", "observation_source": "generated", "first_line_rule": 3})
J5 = add_job(score=8)
s5 = suggest(job_id=J5, scope_items=6)
check(s5["suggested"] == "standard" and s5["reason"] == "multi-part posting (6 items)" and s5["source"] == "multi_part", f"19.2 a posting with 6 items -> standard, reason 'multi-part posting (6 items)' ({s5})")
record({"job_id": J5, "kind": "generate", "text": "A standard letter on a multi-part posting.", "letter_variant": "standard",
        "variant_suggested": s5["suggested"], "variant_reason": s5["source"]})
J6 = add_job(score=7)
check(suggest(job_id=J6, scope_items=2)["suggested"] == "standard", "19.2 the multi-part job did not advance the alternation (last alternation: Short reply on J3 -> the next simple job gets Standard)")
check(suggest(job_id=J5, scope_items=1)["suggested"] == "standard" and suggest(job_id=J5, scope_items=1)["source"] == "multi_part", "19.2 a job keeps its multi-part suggestion (history is not rewritten)")
check(suggest(job_id=J2, scope_items=7)["suggested"] == "standard" and suggest(job_id=J2, scope_items=7)["reason"] == "already suggested for this job", "19.2 a job that already got an alternation suggestion keeps it, even when the count is now 3+")
check(suggest(job_id=add_job(score=4), scope_items=6)["suggested"] is None, "19.2 the score gate still comes first (a 4/10 multi-part job gets no suggestion)")
with Session(engine) as s:
    g5 = s.query(Generation).filter(Generation.job_id == J5).first()
    check(g5.variant_reason == "multi_part", "19.2 the generation stores variant_reason = multi_part")
out5 = submit({"job_id": J5, "bid_amount": "15", "bid_currency": "Connects", "submitted_at": "2027-01-01T12:30:00Z", "sent_text": "A standard letter on a multi-part posting."})
check(out5.get("variant_reason") == "multi_part", "19.2 submit copies variant_reason onto the proposal")

out2 = submit({"job_id": J2, "bid_amount": "15", "bid_currency": "Connects", "submitted_at": "2027-01-01T12:00:00Z", "sent_text": "A standard letter."})
check(out2["letter_variant"] == "standard" and out2["boosted"] is False and out2["first_line_rule"] is None, "a standard letter: variant standard, not boosted, no first-line rule")
pid = out2["id"]
with Session(engine) as s:
    pp = s.get(Proposal, pid); pp.client_reply_text = "Thanks, we will review."; pp.status = "replied"; s.commit()
r = set_q(pid, {"reply_quality": "qualified"})
check(r["reply_quality"] == "qualified" and r["reply_quality_source"] == "manual", "POST /proposals/{id}/reply-quality: the manual override is stored")
live = card()
v = {c["variant"]: c for c in live["variants"]}
check(v["short_reply"]["n"] == 1 and v["standard"]["n"] == 1 and v["standard"]["qualified_pct"] == 100.0, "the live card reads the proposals (n per variant, the override counted; the multi-part job is not in it)")
check(live["multi_part"] == {"n": 1, "standard": 1, "short_reply": 0}, f"19.2 the live card counts the multi-part job apart ({live['multi_part']})")
check(live["suggested_vs_used"] == {"followed": 3, "overridden": 0, "no_suggestion": 0}, f"suggested vs used is recorded ({live['suggested_vs_used']})")

# ── the card's math on fixtures ──────────────────────────────────────────────
def row(variant, status="sent", q=None, mins=60, boosted=False, reply=None, sug="short_reply", auto=False, why=None):
    # 19.2: the variant rows count alternation jobs only, so the fixtures carry a suggestion by default
    return {"letter_variant": variant, "status": status, "reply_quality": q, "minutes_post_to_send": mins, "boosted": boosted,
            "client_reply_text": reply, "first_reply_at": datetime(2026, 12, 1) if reply else None, "variant_suggested": sug,
            "variant_reason": why, "auto_captured": auto}
fx = ([row("short_reply", "viewed")] * 10 + [row("short_reply", "replied", "qualified", reply="Can you start?")] * 8
      + [row("short_reply", "replied", "polite", reply="Thanks")] * 4 + [row("short_reply", "hired", "qualified", mins=500, boosted=True, reply="Go ahead")] * 2
      + [row("short_reply")] * 16
      + [row("standard", "viewed", mins=30)] * 5 + [row("standard", "replied", reply="Thank you, we'll review.")] * 3 + [row("standard", mins=None, boosted=None)] * 4
      + [row("standard", "hired", auto=True)] + [row(None, "hired")])
c = lx.experiment_card(fx)
sr = {x["variant"]: x for x in c["variants"]}["short_reply"]
st = {x["variant"]: x for x in c["variants"]}["standard"]
check(sr["n"] == 40 and sr["low_sample"] is False, f"Short reply n = 40, enough data ({sr['n']})")
check(sr["opened_pct"] == 60.0, f"opened % = viewed/replied/hired over n: 24/40 = 60.0 ({sr['opened_pct']})")
check(sr["qualified_pct"] == 25.0 and sr["polite_pct"] == 10.0, f"qualified 10/40 = 25.0, polite 4/40 = 10.0 ({sr['qualified_pct']}, {sr['polite_pct']})")
check(sr["hires"] == 2 and sr["median_minutes_post_to_send"] == 60 and sr["boosted_share_pct"] == 5.0, f"hires 2, median 60 min, boosted 2/40 = 5.0 ({sr['hires']}, {sr['median_minutes_post_to_send']}, {sr['boosted_share_pct']})")
check(st["n"] == 12 and st["low_sample"] is True, "Standard n = 12 (auto-captured and variant-less rows are not in the experiment): low sample -> 'not enough data'")
check(st["polite_pct"] == 25.0 and st["qualified_pct"] == 0.0, f"a reply with no stored quality is judged by the rule on its text (3 polite of 12 = 25.0) ({st['polite_pct']})")
check(st["boost_known_n"] == 8 and st["boosted_share_pct"] == 0.0, "boosted share counts only rows where the boost is known")
fair = {x["variant"]: x for x in c["fair"]}
check(fair["short_reply"]["n"] == 38 and fair["standard"]["n"] == 8, f"second row: sent within 6 h and not boosted only ({fair['short_reply']['n']}, {fair['standard']['n']})")
# 19.2: multi-part jobs and jobs with no suggestion are not in the comparison
fx2 = fx + [row("standard", "hired", sug="standard", why="multi_part")] * 3 + [row("short_reply", "hired", sug="standard", why="multi_part")] + [row("standard", "hired", sug=None)] * 2
c2 = lx.experiment_card(fx2)
st2 = {x["variant"]: x for x in c2["variants"]}["standard"]
check(st2["n"] == 12 and st2["hires"] == 0, f"19.2 multi-part and no-suggestion jobs stay out of the variant rows (standard n 12, {st2['n']})")
check(c2["multi_part"] == {"n": 4, "standard": 3, "short_reply": 1} and c2["not_compared_no_suggestion"] == 2, f"19.2 the card's separate count line ({c2['multi_part']}, {c2['not_compared_no_suggestion']})")
check("multi-part" in c2["note"], "19.2 the card note says multi-part postings are counted apart")
check(lx.experiment_card([])["variants"][0]["n"] == 0 and lx.experiment_card([])["variants"][0]["opened_pct"] is None, "no data: n = 0, no rates, no crash")

# ── record-only: nothing that writes a letter reads these fields ─────────────
jd = (ROOT / "frontend" / "src" / "components" / "JobDetail.jsx").read_text(encoding="utf-8")
check("/letters/experiment" not in jd and "reply_quality" not in jd, "the generator never reads the experiment results")

print(f"\n{'all passed' if not bad else str(bad) + ' FAILED'}")
sys.exit(1 if bad else 0)
