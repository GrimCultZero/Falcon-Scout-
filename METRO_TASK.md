# Current Metro task

Written by the planning chat. Replaced for every new task (git history keeps the old ones).
Model: Opus 5.5 · Effort: xhigh · New session: yes
Task id: P4a (emails in without manual moves: Hunter + Linked Helper webhook; Minor fixes 11-14, 16, 19) · Written: 2026-11-28 15:50 Kyiv

## How to work
Read CLAUDE.md, METRO_PLAN.md in full (especially the "Minor fixes list" items 11-21 and their sub-lines), DESIGN.md's
Phase 2 and 3 sections, api/metro/emailfinder.py's docstring, and the newest METRO_HANDOFF.md entry (P3b).
Branch metro/phase-4a from main. Start right away, no plan approval. Decisions and questions go into the handoff.
Stop and ask only if something would break a Hard rule. Browser checks ONLY through tools/scratch_check.py with a COPY.
Deadline: Monday 30 Nov Oleh shows his superiors a generic outreach message next to Metro's. The chains are written;
what is missing for a real first batch is EMAIL ADDRESSES: before this task only 2 of the 15 first shortlisted had one.

## Part A - Hunter.io as Metro's second email finder (METRO_PLAN 18 and 21)
Facts from 28 Nov: Hunter's FREE plan includes API access (help centre), 50 credits/month (Oleh's account showed 60 on
sign-up), Email Finder by first name + last name + domain, 1 credit per email FOUND (a miss is free), response has
`data.email`, `data.score`, `data.verification.status`. Apollo's free plan has no API: Apollo is dropped.
Oleh's key is in `.env` as `HUNTER_API_KEY` (he put it there; never print, log or echo it; send it as the `X-API-KEY`
header, never in the URL - Hunter is deprecating URL keys). A working one-off is `tools/hunter_test.py` (read it).
1. `api/metro/hunter.py`: find_email(first, last, domain) -> {email, score, status} with timeout, 429 back-off, and the
   account's credits left (Hunter's `/v2/account` endpoint) shown on the button. No key = the button says so, nothing breaks.
2. Policy (Oleh's #21, binding): only shortlisted leads (fit 50+) with no WORK email (none, or only a personal one:
   gmail/googlemail/outlook/hotmail/live/me.com/icloud/yahoo...). ONE person per company: the highest-fit decision-maker
   (owner / founder / CEO / president / managing partner before other titles at equal fit); if Hunter finds nothing for
   them, try the next person of that company; stop at the first work email. Best-fit companies first.
3. Button "Find work emails (Hunter)" in the Enrichment and shortlist box: label shows companies, people and the most
   credits it may spend, plus "N credits left this month". Never automatic: model and paid calls stay a click. Runs in the
   background with progress in the header strip like other runs, and a result notice ("Found 14 of 17, 3 catch-all").
4. Storing: source `hunter`; Hunter `valid` -> `verified`; `accept_all` -> a new status `catch_all` (not sendable without
   Oleh's "I verified it", shown amber with a plain tooltip "the company's server accepts any address, so this one could
   not be confirmed"); anything else -> `unverified`. A work email beats a personal one (the personal one is kept as a
   second address, not deleted); a `verified` address is never replaced. Suppression list still wins.
5. Import Oleh's real test result NOW, as a one-off the app does on a click, not by editing the DB by hand:
   `Claude outputs/Hunter test results.csv` (columns First, Last, Company, Website, Email we had, Hunter email, Score,
   Verification; 17 found of 19). Accept this file shape in the existing email-results import (or a small "Import Hunter
   results" link under More), matched by first+last name + company domain within the campaign. Report what matched.
6. Chains: a lead that gains a sendable email moves to "ready to write" (fix 14); its existing draft wave keeps its LinkedIn
   part and gets its email part on the next Write chains click (never rewritten automatically).

## Part B - Linked Helper pushes results into Metro by webhook (METRO_PLAN 20)
Confirmed 28 Nov in Oleh's Linked Helper 2 (v2.140.18): the action list has "Send person to webhook" ("Send profile data
to 3rd party systems using Zapier, Make.com, etc") and "Find profile emails" (Snov.io, Apollo.io or LH Data Enrichment).
Linked Helper runs on the same Windows PC as Metro. Artem's account shows Data Credits 286,101 (plenty).
1. Endpoint `POST /api/metro/lh-webhook/{secret}` (secret = `METRO_LH_WEBHOOK_SECRET` in `.env`, generated on first start
   if missing and written to `.env` by the app; shown once in Metro Settings with a Copy button and the full URL to paste).
   Accept Linked Helper's JSON as it arrives: LOG the raw body of the first calls to a gitignored file
   (`lh_webhook_samples.local.json`, add to .gitignore BEFORE committing) so the field names can be checked; map with the
   same code as the CSV import (member_id, profile URL, email, email_type, connected_at, member_distance, names,
   organization_*). Match to existing leads like csvimport does; an unknown person is stored as a pending row shown under
   Import ("N people from Linked Helper not in any campaign") - never silently added to a campaign.
2. Effects: email + its type (business / personal) + source `linkedhelper`; DISTANCE_1 / connected_at -> invite_status
   `connected` (this is how acceptances arrive); idempotent (the same person twice changes nothing).
3. Settings page section "Linked Helper connection": the URL, last call time, calls today, and a "Test" that posts a fake
   person to itself. If Linked Helper refuses `http://localhost`, say so in the handoff (do not add a tunnel; Oleh decides).
4. Write in the handoff the exact clicks for Oleh: where to add "Send person to webhook" in the USA CAN campaign (after
   the "Pass only 1st-degree connections" step, and after "Find profile emails" / Data Enrichment in the email campaign),
   what to paste, which data boxes to tick (email, all profile fields, connection date).
   The CSV import stays as the fallback.

## Part C - Minor fixes list 11, 12, 13, 14, 16, 19 (METRO_PLAN.md, read each item in full)
11 campaign cards + "All campaigns" + the restore bug; 12 counts open what they count + Shortlist/Fit tooltip;
13 one right-side lead panel (Summary · Hooks · Chain, Prev/Next, keys, Esc) replacing the block at the bottom;
14 chains only for leads with a channel (verified / domain_ok / catch_all-confirmed email, or LinkedIn connected), the label
counts them; 16 one "Enrich the N left" button when fewer than a batch are left; 19 Write hooks label counts only
shortlisted leads WITHOUT hooks and greys out at 0.
NOT in this task (later, recorded in the plan): 15 Niche check for non-agencies, 17 LinkedIn enrichment, chain wording
polish (waits for Oleh's read of the 11 ready waves).

## Done means
- Tests for hunter.py (mocked HTTP; key never in output), the policy picker (one per company, decision-maker first, next
  person on a miss), the webhook mapper (fixture built from the CSV export's columns), the Hunter CSV import, and each fix.
- `tools/scratch_check.py` run on a DB COPY showing: the Hunter import matched the 17; the shortlist box shows work emails;
  the lead panel opens from a row and a hooks count.
- Handoff entry in METRO_HANDOFF.md with: what Oleh clicks first (restart, import the Hunter file, paste the webhook URL in
  Linked Helper), what is still manual, decisions made on your own, questions.
- Commit on the branch, merge to main, push if this session can (if not, write the push command for Oleh).
  `git add -u` plus new files BY NAME; never `git add -A`. Never commit `.env`, `*.local.json`, the DB.
