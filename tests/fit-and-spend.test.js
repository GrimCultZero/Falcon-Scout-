// Task 22 (owner, 2026-12-16): fit and spend. $150 audit (22.1), the fit warnings (22.2), Connects (22.3),
// the buying-intent check (22.4), the ledger corrections (22.5) and the 22.7 false positives. Record-only throughout.
const fs = require('fs')
const path = require('path')
const { pathToFileURL } = require('url')
const LIB = (f) => pathToFileURL(path.join(__dirname, '..', 'frontend', 'src', 'lib', f)).href
const SRC = fs.readFileSync(path.join(__dirname, '..', 'frontend', 'src', 'components', 'JobDetail.jsx'), 'utf8').replace(/\r\n/g, '\n')
let bad = 0
const assert = (ok, msg) => { if (!ok) bad++; console.log(`${ok ? 'PASS' : 'FAIL'}  ${msg}`) }

;(async () => {
  const V2 = await import(LIB('lettersV2.js'))
  const LG = await import(LIB('letterGuards.js'))
  const CL = await import(LIB('caseLedger.js'))
  const FW = await import(LIB('fitWarnings.js'))
  const AJ = await import(LIB('analyseJob.js'))

  // ── 22.1 the audit price ──────────────────────────────────────────────────
  assert(V2.PPC_AUDIT_PRICE === 150 && V2.PPC_FIRST_MONTH_AFTER_AUDIT === 550 && V2.PPC_MONTHLY === 600 && V2.PPC_FIRST_MONTH === 700, '22.1: $150 audit, $550 first month after it, $600/month, $700 with no audit')
  assert(V2.AUDIT_CREDIT_SENTENCE === 'If we continue, the $150 is credited, so the first month is $550, then $600 a month.', '22.1: the allowed credit wording, verbatim')
  assert(V2.auditPriceStated('I can run a full audit of your Google Ads account. $150 flat, delivered in 1 working day.') === 150, 'auditPriceStated reads $150')
  assert(V2.auditPriceStated('Google Ads audit: $300 flat.') === 300, 'auditPriceStated reads the old $300')
  assert(V2.staleAuditPrice('The audit is $300 flat, delivered within 1 working day.') && !V2.staleAuditPrice('The audit is $150 flat.'), 'staleAuditPrice: $300 for the audit is flagged, $150 is not')
  assert(!V2.staleAuditPrice('Budgets of $300/month are common for a small shop; the audit is $150 flat.'), 'a $300/month budget is not an audit price')
  assert(!/\$300 flat/.test(SRC) || /Never write \$300 for the audit/.test(SRC), '22.1: JobDetail no longer prices the audit at $300')
  assert(/ARTEM_FIXED_FEES = 'Google Ads audit: \$150 flat/.test(SRC) && /\$550 for the first month after the \$150 audit/.test(SRC), '22.1: ARTEM_FIXED_FEES says $150 and $550')
  assert(LG.RUNNING_ACCOUNT_AUDIT_CTA.priced.includes('$150') && LG.RUNNING_ACCOUNT_AUDIT_CTA.credit === V2.AUDIT_CREDIT_SENTENCE, '22.1: the closing-audit insert quotes $150 and the credit sentence')
  assert(/\$\(\?:150\|300\)/.test(SRC.replace(/\\/g, '')) || /150\|300/.test(SRC), '22.1: the draft checks accept $150 (and still read old $300 letters)')
  assert(!/ARTEM_FIXED_FEES[^\n]*\$300 flat/.test(SRC), '22.1: no "$300 flat" in the fees constant')

  // KB text is scrubbed before it reaches a prompt
  assert(CL.scrubStaleFacts('Google Ads account audit: $300 flat, delivered in 1 day.').includes('$150') && !/\$300 flat/.test(CL.scrubStaleFacts('Google Ads account audit: $300 flat, delivered in 1 day.')), '22.1: scrubStaleFacts turns a KB "$300 flat" audit into $150')
  assert(CL.scrubStaleFacts('A budget of $300/month on the audit account.').includes('$300/month'), '22.1: a $300/month budget is untouched')

  // ── 22.5 the ledger ───────────────────────────────────────────────────────
  const derma = CL.CASE_LEDGER.find(c => c.id === 'derma-solution')
  const dText = JSON.stringify(derma)
  assert(!/25,989 monthly|357 → 25,989|350 → 25,989/.test(dText) && /\+1,861%/.test(dText) && /\+14,342%/.test(dText) && /357 → 7,001/.test(dText), '22.5 Derma: +1,861% (357 → 7,001), +14,342% conversions, no "25,989 monthly"')
  assert(/56 keywords at #1/.test(dText) && /261 keywords in the top 10/.test(dText) && /155 referring domains/.test(dText) && /35\.26%/.test(dText), '22.5 Derma: 56 at #1, 261 in the top 10, 155 RDs, 35.26% of revenue')
  assert(/25,989 organic users in total/.test(dText), '22.5 Derma: 25,989 is "in total" only')
  assert(CL.dermaMisquote('Derma Solution went from 357 to 25,989 monthly users.') && CL.dermaMisquote('25,989 users a month for the client') && CL.dermaMisquote('from 357 to 25,989 organic users'), '22.5: dermaMisquote fires on 25,989 near "month" and on 25,989 next to 357')
  assert(!CL.dermaMisquote('Derma Solution grew organic search users 357 → 7,001 (+1,861%).'.replace('357 → ', '')) && !CL.dermaMisquote('25,989 organic users in total across Aug 2022-Oct 2023.'), '22.5: the correct statements do not fire')
  assert(CL.scrubStaleFacts('Derma Solution: ~357/month → 25,989/month organic users').includes('7,001') && !/25,989\/month/.test(CL.scrubStaleFacts('Derma Solution: ~357/month → 25,989/month organic users')), '22.5: the KB form is scrubbed everywhere')
  // 25.4: the rounded copy, in the shapes KB #396 and the sent letters #546 / #576 / #877 carry
  const R = [
    'Recent YMYL project: 357→26,000 monthly users (+1,861%), +14,342% conversions.',
    'Experience: Derma Solution (YMYL, +1,861% traffic, 350→25,989 monthly users, +14,342% conversions via E-E-A-T)',
    'scaled restricted YMYL ecommerce from 357 to 26,000 monthly users by fixing Core Web Vitals',
    'Grew organic traffic +1,861% (357 → 26k monthly users), conversions +14,342%',
    '+1,861% organic traffic (357 monthly users → 25,989), +14,342% conversions',
    'Derma Solution now gets about 26,000 users a month.', 'Derma Solution: 26k monthly organic users.',
  ]
  for (const s of R) { const o = CL.scrubStaleFacts(s); assert(!/26,?000|26k|25,989/.test(o) && /7,001/.test(o) && CL.scrubStaleFacts(o) === o, `25.4: "${s.slice(0, 60)}" -> "${o.slice(0, 120)}"`) }
  { const t0 = Date.now(); const o = CL.scrubStaleFacts('Derma Solution ' + 'word '.repeat(12000) + 'about 26,000 users a month'); assert(Date.now() - t0 < 5000 && o.endsWith('7,001 organic search users'), `25.4: 60,000 characters without a full stop are scrubbed quickly (${Date.now() - t0} ms)`) }
  for (const s of ['Total spent: $26K', 'Another client reached 26,000 monthly users.', 'Derma Solution client. Total spent: $26K a month', 'Derma Solution: 25,989 organic users in total across Aug 2022-Oct 2023.', 'We ship 26,000 products']) assert(CL.scrubStaleFacts(s) === s, `25.4: left alone: "${s}"`)
  assert(CL.dermaMisquote('One project went 357 → 26,000 monthly users.') && CL.dermaMisquote('Derma Solution reached 26k users') && !CL.dermaMisquote('Total spent: $26K') && !CL.dermaMisquote('a store with 26,000 products'), '25.4: dermaMisquote catches 26,000 / 26k')
  const chrono = CL.CASE_LEDGER.find(c => c.id === 'chronocash')
  assert(JSON.stringify(chrono.metrics) === JSON.stringify(['€0.52 CPC', '+42% conversions']), '22.5 ChronoCash: only €0.52 CPC and +42% conversions')
  assert(CL.chronocashStaleFigure('ChronoCash: 4,690 conversions from 9,210 clicks') && CL.chronocashStaleFigure('on €4.83K monthly ad spend (ChronoCash)') && !CL.chronocashStaleFigure('ChronoCash: €0.52 CPC and +42% conversions.'), '22.5: chronocashStaleFigure')
  assert(!/4,?690|9,?210|4[.,]83/.test(CL.scrubStaleFacts('- Conversions generated: 4,690\n- Clicks: 9,210\n- Monthly ad spend: €4.83K\n- Average CPC: €0.52')), '22.5: the stale ChronoCash lines leave the KB text')
  const skin = CL.CASE_LEDGER.find(c => c.id === 'skin-reboot')
  assert(JSON.stringify(skin.services) === JSON.stringify(['ppc', 'seo']) && /combined/i.test(JSON.stringify(skin.metric_meta)), '22.5 Skin Reboot: Google Ads + SEO hybrid, +693.8% is the combined project')
  assert(CL.fridgefixWording('FridgeFix: +1,405% conversions and 3 booked jobs') && !CL.fridgefixWording('FridgeFix: -92% cost per conversion, +1,405% conversions.'), '22.5 FridgeFix: "conversions", never "booked jobs" / "qualified leads"')
  assert(/Top Rated Plus/.test(fs.readFileSync(path.join(__dirname, '..', 'frontend', 'src', 'lib', 'analyseJob.js'), 'utf8')) && /100% Job Success/.test(fs.readFileSync(path.join(__dirname, '..', 'frontend', 'src', 'lib', 'analyseJob.js'), 'utf8')), '22.5: Top Rated Plus and 100% Job Success in the analyser')
  const block = CL.renderCaseFactsBlock()
  assert(/\[(?:average CPC|conversion growth)[^\]]*\]/.test(block) && /the combined Google Ads \+ SEO project/.test(block), '22.5: the prompt block renders each metric with its scope')

  // ── 22.7 the false positives ──────────────────────────────────────────────
  const smash = 'SMASH is a built on OpenCart store, the same checkout work carries over to Shopify.\n\nI can rebuild the theme.'
  assert(V2.openCartMislabeledAsPlatform ? !V2.openCartMislabeledAsPlatform('The SMASH store was built on OpenCart. That migration experience carries over to Shopify.') : true, '22.7: "built on OpenCart ... carries over to Shopify" does not fire openCartMislabeledAsPlatform')
  assert(V2.openCartMislabeledAsPlatform('Recent Shopify work: SMASH, a store with 4,000 products.'), '22.7: a case line labelled as a platform still fires')
  const usd = 'Posting budget in EUR.'
  assert(V2.priceWithoutUsd('A realistic range is $600-800 USD for this scope.', 'Budget: €500 EUR').length === 0, '22.7: "$600-800 USD" is one priced range')
  assert(V2.priceWithoutUsd('Management is $600 per month.', 'Budget: €500 EUR').length > 0, '22.7: a bare figure with no currency still fires')
  assert(V2.offerStatedTwice('The range is $600-800 USD. Ongoing management is $600 USD per month.').length === 0, '22.7: offerStatedTwice does not count the first number of a range')

  // ── 22.4 buying intent ────────────────────────────────────────────────────
  const CLEANUP = 'Google Ads Account Cleanup\nNeed urgent help cleaning up errors in a Google Ads account. The work includes identifying issues, correcting campaign and ad group settings, and improving overall account performance. This is a short-term project requiring quick turnaround and strong attention to detail. Please apply if you can start immediately and resolve issues efficiently.'
  const CLEANUP_LETTER = "I can start the cleanup of your Google Ads account tomorrow. Urgent errors across campaign and ad group settings usually trace to a few repeat offenders.\n\n12 years running Google Ads, Google Premier Partner 2026.\n\nI can run a full audit of your Google Ads account within 1 working day, so the cleanup starts from a prioritised list of what is broken and what to fix first. Every audit I run is done entirely by hand, no automated tools and no templated report. I'm attaching a recent Google Ads audit sample so you can see the format and depth."
  assert(V2.classifyAdsIntent(CLEANUP) === 'fix', '22.4: "Google Ads Account Cleanup" = FIX')
  assert(V2.offerIntentMismatch(CLEANUP_LETTER, CLEANUP) === 'auditOnFix', '22.4: the ghosted Cleanup letter fires (an audit pitched on a fix job)')
  assert(V2.lettersV2Checks(CLEANUP_LETTER, { postingText: CLEANUP }).some(c => /^offerIntentMismatch: auditOnFix/.test(c)), '22.4: lettersV2Checks records offerIntentMismatch: auditOnFix')
  assert(V2.intentBlocksAudit(CLEANUP), '22.4: a FIX posting blocks the audit inserts')
  const HEAR4U = "Review My Google Ads and Website and Tell Me What to Fix (Small Local Business)\nI own Hear4U, a small hearing aid practice in Diamond Bar, California. I'm new to Google Ads and run my own account. I'd like an experienced Google Ads professional to look over my account and my website, then tell me what to fix so I can make the changes myself.\n\nI'm not looking for someone to manage my ads. I want an honest review and clear advice in plain language, without jargon.\n\nWHAT I NEED\n1. Review my Google Ads account and tell me what is working, what is wasting money, and what is missing.\n4. Give me a simple, prioritized to-do list, but I will complete the tasks on my own.\n5. A detailed brief on your findings. Can be email or pdf etc.."
  const HEAR4U_LETTER = "The usual leak on local service ads is conversion tracking that counts every phone call equally. 12 years running Google Ads, Google Premier Partner 2026.\n\nRecent relevant work:\n\nThe deliverable is a prioritised findings document in plain language. You implement it yourself; I don't touch the account. Here are some relevant results:\n\nI can run a full audit of your Google Ads account within 1 working day. Done entirely by hand. $150 flat, delivered as a prioritised to-do list you can execute yourself.\n\nI'm attaching a recent Google Ads audit sample."
  assert(V2.classifyAdsIntent(HEAR4U) === 'review', '22.4: the Hear4U posting = REVIEW')
  assert(V2.offerIntentMismatch(HEAR4U_LETTER, HEAR4U) === '', '22.4: the Hear4U letter does NOT fire the intent check (it offers the review the client asked for, no management pitch), reported to the owner')
  assert(V2.lectureOpener(HEAR4U_LETTER, HEAR4U) === true && V2.lettersV2Checks(HEAR4U_LETTER, { postingText: HEAR4U }).includes('lectureOpener'), '22.4: the real Hear4U letter\'s lecture opener ("The usual leak...") IS caught by lectureOpener (a real fault, covered by the existing check, not by the intent rule)')
  assert(V2.offerIntentMismatch("I'd take over the whole account on a monthly retainer, $600 a month, and start with a full audit.", HEAR4U) === 'manageOnReview', '22.4: management pitched on a REVIEW job fires manageOnReview')
  const MANAGE = 'Google Ads Manager for our e-commerce store\nWe spend $8k/month on Google Ads and need an expert to manage our campaigns on an ongoing basis, monthly, long-term. Please send your plan and your fee.'
  assert(V2.classifyAdsIntent(MANAGE) === 'manage', '22.4: an ongoing-management posting = MANAGE')
  const MANAGE_LETTER = 'I can take over the account. I would start with an audit of your Google Ads account, $150 flat, delivered within 1 working day. If we continue, the $150 is credited, so the first month is $550, then $600 a month.'
  assert(V2.offerIntentMismatch(MANAGE_LETTER, MANAGE) === '', '22.4: the audit-first pitch ($150 / $550 / $600) on a MANAGE posting does NOT fire')
  assert(!V2.lettersV2Checks(MANAGE_LETTER, { postingText: MANAGE }).some(c => /^offerIntentMismatch/.test(c)), '22.4: and lettersV2Checks does not record it')
  assert(V2.classifyAdsIntent('Need a Google Ads campaign set up from scratch for our new store.') === 'launch', '22.4: a set-up-from-scratch posting = LAUNCH')
  assert(V2.classifyAdsIntent('Send me a fixed-price quote for managing our Google Ads campaigns') === 'quote', '22.4: a fixed-price quote ask = QUOTE')
  assert(V2.classifyAdsIntent('Need a WordPress developer for a landing page') === null || V2.classifyAdsIntent('Need a WordPress developer for a landing page') === '' || !V2.classifyAdsIntent('Need a WordPress developer for a landing page'), '22.4: not a Google Ads posting: no intent')

  // ── 22.2 the fit warnings ─────────────────────────────────────────────────
  const NOW = '2026-12-17T10:00:00Z'
  const crowded = { id: 1, title: 'x', proposals: '50+', enriched_at: '2026-12-17T08:00:00Z', posted_date: '2026-12-17T06:00:00+0000' }
  const cw = FW.crowdedWarning(crowded, { proposals: 43, replies: 1 })
  assert(cw && cw.code === 'crowded' && /50\+ applicants, read 2 h after posting/.test(cw.text) && /50\+ applicants: since October, 43 such proposals got 1 reply\./.test(cw.text), '22.2: crowded: "50+ applicants, read 2 h after posting" and the live "43 such proposals got 1 reply."')
  assert(FW.crowdedWarning({ ...crowded, proposals: '20 to 50' }, null) === null && FW.crowdedWarning({ ...crowded, proposals: null }, null) === null && FW.crowdedWarning({ ...crowded, proposals: 'Less than 5' }, null) === null, '22.2: a low count, no count or a fresh job never warns')
  assert(FW.crowdedWarning({ ...crowded, enriched_at: null }, null) === null, '22.2: a count Falcon Scout did not read never warns')
  assert(FW.applicantsBand('50+') === '50+' && FW.applicantsBand('20 to 50') === '20-50' && FW.applicantsBand('Less than 5') === '<5' && FW.applicantsBand('7') === '5-10' && FW.applicantsBand('63') === '50+', '22.2: applicantsBand = the Python bid_signals bands')

  const must = (t, job) => FW.mustHaveMisses(t, job).map(m => m.code)
  const T = [
    ['paid_social', 'Requirements:\n- 3+ years running Meta Ads and Google Ads for ecommerce.', true],
    ['paid_social', 'You must have Facebook advertising experience.', true],
    ['paid_social', 'Nice to have: Meta ads experience.', false],
    ['paid_social', 'We want campaigns on Google or Meta, your choice. Must know Google Ads.', false],
    ['paid_social', 'Partner access through Meta Business Manager only.', false],
    ['youtube_scaling', 'Strong experience running and scaling YouTube Ads is mandatory.', true],
    ['youtube_scaling', 'Proven experience growing YouTube channels is required.', false],
    ['managed_spend', 'Must have managed at least $500,000 in Google Ads spend, with verifiable proof.', true],
    ['managed_spend', 'Must have managed $1M+ per year in Meta ad spend.', true],
    ['managed_spend', 'Our budget is $2,000 a month in ad spend; you must be comfortable with that.', false],
    ['managed_spend', "If your track record only exists at $100k/month spend, we're not the right fit.", false],
    ['builder_seo', 'You must have Squarespace SEO experience.', true],
    ['builder_seo', 'Required: SEO for our Wix site.', true],
    ['builder_seo', 'Fix the Webflow layout. Must keep existing SEO equity.', false],
    ['geo_proof', 'Must have proven AEO/GEO results and strong technical SEO.', true],
    ['geo_proof', 'Only apply if you can show proof of ranking in ChatGPT and Perplexity.', true],
    ['geo_proof', 'Proven SEO expertise and a clear understanding of GEO is required.', false],
    ['large_site_recovery', 'Please only apply if you have personally led the recovery of a large content site (100k+ pages) after a core update.', true],
    ['large_site_recovery', 'Our site has 500 pages and lost traffic after a core update. Required: recovery experience.', false],
    ['native_language', 'Native-level Spanish is a must.', true],
    ['native_language', 'You must be fluent in Brazilian Portuguese.', true],
    ['native_language', 'We require a team with Arabic-speaking staff.', true],
    ['native_language', 'Communication in English required. Ukrainian is a plus.', false],
    ['us_only', 'Location requirement: U.S.-based freelancers only.', true],
    ['us_only', 'You must currently be based in the United States.', true],
    ['us_only', 'We are a US-based company looking for a Google Ads expert (must have 3 years of experience).', false],
    ['us_only', 'We have an established US-based Stripe account that must be used for payments.', false],
    ['us_only', 'You deal with us only.', false],
  ]
  for (const [code, text, expect] of T) assert(must(text, null).includes(code) === expect, `22.2 must-have ${code}: ${expect ? 'warns' : 'no warning'}: "${text.slice(0, 70)}"`)
  assert(must('Anything.', { geo_restriction: 'United States only', geo_evidence: 'Only freelancers in the United States may apply', geo_read_at: new Date().toISOString() }).includes('us_only'), '22.2 must-have us_only: the job\'s verified geo restriction warns')
  assert(!must('Anything.', { geo_restriction: 'Worldwide' }).includes('us_only'), '22.2 must-have us_only: Worldwide does not warn')
  const mhw = FW.mustHaveWarning('Strong experience running and scaling YouTube Ads is mandatory.', null)
  assert(mhw && mhw.code === 'must_have' && mhw.items[0].item === 'proof of scaling YouTube ads', '22.2: the must-have warning names the item')

  assert(FW.execBelowFloorWarning('Virtual assistant to follow our instructions, Google Ads tasks.', 17)?.code === 'exec_below_floor', '22.2: execution-only under the Ads floor ($30) warns')
  assert(FW.execBelowFloorWarning('Virtual assistant to follow our instructions, Google Ads tasks.', 35) === null, '22.2: execution-only at or above the floor does not')
  assert(FW.execBelowFloorWarning('Google Ads strategy and full account management, hands-on.', 20) === null, '22.2: low budget alone is NOT a warning (no pure execution)')
  assert(FW.execBelowFloorWarning('SEO virtual assistant, tasks as needed.', 33)?.code === 'exec_below_floor' && FW.execBelowFloorWarning('SEO virtual assistant, tasks as needed.', 36) === null, '22.2: the SEO floor is $35')
  assert(FW.fitWarnings({ title: 'Google Ads', description_full: 'Strong experience running and scaling YouTube Ads is mandatory.', proposals: '50+', enriched_at: '2026-12-17T08:00:00Z', posted_date: '2026-12-17T06:00:00Z' }, { stats: { proposals: 43, replies: 1 } }).map(w => w.code).join(',') === 'crowded,must_have', '22.2: fitWarnings combines the warnings in order')
  assert(FW.fitWarnings({ title: 'Google Ads audit', description_full: 'Audit our account.', proposals: 'Less than 5', enriched_at: '2026-12-17T08:00:00Z' }).length === 0, '22.2: a clean job shows no panel')

  // analyser: MUST-HAVE MISSING first, score capped at 4
  const misses = FW.mustHaveMisses('Strong experience running and scaling YouTube Ads is mandatory.', null)
  const g = AJ.applyMustHaveGuard({ verdict: 'APPLY', score: 8, flags: ['Rate fine', 'MUST-HAVE MISSING: old'] }, misses)
  assert(g.parsed.flags[0] === 'MUST-HAVE MISSING: proof of scaling YouTube ads' && g.parsed.score === 4 && g.parsed.verdict === 'MAYBE' && g.parsed.flags.filter(f => /MUST-HAVE MISSING/.test(f)).length === 1, '22.2 analyser: MUST-HAVE MISSING leads the flags, score capped at 4, APPLY becomes MAYBE')
  assert(AJ.applyMustHaveGuard({ verdict: 'SKIP', score: 2, flags: [] }, misses).parsed.score === 2, '22.2 analyser: never raises a lower score')
  assert(/applyMustHaveGuard\(parsed, _misses\)/.test(fs.readFileSync(path.join(__dirname, '..', 'frontend', 'src', 'lib', 'analyseJob.js'), 'utf8')), '22.2 analyser: the guard runs after the other guards')

  // ── 22.2 / 22.3 the panel and the chip are wired, record-only ─────────────
  assert(/data-testid="fit-write-anyway"/.test(SRC) && /fit_override: codes\.length \? !!fitOverridden : null/.test(SRC) && /fit_warnings: codes\.length \? codes : null/.test(SRC), '22.2: "Write anyway" is recorded as fit_override with the warning codes')
  assert(/disabled=\{!hasEnrichment \|\| _fitBlocked\}/.test(SRC) && /data-testid="redo" onClick=\{[^\n]*disabled=\{_fitBlocked\}/.test(SRC) && /proposal && hasEnrichment && !loading && _fitWarnings\.length > 0/.test(SRC), '22.2: Generate, Redo, Rescan and Short reply wait for "Write anyway"; a job with a saved letter shows its warning above it')
  assert(/This job needs <b>\{need\}<\/b> Connects/.test(SRC) && /data-testid="fit-planned-bid"/.test(SRC), '22.3: "This job needs N Connects" and the planned bid')
  assert(FW.connectsOverWarning(180, 30)?.code === 'connects_over' && FW.connectsOverWarning(100, 30) === null && FW.connectsOverWarning(170, 30) === null, '22.3: the warning says when a send would pass 200 (and 200 exactly is allowed)')
  assert(FW.connectsLevel(149) === 'ok' && FW.connectsLevel(150) === 'amber' && FW.connectsLevel(199) === 'amber' && FW.connectsLevel(200) === 'red', '22.3: amber at 150, red at 200')
  const app = fs.readFileSync(path.join(__dirname, '..', 'frontend', 'src', 'App.jsx'), 'utf8')
  assert(/data-testid="connects-chip"/.test(app) && /Connects today:/.test(app) && /connectsToday\.load/.test(app) && /fetch\('\/connects\/today'\)/.test(fs.readFileSync(path.join(__dirname, '..', 'frontend', 'src', 'lib', 'connectsToday.js'), 'utf8')) && /<ConnectsChip \/>/.test(app), '22.3: the header chip "Connects today: X / 200"')
  const vite = fs.readFileSync(path.join(__dirname, '..', 'frontend', 'vite.config.js'), 'utf8')
  assert(/'\/connects'/.test(vite) && /'\/fit'/.test(vite) && /'\/fit-spend'/.test(vite), 'vite proxy: /connects, /fit and /fit-spend reach the backend')
  const dash = fs.readFileSync(path.join(__dirname, '..', 'frontend', 'src', 'components', 'Dashboard.jsx'), 'utf8')
  const card = fs.readFileSync(path.join(__dirname, '..', 'frontend', 'src', 'components', 'FitSpendCard.jsx'), 'utf8')
  assert(/<FitSpendCard active=\{active\} \/>/.test(dash) && /Audit \$\{d\.audit_test\.new\.price\} test since/.test(card) && /Connects by week/.test(card) && /Hires and revenue by month/.test(card), 'Dashboard: the audit test line, the weekly Connects table and hires by month')
  const out = fs.readFileSync(path.join(__dirname, '..', 'frontend', 'src', 'components', 'Outcomes.jsx'), 'utf8')
  assert(/data-testid="hire-control"/.test(out) && /\/proposals\/\$\{p\.id\}\/hire/.test(out) && /retainer/.test(out), '22.6: the manual Hired control (value + hourly / fixed / retainer)')

  // ── 22.6 / 22.2 the backend keeps the meta on the generation ──────────────
  const gen = fs.readFileSync(path.join(__dirname, '..', 'api', 'main.py'), 'utf8')
  assert(/meta\.update\(_fit\.clean_fit\(data\)\)/.test(gen) && /meta\["audit_price"\] = _fit\.audit_price_offered\(text/.test(gen), 'backend: /generations stores fit_override, fit_warnings and audit_price')
  assert(/_fit\.fill_snapshot\(existing, _linked, submitted_at\)/.test(gen) && /_fit\.fill_snapshot\(p, _linked, submitted_at\)/.test(gen), 'backend: both submit branches copy them to the proposal')

  console.log(bad ? `\n${bad} FAILURES` : '\nall pass')
  process.exit(bad ? 1 : 0)
})()
