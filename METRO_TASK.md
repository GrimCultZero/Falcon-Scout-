# Current Metro task

Written by the planning chat. Replaced for every new task (git history keeps the old ones).
Model: Opus 5.5 · Effort: xhigh · New session: yes
Task id: P12 (visible buttons, auto-resume, hiring fact, Restart dialog, aligned buttons, campaign-level variety and a connected message 2) · Written: 2026-12-21 20:15 Kyiv

## How to work
Read CLAUDE.md, METRO_PLAN.md, DESIGN.md's Metro sections and the newest METRO_HANDOFF.md entries (P10, P11). Branch
metro/phase-12 from main. Never touch the live DB; checks on a COPY. Commit, merge to main, push; `git add -u` plus new files BY NAME.

## Part A - Enrich all is a visible button (Oleh, 19 Dec)
1. On the Enrich station, "Enrich all (N)" is a primary button next to "Enrich next 20 / 50", not hidden under "More". It keeps the
   confirm above 50 companies and shows the time estimate.
2. A long run that stops at the subscription limit resumes by itself after the reset (or one click), with the remaining count shown.
3. "Retry website scan" and "Retry domain" are confusing as two buttons (Oleh, 19 Dec). Replace both with ONE visible button,
   "Fix missing websites (N)", not under "More": it runs the website finder for companies with no website AND re-reads the sites
   that did not answer (including what the finder just found). One plain line under it says what is left, e.g. "122 companies
   have no website, 45 sites did not answer (44 waiting for the browser)".

## Part B - a hiring fact offers that role's service (from the P10 trial, logged not fixed)
Agatha / GRAIN Group: message 1 uses a hiring fact for a Media Buying Analyst (paid media) and offers SEO. A hiring fact may only
lead to the service of the role (paid media / PPC role -> Google Ads; SEO role -> SEO); otherwise the fact is not used.

## Part C - the Restart dialog's error text stays inside the dialog (Oleh, 19 Dec)
The "Could not restart: ..." line in the Restart dialog opened from Metro's header does not wrap: it runs far outside the white
box and cannot be read in full. Wrap it inside the dialog (check the same dialog in Falcon Scout's header).

## Part D - the Shortlist station's buttons line up (Oleh, 21 Dec)
On "Enrichment and shortlist", the Hunter button carries a line under it ("23 credits left this month"), so it is taller than
"Write hooks", "Emails (Linked Helper)" and "More" and the row does not line up. Put the credits INSIDE the button's label (e.g.
"Find work emails (Hunter) · 66 companies · 23 credits left"), or as its tooltip, so every button in the row has the same height and
baseline. Check the other stations' button rows for the same problem (P11 ported DevScout's five button levels: use them).

## Part E - the planning chat's scan of the 48 chains written 21 Dec (147 messages, DB copy, run 23)
Verdict: a big step up (short, polite, real facts, honest closes, no cringe). What is left is mostly SAMENESS across the campaign
and a weak message 2. Fix in code checks + prompt; use these chains as fixtures.
1. Campaign-level sameness (agencies compare notes): "behind-the-scenes" in 51 of 147 messages, "under your name" 49, "when your
   team is full" 24, "Send us one account / Pick one client" 30, "Read that / Was reading" openers 34, subject "Google Ads and SEO
   for <X> clients" 25 of 48 chains, "Last note / one from me / Closing the loop" 42. Rotate across the CAMPAIGN, not only the wave:
   8+ hand-made variants for the offer line, the ask and the subject; a given variant in at most ~1 of 6 chains; openers vary
   (some start straight on the fact, no "Read that").
2. Message 2 is disconnected: "Read that <fact>. / We ran SEO for <case>; traffic grew X. / Send us one account." The fact, the
   case and the ask do not connect (John / Webolutions: their expertise list, then a food truck builder, for "automotive"; Bernie /
   PPC Ninja: their newsletter and conference talks, then an aesthetic medicine store). Message 2 needs ONE bridge sentence that
   ties the fact to the case ("Clients like First Foundation are where we've done this: ..."). If no fact ties to the case, open
   on the case's relevance to their clients instead.
3. Weak facts still pass (P10 H3 / P9 B1 too narrow): "your expertise spans business strategy, branding, web design, SEO and paid
   online marketing" (service list), "you lead a media-agnostic approach ..." (generic method), "certified LinkedIn and social
   media marketer with over 10 years" (generic bio), "you share AI strategies in a weekly newsletter" (no tie), old awards
   ("Top 10 ... of 2022", "Most Inspiring Women Leaders of 2021": over 2 years old = stale). Widen the checks; awards older than
   24 months are weak.
4. Non-sequitur bridges: "You know that work well, so we can take on ..." (Kyle), "You know how beauty brands sell, so we can take
   that work on" (Edwin), "You know your clients' work from the inside" (Kyrin, Sabrina, template), "More work tends to follow
   that" (Sabrina: a guess). Ban "you know ... so we" and "from the inside" and guesses about their future workload.
5. Case fit still loose: "a food truck builder in California" sent as proof for automotive (Webolutions) and manufacturing (Milan
   Media); "an Irish pub in Switzerland" (Google Ads) for a hotel agency; "an online store for aesthetic medicine products" for
   e-commerce agencies (flagged off_niche: good, but the writer should not pick it). Prefer no case over a far one in message 2.
6. False positive: PPC Ninja's chain is flagged two_services because the company NAME contains "PPC". Company names (theirs and
   their clients') never count as service words in the checks. Same for subject_brand (6 hits): list them in the handoff and say
   which are real.
7. Abrupt imperatives: "Start with a free pilot audit on one of your accounts." (Gil E2). Asks are offers ("happy to start with a
   free pilot audit on one account"), never commands.

## Done means
- Do the Parts in order; commit after each; merge to main and push at the end (or after each Part if the session runs long; say in
  the handoff where the next session starts).
- A REAL-MODEL trial on a COPY through the CLI bridge (as P9/P10 did): rewrite 8 of the chains named in Part E (Tony / The frank
  Agency, John / Webolutions, Kyle / Milan Media, Edwin / Jetfuel, Sabrina / S3, Bernie / PPC Ninja, Onur / Gourmet Marketing, Gil /
  Integrated Media Group), paste them into the handoff with each Part E rule marked holds / does not hold, fix and repeat until they hold.
  Then report the campaign-level counts of Part E 1 over ALL chains on the copy after a rewrite (before / after).
- Bump the checks version so every stored chain is re-checked at the next start.
- Tests per Part; a scratch_check on a COPY where a screen changed; a handoff entry in METRO_HANDOFF.md.
