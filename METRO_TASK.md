# Current Metro task

Written by the planning chat. Replaced for every new task (git history keeps the old ones).
Model: Opus 5.5 · Effort: xhigh · New session: yes
Task id: P8 (no repeated case in a chain, no self-narrating lines) · Written: 2026-12-08 22:35 Kyiv

## How to work
Read CLAUDE.md, METRO_PLAN.md (items 31-33: hyperlinks, the second case, the voice pass), DESIGN.md's Metro sections and the
newest METRO_HANDOFF.md entries (P4d, P6 Part A/B, P7.1). Branch metro/phase-8 from main. Start right away, no plan approval.
Never touch the live DB; read a COPY (tools/scratch_check.py --copy-live) to study today's real chains. The bridge works again,
but do not write chains on the live DB; tests use fakes.

## The bug Oleh found (8 Dec, real chain on the live app: Brad L., NetConnect Digital Agency, agency line, email wave of 3)
- Email 2 links "Google Ads for a household refrigerator repair service"; Email 3 says "Here's another one of ours" and links
  "Google Ads optimization for a refrigeration equipment repair website". To the reader this is the SAME case twice. Oleh: an
  obvious bug, it must be impossible in code, not only in the prompt.
- Email 3 opens "Your home services clients made me want to share one more piece of our work: ...". Oleh: absolute cringe, must
  never happen. We never narrate our own motives or feelings, and never say their clients made us do something.

## Part A - a case is never repeated (code, not prompt)
1. Give every stored case a CASE IDENTITY: the client (domain or name found on the case page when it was read; the 89 stored
   pages) and the project. Two case pages that are the same client, or the same kind of work for a near-identical client
   (here: refrigerator / refrigeration repair), count as the SAME case. Say in the handoff how you decide "near-identical"
   (e.g. same client domain, or title words overlapping after stemming refrigerator/refrigeration), and list every group of
   duplicates you found among the 89 pages.
2. The second case (Email 3, agency line) is picked BY CODE from cases with a different identity than the first case, closest
   to the lead's niche (same industry family, different client). If no such case exists, Email 3 carries NO second case (the
   short close on a fact from P6 Part A). Never fall back to a duplicate.
3. Across a lead's waves too: a case already linked in an earlier wave is not linked again (ledger).
4. A check in code (the chain checks, lintChain / the P4c honest checks): two links in one chain or one lead's waves to the same
   case identity = "Do not send as is", with the reason shown on the card. The model can never get past it.

## Part B - no self-narrating lines (code + prompt)
1. Ban, in the prompt AND as a code check, lines where we narrate our motive, feeling or what made us write: e.g. "made me want
   to", "made me think of", "I wanted to share", "I thought you might like", "one more piece of our work", "couldn't help but",
   "it got me thinking", "inspired me", and any sentence where THEIR clients/work "made" us do something. Keep the list in one
   file with the other banned phrases; match case-insensitively; show the hit on the card.
2. Email 3 (and any message that carries a case) introduces the case plainly: one fact about the work and the link on words,
   e.g. "Another home services account we run: <linked words>." No lead-in sentence about us.
3. Run the P4d voice checks over every fixed wording you touch.
4. A case is introduced ONCE (Oleh, 8 Dec). Real Email 3 (Zak, ECD): "...so I thought one more project of ours was worth sending.
   It was marketing for a cosmetics store, covering the whole picture." then "Here's another one of ours: <link>." = announced
   twice, plus self-narration and a vague filler ("covering the whole picture"). Structure for any message with a case: ONE
   sentence that names the work with the link ON its words and one concrete stored fact about it (a result from the case page
   if stored, else what we did); then the offer / question. No separate "Here's another one of ours:" / "Here's a similar
   case:" line after the case was already described. Code check: a case named or announced in two sentences of one message =
   "Do not send as is". Vague fillers ("covering the whole picture", "end to end", "the full picture") join the banned list.
   Example shape: "We ran SEO, ads and email for <linked words: an online cosmetics store>; organic traffic grew 92%. If SEO
   comes up with one of your stores, I'm happy to look at it with you."

## Part C - the chains already written
1. On a COPY: run the new checks over today's real chains (37 ready, 18 flagged, 0 approved). Report in the handoff: how many
   repeat a case, how many hit the new phrases, and what the 18 existing flags are (group them by reason, counts, one example
   each). Do NOT fix the 18 flags here, only report them.
2. Chains that fail the new checks and are not approved / sending / hand-edited become flagged with the reason on next start,
   and "Write chains" (or a "Rewrite flagged (N)" link on the Chains station if it does not exist) rewrites them. Never touch an
   approved, sending or hand-edited chain.

