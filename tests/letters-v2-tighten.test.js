// Task 16 (2026-12-10): tighten letters, remove deliberate typos.
//   16.1 no deliberate typos in any prompt; a positive "correct writing" line; record-only deliberateTypo on all chains
//   16.3 standard letters: no labelled section headers, no method walkthrough; record-only standardLetterHasHeader
//   16.4 Short reply: no separate "Next, I'd ..." method sentence; rule 1 writes no "keep your account history"
//        unless the posting says there is an existing account
// (16.2 is a one-off KB data fix: tools/fix_kb_letter_typos.py, tests in tests/test_fix_kb_letter_typos.py.)
//
// Run: node tests/letters-v2-tighten.test.js
const fs = require('fs')
const path = require('path')
const { pathToFileURL } = require('url')

let bad = 0
const assert = (ok, msg) => { if (!ok) bad++; console.log(`${ok ? 'PASS' : 'FAIL'}  ${msg}`) }
const SRC = fs.readFileSync(path.join(__dirname, '..', 'frontend', 'src', 'components', 'JobDetail.jsx'), 'utf8').replace(/\r\n/g, '\n')
const SR_SRC = fs.readFileSync(path.join(__dirname, '..', 'frontend', 'src', 'lib', 'shortReply.js'), 'utf8')
const lib = (f) => import(pathToFileURL(path.join(__dirname, '..', 'frontend', 'src', 'lib', f)).href)

