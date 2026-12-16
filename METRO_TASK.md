# Current Metro task

Written by the planning chat. Replaced for every new task (git history keeps the old ones).
Model: Opus 5.5 · Effort: xhigh · New session: yes
Task id: P9 (Rewrite on the review card + what the first real rewrites showed) · Written: 2026-12-16 21:05 Kyiv

## How to work
Read CLAUDE.md, METRO_PLAN.md, DESIGN.md's Metro sections and the newest METRO_HANDOFF.md entry (P8). Branch metro/phase-9 from
main. Never touch the live DB; checks on a COPY. Commit, merge to main, push; `git add -u` plus new files BY NAME.

## Part A - Rewrite from the review card (Oleh, 16 Dec)
1. Put a "Rewrite chain" button on the Review chains card (next to "Send anyway and next" / "Approve and next"), so Oleh can
   rewrite the lead he is looking at without opening Lead details > Chain tab > scrolling to the bottom. Same action as the
   panel's button (one call, a hand-picked case kept); it shows progress on the card and the new chain replaces the old one in
   place. Not shown for an approved chain. A keyboard key too (e.g. R), listed in "Keys:".

## Part B - what the first real P8 rewrites showed (planning chat read 4 chains on a copy, 16 Dec: David Ephraim / ATAK, Brad L. /
NetConnect, Koby Luedtke / AGENCY NEXT, Brian Dordevic / Alpha Efficiency). All 4 PASS every P8 check, yet read badly. Better than
before (no repeated case, no self-narration, cleaner LinkedIn intros), but formulaic and disconnected. Fix in code checks + prompt;
use these 4 chains as test fixtures.
1. No bridge from fact to offer. Pattern now: fact / "We've run Google Ads for X businesses." / "We can be your behind-the-scenes
   ... team, under your name." / question. The fact never connects to why they'd need us. E.g. Brian L2: "Alpha Efficiency runs its
   own Google ads, 65 of them" then offers to run Google Ads for them (they clearly can). Rule: a fact is used only if one sentence
   can tie it to the offer (a hire -> capacity, a published client in X -> help on X, a launch -> more work); otherwise the fact
   is not used. Weak facts (their own ads count, partner badges, review rating, Google profile category) never OPEN a message;
   extend the P8 "echo" check to them.
2. The same offer sentence repeats across a wave: "We can be your behind-the-scenes Google Ads and SEO team, under your name."
   appears in 2-3 messages of one wave (Koby L2 + L3, Brian L2 + L3). Code check: no sentence of 6+ words, or near-identical
   sentence, repeated within a wave. The offer is stated fully ONCE per wave; later messages refer to it differently.
3. Stutter: back-to-back sentences saying the same thing. Brian L2: "We can take on Google Ads work for your clients. We can be your
   behind-the-scenes Google Ads team, under your name." Koby L2: "We've run Google Ads for real estate businesses. We ran Google
   Ads for a residential complex developer ...". Check: two consecutive sentences with the same subject + verb + service = hit.
4. Email 2 is overloaded and has TWO calls to action: fact, offer, time zone, case result, "Send us one account ... and we'll scope
   it, or start with a free pilot audit", then a second question "Which part ... takes your team the most time?". Rule: ONE call to
   action per message; Email 2 max 5 short paragraphs; the case sentence comes BEFORE the call to action, never after it.
5. Case result wording: "Google Ads for a residential complex developer took conversions up 84.97%." (no subject, robotic),
   "conversions grew 1405%" (reads as hype). Write "We ran Google Ads for <linked description>; conversions grew 85%." Round to a
   whole number; above 300% write it as "about Nx" (1405% -> "about 15x"). Never two decimals.
6. Email 3 (Brad) opens straight on an unrelated case: "We ran Google Ads for an online store for construction equipment" to a
   home-services agency. The P8 case_fit check did not fire here: find out why and fix (a construction-equipment STORE is not a
   home-services business). Email 3 opens on the wave's fact or a plain line, not on a case.
7. Niche without client evidence still happens: David / ATAK gets niche "real estate" while every client fact is HubSpot /
   Salesforce work for Randstad, Avocado Green Mattress, TeamSupport; "your real estate clients" passed the their_clients check.
   Find why (P8 Part E 5 / F 2 should have blocked it) and fix; no client fact in a niche = no niche, angle on capacity only.
8. Angle ignores evidence: ATAK's scan says none of 30 service pages is about Google Ads, yet the angle is "already sells SEO ...
   extra Google Ads and SEO capacity". Either service_gap (offer Google Ads) or, since they run 9 ads themselves, say in the
   handoff which evidence wins and why. The angle and the scan must not contradict each other on the screen.
9. LinkedIn L2 puts the raw URL mid-sentence in brackets: "...for a residential complex developer (https://itforce.ua/...) and
   conversions grew 84.97%". On LinkedIn the link goes on its own last line, never inside a sentence.
10. A real-model trial is part of Done: rewrite these same 4 leads on a COPY through the bridge (the bridge works), paste the 4 new
   chains into the handoff, and say for each rule above whether it now holds.

## Done means
Tests for each Part; a scratch_check on a COPY where a screen changed; a handoff entry in METRO_HANDOFF.md.
