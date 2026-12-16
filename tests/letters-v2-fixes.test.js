// Task 15 (2026-12-10): follow-ups to Letters v2 (Task 14).
//   15.1 owner decisions: AI-wording read-checks are written (jobs 27300, 26383), "USD" next to a fee on a posting in
//        another currency, the weekly + monthly Looker Studio report for ongoing management (KB #938)
//   15.2 missing apostrophes: the cause was the generator prompt ("occasional missing apostrophe" in HUMAN WRITING
//        STYLE); contractions pass the REAL post-processing chains unchanged; missingApostrophe is record-only
//   15.3 Short reply openers: the observation first, the answer / keep-and-check second; template-opener check
//   15.4 standard letters: 180-260 words (screening answers excluded), one offer stated once
//
// Run: node tests/letters-v2-fixes.test.js
const fs = require('fs')
const path = require('path')
const { pathToFileURL } = require('url')

let bad = 0
const assert = (ok, msg) => { if (!ok) bad++; console.log(`${ok ? 'PASS' : 'FAIL'}  ${msg}`) }
const SRC = fs.readFileSync(path.join(__dirname, '..', 'frontend', 'src', 'components', 'JobDetail.jsx'), 'utf8').replace(/\r\n/g, '\n')
const lib = (f) => import(pathToFileURL(path.join(__dirname, '..', 'frontend', 'src', 'lib', f)).href)

