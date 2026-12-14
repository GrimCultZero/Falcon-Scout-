// Task 17 (2026-12-14): letters polish.
//   17.1 never an hourly figure below the floor: no "quote at the floor" + ceiling rewrite on a sub-floor posting,
//        a RATE BELOW THE FLOOR note in every path (generator, chat, Short reply, both screening repair calls),
//        record-only subFloorRateQuoted on all three chains
//   17.2 missingApostrophe / deliberateTypo read "its" before all / usually / hard / ... (KB data fix:
//        tools/fix_kb_letter_typos.py, tests in tests/test_fix_kb_letter_typos.py)
//   17.3 one case cited once, one intro line: prompt rule, no second lead-in inserted, record-only stackedCaseIntro
//   17.4 missingDeliverableLine reads "and get / and receive / you'll also get / plus"
//
// Run: node tests/letters-v2-polish.test.js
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
  const H = require('./jobDetailHarness.cjs').load()

  // ═══ 17.1 floors ════════════════════════════════════════════════════════════════════════════
  const P26601 = 'Google Ads Media Buyer for eCom\nWe run several ecommerce stores and need a media buyer. What is your hourly rate?'
  assert(V.rateFloorFor(P26601) === 30, '17.1 PPC / Google Ads floor is $30')
  assert(V.rateFloorFor('Shopify developer for our theme') === 40, '17.1 web development floor is $40')
  assert(V.postingRateBelowFloor(10, P26601), '17.1 a $6-10/hr PPC posting is below the floor')
  assert(!V.postingRateBelowFloor(30, P26601) && !V.postingRateBelowFloor(60, P26601), '17.1 $30 and $60 ceilings are not below the $30 floor')
  assert(V.postingRateBelowFloor(35, 'Shopify theme customization'), '17.1 a $35 Shopify posting is below the $40 web-dev floor')
  assert(!V.postingRateBelowFloor(0, P26601) && !V.postingRateBelowFloor(null, P26601), '17.1 no posted rate (fixed price) is not "below the floor"')
  const note = V.subFloorRateNote(10, P26601)
  assert(/do NOT state any hourly figure/.test(note) && /not \$10\/hr, not \$30\/hr/.test(note) && /fixed-price deliverable/.test(note) && /Never "match"/.test(note), '17.1 the sub-floor note: no hourly at all, the fixed-price deliverable, never match')
  assert(V.subFloorRateNote(45, P26601) === '', '17.1 no note when the ceiling is above the floor')
  assert(V.LETTERS_V2_RULES.includes(V.SUB_FLOOR_RATE_RULE), '17.1 LETTERS_V2_RULES (generator + chat + Short reply) carries the floor rule')

  // ═══ 17.1 every path ════════════════════════════════════════════════════════════════════════
  assert(!/Quote at the floor or as a fixed project price/.test(SRC), '17.1 the generator no longer says "Quote at the floor" on a sub-floor ceiling')
  assert(/_rateAnchorNote = subFloorRateNote\(_hMax,/.test(SRC), '17.1 the generator RATE ANCHOR uses the sub-floor note')
  assert(/If the client's range is below his floor, write NO hourly figure at all/.test(SRC), '17.1 RATE WORDING: no hourly figure below the floor, numbered answers too')
  assert(!/near the floor or the client is clearly budget-tier/.test(SRC) && /the concrete figure is the fixed-price deliverable, never an hourly/.test(SRC), '17.1 RATE DISCLOSURE no longer sends a budget-tier client to $30-40/hr')
  assert(/_subFloor = subFloorRateNote\(job\?\.hourly_rate_max/.test(SRC), '17.1 the chat edit path adds the sub-floor note')
  assert(/\$\{CORRECT_WRITING_RULE\}\n\$\{SUB_FLOOR_RATE_RULE\}/.test(SRC), '17.1 the standard screening repair call carries the floor rule + note')
  assert(/screening answers for a short Upwork reply[^`]*\$\{SUB_FLOOR_RATE_RULE\}/.test(SRC), '17.1 the Short reply screening repair call carries the floor rule + note')
  assert(/buildShortReplyPrompt\(\{[^)]*hourlyMax: job\.hourly_rate_max/.test(SRC), '17.1 the Short reply call passes the posted ceiling')
  const sp = S.buildShortReplyPrompt({ title: 'Google Ads Media Buyer for eCom', postingText: P26601, rule: 1, hourlyMax: 10 })
  assert(sp.system.includes('RATE BELOW THE FLOOR'), '17.1 Short reply prompt: the sub-floor note on a $10 ceiling')
  assert(!S.buildShortReplyPrompt({ title: 'Google Ads', postingText: P26601, rule: 1, hourlyMax: 50 }).system.includes('RATE BELOW THE FLOOR'), '17.1 Short reply prompt: no note on a $50 ceiling')
  assert(/_hMaxForRateCheck >= _genFloor/.test(SRC), '17.1 wrongHourlyRateAboveCeiling does not fire under the floor (subFloorRateQuoted does)')

  // the cause: _forceFixQuotedHourlyRate lowered "$30/hr" to the $10 ceiling
  const ctx = { _postingAsksRate: true, _hMaxForRateCheck: 10, _genFloor: 30, _protectedProperNouns: [], jobIsRegulatedForStrip: false,
    _postingTitleDescLower: P26601.toLowerCase(), job: { id: 26601, title: 'Google Ads Media Buyer for eCom' },
    _digitBombCase: null, _postingOnlyLowerForStrips: P26601.toLowerCase(), _requiredOpenerPhrase: null,
    _postingTitleDesc: P26601, _postingInstr: null, fullDescription: P26601 }
  const L30 = 'I can take on your stores and keep CPA in line.\n\n3. My rate is $30/hr.\n\nArtem'
  const g30 = H.runGenerator(L30, ctx)
  assert(!/\$10\/hr/.test(g30), `17.1 generator chain: "$30/hr" is never lowered to the $10 ceiling (got ${JSON.stringify(g30)})`)
  const g80 = H.runGenerator('I can take on your account.\n\nMy rate is $80/hr.\n\nArtem', { ...ctx, _hMaxForRateCheck: 50 })
  assert(/My rate is \$50\/hr/.test(g80), '17.1 above the floor the ceiling rewrite still works ($80 -> $50 on a $50 ceiling)')
  const fixed = 'I can take on your stores and keep CPA in line.\n\n3. The audit is $300 fixed, delivered within 1 working day.\n\nArtem'
  const gFixed = H.runGenerator(fixed, ctx)
  assert(/\$300 fixed/.test(gFixed) && !V.findSubFloorRateQuotes(gFixed, 30).length && !/\/hr|per hour/.test(gFixed), '17.1 generator chain keeps the fixed price and adds no hourly figure')

  // ═══ 17.1 subFloorRateQuoted (record-only) ══════════════════════════════════════════════════
  for (const [t, want] of [
    ['3. My rate is $10/hr.', ['$10/hr']],                                    // 26601 proof
    ['I can work at $6-10/hr for the trial.', ['$6-10/hr']],
    ['My rate is $25 per hour.', ['$25 per hour']],
    ['That works out to $20 an hour.', ['$20 an hour']],
    ['I charge 15 USD/hr.', ['15 USD/hr']],
  ]) assert(JSON.stringify(V.findSubFloorRateQuotes(t, 30)) === JSON.stringify(want), `17.1 subFloorRateQuoted reads ${JSON.stringify(want)}: "${t}"`)
  for (const t of [
    'My rate is $30/hr.', 'My rate is $45/hr.', '$300 fixed for the audit, 1 working day.',
    '$700 for the first month including setup, then $600/month.', 'Revenue grew 350% at $2 CPC.',
  ]) assert(!V.findSubFloorRateQuotes(t, 30).length, `17.1 subFloorRateQuoted silent: "${t}"`)
  assert(V.findSubFloorRateQuotes('My rate is $35/hr.', 40).length === 1, '17.1 $35/hr is below the $40 web-dev floor')
  assert(V.lettersV2Checks('Hi.\n\n3. My rate is $10/hr.\n\nArtem', { postingText: P26601 }).includes('subFloorRateQuoted'), '17.1 lettersV2Checks (all three chains) records subFloorRateQuoted')
  assert(!V.lettersV2Checks('Hi.\n\n3. The audit is $300 fixed.\n\nArtem', { postingText: P26601 }).includes('subFloorRateQuoted'), '17.1 lettersV2Checks silent on a fixed price')

  // ═══ 17.2 "its" that means "it's" ════════════════════════════════════════════════════════════
  for (const t of ['Its usually cheaper to split by segment.', 'so its hard to tell which channel pays', 'Its all written up as a document.',
    'and its more in the first month', 'Its one person doing the work.', 'its that review that decides', 'its still worth a look',
    'its worth checking first', 'its likely the feed', 'its why I check tracking first']) {
    assert(V.findMissingApostrophes(t).map(x => x.toLowerCase()).includes('its'), `17.2 missingApostrophe reads "its": "${t}"`)
    assert(V.lettersV2Checks(t).includes('deliberateTypo'), `17.2 deliberateTypo fires: "${t}"`)
  }
  for (const t of ['The account and its budget.', 'its feed is thin', 'Google Ads at its best.', 'on its own, it works', 'its campaigns and its conversions',
    "It's usually cheaper."]) assert(!V.findMissingApostrophes(t).length, `17.2 not flagged: "${t}"`)

  // ═══ 17.3 one case cited once, one intro line ════════════════════════════════════════════════
  assert(/EACH CASE AT MOST ONCE in the whole letter, numbered answers included/.test(V.LETTERS_V2_RULES), '17.3 the prompt rule: each case at most once')
  assert(/At most ONE lead-in sentence before the case\(s\)/.test(V.LETTERS_V2_RULES), '17.3 the prompt rule: at most one lead-in')
  for (const s of ['These are my two closest ecommerce examples.', 'A couple of relevant wins:', '1. These are my two closest ecommerce examples.',
    'Here are some relevant results:', 'Two similar cases:']) assert(V.isCaseIntroSentence(s), `17.3 intro sentence: "${s}"`)
  for (const s of ['Skin Reboot (attached as PDF), US skincare store.', 'Revenue grew 350%.', 'I check purchase tracking first.',
    'I can audit your account within 1 working day and send you a prioritized list of fixes with the evidence for each.'])
    assert(!V.isCaseIntroSentence(s), `17.3 not an intro: "${s}"`)
  const L27555 = `I can audit Paradise Canvas Prints and find why the clicks brought no add-to-carts.

1. These are my two closest ecommerce examples.

A couple of relevant wins:

Skin Reboot (attached as PDF), US skincare store, September 2024 to October 2025. Revenue grew 693.8%.

Nectar Flowers (attached in profile highlights), Ottawa florist. Cost per conversion fell 72%.

Artem`
  assert(V.stackedCaseIntro(L27555).length === 1, '17.3 stackedCaseIntro reads the 27555 shape')
  assert(V.lettersV2Checks(L27555).includes('stackedCaseIntro'), '17.3 lettersV2Checks records stackedCaseIntro')
  const ONE = L27555.replace('A couple of relevant wins:\n\n', '')
  assert(!V.stackedCaseIntro(ONE).length, '17.3 one intro: silent')
  // the cause: the generator inserted "A couple of relevant wins:" under the model's own intro sentence
  const ctx2 = { ...ctx, _postingAsksRate: false, _hMaxForRateCheck: NaN, job: { id: 27555, title: 'Google Ads Specialist for Shopify' },
    _postingTitleDescLower: 'google ads specialist for shopify', _postingOnlyLowerForStrips: 'google ads specialist for shopify',
    _postingTitleDesc: 'Google Ads Specialist for Shopify', fullDescription: 'Google Ads Specialist for Shopify' }
  let stacked = 0
  for (let i = 0; i < 12; i++) if (V.stackedCaseIntro(H.runGenerator(ONE, ctx2)).length) stacked++   // the lead-in pick is random
  assert(stacked === 0, `17.3 generator chain adds no second intro under "These are my two closest ecommerce examples." (${stacked}/12 runs stacked)`)
  const noIntro = ONE.replace('1. These are my two closest ecommerce examples.\n\n', '')
  const gNo = H.runGenerator(noIntro, ctx2)
  assert(V.isCaseIntroSentence((gNo.split(/\n{2,}/).find((p, i, a) => /^Skin Reboot/.test(a[i + 1] || '')) || '').trim()), '17.3 with no intro at all, the generator still adds its one lead-in')

  // ═══ 17.4 missingDeliverableLine reads "and get" ═════════════════════════════════════════════
  for (const t of [
    'You keep your account history, campaign learning and working campaigns, with no rebuild, and get weekly and detailed monthly Looker Studio reports.', // 28034
    'I run the account and you receive a weekly report in Looker Studio.',
    "You'll also get a detailed monthly report in Looker Studio.",
    'Full setup within 5 working days, plus a weekly report and a detailed monthly report in Looker Studio.',
    'I fix the tracking and receive nothing in return.'.replace('receive nothing in return', 'and receive a prioritized list of fixes'),
  ]) assert(!V.missingDeliverableLine(t), `17.4 deliverable line read: "${t}"`)
  for (const t of ['I can take on your account and keep CPA in line.', 'Plus I have 12 years in Google Ads.', 'You keep your history and get results.'])
    assert(V.missingDeliverableLine(t), `17.4 still missing (no deliverable noun): "${t}"`)

  console.log(bad ? `\n${bad} FAILED` : '\nall passed')
  process.exit(bad ? 1 : 0)
})().catch(e => { console.log('FAIL  the suite threw'); console.error(e); process.exit(1) })
