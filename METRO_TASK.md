# Current Metro task

Written by the planning chat. Replaced for every new task (git history keeps the old ones).
Model: Opus 5.5 · Effort: xhigh · New session: yes
Task id: P6 (waves of 3 to match the story, the Direct line writer, Niche check, CRM and reminders, LinkedIn scraping, small fixes) · Written: 2026-12-02 19:50 Kyiv

## How to work
Read CLAUDE.md, METRO_PLAN.md in full (items 15, 17, 22-33 and Phases 4-6), DESIGN.md's Metro sections, the newest
METRO_HANDOFF.md entry (P5) and PLANNING_CHAT_HANDOFF.md (the deck's story, the approved Brad email). Branch metro/phase-6 from
main. Start right away, no plan approval. Decisions and questions go into the handoff.
This is a LARGE task: do the Parts IN ORDER, and after EACH Part commit, merge to main and push, and append a short section to
the handoff entry. If the session runs short, stop after a finished Part with a full handoff saying exactly where the next session
starts. A finished A-C beats six half Parts. Never touch the live DB; browser checks only via tools/scratch_check.py on a COPY.
NOTE: the CLI bridge's Claude login has a payment past due, so model calls fail; nothing here may need a live model call (tests use
fakes; a writer change is proved by prompt/plan inspection and tests, as in P4d).
The presentation to IT Force's owners moved to next week; the deck (docs/presentation/metro-deck.html) tells this story, and
Oleh decided Metro must MATCH it: "3 messages, then 60-90 days of quiet; LinkedIn first, email if not connected or quiet;
a reply stops everything; nothing new = no message; a person approves every chain; opt-out = never again".

## Part A - every wave is 3 messages (Oleh, 2 Dec: "make Metro match the story")
1. A WAVE is exactly 3 messages on one channel, on working days 0 / 4 / 9 (Kyiv time, add_working_days).
2. CONNECTED lead: wave 1 = LinkedIn L1 (intro, code-built as now), L2 (observation + offer), L3 (short close). If LinkedIn stays
   quiet (no reply by L3 + 3 working days), the EMAIL wave of 3 starts right after (Oleh's answer): E1 (a new fact + the offer),
   E2 (how it works: under their name / a free pilot audit; the matched case linked), E3 (short close; for the AGENCY line it
   may carry the SECOND close case from P4d/P5 Part 0, else a short close on a fact). Different facts from the LinkedIn wave
   (ledger). Then the REST.
3. NOT CONNECTED lead (or invited, not accepted): the email wave of 3 alone, then the REST. If they accept during the email wave,
   no LinkedIn wave starts while it runs.
4. The REST: 60-90 days (setting, default 75). A resting lead gets nothing. When the rest is over, the lead is "due for a new
   wave" ONLY if new usable facts exist after a re-read (re-enrich + hooks, by Oleh's click, never automatic); 0 new facts =
   "nothing new, skipped", never padded. At most 3 waves a year (METRO_PLAN Phase 6). Build the states, the due list
   ("Waves due: N" on the Chains station, a click lists them) and "Prepare next wave (N leads)" that only RE-READS (scrape +
   hooks); writing the new wave is the normal Write chains click.
5. "Nothing new = no message": a wave needs at least 2 usable facts (as now); with 1 or 0 the lead is not written and says why.
6. Replace the old shapes (P4b's 3 LinkedIn + 4 emails; the 4-email wave) everywhere: writer, schedule, Review chains cards,
   Linked Helper CSV, Email/LinkedIn Wizards, checks (lintChain roles). Old drafts: rewritten on the next Write chains click
   (never an approved, sending or hand-edited chain: those keep their shape and say so). Tests for every rule above.

## Part B - the Direct line writer (Oleh, 1 Dec; PLANNING_CHAT_HANDOFF "Queued")
For the NICHE (direct) line, each wave of 3 follows: (1) ONE thing we noticed on their site or in Google, (2) why it costs them
customers in plain words, (3) a SMALL next step tied to that observation ("want the list of searches you're missing?", "should I
send a screenshot of what a customer sees on mobile?"), a matching IT Force case as proof (same niche, linked by code), and the
free mini-audit only LATER (E3 or the next wave, never the first message). Tips are allowed on this line (business owners, not
marketers). The P4d voice rules apply. Tests on prompt/plan inspection with a fake model.

## Part C - the Niche check (METRO_PLAN 15)
A lead that fails the AGENCY line (fit under 50 points, or clearly not a marketing agency) is NOT dropped: it goes to "Check for
the direct line", is scored with the NICHE rules (rule-based, no model), and with 50 points or more is offered to a Direct
campaign (a "Direct candidates" pool when none exists), keeping its LinkedIn state and email. Under 50 on both lines = dropped for
good (hard exclusion). No readable company = "Needs a company", not dropped. The Leads table says which line rejected it and why.

## Part D - small fixes
1. A "LinkedIn wave done (Linked Helper)" button in the lead panel and the Review chains header (P5 handoff: the endpoint exists),
   so the email wave after a LinkedIn wave sent through Linked Helper gets its dates.
2. The Metro header's right end is cut at 1440 px with 7 tabs: make it fit (wrap or compact the chips).
3. Check METRO_PLAN 23 and 28 against the code and finish whatever is still missing (say what was already done).

## Part E - CRM and reminders (Phase 4 items 5 and 7; P5 built only a "Replied" list)
CRM card on a reply (person, company, line, the conversation, the next step, a note); temperature (hot / warm / cold, set by Oleh);
Prospect cards for the top 15% of fit with 2+ hooks (no message needed); opt-outs go to hard suppression with no card; cards
archived after 12 months. Reminders: a "due today" pop-up in Metro, a desktop notification on a new reply (Windows, through the
browser Notification API while Metro is open), and a daily reminder email to Oleh's own address through the configured mailbox
(off until a mailbox exists; TEST MODE rules apply). Copy DevScout's CRM rules where they fit (baba-leada docs/crm.md, crm.js).

## Part F - LinkedIn scraping (METRO_PLAN 17)
Port DevScout's scrapers into the Metro extension for: the company page (open jobs - a PPC / SEO / paid-media opening is a top hook,
website, team size, specialties) and the person's last 2-3 posts. Only for SHORTLISTED leads that have a channel (or no website
yet), at most 1-2 visits per company, never the same page twice in 30 days. Runs on SCRAPER accounts (metro_senders role scraper,
2 more are coming), each with its own daily visit budget and DevScout's per-account monthly tally; Artem's account is a messenger,
not a scraper, unless Oleh sets it. Week mode per account applies. A wall or limit pauses that account. Each result is a stored
fact with source and date, usable by hooks. Static checks + unit tests; say plainly what needs Oleh's logged-in Chrome to verify.

## Done means (per Part)
Tests for the Part's rules; a scratch_check on a COPY where a screen changed; a handoff section with what Oleh does by hand.
Commit, merge to main, push after each Part. `git add -u` plus new files BY NAME; never `git add -A`; never commit `.env`,
`*.local.json`, `u.db`, `PLANNING_CHAT_HANDOFF.md` unless asked, or any DB.
