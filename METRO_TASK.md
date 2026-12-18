# Current Metro task

Written by the planning chat. Replaced for every new task (git history keeps the old ones).
Model: Opus 5.5 · Effort: xhigh · New session: yes
Task id: P10 (holidays, the closing message, how messages end, claim needs its link, the CEO intro) · Written: 2026-12-18 21:00 Kyiv

## How to work
Read CLAUDE.md, METRO_PLAN.md, DESIGN.md's Metro sections and the newest METRO_HANDOFF.md entry (P9). Branch metro/phase-10 from
main. Never touch the live DB; checks on a COPY. Commit, merge to main, push; `git add -u` plus new files BY NAME.

## Part A - leftovers from P9
1. niches_named does not know "assisted living", "coaching", "mortgage": AGENCY NEXT's L2 opens on assisted living / coaching
   clients and links a real-estate case, and the one-thread check saw one niche. Add these (and look for other client words in the
   stored hooks that map to no niche; list them in the handoff).
2. ATAK Email 2: "While that takes their hours" (should be "your team's hours"). Pronoun check: "their" referring to the
   recipient's own team in a message to them = hit.

## Part B - from Oleh's review of the rewritten chains (18 Dec)
Real chain: Tim, Right Rudder Marketing (flight schools). Good chain overall; these slipped through:
1. US holidays: Email 2 is dated Thu 24 Dec (Christmas Eve), Email 3 Thu 31 Dec (New Year's Eve). The schedule (add_working_days)
   must skip US/Canada holidays and their eves: Dec 24-26, Dec 31-Jan 1, Thanksgiving Thu+Fri, July 4, Memorial Day, Labor Day
   (and Canada Day for Canadian leads). A send that lands on one moves to the next working day. Applies to email AND LinkedIn,
   to the scheduler and to the dates shown on the cards. Tests with these exact dates.
2. The offer is restated in near-identical words in all 3 emails: "We can take on Google Ads and SEO for clients like those when
   your team is full" / "We can take on Google Ads and SEO for accounts like that one when your team is full" / "needs more Google
   Ads and SEO capacity than your team has". P9's offer_repeat only looks for "behind-the-scenes / white-label / under your name"
   and repeat_sentence missed it. Widen: "we can take on <service>" / "when your team is full" / "more ... than your team has"
   count as the offer too; the full offer once per wave, later messages only a short different pointer or none.
3. A result with no metric: "We ran SEO for an English language school; it grew 155% since we started." "It" = what? The case
   sentence must name the metric from the stored result ("organic traffic grew 155%"). If the stored result has no metric name,
   no number.
4. Subjects in Title Case slipped through: "Google Ads and SEO for your Flight school clients", "Right Rudder Marketing and Flight
   schools". The subject check must lower-case common nouns after the first word (keep brands and proper names).
5. The same question shape in nearly every chain across leads: "How do you handle it when several of those clients want more ...
   at the same time?". Agencies talk to each other. Keep a list of 6+ question shapes and rotate them across the campaign (a
   given shape at most in ~1 of 5 chains); check across the campaign, not only the wave.
6. Thin proof line: "We've run SEO for schools." stated bare in Email 1 (the backing case is an English language school). Either
   say it with the case's words ("We've done SEO for an English language school") or leave it to Email 2's case sentence.

## Part C - the last message of a wave is a short close, with no new fact (Oleh, 18 Dec; changes P6 Part A)
Two real chains read badly at the end:
- Tim (Right Rudder, Email 3): "You describe yourself as a pilot who runs the digital marketing agency for flight schools." = opens
  like a first cold email in a third message, reads his bio back to him, and spends the best personal fact at the end.
- Jason (The Profound Agency, L3): "You spent more than two decades building tech startups and PR firms before The Profound Agency.
  Would spare Google Ads and SEO capacity for your SaaS clients be useful this quarter?" = a bare fact statement, AI-sounding.
Decision (Oleh):
1. The LAST message of every wave (Email 3, L3, and the last message of any later wave) carries NO new fact. It is a short,
   low-pressure close that knows it is the last one: 2-3 short sentences, one easy reply, no question softener. It MAY carry
   one second case (agency line, a different case identity in the same niche, unused in the chain), introduced plainly as
   evidence, never as "a thought" (Oleh, 18 Dec, Chris / KickStart: "One more thought on the dental practices you work for. We
   ran SEO for a laser medicine and surgery clinic." -> e.g. "Last note from me: we also ran SEO for <a laser medicine and surgery
   clinic>, close to your dental work. If an account ever needs extra hands, just reply here."). Example without a case:
   "Hi Tim, / Last note from me on this. If a flight school account ever needs more Google Ads or SEO hands than your team has,
   just reply here. Happy to help under Right Rudder's name. / Artem". Write 6+ hand-made close variants (fixed wordings,
   voice-checked) that the model adapts with the wave's niche and the company name; rotate them across the campaign.