## Part D - no claim without a stored case (code, not prompt) - added 8 Dec 22:40
Real chain, live app: "We've run SEO for saas / tech businesses too. In SaaS accounts, plenty of the budget can go to searches
that never turn into a demo. Cutting those is much of the job." Of the 90 stored case pages, NONE is SaaS (closest: SEO for legal
services for IT, ASO for a Minecraft app, hardware stores). And "budget going to searches" is a Google Ads idea, not SEO.
1. A sector track record ("we've run / we do X for Y businesses", "in Y accounts we ...") may only be written when a stored case
   (metro_case_links) exists for that industry AND that service (SEO vs PPC). Otherwise the line states the capability only, in a
   fixed safe wording, never a track record. Pass the writer the list of sectors x services that ARE backed; code-check every
   sector claim against it ("Do not send as is" with the claim and "no stored case for <sector> + <service>").
2. PPC ideas (budget, spend, bids, clicks paid for, wasted spend, search terms that cost) may not sit in an SEO sentence, and SEO
   ideas (rankings, organic, backlinks) not in a PPC sentence. Code check on the sentence that names the service.
3. Part C's report counts these hits too. Tests: the SaaS sentence above fails on both rules; a backed claim (e.g. SEO for B2B
   industry, which has stored cases) passes.
4. Second real example (Eric Ritter, Digital Neighbor, Email 1): "We've run SEO for legal businesses. On the ads side, clicks are
   expensive. Most of our effort goes into keeping spend on the case types a firm actually takes." The SEO line is backed (stored
   legal SEO case); the Ads line claims a legal PPC track record with NO stored legal PPC case, and mixes services (Part E 6).
   Test: fails on Part D 1 and Part E 6; the SEO-only version passes.

