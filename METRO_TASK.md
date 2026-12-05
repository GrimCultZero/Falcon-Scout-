# Current Metro task

Written by the planning chat. Replaced for every new task (git history keeps the old ones).
Model: Opus 5.5 · Effort: high · New session: yes
Task id: P7.1 (stronger agency rule) · Written: 2026-12-05 18:45 Kyiv

## How to work
Read CLAUDE.md, METRO_PLAN.md item 35, and the P7 entry in METRO_HANDOFF.md (Part A). Branch metro/phase-7-1 from main. Start
right away. Never touch the live DB; browser checks only via tools/scratch_check.py on a COPY. No live model call.

## The change (METRO_PLAN 35)
1. In the agency rules (linecheck.agency_kind): a company NAME containing the word "Agency" or "Marketing" (whole word, any case,
   e.g. "Blue Fox Marketing", "XYZ Agency", "Marketing Pros LLC") = an agency, even with no service found on the site.
   "Media" and "Digital" alone change nothing: those stay "Agency? Check by hand" when the site shows no service.
2. Oleh's own pick (Agency / Not an agency) always wins over this rule.
3. Re-run the check once at start (as P7 Part A does) so today's 12 "check by hand" leads are re-sorted; report how many moved.
4. Record in DESIGN.md that Claude Code's P7 decisions (A a-e, B a-f, C a-e) are accepted by Oleh.

## Done means
Tests (a name with Agency, with Marketing, "Marketing" as part of another word does not count e.g. "Marketingly" — say what you
chose, Media/Digital unchanged, Oleh's pick wins); a scratch_check on a COPY with the before/after count of "Agency? Check by
hand". Handoff entry in METRO_HANDOFF.md. Commit, merge to main, push. `git add -u` plus new files BY NAME; never `git add -A`.
