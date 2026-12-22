# Current Metro task

Written by the planning chat. Replaced for every new task (git history keeps the old ones).
Model: Opus 5.6 · Effort: xhigh · New session: yes
Task id: P13 (one strong fact + a case is enough, true claims about our cases, honest bridges, small fixes) · Written: 2026-12-22 15:20 Kyiv

## How to work
Read CLAUDE.md, METRO_PLAN.md (items 33-41), DESIGN.md's Metro sections and the newest METRO_HANDOFF.md entry (P12). Branch
metro/phase-13 from origin/main (P12: the local `main` ref may lag behind). Start right away, no plan approval. Never touch the live
DB; checks on a COPY (upwork_jobs.db + -wal + -shm together). Commit after each Part, merge to main, push; `git add -u` plus new
files BY NAME; never `git add -A`; never commit `.env`, `*.local.json`, `u.db` or any DB.
Numbers below: DB copy of 22 Dec ~14:45, campaign 1, 44 stored chains, 34 leads "ready to write" that run 28 did not write.

## Part A - TRUE claims about our cases (first: a prospect can check these)
1. A result is credited to the wrong service. The case sentence takes the first stored number whatever service it belongs to:
   - Case #18 (skin-reboot.com, "Comprehensive marketing"): "We ran Google Ads for an online cosmetics store; traffic grew 92%"
     (Edwin, Kellis). IT Force's own proposal calls the same +91.58% ORGANIC traffic.
   - Case #14 (car insurance, SEO + PPC): conversions +1171% is told as "We ran Google Ads ... 13x" (Joe, Koby, Steve) and as "We ran
     SEO ... 13x" (Richard). The page gives it for both together.
   Rule: a number is used only with the service the case page ties it to. A combined case says so ("We ran SEO and Google Ads for ...")
   and may carry the number then; when the page does not say, no number. Store per result: its service (seo / ppc / both / unknown)
   and its exact metric (organic traffic, sessions, conversions). Re-read the 89 pages, list every combined or unknown case in the
   handoff. A combined sentence must not trip two_services. Code check on the sentence against the stored service.
2. False bridges. "Accounts like that are the kind we know" / "we know best" is in 14 chains, "where we've done this" in 7, often
   with no link between their client and our case:
   - Isadora: Razor USA, The Honest Company -> "Accounts like that are the kind we know" -> a residential complex developer.
   - Jesse: an MxD website redesign -> an English language school. Edwin: Perfect Bar (snacks) -> a cosmetics store.
   - Julio: 71% Meta ROAS -> "B2B accounts like that" -> a glass bottle printer. Agatha: "Brands at those stages are where we've done
     this" -> a coffee shop chain. Gil: 10.6% LinkedIn engagement -> "Clients like that" -> a dental clinic.
   Rule: the bridge names the SHARED trait of the named client and the case in plain words ("Oya Beauty is close to work we've done:"),
   and is written only when code finds that trait (same industry family of THAT client, not of the wave). No shared trait = no bridge
   and no case in that message. Glen's "This one comes from home services, the same field as your clients." is a good model. Rotate
   the wordings across the campaign (P12 E1): one bridge wording in at most ~1 of 6 chains.

## Part B - one strong fact + a fitting case is enough (Oleh, 22 Dec: "allow"; changes MIN_FACTS)
1. A wave may be written with ONE usable fact when that fact is STRONG and message 2 has a fitting case (Part A 2: the case fits the
   client named in the fact). STRONG = names a real client of theirs, a published result, or an open role for the offered service.
   Never strong: founder bios, "they publish case studies on their site", a client field with no name, a positioning line.
   Message 1 = the fact, message 2 = our case as proof and one ask (it opens on the case's relevance, no second fact, no repeat of the
   first one), message 3 = the close. Otherwise 2 facts stay the rule. The email wave after a LinkedIn wave follows the same rule.
