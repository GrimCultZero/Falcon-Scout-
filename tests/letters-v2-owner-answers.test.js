// Task 21 (2026-12-16): owner answers.
//   21.1 the word count is an AIM, not a cutter; answers to the client's explicit asks do not count toward 220
//   21.2 retainers first; hourly only when asked; SEO $35/hr (was $30); web dev $40/hr, NO retainer, NO monthly figure
//   21.3 one case by default, two only when both are direct matches, never three; the proof is never cut
//   21.4 Casa Eleganza retired; ecommerce build proof order SMASH, GKit, Game-X only for a tech store
//   21.5 the lecture check is unchanged
// The letter texts are the Task 20 proof generations (Gen 130 = job 28097, Gen 131 = job 28898).
//
// Run: node tests/letters-v2-owner-answers.test.js
const fs = require('fs')
const os = require('os')
const path = require('path')
const { pathToFileURL } = require('url')

let bad = 0
const assert = (ok, msg) => { if (!ok) bad++; console.log(`${ok ? 'PASS' : 'FAIL'}  ${msg}`) }
const read = (...p) => fs.readFileSync(path.join(__dirname, '..', ...p), 'utf8').replace(/\r\n/g, '\n')
const LIB = path.join(__dirname, '..', 'frontend', 'src', 'lib')
const lib = (f) => import(pathToFileURL(path.join(LIB, f)).href)
const SRC = read('frontend', 'src', 'components', 'JobDetail.jsx')

// 28898: the winter-clothing store posting (build list shortened; section 8 verbatim)
const P28898 = `Looking for an Experienced E-commerce Website Developer – Winter Clothing Brand\nSummaryI'm planning to launch a new online winter clothing store and currently looking for a highly skilled and experienced website developer to build a complete, modern, and professional e-commerce platform.\n\nProduct pricing and sale-price displays.\n\nOrder history and tracking functionality.\n\nFast loading speed and optimized performance.\n\nCan recommend the most suitable platform (Shopify, WooCommerce, or custom development).\n\n8. What to Include in Your Proposal\n\nIf you're interested in this project, please provide:\n\nYour portfolio and previously completed e-commerce websites.\n\nEstimated total development cost.\n\nExpected project completion timeline.\n\nDetails of what's included in your development package.\n\nAvailable maintenance and post-launch support options.`
const P_PC = `Experienced E-commerce Website Developer – PC Components Store\nSummary I'm planning to launch a new online store. We sell PC components and gaming hardware and want a new online store built. Please send your portfolio and an estimated total development cost.`
const P_FURN = `Furniture store website\nSummary We are a furniture store and need a new online store. Please send your portfolio and an estimated total development cost.`

// Task 20, Gen 131 (28898): three cases, a monthly maintenance retainer from $800
const G131 = "A winter clothing store on Shopify, built by me from design to launch, is what I'd recommend for you. Variants by size and colour, stock tracking, discount codes, wishlists and abandoned cart recovery all work natively. You also manage products and orders yourself in the admin.\n\nI have 12 years in digital, building and ranking ecommerce stores on Shopify, WordPress and OpenCart.\n\nMy closest build is Casa Eleganza (attached in profile highlights), a custom Shopify 2.0 store for a premium US furniture retailer. It has multi-axis filtering and a \"Complete the Look\" bundler, and it delivered +41% conversion on filtered pages and +28% AOV. For fashion, I built SMASH, a streetwear store with a custom theme and a Lucky Box discount module, and GKit, a bilingual branded footwear store (both attached in profile highlights). Live Shopify stores: casaeleganza.com and paramusmegafurniture.com.\n\nI estimate about 90 hours at $40/hr, so about $3,600, covering the custom premium theme, product structure, checkout, payments, shipping, SEO and analytics. The timeline is about 5 weeks from approved design to launch. Post-launch support and maintenance is available as a monthly retainer from $800. You get a fast, premium store live with tracking working and a backend you run yourself.\n\nArtem"

