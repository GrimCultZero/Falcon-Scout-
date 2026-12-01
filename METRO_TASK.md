# Current Metro task

Written by the planning chat. Replaced for every new task (git history keeps the old ones).
Model: Opus 5.5 · Effort: xhigh · New session: yes
Task id: P4d (the voice pass + messages that breathe + case lines + small fixes) · Written: 2026-12-01 15:25 Kyiv
NEXT after this one: P5, parked in METRO_TASK_NEXT_P5.md. Do NOT start P5 in this session.

## How to work
Read CLAUDE.md, METRO_PLAN.md items 30-33 IN FULL (33 carries Oleh's approved example and his review notes a-c), DESIGN.md's Phase 3
writing sections, `api/metro/writing.py`, `chaincheck.py`, `chains.py`, and the newest METRO_HANDOFF.md entry (P4c). Branch
metro/phase-4d from main. Start right away, no plan approval. Decisions and questions go into the handoff.
TIMING: Oleh presents on Wednesday 2 Dec. After this task he clicks Write chains ONCE on the live app to rewrite the drafts in the new
voice and reviews them tonight. Merge and push within about 3 hours. Never change an APPROVED chain or a hand-edited touch; never lose
an approval or a Send anyway date. Browser checks ONLY through tools/scratch_check.py with a COPY. Model calls on the COPY are fine and
needed (Part F) if the bridge answers.

## Why
Oleh started reviewing the 29 "ready" chains and stopped after three leads: the same problems repeat in every chain, so they are fixed
in the writer, not by hand. His words: the messages read like "the machine wrote it" and "tutoring".

## Part A - the voice (METRO_PLAN 33): rules in the prompt, checks where a string check is honest
Write these into writing.py's style rules for every model-written message, and add checks (chaincheck) where marked [check]:
1. Never explain their own business to them. An agency that serves plumbers knows homeowners google plumbers; a PPC agency knows
   negative keywords. Say what WE see from our own work instead. [check: staged-scene openers, below]
2. No staged hypothetical scenes ("When a pipe bursts or a roof starts leaking, the homeowner googles...", "Picture a ...",
   "Imagine ...", "The moment a ... needs ..."). [check: "when a/an ... , the/a ..." scene patterns, "picture", "imagine"]
3. No balanced pairs and triads in every sentence ("X or Y", "A, B and C" stacked); one list per message at most.
4. No "not just X but Y", "it's less about X and more about Y", "it isn't X, it's Y". [check]
5. Question softeners ("Just curious,", "Out of curiosity,", "I'm curious,", "I was wondering,") at most ONCE per chain; most
   questions plain. Change the code that adds them (softenQuestion-style) accordingly. [check: more than one per chain]
6. No tidy moral endings ("..., and that's the one that gets the call"), no "That matters:", "Here's how it would work:".
7. Vary sentence length: a short sentence next to a longer one; plain verbs.
8. Word list [check]: crucial, vital, robust, streamline, elevate, unlock, tailored, seamless, leverage, navigate, landscape,
   game-changer, "don't hesitate", "I'd love to", "excited to", moreover, furthermore, "it's worth noting", "that said".
9. Facts are about their CLIENTS or their WORK and lead to the offer. Never a fact about how their website is organised (menus,
   categories, which section a page sits under, footers, page placement) - Oleh's note (a). [check where feasible: "sits under",
   "listed under", "next to a", "in your menu", "in the footer"]
10. Claims about IT Force stay true: "we've run Google Ads for repair and home-service businesses" is fine; never "a lot of", "many
    agencies", numbers we do not have. The delivery paragraph (under your name / never contact your client / European time zone /
    done by morning / behind agencies) keeps its facts but is WORDED DIFFERENTLY per chain and kept to 1-2 sentences - note (b).
11. Use Oleh's APPROVED example (METRO_PLAN 33, Brad L. / NetConnect, Email 1) and the Eric shapes (notes b, c) as few-shot
    examples in the prompt, marked as style models (never copied word for word into another lead's message).

## Part B - the agency wave: no tip email; Email 3 carries the second case (note c, METRO_PLAN 32 second half)
For the AGENCY line: drop the "value / tip" email. Email 3 carries the SECOND, different matching case for the same client niche (e.g.
HVAC/plumbing + refrigerator repair for a home-services agency), one plain line saying what kind of work it was (only what the case
title / page says, never invented detail), a soft close, no question needed. Never the same case twice in a wave; at most one case
link per email. No second case available = Email 3 is a short soft follow-up on a different fact (still no lesson). Tips stay allowed
for the NICHE line. Mark item 8 of METRO_TASK_NEXT_P5.md as "done in P4d" (the hyperlink item 7 stays for P5).

## Part C - messages breathe (METRO_PLAN 31)
Short paragraphs with blank lines (observation / why it matters / offer / question), none over about 45 words. In the prompt AND
enforced in code after the model answers (a deterministic splitter: before the offer sentence, before the final question, at sentence
ends when still too long; never inside a sentence, a URL or a quoted name). Tests: an 80-word block becomes 3-4 paragraphs with the
same words; a URL is never split.

## Part D - the LinkedIn case line (METRO_PLAN 31)
LinkedIn messages attach the case as one line "<case title>: <url>" under the message (like the emails today), never a lead-in line
ending with a colon and the URL two lines below. The email side's "Another legal project of ours, below." / "Below is one close to
..." pointer sentences go away: the case line under the signature stands on its own (P5 turns it into a hyperlink on natural words).

## Part E - small
1. The metro-line station frame (METRO_PLAN 30): no cyan rectangle on hover or click; keyboard focus stays visible subtly (the ring
   thickens), never a box.
2. The model's "a fact may contradict the angle" note (P4c question 1; Oleh: show it as a note) is an amber NOTE on the "Whole chain"
   strip and does NOT make a chain "Do not send as is" by itself; real chain checks still block. Re-run the checks on stored chains
   (no text change).

## Part F - proof on a COPY before handing over
On a DB copy, rewrite the chains of these leads with the new writer (real model calls through the bridge): Brad L. (NetConnect
Digital Agency), Eric Ritter (Digital Neighbor), Brian Dordevic (Alpha Efficiency, connected: LinkedIn wave), Duncan Alney (FIREBELLY
Marketing). Paste their full new chains into the handoff. Each must pass the new checks with no Send anyway; read them yourself
against Part A before you hand over, and fix the writer if any message still lectures, stages a scene or repeats the delivery wording.
If the bridge does not answer, say so plainly and hand over without Part F's proof.

## Done means
Tests for every [check] (each AI-tell example caught; the approved Brad example and the Eric shapes pass), the agency wave without a
tip email and with a different case in Email 3, the paragraph splitter, the case line, the station focus, the note-not-blocking rule.
Handoff entry: the 4 rewritten chains (Part F), what Oleh does (restart; Ctrl+F5; Write chains ONCE - it rewrites every unapproved,
unedited draft; then review on the Chains station), decisions made on your own, questions. Commit, merge, push. `git add -u` plus new
files BY NAME; never `git add -A`; never commit `.env`, `*.local.json`, `u.db` or any DB.
