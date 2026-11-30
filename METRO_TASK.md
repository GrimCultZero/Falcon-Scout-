# Current Metro task

Written by the planning chat. Replaced for every new task (git history keeps the old ones).
Model: Opus 5.5 · Effort: xhigh · New session: yes
Task id: P4b (LinkedIn-first waves for connected leads, writing rules from Oleh's review, retry failed site scans, no false disclaimers) · Written: 2026-11-30 19:40 Kyiv

## How to work
Read CLAUDE.md, METRO_PLAN.md items 22, 23, 24 and 25 in full (and the P3b "Chain shape" decision row), DESIGN.md's Phase 3
section, and the newest METRO_HANDOFF.md entry (P4a). Branch metro/phase-4b from main. Start right away, no plan approval.
Decisions and questions go into the handoff. Stop and ask only if something would break a Hard rule. Browser checks ONLY
through tools/scratch_check.py with a COPY.
Deadline: Oleh presents to his superiors on WEDNESDAY 2 Dec (generic outreach message vs Metro's). After this task he rewrites
the chains on the live app on Tuesday 1 Dec and the planning chat builds the showcase from them. So this task must be finished,
merged and pushed by Tuesday midday Kyiv; prefer a smaller, solid result over a broad, shaky one.

## Part A - connected leads: LinkedIn FIRST, email only if no reply (METRO_PLAN 22, Oleh's decision)
Replaces P3b's mixed wave (intro + emails + pointer) for leads that are CONNECTED on LinkedIn. Not connected and invited leads keep
today's behaviour (email wave; for invited, no LinkedIn wave while their email wave runs).
1. LinkedIn wave, about 10 working days (use add_working_days):
   - L1 day 0: the intro, built by code as now (greeting + one rotated network line + their role + one line on what we do tied
     to their business + a rotated close). No question, no pitch.
   - L2 about working day 4: the observation + offer, written for chat: the hook email's content (the observed fact stated
     plainly, a niche-specific reason, "behind-the-scenes Google Ads and SEO team under your name", one soft question).
     Under 90 words, no subject, no link unless the matched case is a direct fit (then the case link, as the approach email does).
   - L3 about working day 9: a short close with one easy way back, under 50 words, anchored on a fact.
2. The EMAIL wave for a connected lead is written in the same Write chains click but scheduled to start only after L3 plus
   3 working days, and only if no reply. It is built on DIFFERENT facts from the LinkedIn wave (the ledger: nothing reused across
   the two waves). A connected lead with no sendable email gets the LinkedIn wave alone (it does not wait for an email).
3. A reply on either channel stops everything for that company (stop_company, as designed for Phase 4).
4. The lead panel's Chain tab shows the two waves as "LinkedIn first" and "Email, only if no reply on LinkedIn", with dates.
   The Linked Helper CSV export carries L1-L3 in order with their dates.
5. Existing drafts of connected leads (mixed shape) are rewritten on the next Write chains click; never an approved, sending or
   hand-edited chain (those keep their shape and say so in the panel).
6. Note the 50/50 test (half LinkedIn-first, half mixed) is NOT built; leave a short design note in DESIGN.md only.

## Part B - writing rules from Oleh's review (METRO_PLAN 22, the FIREBELLY lines; the P3b questions)
Apply to every model-written message (LinkedIn and email), in the prompt AND as lint checks where a string check is honest:
1. State the observed fact plainly ("your services cover social, creators, paid social and retail media, but not search"),
   never vague praise ("strong on social and branding", "impressive work", "love what you're doing").
2. The "why it matters" line is niche-specific (for food and beverage: shoppers google "where to buy", Shopping and branded
   search turn a social campaign into a sale), never the generic "I've seen that when an agency ..." / "I've noticed that when
   an agency ..." (lint: forbid those openers).
3. No filler openers: "Came across", "I came across", "I stumbled upon", "Hope you're well" (lint).
4. The P3b polish items Oleh agreed to: no repeated "Here's a similar project of ours" (vary or drop); the approach email under
   120 words; no compliment closes ("Keep up the great work"); one question per message at most.
Use the FIREBELLY example below as the reference shape for the hook message (Oleh approved this direction on 28 Nov):
  "FIREBELLY's services cover social, creators, paid social and retail media, but not search. For food and beverage brands,
  that's often where a social campaign turns into a sale: people see the product, then google "where to buy" it. We can be your
  behind-the-scenes Google Ads and SEO team, under your name, so you can offer search to clients without hiring for it.
  When a client asks about Google today, how do you handle it?"

## Part C - no false disclaimers (METRO_PLAN 24)
In api/metro/writing.py INTRO_CLOSES replace "No agenda beyond that, just glad to be in touch." with "Just glad to be in touch."
Add BANNED / lint entries for "no agenda", "nothing to sell", "not selling anything", "no pitch", "no strings attached" in every
message the model or code writes. List in the handoff the stored touches that still contain any of them (lead, step) so Oleh can
fix them before sending; Write chains rewrites them if they are plain drafts.

## Part D - failed website scans are not "enriched" (METRO_PLAN 23)
Real case: Joe Freeman (digitopia.agency), Bob Generale (percepture.com), Gil Lantini (growwithimg.com), Ilhami G. (magnero.com),
Bill Dinan (streetfightmag.com) are connected, have business emails, and have NO fit score because their 25 Nov scan said "the site
did not answer"; a failed scan counts as enriched, so nothing re-tries it.
1. A failed scan is not "enriched": the table shows "site did not answer" and the Enrich card says "N sites did not answer - Retry".
2. "Retry website scan (N)" re-reads them: a browser-like user agent and a longer timeout first; if still blocked, queue the
   browser reading (the existing scrape job kind) as the fallback. Then the fit score is worked out as after any enrich.
3. A lead whose fit coverage is 0 shows "not scored: no website data", never fit 0 or silently missing.

## Part E - small, only if A-D are done
1. If `lh_webhook_samples.local.json` exists with real Linked Helper bodies, check the mapper against them and fix any missed
   field (never commit the samples).
2. tests/test_country_codes.py fails on the live jobs table (a new 3-letter country in the Upwork feed): add it to the map.

## Done means
- Tests: the LinkedIn-first schedule (working days, the email wave starts after L3 + 3 working days, nothing reused across the
  waves), the lint rules (each banned phrase caught, the FIREBELLY example passes), the retry-scan path (mocked fetch), the
  fit-coverage-0 display, the intro close change.
- tools/scratch_check.py on a DB COPY: one connected lead (e.g. Mark Spera or Kyrin Hall) shows the LinkedIn-first wave with
  dates and the later email wave in the panel; Write chains on the copy produces L2 messages that pass the new lints (model calls
  on the copy are fine if the bridge answers; if not, say so).
- Handoff entry in METRO_HANDOFF.md with what Oleh clicks first (restart, Retry website scan, Write chains), decisions made on
  your own, questions. Commit on the branch, merge to main, push. `git add -u` plus new files BY NAME; never `git add -A`; never
  commit `.env`, `*.local.json`, `u.db` or any DB.