// Task 20, Gen 130 (28097): the 319-word letter; the posting asks about ten explicit questions
const P28097 = "Local SEO Specialist for Ongoing Work, One Business Location\nSummaryI’m looking for an SEO specialist to handle an ongoing local SEO campaign for one existing business website and one Google Business Profile covering a single location.\n\nI’d like a comprehensive strategy tailored to the business, its services, competitors, and target market. The deliverables should remain consistent, while the keywords, content topics, and campaign priorities are individualized.\n\nThe proposed scope includes:\n1. Strategy and campaign roadmap.\n2. Website SEO audit, detailed onsite analysis report, and SEO cleanup.\n3. Ongoing onsite optimization and implementation of agreed technical fixes.\n4. Optimization of meta tags, page titles, image alt tags, and URLs.\n5. Analytics setup.\n6. Keyword targeting: up to 30 keywords.\n7. Content recommendations and optimization for four existing pages per month.\n8. Up to six new SEO-focused pages as a one-time allowance during the initial campaign, including writing, design/layout, and publishing. This allowance does not renew monthly. Additional new pages would be quoted and approved separately.\n9. Up to 80 backlink/citation placements per month on DA 30+ domains. Please explain the types of placements you provide and how you obtain them.\n10. Google Business Profile optimization, marketing, and full management. Please outline the specific tasks included.\n11. Social signal links. Please explain what these placements involve.\n12. Review Foundation Kit in Month 1. Please describe what you would include.\n13. Weekly reports in Excel format.\n14. A progress review call every two weeks.\n15. Priority campaign support and communication. Please confirm whether you can respond within 48 hours.\nPlease quote on the basis that you would handle the writing, page layout/design, publishing, and agreed technical implementation, rather than only providing recommendations. Please identify any technical or website-platform limitations and clearly state any exclusions.\n\nIn your proposal, please provide:\n- Your ongoing monthly price.\n- Any initial setup fee.\n- The one-time cost of the six new pages, stating whether it is separate or included in your quoted fee.\n- Your complete price per additional page, including writing, layout/design, and publishing.\n- If you work hourly, your hourly rate and estimated hours for the initial work versus a typical ongoing month.\n- Any additional software, placement, or third-party fees.\n- Any minimum commitment and your proposed timeline for the initial work.\n- A relevant work example and a sample report, with confidential information removed.\nPlease also let me know whether you would perform the work yourself or involve other team members, and whether you recommend changing anything in the proposed scope.\n\nI understand you may need to review the website before providing a firm quote, so an initial estimate or range is welcome.\n\nThank you!"
const G130 = "I'll run this local SEO campaign myself: one website and one Google Business Profile for a single location. Analytics goes in first, so the meta tag cleanup, the four existing pages a month, the six new pages and the 80 monthly backlink/citation placements can each be tied to results. I have 12 years in technical SEO.\n\nYour closest comparable is Golden State Trailers (attached in profile highlights), a US manufacturer where localized city landing pages and steady link building took organic traffic up 350%, with 72 city pages and 67 keywords in the Top 3.\n\nThe fee is $1,050 per month, all inclusive. It covers the technical audit, so there is no separate setup fee, and I'm not aware of any third-party or software costs on my side. The audit lists issues by priority, each with its business impact, the exact URLs affected and an implementation-ready fix, and I'm attaching a sample technical SEO audit so you can see the format and depth.\n\nI make the on-site changes myself. If your platform blocks any change, I'll flag it before I start on it.\n\nPlacements are local directory and industry citations plus links from relevant sites. Social signal links are profile and post links on the major social platforms that point back to your site and GBP. GBP management covers categories, services, descriptions, photos, posts, Q&A and review replies.\n\nThe Month 1 Review Foundation Kit is a review-request link and QR code, ready-to-send email and text templates, and reply templates for positive and negative reviews.\n\nReporting is a weekly report and a detailed monthly report in Looker Studio. In place of a biweekly call, you get everything in writing, so you have a record to re-read and share. I reply within 48 hours.\n\nVisible results usually take 60-90 days. I'd recommend no changes to your scope. Once I see which platform the site runs on, I'll confirm the details.\n\nArtem"

