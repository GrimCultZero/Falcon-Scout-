# Current Metro task

Written by the planning chat. Replaced for every new task (git history keeps the old ones).
Model: Opus 5.5 · Effort: xhigh · New session: yes
Task id: P4c (Metro Leads reworked into steps + a "Review chains" screen; honest chain checks; chain status everywhere) · Written: 2026-11-30 22:45 Kyiv
NEXT after this one: P5 (Email Wizard + LinkedIn Wizard), written and parked in `METRO_TASK_NEXT_P5.md` (commit that file with
this task's docs). Do NOT start P5 in this session.

## How to work
Read CLAUDE.md, METRO_PLAN.md items 27 and 28 (and 22-26 for context), DESIGN.md's Metro sections, and the newest METRO_HANDOFF.md
entry (P4b). Branch metro/phase-4c from main. Start right away, no plan approval. Decisions and questions go into the handoff.
Stop and ask only if something would break a Hard rule. Browser checks ONLY through tools/scratch_check.py with a COPY.
DEADLINE: Oleh reviews and approves the chains on the LIVE app on TUESDAY 1 Dec and presents on Wednesday 2 Dec. Merge and push by
Tuesday 12:00 Kyiv at the latest. No model calls are needed for this task; nothing in it may rewrite, re-run or lose a stored chain,
an edit, an approval or a Send anyway date. Prefer a smaller solid result over a broad shaky one; Part A and Part B come first.

## Why (Oleh, 30 Nov)
"Not user friendly": everything is one long Leads page, he has to scroll to find things, the "Enrichment and shortlist" box is easy to
miss, chains are only visible inside a panel opened from a row, there is no one-click way to see "the chains that are written" and go
through them one by one, and a chain reads top to bottom although he would rather read it left to right. The planning chat showed him a
sketch and he asked for this rework.

## Part A - the "Review chains" screen (the main thing)
1. A screen for reviewing chains of the open campaign, reached from the stepper (Part C) and from the Write card.
2. Filter chips with counts at the top, ONE click each, exactly one active: Ready to review · Flagged · Approved · Held (same company) ·
   Waiting for a channel · Not written. Default: Ready to review. The counts come from the same code as the Write card's states line.
3. Left: the lead list for the active chip, top to bottom (person, company, fit; a small dot for the channel: connected / email),
   the selected one highlighted. Right: the selected lead's header (person, company, channel line, email chip, Change case,
   Approve and next / Send anyway and next) and its chain as CARDS LEFT TO RIGHT in send order: L1, L2, L3, then the email wave
   (Email 1..n), each card with channel icon, step, day ("day 4", plus the date "if L1 goes today"), subject for emails, the full text,
   and its case link where one is attached. The row scrolls horizontally; cards are a readable width (about 320-380 px), not squeezed.
   The email wave after a LinkedIn wave is marked "only if no reply on LinkedIn" (dashed border).
4. Editing in place: click a card's text to edit, Save / Cancel, the same save path and rules as the lead panel (an edit clears the
   approval as today; checks re-run on save). A flagged card shows its flag ON the card (amber border + the check's plain sentence).
5. Approve and next: approves (or Send anyway when flagged, with the same confirm and stored date) and moves to the next lead in the
   list; the approved lead leaves the Ready chip's list and the counts update. Keys: Down / Up = next / previous lead, A = approve and
   next, E = edit the first card, Esc = cancel an edit. Never while typing in a field.
6. The lead panel (fix 13) stays for Summary and Hooks; its Chain tab gets an "Open in Review chains" link.

## Part B - honest chain checks (METRO_PLAN 27)
Fix the false positives found on the live run of 30 Nov (16 flagged leads; most flags were wrong):
(a) `price`: flag a price or rate only (a currency sign or amount, "$40", "per hour", "/month", "a month for"), never the word
    "prices" ("buyers compare products and prices" must pass);
(b) `number`: ignore numbers that are part of the company's own name or domain ("215 Marketing");
(c) `delivery`: match the delivery claim ("work done overnight", "overnight for you", "while you sleep"), not every "overnight"
    ("demand jumps overnight" must pass);
(d) `tagline`: flag only a quoted or near-verbatim copy of their slogan / meta description; a plain list of their services in our own
    words ("Your team already handles Shopify store design, Google Ads and PPC") must pass - it is the approved FIREBELLY rule;
(e) `this_company`: find why it fired on a tip email that opens "One setting that helps home services accounts on Google Ads" and fix
    the trigger (a follow-up that opens on a general tip for their client niche is fine);
(f) `names_list`: places (cities, states, countries) do not count; the rule stays for client and brand names.
Keep the real ones (`call_ask`, `length`, the others). After the fix, re-run ONLY the checks on every stored touch (no model call, no
text change), so the live chips are right on Tuesday; a chain approved with Send anyway keeps its date. Tests: each example above
passes, each real violation still fails.

## Part C - steps instead of one long page (METRO_PLAN 28 and Oleh's layout note)
1. A stepper under the campaign title: 1 Import · 2 Enrich · 3 Shortlist · 4 Chains · 5 Send, each with its count; a click opens that
   step's screen. The current four stage cards keep their buttons but move into their step's screen; nothing is lost and every button
   keeps its rules (one primary per card, scope = what is shown, counts on buttons).
2. "Enrichment and shortlist" becomes the Shortlist step: the shortlist table with its buttons (Write hooks, Find work emails (Hunter),
   Emails (Linked Helper), More) at the top, and a CHAIN column with the same pill as the Leads table (a click opens Review chains at
   that lead).
3. The Leads table gets a filter "Chain: any / ready to review / flagged / approved / held / waiting / not written".
4. The step remembered per campaign (opens where Oleh left it). The header strip, notices and progress stay as they are.

## Part D - the stepper is a METRO LINE (METRO_PLAN 29, Oleh 30 Nov; after A-C)
Style Part C's stepper as a metro line, like the brand-refresh draft (docs/brand-refresh/Metro.dc.html): the five steps are stations
on a line in the campaign's line colour (agency = lime #B8F82C, niche = cyan #37bbd5); passed stations filled, the current one a large
ring with the wagon icon (frontend/public/brand/metro-wagon.svg or the existing mark) above it, later ones hollow; each station's count
under its name like a platform sign ("Shortlist · 79"); while a run is going, the segment between the stations it connects animates
lightly (transform / opacity only). Metro opens a campaign on the step that needs Oleh next (Chains when chains wait for review,
Shortlist when hooks or emails are missing...), not on Import; a run keeps going when he switches steps. No red anywhere.

## Done means
- Tests for the chip counts and lists, Approve and next (moves on, counts update, Send anyway keeps its date), keyboard keys (not
  while typing), each check fix (b-f pass, real ones fail), the re-check of stored touches (text unchanged), the stepper's
  navigation and memory.
- tools/scratch_check.py on a DB COPY: screenshots of Review chains (Ready chip, a lead's cards left to right, a flagged card), the
  Shortlist step with the Chain column, and the stepper; the flagged count on the copy drops from 16 to the real ones.
- Handoff entry in METRO_HANDOFF.md: what Oleh clicks first on Tuesday (restart, Ctrl+F5, Chains step, Ready chip), decisions made
  on your own, questions. Commit, merge to main, push. `git add -u` plus new files BY NAME; never `git add -A`; never commit `.env`,
  `*.local.json`, `u.db` or any DB.