2. The ledger and "nothing new = no message" now count facts for messages 1-2 only: a wave needs 2 usable facts (was 3).
   Re-measure how many of the 55 agencies get chains / two waves with this (P9 said 9 got none, 38 got one wave).
3. The STRONGEST personal-professional fact (founder background in the field they serve: "a pilot who runs an agency for flight
   schools", "20 years building tech startups and PR firms") goes into message 1 as the opener when it ties to the offer.
4. Banned constructions: "You describe yourself as ...", "You spent X years ..." as a sentence on its own, any bio sentence that
   is not tied to the offer in the same or next sentence.

## Part D - more slips in Jason's LinkedIn wave (18 Dec)
1. SaaS assumed again: L2 "If that coverage brings in more SaaS work", "We can take on Google Ads and SEO work for SaaS companies",
   L3 "your SaaS clients". No client fact of theirs is SaaS (a founder who built tech startups is not a client list), and IT Force
   has NO SaaS case (P8: SaaS none). Find why their_clients / unbacked did not fire on LinkedIn messages; fix.
2. Two offers back to back in L2: "we can be your behind-the-scenes Google Ads and SEO team, under your name." then "We can take on
   Google Ads and SEO work for SaaS companies." (P9 stutter / offer_repeat missed it: different subject words). Treat any two
   "we can ..." offer sentences in one message as a hit.
3. Weak leap from fact to offer: "Your site shows publication logos including Fortune and VentureBeat. If that coverage brings in
   more SaaS work..." Press logos on THEIR site are their clients' coverage, not a reason they need search capacity. Press logos
   = weak fact (P9 B1 list).
4. Date-bound words: "this quarter" in a message dated 31 Dec. Ban "this quarter / this month / this year / rest of the year /
   before the holidays" etc. in all messages (the send date is not known when the text is written).

## Part E - how a message ends (Oleh, 18 Dec; applies to every message, both lines' agency chains)
Oleh: probing questions like "How do you cover your clients' SEO until that seat is filled?" / "How do you handle it when several
of those clients want more ... at the same time?" sound AI-generated. Replace the closing question with a warm, plain statement.
1. Message 1 ends with a warm line + a concrete, low-effort offer, e.g. "Would be glad to work together. Happy to send a couple of
   case studies and a sample of our monthly reporting if useful." (IT Force HAS sample reports: the SEO monthly report and the
   Google Ads Looker Studio report examples, so "a sample of our reporting" is a true offer.) Write 6+ variants by hand,
   voice-checked, rotated across the campaign; no question mark needed.
2. Message 2 keeps ONE ask ("Send us one account you're stretched on and we'll scope it" or the pilot audit), no extra question.
3. The last message is the Part C close.
4. Ban the probing-question shapes in all messages: "How do you handle it when ...", "How do you cover ...", "Who looks after ...",
   "Where does your team get stretched ...", "What happens on your side when ...", "Do your ... clients ask you about ...".
   Supersedes Part B 5 (rotating question shapes): there is no closing question any more.
5. Same chain (Onur, Gourmet Marketing), Email 1: "While you hire, or instead of the hire, we can take that work on" suggests
   they skip a hire they chose to make. With a hiring fact, offer help WHILE they hire, never instead of it.

## Part F - a claim gets its proof; message 2 proves, it does not re-pitch (Oleh, 18 Dec)
Real chain: Agatha, GRAIN Group (food & beverage brands). Email 1: hiring fact + "we can take the SEO for your food and drink
clients ... We've run SEO for food and drink brands." Email 2: "mostly food and beverage brands, like Egglife and Honey Stinger.
When your team is full, we can take on the SEO for accounts like those." = the same pitch twice, and NO case link anywhere, while
case #74 "a coffee shop chain in Australia" has sectors "restaurants / hospitality, food & beverage" + SEO and backed the claim.
chain_json.case_note says "no IT Force case matches their client niche and the service" (probably P9 B6: a service business vs a
goods niche).
1. One rule both ways: if a message states a sector track record ("We've run SEO for food and drink brands"), the case that backs
   it is linked in that wave (Email 2). If no case is close enough to link, the track-record line is not written either. Never a
   claim without its link, never a link the claim did not need. Code check: track-record sentence in a wave with no case = hit.