;(async () => {
  const V = await lib('lettersV2.js')
  const L = await lib('caseLedger.js')
  const M = await lib('digitBombMatch.js')
  const C = await lib('digitBombConfig.js')
  const A = await lib('analyseJob.js').catch(() => null)

  // groundingCheck.js imports './caseLedger' extensionless: scratch copy with a real file URL (the geo-result-fabricated technique)
  const gcSrc = fs.readFileSync(path.join(LIB, 'groundingCheck.js'), 'utf8')
    .replace("from './caseLedger'", `from '${pathToFileURL(path.join(LIB, 'caseLedger.js')).href}'`)
  const tmp = path.join(os.tmpdir(), `groundingCheck-t21-${process.pid}.mjs`)
  fs.writeFileSync(tmp, gcSrc)
  const { groundingCheck } = await import(pathToFileURL(tmp).href)
  fs.unlinkSync(tmp)

  // ── 21.1 word count: an aim, not a cutter ──
  const wc = (s) => (String(s).match(/\S+/g) || []).length
  assert(wc(G130) >= 300, `21.1 the Gen 130 letter is the long one (${wc(G130)} words)`)
  const ar = V.askAnswerSentences(G130, P28097)
  const answers = ar.sentences
  const answerWords = ar.words
  const bodyWords = V.standardBodyWords(G130, { postingText: P28097 })
  assert(answers.length >= 8, `21.1 the answers to the client's explicit asks are found (${answers.length} sentences, ${answerWords} words)`)
  assert(bodyWords <= 220, `21.1 Gen 130 counted WITHOUT the answers to the client's own questions: ${bodyWords} words, inside 150-220 (total ${wc(G130)})`)
  assert(!V.standardLetterTooLong(G130, { postingText: P28097 }), '21.1 standardLetterTooLong does NOT fire on Gen 130 once the answers are excluded')
  assert(!V.lettersV2Checks(G130, { postingText: P28097, standard: true }).includes('standardLetterTooLong'), '21.1 lettersV2Checks: no standardLetterTooLong on Gen 130 with its posting')
  const long = 'Word '.repeat(300).trim() + '.\n\nArtem'
  assert(V.standardLetterTooLong(long, { postingText: 'Google Ads manager needed.' }), '21.1 a genuinely long letter with no explicit asks still flags (record-only)')
  assert(V.lettersV2Checks(long, { postingText: 'Google Ads manager needed.', standard: true }).includes('standardLetterTooLong'), '21.1 the flag is a recorded code')
  // record-only: the letter text is never cut by the check
  const before = long
  V.standardLetterTooLong(long, { postingText: 'x' })
  assert(before === long, '21.1 the check does not touch the letter')
  assert(/150-220 words is an AIM, not a cutter/.test(SRC), '21.1 the length rule says "an AIM, not a cutter"')
  assert(/NEVER by dropping an answer the client asked for/.test(SRC), '21.1 the rule: cut filler, never an answer the client asked for')
  // no post-generation step trims or rewrites for length: the only splitter inserts paragraph breaks
  assert(!/function\s+_?(?:trim|truncate|shorten|cut)\w*(?:Letter|Length|Words)\b/i.test(SRC), '21.1 JobDetail has no length-trimming function')
  assert(/_splitLongBodyParagraphs/.test(SRC), '21.1 the only length-related step is the paragraph splitter (inserts breaks, drops nothing)')

  // ── 21.2 rates ──
  const P_SEO = 'SEO specialist needed\nWe need an SEO specialist for ongoing organic growth. Please send your hourly rate.'
  const P_ADS = 'Google Ads manager\nManage our Google Ads and PPC campaigns. Please send your hourly rate.'
  const P_MIX = 'SEO and Google Ads\nWe need an SEO and Google Ads specialist.'
  assert(V.rateFloorFor(P_SEO) === 35, '21.2 SEO floor is $35 (was $30)')
  assert(V.rateFloorFor(P_ADS) === 30, '21.2 Google Ads floor stays $30')
  assert(V.rateFloorFor(P28898) === 40, '21.2 web development floor stays $40')
  assert(V.rateFloorFor(P_MIX) === 30, '21.2 a mixed Ads + SEO posting takes the $30 floor (neither lane figure is flagged)')
  assert(V.findSubFloorRateQuotes('My rate is $30/hr.', V.rateFloorFor(P_SEO)).length === 1, '21.2 "$30/hr" is flagged on an SEO posting')
  assert(V.findSubFloorRateQuotes('My rate is $35/hr.', V.rateFloorFor(P_SEO)).length === 0, '21.2 "$35/hr" is fine on an SEO posting')
  assert(V.lettersV2Checks('My rate is $30/hr.\n\nArtem', { postingText: P_SEO }).includes('subFloorRateQuoted'), '21.2 subFloorRateQuoted fires for $30/hr on SEO')
  assert(/\$35\/hr/.test(V.SUB_FLOOR_RATE_RULE) && /\$30\/hr/.test(V.SUB_FLOOR_RATE_RULE) && /\$40\/hr/.test(V.SUB_FLOOR_RATE_RULE), '21.2 the floor rule names all three lanes')
  assert(/SEO \$35\/hr/.test(V.ARTEM_HOURLY_RATES_FACT) && /Google Ads \$30\/hr/.test(V.ARTEM_HOURLY_RATES_FACT) && /web development \$40\/hr/.test(V.ARTEM_HOURLY_RATES_FACT), '21.2 the rates fact: Ads $30, SEO $35, web dev $40')
  assert(/Retainers first/.test(V.ARTEM_HOURLY_RATES_FACT) && /\$700 USD/.test(V.ARTEM_HOURLY_RATES_FACT) && /\$1,050 USD/.test(V.ARTEM_HOURLY_RATES_FACT), '21.2 retainers first in the rates fact')
  assert(V.postingAsksHourlyRate(P_SEO) && !V.postingAsksHourlyRate('Please send a fixed monthly quote.'), '21.2 hourly is allowed only when the client asks for an hourly rate')
  const note = V.subFloorRateNote(25, P_SEO)
  assert(/\$35\/hr floor/.test(note), '21.2 the sub-floor note on an SEO posting quotes the $35 floor')
  assert(!/\$800\s*[-–]\s*\$2,?500/.test(SRC), '21.2 no "$800-$2,500" web-dev retainer guidance left in JobDetail')
  assert(/WEB_DEV_PRICING_FACT/.test(SRC) && /ARTEM_HOURLY_RATES_FACT/.test(SRC), '21.2 JobDetail facts block uses the shared rate / web-dev pricing facts')
  assert(/NO web-development retainer and NO monthly maintenance/.test(V.WEB_DEV_PRICING_FACT) && /80-100 hours/.test(V.WEB_DEV_PRICING_FACT) && /firm once I've reviewed the full scope/.test(V.WEB_DEV_PRICING_FACT), '21.2 web-dev pricing fact: no retainer, an hours range, "firm once I\'ve reviewed the full scope"')
  assert(V.webDevRetainerQuoted(G131, P28898).length >= 1, '21.2 webDevRetainerQuoted fires on the Task 20 Gen 131 text ("monthly retainer from $800")')
  assert(V.lettersV2Checks(G131, { postingText: P28898, standard: true }).includes('webDevRetainerQuoted'), '21.2 and it is a recorded code')
  const wdOk = 'I estimate about 80-100 hours at $40/hr, so about $3,200-4,000, firm once I\'ve reviewed the full scope. After launch, support is billed by the hour at $40/hr according to volume.\n\nArtem'
  assert(V.webDevRetainerQuoted(wdOk, P28898).length === 0, '21.2 hourly maintenance wording ($40/hr by the volume) is not a retainer')
  assert(V.buildPriceWithoutBasis(wdOk, P28898).length === 0, '21.2 an hours RANGE x $40/hr with the basis passes buildPriceWithoutBasis')
  assert(V.buildPriceWithoutBasis('The full build is $4,500.\n\nArtem', P28898).length >= 1, '21.2 a bare build price still fires buildPriceWithoutBasis')
  assert(V.unaskedBuildPrice('The full build is about $3,200-4,000.\n\nArtem', 'Shopify store build\nWe need a new Shopify store built.').length >= 1, '21.2 unaskedBuildPrice kept: a price nobody asked for')
  assert(V.webDevRetainerQuoted('Google Ads is $700 USD for the first month, then $600 USD/month.\n\nArtem', 'Google Ads manager\nManage our Google Ads.').length === 0, '21.2 a Google Ads $600/month fee on an Ads posting is not a web-dev retainer')
  const note28898 = V.buildPostingNote(P28898)
  assert(/NO retainer and NO monthly|NO web-development retainer/.test(note28898) || /no retainer/i.test(note28898), '21.2 the build note on a priced posting carries the no-retainer rule')
  assert(/NO maintenance figure/.test(V.buildPostingNote('Build a Shopify store\nWe want a new Shopify store.')), '21.2 the build note on an unpriced posting says no maintenance figure')

  // ── 21.3 cases per letter ──
  const g131 = groundingCheck(G131, { postingText: P28898, directCaseIds: (t) => M.directMatchCaseIds(t, C.DIGIT_BOMB_CONFIG, L.CASE_LEDGER) })
  assert(g131.violations.includes('tooManyCaseStudies'), '21.3 tooManyCaseStudies fires on Task 20 Gen 131 (Casa Eleganza + SMASH + GKit)')
  const two = 'The closest fashion build is SMASH (attached in profile highlights), a streetwear store with a custom theme. Another is GKit (attached in profile highlights), a branded footwear store.\n\nArtem'
  const directFn = (t) => M.directMatchCaseIds(t, C.DIGIT_BOMB_CONFIG, L.CASE_LEDGER)
  const dm = [...directFn(P28898)]
  assert(dm.includes('smash') || dm.includes('gkit'), `21.3 direct matches for 28898 include a fashion build (${[...dm].join(', ')})`)
  assert(!groundingCheck(two, { postingText: P28898, directCaseIds: directFn }).violations.includes('tooManyCaseStudies'), '21.3 two cases that are both direct matches do NOT fire')
  const nonDirect = 'My closest build is SMASH (attached in profile highlights), a streetwear store. I also ran Skin Reboot (attached as PDF), a skincare Google Ads account that reached ROAS 17.51.\n\nArtem'
  assert(groundingCheck(nonDirect, { postingText: P28898, directCaseIds: directFn }).violations.includes('tooManyCaseStudies'), '21.3 two cases where one is not a direct match DO fire')
  assert(!groundingCheck('The closest build is SMASH (attached in profile highlights), a streetwear store.\n\nArtem', { postingText: P28898, directCaseIds: directFn }).violations.includes('tooManyCaseStudies'), '21.3 one case never fires')
  const three = 'SMASH (attached in profile highlights), GKit (attached in profile highlights) and Game-X (attached in profile highlights) are my builds.\n\nArtem'
  assert(groundingCheck(three, { postingText: P28898, directCaseIds: directFn }).violations.includes('tooManyCaseStudies'), '21.3 three cases always fire')
  assert(!groundingCheck('I built the live store casaeleganza.com and paramusmegafurniture.com.\n\nArtem', { postingText: P28898, directCaseIds: directFn }).violations.includes('tooManyCaseStudies'), '21.3 live site links are not cases')
  const rules = read('frontend', 'src', 'lib', 'lettersV2.js')
  assert(/CASES PER LETTER/.test(rules) && /never three/i.test(rules), '21.3 the rules carry the CASES PER LETTER rule (one by default, two only when both direct, never three)')
  assert(/at least one proof|keeps? (?:at least )?one (?:case|proof)|never cut the (?:case|proof)/i.test(rules), '21.3 every letter keeps at least one proof')
  assert(/tooManyCaseStudies/.test(SRC), '21.3 the generator records tooManyCaseStudies')

  // ── 21.4 Casa Eleganza retired ──
  assert(!L.CASE_LEDGER.some(c => /casa/i.test(c.id) || /casa\s*eleganza/i.test(c.name || '')), '21.4 no Casa Eleganza entry in CASE_LEDGER (never offered)')
  assert(L.RETIRED_CASES.some(c => c.id === 'casa-eleganza' && c.retired === true), '21.4 RETIRED_CASES marks it retired: true')
  assert(L.retiredCasesMentioned('My closest build is Casa Eleganza, a Shopify store.').length === 1, '21.4 a letter naming Casa Eleganza is detected')
  assert(L.retiredCasesMentioned('Live Shopify stores: casaeleganza.com and paramusmegafurniture.com.').length === 0, '21.4 the plain domain casaeleganza.com is NOT a case mention (live links stay)')
  assert(V.lettersV2Checks(G131, { postingText: P28898, standard: true }).includes('retiredCaseCited'), '21.4 retiredCaseCited fires on Gen 131')
  const kb = '## Casa Eleganza\nA furniture store case.\n\n## SMASH\nA streetwear store.\n\nShopify: Skin & Casa Eleganza.'
  const scrubbed = L.scrubRetiredCases(kb)
  assert(!/casa\s*eleganza/i.test(scrubbed) && /SMASH/.test(scrubbed), '21.4 scrubRetiredCases removes the case from KB text and keeps the rest')
  assert(L.scrubRetiredCases(scrubbed) === scrubbed, '21.4 the scrub is idempotent')
  for (const f of ['analyseJob.js', 'digitBombConfig.js', 'groundingCheck.js']) {
    const s = read('frontend', 'src', 'lib', f)
    assert(!/casa-eleganza/.test(s.replace(/^\s*\/\/.*$/gm, '')), `21.4 ${f} no longer lists casa-eleganza`)
  }
  assert(V.postingIsTechStore(P_PC), '21.4 "PC components store" is a tech store (Game-X allowed)')
  assert(!V.postingIsTechStore(P28898), '21.4 "winter clothing store" is NOT a tech store')
  assert(!V.postingIsTechStore(P_FURN), '21.4 "furniture store" is NOT a tech store')
  const bn = V.buildPostingNote(P28898)
  assert(/SMASH/.test(bn) && /GKit/.test(bn) && !/Casa Eleganza/i.test(bn.replace(/casaeleganza\.com/gi, '')), '21.4 the 28898 build proof offers SMASH / GKit and never Casa Eleganza')
  assert(bn.indexOf('SMASH') < bn.indexOf('GKit'), '21.4 SMASH comes first, GKit second')
  assert(/Game-X is NOT offered/.test(bn), '21.4 Game-X is not offered on a clothing store')
  const bnPc = V.buildPostingNote(P_PC)
  assert(/Game-X \(PC-hardware store[^)]*\): offered here/.test(bnPc), '21.4 Game-X IS offered on a PC components store')
  assert(/casaeleganza\.com/.test(bn) && /paramusmegafurniture\.com/.test(bn) && /plain links with NO description/.test(bn), '21.4 both live Shopify links stay as plain links with no description')
  assert(JSON.stringify(V.SHOPIFY_LIVE_STORES) === JSON.stringify(['casaeleganza.com', 'paramusmegafurniture.com']), '21.4 one list to edit to drop casaeleganza.com (SHOPIFY_LIVE_STORES)')
  const dmIds = [...M.directMatchCaseIds(P28898, C.DIGIT_BOMB_CONFIG, L.CASE_LEDGER)]
  assert(!dmIds.includes('game-x') && !dmIds.includes('gamex'), '21.4 Game-X is not a direct match for a winter clothing store')
  assert(/OpenCart/.test(bn) && /never call them Shopify/.test(bn), '21.4 PLATFORM INTEGRITY: SMASH / GKit / Game-X stay OpenCart')
  assert(/ToTheBeauty/.test(V.buildPostingNote('Build a WordPress site\nWe need a new WordPress website built.')), '21.4 WordPress proof unchanged (ToTheBeauty, EnvieQ, Redwall Mural)')

  // ── 21.5 the lecture check stays ──
  assert(typeof V.lectureOpener === 'function' && V.NO_LECTURE_RULE && /lectureOpener/.test(read('frontend', 'src', 'lib', 'lettersV2.js')), '21.5 the lecture check and rule are still in place')
  assert(V.lectureOpener('Electrical work gets searched two ways: emergency and planned.\n\nArtem', 'Google Ads for an electrician\nManage our ads.'), '21.5 a lecture opener is still flagged')

  // ── Python side: the /chat scrub ──
  const py = read('api', 'main.py')
  assert(/def _scrub_retired_cases/.test(py) && /_RETIRED_CASE_RE/.test(py), '21.4 api/main.py scrubs the retired case from the /chat KB context')

  console.log(bad ? `\n${bad} FAILED` : '\nall pass')
  process.exit(bad ? 1 : 0)
})()
