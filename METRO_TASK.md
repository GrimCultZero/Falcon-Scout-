# Current Metro task

Written by the planning chat. Replaced for every new task (git history keeps the old ones).
Model: Opus 5.5 · Effort: xhigh · New session: yes
Task id: P10 finish + P11 (replies done by hand + copy what already works in DevScout) · Written: 2026-12-18 21:55 Kyiv

## How to work
Read CLAUDE.md, METRO_PLAN.md (items 36-40), DESIGN.md's Metro sections, the newest METRO_HANDOFF.md entry (P9), WORKLOG.md's
last entries and PLANNING_CHAT_HANDOFF.md. Never touch the live DB; checks on a COPY (tools/scratch_check.py --copy-live).
Commit, merge to main, push; `git add -u` plus new files BY NAME; never `git add -A`; never commit `.env`, `*.local.json`, `u.db`
or any DB. Start right away, no plan approval. Decisions and questions go into the handoff.

## Part 0 - FINISH P10 FIRST (the previous session hit its usage limit)
State found by the planning chat (18 Dec 21:50): branch metro/phase-10, NOT merged. Commits c1ed7c8 (A), 1d46606 (B),
6d09c2e (C-E), bf32622 (F-H, tests). CHECKS_VERSION is 5. The working tree was clean. There is NO P10 handoff entry yet.
The full P10 task text is in git: `git show dadfaeb:METRO_TASK.md` (Parts A-H and its "Done means"). Read it in full.
1. `git checkout metro/phase-10`. Check every Part A-H against the code; finish anything missing (say what was missing).
2. Run the full test suite (node tests/run_all.mjs --python); fix what fails because of P10.
3. The REAL-MODEL trial from P10's "Done means": on a COPY, through the CLI bridge (it works), rewrite these 8 leads and paste
   each new chain into the handoff with every P10 rule marked holds / does not hold: Tim (Right Rudder Marketing), Jason (The
   Profound Agency), Onur (Gourmet Marketing), Agatha (GRAIN Group), Mark (Growth Marketing Pro), Hayley (Digital Hot Sauce), Joe
   (Digitopia), Chris (KickStart). Fix and repeat until they hold. Replace agencies' own client names with [client] in the
   handoff as P9 did.
4. Re-measure on the copy: how many of the 55 agency leads get a chain, how many get two waves (P10 Part C 2).
5. Write the P10 handoff entry (template at the top of METRO_HANDOFF.md), merge metro/phase-10 into main, push.
Only then start P11, on a new branch metro/phase-11 from main.

# P11 - replies done by hand + copy what already works in DevScout

## Why
18 Dec: Michael Murphy (Next Level SEM, lead 317, campaign 1) accepted Artem's connection and WROTE FIRST on LinkedIn ("Thanks for
connecting, Artem - appreciate it. Looking forward to staying in touch."). Metro has him as invite "none", no chain, and there is
NO way in Metro to record "this person replied / we answered by hand" or to exclude one lead from all sending. Oleh: don't invent;
DevScout (C:\Users\syzov\baba-leada, read-only) already solved most of this - read its docs and commits and PORT, adapting to
Metro's data model. Say per item what was copied, what was adapted, and what was not needed.

## Part A - a reply or a contact done by hand
1. Lead panel + Review chains card: "They replied" (channel LinkedIn / email, date, optional pasted text) and "I answered by hand".
   Either one stops every channel for that person at once (no wave, no scheduled step, no LinkedIn task), makes a CRM card with
   the text, and shows "Replied (by hand)" in Leads. Reversible ("Undo") until something new is sent.
2. "Exclude from sending" on a lead (reason required: replied / asked not to / client / not a fit / other): never written to on any
   channel, in any campaign, until "Include again".
3. Someone who messages us FIRST after connecting (Michael's case) counts as a reply when the LinkedIn reply check sees it, even
   with no Metro step sent: copy DevScout item 50 ("their answer after our own LinkedIn steps = REPLIED") and widen it to "any
   message from them in a conversation Metro did not start". Also mark the connection (invite_status connected).
4. Apply to lead 317 (Michael Murphy) as the first real case: excluded, reason "replied: wrote first after connecting, 18 Dec".

## Part B - port from DevScout (read baba-leada docs/handoff-devscout.md session log, docs/crm.md, docs/gmail-sender.md,
## tasks/REPORT.md, and these commits; copy the logic, keep Metro's screens)
- Replies and CRM: 36a-36f (triage that reads past "left the company", replier name, Reply dialog when someone else answered, the
  outcome store: user beats AI beats rules, re-triage by version), 39 (a no never becomes a CRM card; in-house holds the company),
  38 (old LinkedIn chats are not "waiting for your answer"), 34d/34e ("Needs you" list: Open chat, I answered, Skip, pick the
  similar name, Try again; 30-day stale holds re-checked). Metro's CRM (P6 Part E) exists: merge, don't duplicate.
- LinkedIn sending: 55 (send confirmed on the page, then in Messages after 5/20/60 s; every clicked Send counts toward caps), 57
  (hand-over results acked; a step marked sent by hand is never overwritten), 49 + 53 + 54 (one "Prepare for sending", preview by
  account, hand-over to the other account's window, connection gate on every type), 58 (every run line names the account), 56
  (first message to a new connection opens with a "connected" line - Metro has its own L1 builder: compare, keep the better).
- Email: 35a-35d (every bounce found; "Message blocked" stops the whole domain; bounce-rate guard on Send / scheduler /
  pre-flight; address-quality suggestions), 40 (send by step to delivered people only), 48 (bounce-guard override with the
  delivered-only condition), 37 (Send now, fast) only if Metro lacks an equivalent.
- App safety: 42a-42e (page errors on disk, error boundary - never a blank page, boot watchdog, freeze detector), Restart button
  (closes every Metro process and starts them again), 62 (one list of running jobs for the header strip and the bottom dock, Stop
  in its own row), 59 (five button levels as tokens) only where Metro's buttons are inconsistent.
- NOT to port: Apollo items (41, 45, 46; Metro uses Linked Helper + Hunter), Expo / event items (44, 60), product data (61).

## Done means
Tests per item ported; a scratch_check on a COPY where a screen changed; a handoff table: DevScout item -> Metro file -> copied /
adapted / skipped (why). Commit per Part, merge to main, push. `git add -u` plus new files BY NAME.
Order and size: this is a LARGE task. Priority if the session runs short: Part 0 (finish P10) > P11 Part A > P11 Part B. After
EACH finished piece commit, merge to main, push and append to the handoff, so the next session can pick up exactly where you
stopped (say it in the handoff: "the next session starts at ...").