## Part E - one thread through each message (code + prompt) - added 8 Dec 22:45
Real Email 1, live app (Ryan Mathis, Baal & Spots): opens "Noticed your client logos include several law firms, Mithoff Law and
Thiessen Law Firm among them." then jumps to "We've run SEO for saas / tech businesses too." and "If you've got SaaS or tech
clients, we can take that work on". The fact is LAW, the proof and the offer are SAAS: no connection, and "too" refers to nothing.
Metro HAS legal cases (e.g. SEO for a company providing legal services for IT; the lawyer review in IT Force's materials).
1. The industry of the opening fact decides the rest of the message: the proof line, the case and the offer name THAT industry
   (here: law firms -> our legal SEO / Google Ads work). The writer is given the fact's industry and only the backed claims and
   cases for it (Part D). If the fact's industry has no stored case, state the capability plainly for that industry; never swap
   in another industry.
2. Code check: each message names at most ONE client industry, and it must match the industry of the fact it opens with (and of
   the case it links). A second, different industry in the same message = "Do not send as is" ("opens on law firms, then talks
   about SaaS"). Words like "too" / "also" with no earlier mention of that thing are a hit as well.
3. Part C's report counts these hits. Tests: Ryan's email fails; the same email rewritten around law firms passes.
4. The linked case must match the fact's SERVICE as well as its industry. Ryan's Email 2 opens on their published 4x ROAS for Texas
   Mattress Makers (paid search, retail) and links "SEO promotion for an online games boosting website" (SEO, gaming): wrong on
   both. Pick a PPC case close to the fact's industry, or link none.
5. Why SaaS came up at all: the website scan's "niches" counter ranked "saas / tech" first (60 word hits) while the client logos
   are law firms, a mattress maker, a smokehouse. Word counts from a site's industry menu must not outrank real client logos and
   case studies when the writer picks the client niche. Say in the handoff how the niche is now chosen.
6. ONE service per message: the fact, the offer and the case are all PPC or all SEO. No bridge sentence that drags in the other
   service ("when that kind of paid search work stacks up next to your SEO, we can carry part of it" is a hit). To pitch SEO,
   open on their SEO fact. Good pairing on the same lead: their "219% YoY organic lead increase for Kaplan Sinus Relief"
   (SEO, healthcare) + our SEO case for an aesthetic medicine store (SEO, health), if the case identity is unused in the chain.
   Third real example (Zak, ECD Digital Strategy, Email 1): good fact (e-commerce clients, Feltman's Hotdogs), a smart angle (ECD
   sells email, paid ads, paid search, direct mail but NOT SEO, so "add SEO for your clients" fills a real gap) and backed claims,
   but the middle sentence ("In store ad accounts, we find most of the work sits in the product feed and Shopping...") is a PPC
   tip in an SEO email and lectures an agency that runs paid search. Test: fails on rule 6; without that sentence it passes.
   Keep the "service they don't sell" angle as a preferred opener when the scan shows the gap, with these limits (checked on
   ECD's stored scan: 21 services listed from 5 pages, none is SEO, yet the word "seo" appears somewhere on the site):
   - A gap is only "likely", never confirmed: it needs the service missing from the services list AND a services page read.
     Store it as a hook of kind "service_gap" with that evidence.
   - Never ASSERT the gap ("you don't offer SEO", "since you don't do SEO"). Only offer and ask, as this email does ("We can add
     SEO for your clients...", "How do you handle it when a store client asks about SEO?"). Code check: a sentence that says
     they don't do / offer / sell a service = "Do not send as is".
   - Oleh, 8 Dec: if their scan shows they sell BOTH PPC and SEO, never push one of them as something they need. The angle is
     then capacity: extra white-label hours on the service the message's fact is about ("when several accounts need attention
     at once"). Only when one service is likely missing (service_gap) does the message offer that missing service.

## Part F - case wording in natural English, no guessing about their clients - added 8 Dec 22:50
Real Email 3, same lead (Ryan, Baal & Spots): "Your SEO clients in tech might make this one relevant: we've also done SEO for an
online service where people search for masters."
1. "masters" is a literal translation of Ukrainian "майстри" (tradespeople / handymen); no English speaker says it. Each stored
   case gets a SHORT ENGLISH DESCRIPTION field (e.g. "a marketplace for hiring local tradespeople"), filled once from the case
   page, shown and editable in Metro (Settings or a Cases list), and the writer must use that wording when it names a case,
   never its own paraphrase of a translated title. List in the handoff every description you generated so Oleh can check them;
   flag any title that reads as a translation.
2. "Your SEO clients in tech" is an ASSUMPTION: Baal & Spots only has a "SaaS & Startups" menu page, no tech client logo or case.
   A claim about THEIR clients needs a stored client fact (logos, case studies, reviews); an industry menu page is not one.
   Code check: "your <industry> clients" must match a stored client fact of that industry.
3. Hedged relevance lines ("might make this one relevant", "this may be relevant", "in case it's useful") are banned (Part B list).
4. One client niche per wave: Ryan's wave went law firms (E1) -> mattress retail / gaming (E2) -> tech / tradespeople marketplace
   (E3), which reads scattered. A wave picks ONE backed client niche of theirs and stays on it; the facts still differ per message
   (ledger). Another niche can be the next wave.
5. Tests: this Email 3 fails on 1-3; Ryan's whole wave fails on 4.
6. Excluding a case (Oleh, 8 Dec): add an "Excluded" switch per case (stored, with date and reason, editable in the same Cases list).
   An excluded case is never offered to the writer, never linked, and a "Read the case pages again" run must not bring it back.
   Exclude NOW: https://itforce.ua/en/cases/seo-for-a-website-subject-to-online-service-for-masters-search/ (reason: poor
   translation, weak visuals). Unsent, unapproved chains that link it become flagged ("excluded case") for a rewrite.

## Part G - the planning chat's scan of all 56 written chains (196 drafts, live data copy, 15 Dec) - added 15 Dec
Counts are over all 196 drafts. Fix each in code (a check that flags "Do not send as is") AND in the prompt; add each example
below as a test.
1. Template lines repeated across leads (prospects talk to each other; the same agency gets several of our people):
   "We already work behind a few agencies" (27), the European time zone line (25), "free pilot audit" (55), the niche tip
   lines: weather / home services (7), product feed and Shopping (10), cheap leads / listings (5), "past the form" (5), clinic
   ad policies (4). Rule: no fixed niche tip paragraph for agencies (they know their niche; it lectures). Rotate the delivery
   lines from a list of 4+ variants, at most one delivery detail per message, and the pilot-audit offer once per wave.
   ANSWERED by Oleh (15 Dec): "we already work behind a few agencies" is TRUE; keep it as an allowed claim, but as one of the
   rotated delivery lines (at most once per wave), not in every chain. Record it in METRO_PLAN as a backed claim.
2. Metro's own counting leaks into the copy: "X is the niche you name most", "Medical comes up more than any other client
   field", "SaaS and tech come up more than any other client niche on your website". Nobody talks like that; it reads like a
   bot counted words. Ban "name(s) most / most often / comes up more than any / mentions most" in messages; say the clients
   plainly ("you work with a lot of law firms") only when logos / case studies back it.
3. Echo facts: opening on a paraphrase of their own service list or niche menu ("Your services already cover both Healthcare
   Paid Search and Healthcare SEO", "Your service list leans on website design... PPC gets a single line") tells them
   nothing. A message's fact must be SPECIFIC: a named client, a published result, a launch, a hire, a post. Service lists and
   niche lists may shape the angle but never be the opening line.
4. Absence facts as openers are banned: "Saw that no Google ads turned up for The Profound Agency itself, zero in total",
   "Digital ShortCutz isn't running any Google ads for itself", "your site lists no Google partner badge". They read as
   criticism. A missing thing may only drive the angle (service_gap, Part E), never be stated.
5. Personal life facts are banned: Brian (Alpha Efficiency) step 6 uses "started as an offshore virtual assistant and became a
   US citizen". Only professional facts (role, company, published work, posts about work); never origin, citizenship,
   family, health, age.
6. Wrong targets: Selfcraft Media sells "White Label Link Building" and is "trusted by 500+ agencies": a vendor TO agencies,
   i.e. a competitor, not a prospect. Rule (fit score + agency check): an agency whose main offer is white-label / wholesale
   services for other agencies is "Not a fit: white-label vendor" and gets no chain. Report how many such leads exist.
7. Niche picked without evidence: Selfcraft's chain pitches "home services" while its case studies are CloudTalk, Swovo, factoHR
   (SaaS / HR). Same root cause as Part E 5. The wave's niche must come from logos / case studies.
8. "Google Ads and SEO team" is said in 64 drafts, including SEO-only and Ads-only pitches (service_gap). Use the one service
   the message is about; "Google Ads and SEO" only when the angle is capacity on both (Part E 6).
9. LinkedIn L1 (intro): the formula "I see you're running X... so X's SEO and social media work is close to ours / close to our
   world" repeats the company name twice and sounds robotic; sign-offs "Who knows where our paths cross next", "Good luck with
   the rest of the year" (wrong after New Year), "Just glad to be in touch" are cheesy. Write 5+ natural L1 variants by hand
   (fixed wordings, voice-checked), rotate them; no date-bound lines. Koby's L1 starts "Koby, glad..." with no "Hi": the
   greeting comes from code and is always present.
10. LinkedIn L3: gimmicks "send me the word 'capacity' / 'SEO' / 'search'" (6) and fillers "so I'll keep this short", "I'll leave
   this with you", "I'll leave one thought with you" (10) are banned. L3 = one plain line of offer + an easy reply.
11. Hedged claims: "We've run Google Ads or SEO for legal businesses" ("or" = we don't know which). A track-record line names one
   service that a stored case backs (Part D).
12. Subjects: "More real estate work from US" (reads as "from the US"), "Your Hotel clients", "Your Real Estate clients"
   (Title Case), "Search for jetfuel's food brands" (brand in lower case). Subject check: sentence case with the brand as
   they write it; no "from US".
13. Cases from Ukraine / Kyiv sent to US agencies ("Residential Complex in the Kyiv Suburbs", "real estate developer in
   Ukraine", 8 drafts): when a case of the same niche from the US / UK / EU exists, prefer it; a Ukraine-only case is named
   without the place in the copy (the place is in the page), and never with "in Ukraine" in a subject.
14. LinkedIn carries the raw URL; 19 drafts link pages whose address is a Ukrainian transliteration ("kompleksne-seo-
   prosuvannya-...", "kontekstnaja-reklama-s-nulja..."). On LinkedIn prefer a case with an English address; if none fits, no
   link on LinkedIn (the email wave carries it as a hyperlink).
15. Case fit across the board (Part E 4, more examples): food truck SEO sent to a B2B agency (Brick Marketing) and to store
   agencies; a balloon store for an entertainment / travel agency; "legal services for IT" for a SaaS agency; a coffee shop
   chain for a hotel-SEO agency. Closest by niche AND service, else none.

## Done means
Tests: Brad's two refrigerator cases as a fixture (must be one identity; the writer must pick a different one or none); a chain
with a repeated case fails the check; each banned phrase fails; a clean chain passes; the cross-wave ledger. A scratch_check on
a COPY of the Chains screen showing the new reason on a card. Handoff entry in METRO_HANDOFF.md with what Oleh does by hand
(restart, then rewrite the flagged chains). Commit, merge to main, push. `git add -u` plus new files BY NAME; never `git add -A`;
never commit `.env`, `*.local.json`, `u.db` or any DB.