2. Named-client facts are thrown away because they name several industries (fact_on_niche). This costs more chains than the 2-fact
   rule: PPC Profit Pros' "Allied Public Adjusters in insurance, a leading legal firm, Compass Behavioral Health ..." is dropped although
   the wave is finance, and its founder bio is used instead. Same for Executive Digital, Jacob Tyler, Ziton, Marketing Websites (Royal
   LePage, Herzing College, ...). Keep such a fact and use only the names that are on the wave's niche; choose the niche by where a
   named client AND a case of ours meet. Never write a name whose industry is a guess.
3. Lotus Marketing (hotel-only agency, 30-year hotel marketing veteran as principal) ends with 0 facts and no niche: find why
   restaurants / hospitality is not recognised and fix it.
4. Report in the handoff, for the 34 leads (ids 6 8 16 19 22 24 29 44 51 57 59 66 92 96 107 133 157 169 183 202 221 228 232 261 266
   268 272 276 278 434 444 450 456 465): written or not, on which fact and case, else why. The planning chat's dry run found 13 with 0
   facts, 21 with 1, and a case for 12 of those 21; about 6-8 look strong. Do NOT loosen the rules to raise the number.

## Part C - weak or wrong niches and openers that still pass
1. Assumed niche: Grant (Digital Position) "When a new veterinary client lands", his only client fact is Dooney & Bourke (handbags);
   Steve (Full Circle) subject "A Google Ads team for your financial services clients" from ONE credit union among furniture makers;
   Chris (Digital-Ignite) baseball and football clubs = "fitness", then a laser clinic; Carly (FlyDog) naturopathic, mental health and
   physical therapy practices = "fitness" (should be medical / wellness, so our clinic cases fit); Brian (Workshop Digital) "medical" from
   a 2,400% ROAS case with no client named. A niche in the text or subject needs 2+ named clients in it, or their own statement
   that they only serve it.
2. Bio openers still pass in message 2: Grant "You've been CEO of Digital Position since March 2023 and list PPC and Google Analytics
   among your skills", David (ATAK) "You lead ATAK's technical direction ...", Frank "Over 14 years in digital marketing, and
   strategies built for 175+ clients." (no verb), Michael (i5: both messages), Bob "every member a battle-ready professional".
   These are weak facts: not used. Re-check that a lead left with nothing gets no chain.

## Part D - our own code trips our own checks (chains flagged for nothing)
1. The hand-written subject "{svc} for {clients}, done quietly" contains the banned word "quietly": Zak, Frank, Jeremy and Richard are
   flagged by our own template. Remove it. Add a test that runs EVERY hand-written pool (intros, offers, asks, endings, closes,
   subjects) through every check.
2. Company names again: "215" (215 Marketing) flagged as an unknown number, "i5 Web Works" as a lowercase "i". Company and client names
   are masked before every check.
3. "This is my last email on it" is written in a LinkedIn message (Gil, L3): the wording follows the channel.
4. Ahmad (TISKON, 209) still has a 4-message chain from before P6 (never edited, not approved). Find why Rewrite flagged and Write
   chains leave it, and fix it.

## Part E - the screen says why a lead has no chain
The Chains station says "34 ready to write", yet Write chains writes none of them, every time. chain_status returns "ready" for any
lead without messages. A lead the rules would not write must count under "Not written" with its reason ("1 usable fact, no fitting
case"), and the button must count only leads it will really write.

## Done means
- Tests per Part, using the examples above as fixtures. Bump the checks version (every stored chain is re-checked at the next start).
- REAL-MODEL trial on a COPY through the CLI bridge: Edwin, Joe, Isadora, Jesse, Grant, Carly, Steve, Gil, plus PPC Profit Pros (66),
  FIREBELLY (8), Healthcare Success (24), Ziton (444). Paste the chains into the handoff with each rule marked holds / does not hold;
  fix and repeat until they hold.
- After a full rewrite on the copy: chains written / flagged / not written before and after, and the P12 E1 variety counts again.
- A scratch_check on a COPY where a screen changed; a handoff entry in METRO_HANDOFF.md with what Oleh does by hand. If the session
  runs short: A > B > D > E > C, and say where the next session starts.