;(async () => {
  const V = await lib('lettersV2.js')
  const S = await lib('shortReply.js')
  const G = await lib('letterGuards.js')
  const H = require('./jobDetailHarness.cjs').load()

  // ═══ 15.2 missing apostrophes ═══════════════════════════════════════════════════════════════
  // the cause: the prompt asked for it
  assert(!/occasional missing apostrophe/.test(SRC) && !/"thats" instead of "that's"/.test(SRC), '15.2 cause removed: the prompt no longer asks for an "occasional missing apostrophe"')
  // Task 16.1 replaced the 15.2 wording with a stricter one: no deliberate mistakes of any kind
  assert(/every contraction keeps its apostrophe/.test(SRC), '15.2: the HUMAN WRITING STYLE block says every contraction keeps its apostrophe')
  assert(/never a dropped apostrophe/.test(SRC), '15.2: the chat answer instruction says it too')

  const CONTRACTIONS = [
    "Your feed is where the budget leaks, and that's the first thing I'd check. There's usually a tracking gap behind it too.",
    "What's working today is the brand campaign, and you'll see that in the search terms. I have 12 years running Google Ads, so it's a pattern I know.",
    "You get a prioritized list of fixes with the URLs, and I make the account changes myself.",
  ]
  const ctx = { _postingAsksRate: false, _hMaxForRateCheck: NaN, _protectedProperNouns: [], jobIsRegulatedForStrip: false,
    _postingTitleDescLower: 'google ads specialist for our clothing store', job: { id: 1, title: 'Google Ads Specialist' },
    _digitBombCase: null, _postingOnlyLowerForStrips: 'google ads specialist for our clothing store', _requiredOpenerPhrase: null,
    _postingTitleDesc: 'Google Ads Specialist for our clothing store', _postingInstr: null, fullDescription: 'We need a Google Ads specialist for our clothing store.' }
  for (const [label, q] of [['straight', "'"], ['curly', '’']]) {
    const L = CONTRACTIONS.map(p => p.replace(/'/g, q)).join('\n\n') + '\n\nArtem'
    const g = H.runGenerator(L, ctx)
    assert(g === L, `15.2 generator chain: a letter with there's / what's / that's / you'll / I'd (${label}) passes unchanged${g === L ? '' : `\n      got: ${JSON.stringify(g)}`}`)
    const c = H.runChat(L, { job: ctx.job, _chatJobContextLower: ctx._postingTitleDescLower, _chatRequiredOpener: null })
    assert(c === L, `15.2 chat chain: the same letter (${label}) passes unchanged${c === L ? '' : `\n      got: ${JSON.stringify(c)}`}`)
    const s = H.runShortReply(L, { job: ctx.job })
    assert(s === L, `15.2 Short reply steps: the same letter (${label}) passes unchanged${s === L ? '' : `\n      got: ${JSON.stringify(s)}`}`)
    assert(!V.findMissingApostrophes(L).length, `15.2 missingApostrophe silent on the correct letter (${label})`)
  }
  // the check, both directions, on the real proof-letter sentences
  for (const [t, want] of [
    ["If the data is wrong theres no way to tell which change actually moved it.", 'theres'],   // 26601
    ["You get a plain-English written summary of whats working and whats broken.", 'whats'],    // 27555
    ["each sale in Google Ads matches a real order in your store, thats the number every budget decision should rest on.", 'thats'], // 28257
    ["logging whether youre named and linked.", 'youre'],
    ["and its the first thing I verify on any local lead account.", 'its'],
    ["so the problem doesnt keep coming back.", 'doesnt'],
  ]) assert(V.findMissingApostrophes(t).includes(want), `15.2 missingApostrophe reads "${want}"`)
  for (const t of ["Its conversion data is thin.", "The account and its campaigns.", "caller id and the GA4 ID", "IM channels", "I won't, can't, don't, isn't, it's.", "ill-advised"])
    assert(!V.findMissingApostrophes(t).length, `15.2 missingApostrophe silent: "${t}"`)
  assert(V.lettersV2Checks("Thats the fix. You get a prioritized list of fixes.").includes('missingApostrophe'), '15.2 lettersV2Checks records missingApostrophe (generator, chat and Short reply share it)')

  // ═══ 15.1 owner decisions ═══════════════════════════════════════════════════════════════════
  // AI-wording read-checks are the client's code word (jobs 27300, 26383)
  const P27300 = 'Please don\'t use AI to write your entire response, start your proposal with "i\'m not ai" so we know you\'ve read the brief.'
  const P26383 = 'What to include:\n1. Your experience with tourism businesses\n4. Start your proposal withimnotbot'
  for (const [job, posting, phrase] of [[27300, P27300, "i'm not ai"], [26383, P26383, 'imnotbot']]) {
    const instr = V.classifyPostingInstructions(posting)
    const rc = instr.readChecks.find(r => r.kind === 'phrase')
    assert(rc && rc.phrase === phrase && rc.aiWording && !instr.aiTraps.length, `15.1 job ${job}: "${phrase}" is a read-check for every applicant (aiWording kept as a label)`)
    assert(V.requiredStartPhrase(instr, G.postingRequiredOpener(posting)) === phrase, `15.1 job ${job}: requiredStartPhrase is "${phrase}" (the opener strips protect it)`)
    const note = V.postingInstructionsNote(instr)
    assert(note.includes(`"${phrase}"`) && /write it exactly/.test(note) && /Do NOT explain it/.test(note), `15.1 job ${job}: the prompt note asks for the exact phrase and nothing about AI around it`)
    const a = V.applyPostingInstructions('Tracking first. You get a prioritized fix list.\n\nArtem', instr, { postingText: posting })
    assert(a.text.startsWith(`${phrase}\n\nTracking first.`) && a.inserted[0] === phrase && !a.needsOwner.length, `15.1 job ${job}: A.3 inserts "${phrase}" at the top; no owner note`)
    assert(!V.lettersV2Checks(a.text, { postingText: posting }).includes('mentionsAiOrHuman'), `15.1 job ${job}: mentionsAiOrHuman silent on the client's exact phrase`)
    assert(V.lettersV2Checks(`${a.text.replace('\n\nArtem', '')} I'm a real person, not a bot.\n\nArtem`, { postingText: posting }).includes('mentionsAiOrHuman'), `15.1 job ${job}: …but fires on anything we add about being human`)
  }
  assert(V.lettersV2Checks("i'm not ai\n\nTracking first. You get a prioritized fix list.", { postingText: 'We need Google Ads help.' }).includes('mentionsAiOrHuman'), '15.1: with no such request in the posting, the same phrase still fires mentionsAiOrHuman')
  assert(!/n\.why === 'ai-wording'/.test(SRC), '15.1: the preview box no longer asks the owner about AI-wording read-checks')

  // USD next to a fee on a posting in another currency
  for (const [p, cur] of [['Monthly budget: 2,000 CAD', 'CAD'], ['Budget £500 per month', '£'], ['We spend about €3k/month', '€'], ['Budget: A$1,500', 'A$'], ['Budget 5000 AED', 'AED']])
    assert(V.postingForeignCurrency(p) === cur, `15.1 currency: "${p}" -> ${cur}`)
  for (const p of ['Budget: $2,000/month', 'Hourly $30-50', 'We are a Canadian company.'])
    assert(V.postingForeignCurrency(p) === null, `15.1 currency: "${p}" is USD / no currency -> null`)
  assert(/write "USD" right next to the figure/.test(V.usdCurrencyNote('Budget 2000 CAD')) && V.usdCurrencyNote('Budget $2000') === '', '15.1 usdCurrencyNote only on a foreign-currency posting')
  assert(V.priceWithoutUsd('The audit is $300, then $700 for the first month.', 'Budget 2000 CAD').join() === '$300,$700', '15.1 priceWithoutUsd lists fees without USD')
  assert(!V.priceWithoutUsd('The audit is $300 USD, then $700 USD for the first month and US$600 after.', 'Budget 2000 CAD').length, '15.1 priceWithoutUsd silent with USD next to each fee')
  assert(!V.priceWithoutUsd('The audit is $300.', 'Budget $2000').length, '15.1 priceWithoutUsd silent on a USD posting')
  assert(/usdCurrencyNote\(`\$\{job\.title \|\| ''\}\\n\$\{fullDescription\}`\)/.test(SRC) && /const _usd = usdCurrencyNote\(/.test(SRC), '15.1 the USD note reaches the generator and the chat path')
  assert(/usdCurrencyNote\(postingText\)/.test(fs.readFileSync(path.join(__dirname, '..', 'frontend', 'src', 'lib', 'shortReply.js'), 'utf8')), '15.1 …and the Short reply prompt')
  assert(/CURRENCY: this posting states money in CAD/.test(S.buildShortReplyPrompt({ title: 't', postingText: 'What is your fee? Budget 2000 CAD', rule: 1 }).system), '15.1 Short reply prompt carries the CAD note')

  // reporting: facts block + rule C + the logistics guard
  assert(/• REPORTING: \$\{ARTEM_REPORTING_FACT\}/.test(SRC) && /weekly report and a detailed monthly report in Looker Studio/.test(SRC), '15.1 ARTEM\'S BUSINESS FACTS carries the weekly + detailed monthly Looker Studio report')
  assert(/never with a one-off audit/.test(SRC.match(/const ARTEM_REPORTING_FACT = '[^\n]*/)[0]), '15.1 the facts line limits it to ongoing management')
  assert(/For ONGOING MANAGEMENT only/.test(V.LETTERS_V2_RULES) && /no daily report, no change log, no separate dashboard access/.test(V.LETTERS_V2_RULES), '15.1 rule C allows it for ongoing management only, nothing else invented')
  const rep = 'After setup you get a weekly report and a detailed monthly report in Looker Studio covering spend, leads and CPL.'
  assert(!G.findUnsolicitedLogistics(rep, { postingText: 'Google Ads management for our clinic.' }).length, '15.1 the on-record Looker Studio report line is not "volunteered logistics"')
  assert(G.findUnsolicitedLogistics('You get a structured weekly report covering spend and leads.', { postingText: 'Google Ads management for our clinic.' }).length === 1, '15.1 …another unasked reporting cadence still is')

  // ═══ 15.3 Short reply openers ═════════════════════════════════════════════════════════════════
  const R1 = S.buildShortReplyPrompt({ title: 'Google Ads', postingText: 'What is your monthly fee?', rule: 1, observation: 'Broad match outside Port Moody eats the budget.' }).system
  assert(/SENTENCE 1 = ARTEM'S OWN OBSERVATION[^\n]*Port Moody/.test(R1) && /SENTENCE 2 = the direct answer/.test(R1), '15.3 rule 1: sentence 1 the observation, sentence 2 the answer with figures')
  assert(/Do NOT open with your fee \("My management fee is…", "My fee is…"\)/.test(R1), '15.3 rule 1: never open with the fee')
  const R1pf = S.buildShortReplyPrompt({ title: 'Google Ads', postingText: 'Start your proposal with your monthly fee. What is included?', rule: 1, observation: 'x y z.' }).system
  assert(/the posting says to START with the price\): SENTENCE 1 = the direct answer/.test(R1pf) && /SENTENCE 2 = ARTEM'S OWN OBSERVATION/.test(R1pf), '15.3 exception: "start your proposal with your fee" -> the price first, then the observation')
  for (const p of ['Start your proposal with your hourly rate.', 'Please begin your application by stating your fixed price', 'Lead with your monthly fee'])
    assert(S.postingWantsPriceFirst(p), `15.3 price-first: "${p}"`)
  for (const p of ['Start your proposal with the word "BUILD".', 'What is your rate?', 'Begin your proposal with a short summary of your experience.'])
    assert(!S.postingWantsPriceFirst(p), `15.3 not price-first: "${p}"`)
  const R2 = S.buildShortReplyPrompt({ title: 'Takeover', postingText: 'Our previous agency ran the account.', rule: 2 }).system
  assert(/OPENING \(rule 2[^\n]*SENTENCE 1 = ONE specific observation/.test(R2) && /SENTENCE 2 = ONE sentence on what Artem KEEPS/.test(R2) && /Do NOT use the stock wording "I'd keep your account history"/.test(R2), '15.3 rule 2: observation first, keep + check first second, no stock wording')
  assert(/If the posting requires a phrase or code word first[^\n]*it comes first, then sentence 1/.test(R2), '15.3 a required read-check phrase still comes first')
  const body = (first) => `${first} Then I would check the search terms.\n\nYou get a prioritized fix list. Which campaign spends most?\n\nArtem`
  for (const t of ['My management fee is $700 for the first month.', 'My fee is $300 for the audit.', "I'd keep your account history and the campaigns that convert.", 'I would keep the account history intact.', '“My management fee is $700.”'])
    assert(S.shortReplyChecks(body(t), { rule: 2 }).includes('shortReplyTemplateOpener'), `15.3 shortReplyTemplateOpener fires: "${t}"`)
  assert(S.shortReplyChecks(`PRICE ALERT\n${body('My management fee is $700.')}`, { rule: 1 }).includes('shortReplyTemplateOpener'), '15.3 …also behind a code-word line')
  for (const t of ['Broad match outside Port Moody usually eats the budget.', 'Your fee question first: $700 for the first month.', "Keeping your Shopping history matters here because PMax learned from it."])
    assert(!S.shortReplyChecks(body(t), { rule: 2 }).includes('shortReplyTemplateOpener'), `15.3 shortReplyTemplateOpener silent: "${t}"`)
  const r1 = (a, b) => `${a} ${b}\n\nYou get a prioritized fix list. Which campaign spends most?\n\nArtem`
  assert(!S.shortReplyChecks(r1('Broad match outside Port Moody eats the budget.', 'Management is $700 for the first month, then $600.'), { rule: 1 }).includes('shortReplyRule1NoFigureEarly'), '15.3 shortReplyRule1NoFigureEarly silent: the figure in sentence 2')
  assert(S.shortReplyChecks(r1('Broad match outside Port Moody eats the budget.', 'I would start with the search terms.'), { rule: 1 }).includes('shortReplyRule1NoFigureEarly'), '15.3 shortReplyRule1NoFigureEarly fires: no figure in the first two sentences')
  assert(!S.shortReplyChecks(`READY\n${r1('Broad match eats the budget.', 'The audit is $300 USD.')}`, { rule: 1 }).includes('shortReplyRule1NoFigureEarly'), '15.3 a code-word line is not counted as sentence 1')
  assert(!/shortReplyRule1NoFigureFirst/.test(fs.readFileSync(path.join(__dirname, '..', 'frontend', 'src', 'lib', 'shortReply.js'), 'utf8')), '15.3 the old check name is gone')

  // ═══ 15.4 standard letters ═══════════════════════════════════════════════════════════════════
  // Task 20.2 (owner, 2026-12-14) replaced 180-260 / 280 with 150-220 / 220
  assert(/150-220 words is an AIM, not a cutter/.test(SRC) && !/even if that means 300–500 words/.test(SRC), '15.4 / 21.1 prompt: 150-220 words is an aim, not a cutter; the old "300-500 words" licence is gone')
  assert(/Numbered screening \/ application answers have their own space/.test(SRC) && /answers to the client's OWN explicit questions/.test(SRC), '15.4 / 21.1 prompt: the answers to the posting\'s own asks are outside the aim')
  assert(/ONE receive line in the whole letter: it REPLACES/.test(V.LETTERS_V2_RULES) && /ONE OFFER, STATED ONCE/.test(V.LETTERS_V2_RULES), '15.4 rules: one receive line, one offer stated once')
  assert(/It is also the ONLY place the audit's turnaround and price appear/.test(SRC), '15.4 the RUNNING ACCOUNT note keeps price and turnaround in the closing offer')
  const w = (n) => Array.from({ length: n }, (_, i) => `word${i}`).join(' ')
  const screen = `${w(150)}.\n\n1. ${w(80)}.\n\n2. ${w(80)}.\n\n${w(60)}.\n\nArtem`
  assert(V.standardBodyWords(screen, { screeningAnswers: true }) === 210 && V.standardBodyWords(screen) === 372, '15.4 standardBodyWords: numbered answers are left out only when the posting has screening questions')
  assert(!V.standardLetterTooLong(screen, { screeningAnswers: true }) && V.standardLetterTooLong(screen), '15.4 standardLetterTooLong: 210 body words + answers -> silent; the same counted whole (372) -> fires')
  assert(V.standardLetterTooLong(`${w(221)}.\n\nArtem`) && !V.standardLetterTooLong(`${w(220)}.\n\nArtem`), '15.4 / 20.2 standardLetterTooLong: over 220 fires, 220 does not')
  assert(V.lettersV2Checks(`${w(300)}. You get a prioritized fix list.`, { standard: true }).includes('standardLetterTooLong') && !V.lettersV2Checks(`${w(300)}. You get a prioritized fix list.`).includes('standardLetterTooLong'), '15.4 standardLetterTooLong only on the standard path')
  assert(/standard: true, screeningAnswers: !!\(inlineScreening \|\| applicationChecklist\)/.test(SRC), '15.4 the generator passes standard + screeningAnswers')
  // job 27555's real letter, the two audit statements
  const L27555 = 'Audit price and turnaround: $300 fixed, 1 working day. The audit itself is 100% manual.\n\nOngoing management: $700 for the first month, including full setup within 5 working days, then $600/month. If you continue with me, the $300 audit fee is credited back.\n\nI can run a full audit of your Google Ads account within 1 working day, done entirely by hand.\n\nArtem'
  assert(V.offerStatedTwice(L27555).join() === '1 working day', `15.4 offerStatedTwice on job 27555: the audit turnaround twice (${V.offerStatedTwice(L27555).join()})`)
  const once = 'I can run a full audit of your Google Ads account within 1 working day, done entirely by hand, for $300. If you continue into management, the $300 is credited back.\n\nArtem'
  assert(!V.offerStatedTwice(once).length, '15.4 offerStatedTwice silent: one offer, and the credit-back sentence names the fee again')
  assert(V.offerStatedTwice('The SEO plan takes 2 working days. You get it in 2 working days.').join() === '2 working days', '15.4 offerStatedTwice: the SEO plan turnaround twice')
  // the manual-audit insert no longer duplicates "done entirely by hand"
  const manualRe = new Function(`return ${SRC.match(/const _MANUAL_AUDIT_CLAIM_RE = (\/.*\/i)\n/)[1]}`)()
  assert(manualRe.test('I can run a full audit of your Google Ads account within 1 working day, done entirely by hand.'), '15.4 job 27555: "…within 1 working day, done entirely by hand" counts as the manual claim (no second claim inserted)')
  assert(!manualRe.test('I can run a full audit of your Google Ads account within 1 working day.'), '15.4 …an audit offer with no manual claim still gets one')
  const withClaim = 'Audit: $300 fixed.\n\nI can run a full audit of your Google Ads account within 1 working day, done entirely by hand. I have 12 years running Google Ads.\n\nArtem'
  assert(!/100% manual|done entirely by hand — no automated|by hand — no automated/.test(H.runGenerator(withClaim, { ...ctx, _postingAsksRate: true })), '15.4 harness: the generator chain adds no second manual-audit claim to that letter')

  // Task 15 proof (generation 123, job 28034): the plural reporting line is a deliverable line
  assert(!V.missingDeliverableLine('Management is $700 USD for the first month.\n\nYou get weekly and detailed monthly Looker Studio reports showing spend and conversions.\n\nArtem'), 'missingDeliverableLine reads a plural deliverable ("reports")')
  assert(V.missingDeliverableLine('Management is $700 USD for the first month.\n\nDo clients mostly book online or by phone?\n\nArtem'), 'missingDeliverableLine still fires with no receive line')

  console.log(bad ? `\n${bad} FAILED` : '\nall passed')
  process.exit(bad ? 1 : 0)
})().catch(e => { console.error(e); console.log('FAIL  the suite threw'); process.exit(1) })