2. Revisit P9 B6 for close-but-not-identical cases: a coffee shop chain for a food & drink brands agency is a fair proof of
   "SEO for food and drink"; say in the handoff which pairs now fit and which still do not (list per niche).
3. Each message adds something new. Email 2's job is PROOF: their client fact + our case sentence + the one ask. It does not
   restate the offer of Email 1 (Part B 2). Check: messages 1 and 2 must not both carry "<service> for your <niche> clients /
   accounts like those".
3b. Second fixture (Joe, Digitopia, LinkedIn): L2 says "We've run Google Ads for financial services firms." with no case, while
   case #14 "a car insurance seller" (finance, PPC + SEO, English address, so allowed on LinkedIn) backs it. Must be linked.
   Same chain: L1 "At IT Force we do Google Ads work for agencies, behind the scenes, so I like knowing the people who run them"
   (Part G: Artem runs IT Force; the "I like knowing the people who run them" line reads like networking to sell, drop it);
   L3 "You went from lead programmer at Elevator to running an agency." (Part C: a bio fact in the last message).
4. Note: Oleh's description edits for #50 and #61 (16 Dec: "an online store for coffee and coffee machines", "an online liquor
   store") are not in the database; #23 too. Check the Cases list save (blur / Enter) works and say why they were lost.

## Part G - the sender is the CEO (Oleh, 18 Dec)
Messages go out as Artem Yatsuk, CEO of IT Force. L1 now says "A word on me: I work at IT Force, where we run Google Ads and SEO
for agencies, behind the scenes." Wrong: Artem RUNS IT Force.
1. Every self-introduction says Artem runs the company, e.g. "I run IT Force, a Google Ads and SEO agency; for other agencies we
   work behind the scenes." Write 4+ variants by hand (rotated); never "I work at / I'm with / I'm part of IT Force".
   Keep the sender's role in one setting (Settings: sender name + role, default "Artem Yatsuk, CEO"), used by the L1 builder and
   the prompt; a code check flags "I work at / I'm with / I'm part of <our company>".
2. Real chain (Mark, Growth Marketing Pro): L2 ends "How do you handle it when several clients want more Google Ads and SEO at the
   same time?" (Part E 4 bans it); L3 "Your site shows an Inc 5000 logo, so more client work may be on its way." = a new fact
   plus a guess in the last message (Part C). Use both as test fixtures.

## Part H - no false framing; generic bios are weak facts (Oleh, 18 Dec)
Real chain: Hayley, Digital Hot Sauce. Email 3: "One more thought on Digital Hot Sauce. / When Google Ads and SEO work for your
clients runs past what the team can carry, we can take a share of it." = announces a thought, then repeats the pitch.
1. Ban framing lines that promise something the message does not deliver: "One more thought", "A quick idea", "One more thing",
   "A quick tip", "Something I noticed" (unless a real new observation follows in the same message). The Part C close says
   plainly that it is the last note ("Last note from me on this ..."); it never poses as a new idea.
2. The Part C close must not restate the offer in the wave's earlier words (Part B 2): it points back briefly ("if a client account
   ever needs extra hands, just reply here").
3. Generic leadership bios are weak facts (extend P9 B1): "how you guide the agency's vision, team and partnerships, and have
   built processes that help the team do its best work", "worked more than a decade across paid media, email, CRO and SEO". They
   say nothing specific and tie to no need. A wave built only on such facts is not written ("nothing new = no message").
4. Test fixtures: this chain's Email 3 (fails 1 and 2), Email 1 and 2 openers (fail 3).

## Done means
- Do the Parts in order; commit after each; merge to main and push at the end (or after each Part if the session runs long).
- A REAL-MODEL trial on a COPY (as P9 did): rewrite these 8 leads through the bridge and paste each new chain into the handoff,
  with every rule above marked holds / does not hold: Tim (Right Rudder), Jason (The Profound Agency), Onur (Gourmet Marketing),
  Agatha (GRAIN Group), Mark (Growth Marketing Pro), Hayley (Digital Hot Sauce), Joe (Digitopia), Chris (KickStart). Fix and repeat
  until they hold.
- Re-measure on the copy: how many of the 55 get a chain, how many get two waves (Part C 2).
- At the first start every stored chain is re-checked (bump the checks version) so all old chains turn flagged.
Tests for each Part; a scratch_check on a COPY where a screen changed; a handoff entry in METRO_HANDOFF.md.