;(async () => {
  const V = await lib('lettersV2.js')
  const S = await lib('shortReply.js')
  const H = require('./jobDetailHarness.cjs').load()

  // ═══ 16.1 prompts ═══════════════════════════════════════════════════════════════════════════
  for (const [re, what] of [
    [/MINOR TYPOS/, 'the MINOR TYPOS item'],
    [/occasional "alot"/, '"alot"'],
    [/double word like "the the"/, '"the the"'],
    [/"some thing" instead of "something"/, '"some thing"'],
    [/drop a comma in a place it's technically needed/, 'the dropped comma'],
    [/end a line without a period/, 'the missing full stop'],
    [/at most 1 minor non-casing typo or punctuation quirk/, 'the chat answer typo'],
    [/typed fast and didn't proofread/, '"typed fast and didn\'t proofread"'],
  ]) assert(!re.test(SRC) && !re.test(SR_SRC), `16.1 no prompt asks for ${what}`)
  assert(V.CORRECT_WRITING_RULE === 'Spelling, grammar and punctuation are correct. Never add a mistake on purpose.', '16.1 the positive line, word for word')
  assert(V.LETTERS_V2_RULES.startsWith(V.CORRECT_WRITING_RULE), '16.1 LETTERS_V2_RULES (generator + chat + Short reply) carries it')
  assert(/Spelling, grammar and punctuation are correct\. Never add a mistake on purpose\. No deliberate typos/.test(SRC), '16.1 HUMAN WRITING STYLE says it')
  assert(/MISSING QUESTIONS TO ANSWER:/.test(SRC) && /\$\{CORRECT_WRITING_RULE\}\n(?:\$\{SUB_FLOOR_RATE_RULE\}[^\n]*\n)?MISSING QUESTIONS TO ANSWER:/.test(SRC), '16.1 the standard-letter screening repair call carries it')
  assert(/screening answers for a short Upwork reply[^`]*\$\{CORRECT_WRITING_RULE\}/.test(SRC), '16.1 the Short reply screening repair call carries it')
  assert(/Spelling, grammar and punctuation are correct\. Never add a mistake on purpose \(no typos/.test(SRC), '16.1 the chat screening-answer instruction carries it')
  const sp = S.buildShortReplyPrompt({ title: 'Google Ads', postingText: 'Need help with Google Ads for our shop.', rule: 3 })
  assert(sp.system.split(V.CORRECT_WRITING_RULE).length >= 2, '16.1 the Short reply prompt carries it')
  // the rest of the human style guidance stays
  assert(/PLAIN WORDS, NO CORPORATE FILLER/.test(SRC) && /SENTENCE RHYTHM VARIATION/.test(SRC) && /MINIMAL DASHES/.test(SRC), '16.1 plain words, rhythm, dashes kept')

  // ═══ 16.1 deliberateTypo ═══════════════════════════════════════════════════════════════════
  const pats = (t) => V.findDeliberateTypos(t).map(h => `${h.pattern}:${h.token.toLowerCase()}`)
  for (const [t, want] of [
    ['There is alot of wasted spend in broad match.', 'alot:alot'],                               // 28229 proof
    ['Alot of it is brand traffic.', 'alot:alot'],
    ['I would fix the the tracking first.', 'doubledWord:the the'],
    ['You need to to check it.', 'doubledWord:to to'],
    ['It is A a small account.', 'doubledWord:a a'],
    ['There is some thing off in the feed.', 'someThing:some thing'],
    ['I do not see any thing wrong.', 'anyThing:any thing'],
    ['and thats the number every budget decision should rest on.', 'missingApostrophe:thats'],
  ]) assert(pats(t).includes(want), `16.1 deliberateTypo reads ${want}: "${t}"`)
  for (const t of [
    'A lot of the spend goes to brand. That that number is low is the point.',
    'They had had three agencies before.',
    'Any thing that moves the number is worth testing.',
    "Something is off, and anything else can wait. That's it.",
    'The theme and the menu.',
  ]) assert(!pats(t).length, `16.1 deliberateTypo silent: "${t}"`)
  for (const [chain, opts] of [['generator', { standard: true }], ['chat', {}], ['Short reply', {}]]) {
    assert(V.lettersV2Checks('There is alot to fix.\n\nArtem', { postingText: 'x', ...opts }).includes('deliberateTypo'), `16.1 deliberateTypo recorded on the ${chain} chain`)
    assert(!V.lettersV2Checks("There's a lot to fix.\n\nArtem", { postingText: 'x', ...opts }).includes('deliberateTypo'), `16.1 deliberateTypo silent on a clean letter (${chain})`)
  }
  // the three call sites pass the letter through lettersV2Checks (generator standard, Short reply, chat)
  assert(/lettersV2Checks\(text, \{ postingText: `\$\{job\?\.title \|\| ''\}\\n\$\{fullDescription\}`, standard: true/.test(SRC), '16.1 generator records lettersV2Checks')
  assert(/\.\.\.lettersV2Checks\(text, \{ postingText: titleDesc(?:, intentFallback: _jobIntentFallback\(job\))? \}\)/.test(SRC), '16.1 Short reply records lettersV2Checks')
  assert(/\.\.\.lettersV2Checks\(_t, \{ postingText: _chatPostingText(?:, intentFallback: _jobIntentFallback\(job\))? \}\)/.test(SRC), '16.1 chat records lettersV2Checks')
  // no post-processing step adds or removes a typo: a correct letter passes the real chains unchanged
  const CLEAN = "Your feed is where the budget leaks, and that's the first thing I'd check. Something in the search terms usually explains a lot of it, and with 12 years running Google Ads I've seen it often.\n\nYou get a prioritized list of fixes with the URLs.\n\nArtem"
  const ctx = { _postingAsksRate: false, _hMaxForRateCheck: NaN, _protectedProperNouns: [], jobIsRegulatedForStrip: false,
    _postingTitleDescLower: 'google ads specialist for our clothing store', job: { id: 1, title: 'Google Ads Specialist' },
    _digitBombCase: null, _postingOnlyLowerForStrips: 'google ads specialist for our clothing store', _requiredOpenerPhrase: null,
    _postingTitleDesc: 'Google Ads Specialist for our clothing store', _postingInstr: null, fullDescription: 'We need a Google Ads specialist for our clothing store.' }
  assert(H.runGenerator(CLEAN, ctx) === CLEAN, '16.1 generator chain leaves a correct letter unchanged')
  assert(H.runChat(CLEAN, { job: ctx.job, _chatJobContextLower: ctx._postingTitleDescLower, _chatRequiredOpener: null }) === CLEAN, '16.1 chat chain leaves it unchanged')
  assert(H.runShortReply(CLEAN, { job: ctx.job }) === CLEAN, '16.1 Short reply steps leave it unchanged')

  // ═══ 16.3 standard letters: headers and method ═════════════════════════════════════════════
  assert(/NO LABELLED SECTION HEADERS in a standard letter/.test(SRC), '16.3 prompt: no labelled section headers')
  assert(/answer them as numbered answers \("1\. ", "2\. "\), in the posting's order/.test(SRC), '16.3 prompt: requested items answered as numbered answers')
  assert(/A rate or fee is stated inside a normal sentence/.test(SRC), '16.3 prompt: a rate goes inside a sentence')
  assert(/NO METHOD WALKTHROUGH: no multi-step "first \/ then \/ next" process and no numbered plan, unless the posting asks how you would approach it; then at most 3 short sentences/.test(SRC), '16.3 prompt: no method walkthrough unless asked; then 3 short sentences')
  assert(!/use a short label per answer taken from the client's/.test(SRC), '16.3 HOUSE STYLE (c) no longer asks for labelled answers')
  assert(!/name the\s+window and the first three things you will look at/.test(SRC), '16.3 HOUSE STYLE (f) no longer asks for "the first three things"')
  assert(!/describe the week-by-week build approach/.test(SRC), '16.3 the launch offer no longer asks for a week-by-week walkthrough')
  // kept: the control's opening shape, the 180-260 target and cap 280, one offer, one receive line
  // Task 23.10 (owner, 2026-12-21): the first sentence is the first check, never the brief restated
  assert(/OPEN WITH THE FIRST CHECK OR ACTION ON THIS CLIENT'S SITE, ACCOUNT OR\s+BUSINESS, THEN A DIFFERENTIAL DIAGNOSIS/.test(SRC), '16.3 / 23.10 the Standard opening shape: the first check, then the diagnosis')
  assert(/150-220 words is an AIM, not a cutter/.test(SRC) && V.STANDARD_MAX_WORDS === 220, '16.3 length rule kept (Task 21.1: 150-220 is an aim; the record-only check fires over 220)')
  assert(/ONE OFFER, STATED ONCE/.test(V.LETTERS_V2_RULES) && /ONE receive line in the whole letter/.test(V.LETTERS_V2_RULES), '16.3 one offer, one receive line kept')

  const H16 = (t, p = '') => V.standardLetterHeaders(t, p)
  const PROOF = "I can audit your account.\n\nMy usual eCom structure:\nBrand, generic and Shopping split.\n\nRate: $300 fixed, 1 working day.\n\nWhat I did and how it was measured:\nSkin Reboot (attached as PDF): 17.51 ROAS.\n\nFirst three things I'd investigate:\nfeed, tracking, bids.\n\nOngoing management fee:\n$700 then $600/month.\n\nArtem"
  const got = H16(PROOF)
  for (const h of ['My usual eCom structure:', 'Rate:', 'First three things I\'d investigate:', 'Ongoing management fee:'])
    assert(got.includes(h), `16.3 standardLetterHasHeader reads "${h}"`)
  assert(V.lettersV2Checks(PROOF, { postingText: 'Need a Google Ads expert.', standard: true }).includes('standardLetterHasHeader'), '16.3 the code is recorded on the generator path')
  assert(!V.lettersV2Checks(PROOF, { postingText: 'Need a Google Ads expert.' }).includes('standardLetterHasHeader'), '16.3 not on the chat / Short reply paths (standard letters only)')
  for (const [t, p, why] of [
    ['I can audit it.\n\n1. Rate: $300 fixed.\n\n2) Timeline:\n1 working day.\n\nArtem', '', 'numbered screening answers'],
    ['I can audit it.\n\nTwo results from similar stores:\n\nSkin Reboot (attached as PDF): 17.51 ROAS on PMax.\n\nGKit (attached as PDF): a store build.\n\nArtem', '', 'the case-study lead-in and case entries'],
    ['I can audit it.\n\nExamples of account turnarounds:\nNectar Flowers cut cost per conversion by 72%.\n\nArtem', 'Please include: examples of account turnarounds, your rate.', "the posting's own requested item"],
    ['I can audit it.\n\nRate: $300.\n\nArtem', 'Please include:\n- Rate:\n- Timeline', 'a one-word label the posting writes as a label'],
    ['I can audit it. Here is the one thing I check: the feed.\n\nArtem', '', 'a sentence with a colon inside'],
    ['PIPTO\nPhrase: PIPTO. I can audit it.\n\nArtem', '', 'the read-check lead'],
  ]) assert(!H16(t, p).length, `16.3 standardLetterHasHeader silent on ${why}`)
  // "rate" inside other words / an ordinary ask is not the posting writing "Rate" as an item
  assert(H16('I can audit it.\n\nRate:\n$300.\n\nArtem', 'We need to separate campaigns. What is your hourly rate?').length === 1, '16.3 "Rate:" still fires when the posting only asks "what is your hourly rate?"')

  // ═══ 16.4 Short reply ══════════════════════════════════════════════════════════════════════
  const p2 = S.buildShortReplyPrompt({ title: 'Take over our Google Ads', postingText: 'Our current agency is not delivering. Take over our Google Ads account.', rule: 2, observation: 'Your brand terms eat most of the budget.' })
  assert(!/then what Artem would do FIRST/.test(p2.system), '16.4 the Order line no longer adds "what Artem would do FIRST" after the opening')
  assert(/NO METHOD SENTENCE \(Task 16\.4\)/.test(p2.system) && /Next, I'd go through search terms, location targeting, bidding and ad copy/.test(p2.system), '16.4 prompt forbids the "Next, I\'d ..." method sentence (every rule)')
  for (const r of [1, 2, 3]) {
    const pr = S.buildShortReplyPrompt({ title: 'Google Ads', postingText: 'What is your monthly fee? Our current agency is leaving.', rule: r })
    assert(/NO METHOD SENTENCE/.test(pr.system), `16.4 rule ${r} prompt carries the no-method rule`)
  }
  // rule 1: account history only with an existing account
  const beauty = 'We are a new beauty studio in Toronto and want to start Google Ads. What is your monthly fee? Budget CAD 1,000.'
  assert(!S.postingHasExistingAccount(beauty), '16.4 a new beauty studio (28034-like) has no existing account')
  assert(/write nothing about keeping their account history/.test(S.buildShortReplyPrompt({ title: 'Google Ads for a beauty studio', postingText: beauty, rule: 1 }).system), '16.4 rule 1 without an existing account: the prompt says to write nothing about account history')
  for (const t of [
    'Our Google Ads account has been running for two years. What is your monthly fee?',
    'We have existing campaigns that need optimization. What is your rate?',
    'We are currently running Search and PMax. How much do you charge?',
    'Looking for someone to take over our PPC. What is your fee?',
  ]) {
    assert(S.postingHasExistingAccount(t), `16.4 existing account read: "${t.slice(0, 50)}"`)
    assert(!/write nothing about keeping their account history/.test(S.buildShortReplyPrompt({ title: 'PPC', postingText: t, rule: 1 }).system), `16.4 rule 1 with an existing account: no history ban ("${t.slice(0, 30)}...")`)
  }
  // record-only checks
  const R2 = "Your brand terms are eating most of the budget, which hides how the generic campaigns really do.\n\nI'd keep your converting campaigns and check the brand / generic split first.\n\nNext, I'd go through search terms, location targeting, bidding and ad copy.\n\nYou get a prioritized list of fixes within 1 working day.\n\nWhich campaign brings most of your leads today?\n\nArtem"
  assert(S.shortReplyChecks(R2, { postingText: 'Our current agency is leaving. Take over our account.', rule: 2 }).includes('shortReplyMethodSentence'), '16.4 shortReplyMethodSentence reads "Next, I\'d go through ..." (28223)')
  assert(!S.shortReplyChecks(R2.replace(/\n\nNext, I'd go through[^\n]*/, ''), { postingText: 'Our current agency is leaving.', rule: 2 }).includes('shortReplyMethodSentence'), '16.4 shortReplyMethodSentence silent without it')
  const R1 = "A beauty studio in Toronto lives on map-pack and near-me searches.\n\nManagement is $700 USD for the first month, then $600 USD per month, and I'd keep your account history intact.\n\nYou get a weekly report.\n\nWhich services book best?\n\nArtem"
  assert(S.shortReplyChecks(R1, { postingText: beauty, rule: 1 }).includes('shortReplyHistoryWithoutAccount'), '16.4 shortReplyHistoryWithoutAccount fires on 28034-like text')
  assert(!S.shortReplyChecks(R1, { postingText: 'Our Google Ads account has been running for two years. What is your fee?', rule: 1 }).includes('shortReplyHistoryWithoutAccount'), '16.4 silent when the posting names an existing account')

  console.log(bad ? `\n${bad} failed` : '\nall passed')
  process.exit(bad ? 1 : 0)
})()
