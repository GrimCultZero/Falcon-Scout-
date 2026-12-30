// Task 24.1 - 24.3 (owner, 2026-12-28): the audit rule changes money only; a mandatory experience no case covers caps
// the score at 4; instructions written for the model never reach the screen. The REAL runJobAnalysis runs here with a
// stubbed /claude answer, so the guards are tested in the order the app runs them.
const path = require('path')
const { pathToFileURL } = require('url')
const LIB = (f) => pathToFileURL(path.join(__dirname, '..', 'frontend', 'src', 'lib', f)).href
let bad = 0
const log = console.log
const assert = (ok, msg) => { if (!ok) bad++; log(`${ok ? 'PASS' : 'FAIL'}  ${msg}`) }

;(async () => {
  const A = await import(LIB('analyseJob.js'))
  const F = await import(LIB('fitWarnings.js'))
  let sent = null
  const run = async (job, answer) => {
    const fetch = async (url, opts) => {
      if (String(url).startsWith('/claude')) {
        sent = JSON.parse(opts.body)
        const a = typeof answer === 'function' ? answer(sent) : answer
        return { ok: true, json: async () => ({ content: [{ type: 'text', text: JSON.stringify(a) }] }) }
      }
      return { ok: true, json: async () => (String(url).startsWith('/feed-config') ? {} : []) }
    }
    console.log = () => {}
    try { return (await A.runJobAnalysis(job, { deps: { fetch, rulesForAnalyser: (r) => r } })).parsed } finally { console.log = log }
  }
  const audit = (o = {}) => ({ id: 1, title: 'Google Ads Account Audit', description_full: 'We need a written audit of our Google Ads account for our online shop.',
    hourly_rate_min: 8, hourly_rate_max: 15, avg_rate: 9, payment_verified: true, client_country: 'United States', proposals: '5 to 10', ...o })
  const ans = (o = {}) => ({ verdict: 'APPLY', score: 8, summary: 'Good fit.', key_points: [], reasons: ['Audit is the flagship.'], flags: [], lowered_by: [], must_have_unmet: [], ...o })
  const userText = () => sent.messages[0].content

  // ── 24.1: money and size only ──
  let p = await run(audit(), ans())
  assert(p.verdict === 'APPLY' && p.score === 8, 'a clean audit job with a low rate keeps the model\'s 8')
  assert(!p.flags.some((f) => /rate.?floor/i.test(f)), '…and carries no rate-floor flag')
  assert(/SHOW: Audit job: your \$150 fixed-price audit fits; the hourly rate does not matter here\./.test(userText()), 'the audit flag is a plain SHOW line with its order in a NOTE')
  assert(!/always worth applying|ALWAYS APPLICABLE|ONE exception|score 7-9 unless/i.test(sent.system + userText()), '"always worth applying to", the forced APPLY 7-9 and the "ONE exception" wording are gone')
  assert(/a clean audit job normally scores 7-9 on its merits/i.test(sent.system), 'the prompt says a clean audit normally scores 7-9 on merit')
  assert(!/Client (historical )?avg rate|FAR below/.test(userText()), 'an audit job gets no rate-floor note')

  p = await run(audit(), ans({ verdict: 'SKIP', score: 3, lowered_by: ['rate', 'small_scope'], reasons: ['Rate-floor risk dominates.'], flags: ['Rate-floor risk'] }))
  assert(p.verdict === 'APPLY' && p.score === 7, 'lowered only by the rate and the size -> raised to APPLY 7')
  assert(p.flags.some((f) => /^Score raised to 7\/10/.test(f)) && !p.flags.concat(p.reasons).some((f) => /rate-floor|always worth|standing policy/i.test(f)), '…with a plain line, the rate noise removed and no "standing policy" text')
  for (const why of [['fit'], ['rate', 'proof'], ['competition'], ['client_risk'], ['experience'], ['live_session'], []]) {
    p = await run(audit(), ans({ verdict: 'SKIP', score: 3, lowered_by: why }))
    assert(p.verdict === 'SKIP' && p.score === 3, `lowered by ${JSON.stringify(why)} -> stays SKIP 3`)
  }
  p = await run(audit(), { verdict: 'MAYBE', score: 5, summary: 's', reasons: [], flags: [] })
  assert(p.verdict === 'MAYBE' && p.score === 5, 'no "lowered_by" in the answer -> unknown reason -> left alone')

  p = await run(audit({ proposals: '50+' }), ans({ score: 9 }))
  assert(p.score === 6 && p.verdict === 'MAYBE' && p.flags.some((f) => /Score capped at 6\/10/.test(f)), 'an audit job with 50+ applicants gets the same ceiling as any job')
  p = await run(audit({ proposals: '50+', interviewing: 3 }), ans({ verdict: 'SKIP', score: 3, lowered_by: ['rate'] }))
  assert(p.score === 4 && p.verdict === 'SKIP', 'the money override runs first; the competition ceiling still applies on top')

  // ── 24.2: a mandatory niche no case covers ──
  const THERAPY = audit({ title: 'Google Ads Expert For Mental Health Therapist', proposals: 'Less than 5',
    description_full: 'We want an audit of our existing Google Ads account.\n**Non-negotiable:** You must have successfully managed Google Ads for MULTIPLE therapists or private therapy practices within the last two years. Experience from five years ago is not enough.' })
  let note = ''
  p = await run(THERAPY, (body) => {
    note = body.messages[0].content.match(/NOTE: (This is a Google Ads[^\n]+)/)[1]
    return ans({ score: 7, summary: `APPLY only on paper. ${note.slice(0, 160)}.`, flags: [note, 'Doesn\'t meet preferred: Location: United States'],
      reasons: ['The client is solid.', 'Any proposal should state plainly that there is no therapist case and lead with tracking.'] })
  })
  assert(p.verdict === 'SKIP' && p.score <= 4, 'job 30226 shape: SKIP, score at most 4, the audit override cannot lift it')
  assert(/^MUST-HAVE MISSING: managed Google Ads for MULTIPLE therapists or private therapy practices within the last two years$/.test(p.flags[0]), `MUST-HAVE MISSING comes first, in the client's own words: ${p.flags[0]}`)
  assert(!JSON.stringify(p).includes('NATURE of an audit') && !JSON.stringify(p).includes('lowered_by",') && !p.flags.concat(p.reasons, [p.summary]).some((s) => /sold as a FIXED|hourly rate floor does not apply: no deduction/i.test(s)), 'an instruction the model copied into flags or the summary is removed')
  assert(p.flags.some((f) => /^Audit job:/.test(f)), '…and the copied flag becomes its plain SHOW line')
  assert(!p.reasons.concat(p.flags).some((s) => /there is no therapist case/i.test(s)) && p.reasons.includes('The client is solid.'), 'advice to admit the gap in the letter is removed; the rest stays')
  assert(p.must_have_misses && p.must_have_misses.length === 1 && !('must_have_unmet' in p), 'the verified misses are stored on the analysis for the fit panel')
  assert(F.fitWarnings(THERAPY).some((w) => w.code === 'must_have' && w.items[0].niche === 'therapy'), 'the fit panel shows it too (deterministic)')

  // soft wishes, general skills and covered niches are not misses
  for (const line of ['Experience with dental practices is a plus.', 'Ideally you have worked with law firms.', 'Nice to have: SaaS experience.',
    'GoHighLevel experience is a big plus.', 'You must have Google Ads experience.', 'Must know GA4 and GTM.', 'You must have experience with ecommerce brands.',
    'Proven experience in healthcare or SaaS is required.', 'Only apply if you have experience with local service businesses such as dental offices.',
    'We are a dental practice. You must have Google Ads experience.', 'Must have experience managing Google Ads for our SaaS product.']) {
    assert(F.experienceMisses(line).length === 0, `no miss: "${line}"`)
  }
  for (const line of ['You must have experience with dental practices.', 'Only apply if you have run ads for law firms.', 'Required: experience with B2B SaaS.',
    'Do not apply unless you have managed Amazon PPC.', 'Non-negotiable: a track record with nonprofits.', 'Requirements:\n- Proven experience with Squarespace websites.',
    'Must-haves:\n\n- Previous work with casino brands']) {
    assert(F.experienceMisses(line).length === 1, `miss: ${JSON.stringify(line)}`)
  }
  p = await run(audit({ description_full: 'Written audit of our Google Ads account. Experience with dental practices is a plus.' }), ans())
  assert(p.score === 8 && !p.flags.some((f) => /MUST-HAVE MISSING/.test(f)), 'a soft preference: no must-have miss')

  // the analyser's own item: only verified quotes count
  const post = 'We sell accessories for firearms online.\nYou must have experience marketing firearms accessories.\nYou must have Google Ads experience.\nKnowing our market is a plus.'
  const V = (quote) => F.verifiedMustHaveUnmet([{ quote, why: 'x' }], post)
  assert(V('You must have experience marketing firearms accessories').length === 1, 'a quoted mandatory niche outside the word list is accepted')
  assert(V('You must have experience selling firearms to the military').length === 0, 'words that are not in the posting are rejected')
  assert(V('You must have Google Ads experience').length === 0, 'a general skill is rejected')
  assert(V('We sell accessories for firearms online').length === 0, 'a sentence that demands nothing is rejected')
  assert(V('Knowing our market is a plus').length === 0, 'a soft wish is rejected')
  p = await run({ ...audit({ title: 'Audit', description_full: post }) }, ans({ must_have_unmet: [{ quote: 'You must have experience marketing firearms accessories', why: 'no firearms case' }] }))
  assert(p.verdict === 'SKIP' && p.score === 4 && /^MUST-HAVE MISSING: experience marketing firearms accessories/.test(p.flags[0]), 'a verified analyser item caps the score at 4 as a SKIP')

  // the older phrase-table misses keep their MAYBE
  p = await run(audit({ description_full: 'Google Ads audit needed. Native German speaker required.' }), ans())
  assert(p.verdict === 'MAYBE' && p.score === 4, 'a phrase-table must-have (not experience) caps at 4 and stays MAYBE')

  // ── 24.3: every shown line is plain ──
  p = await run({ id: 2, title: 'Google Ads manager', description_full: 'Manage our search campaigns. We also want an AI chatbot on the site.', hourly_rate_min: 20, hourly_rate_max: 40, avg_rate: 12,
    payment_verified: false, client_country: 'Germany', interviewing: 6, proposals: '50+', boost_bids: [{ rank: 1, connects: 120 }] }, ans())
  const shows = [...userText().matchAll(/SHOW: ([^\n]+)/g)].map((m) => m[1])
  assert(shows.length >= 5 && shows.every((s) => s.length <= 140 && !/verdict|deduct|cap\b|points?\b|do not|must include|NOT a/i.test(s)), `every SHOW line is short and carries no order: ${JSON.stringify(shows)}`)

  // 25.1 (job 30568): scoring instructions copied into a flag are stripped; ordinary text with numbers stays
  const { stripPointsNote } = await import(require('url').pathToFileURL(path.join(__dirname, '../frontend/src/lib/analyseJob.js')).href)
  const S = [
    ['Client already interviewing 4 candidates, funnel is filling: -2 points, score at most 7', 'Client already interviewing 4 candidates, funnel is filling'],
    ['Crowded: 50+ applicants (-1 point, score at most 6).', 'Crowded: 50+ applicants.'],
    ['Client already interviewing 4 candidates — funnel is filling, -2 points.', 'Client already interviewing 4 candidates — funnel is filling.'],
    ['Heavy boost competition: top bid 120 Connects, -1 point', 'Heavy boost competition: top bid 120 Connects'],
  ]
  for (const [a, b] of S) assert(stripPointsNote(a) === b, `25.1: "${a}" -> "${stripPointsNote(a)}"`)
  for (const t of ['-92% cost per conversion on FridgeFix.', 'Client wants 3 points of contact.', 'Lighthouse score of 45 to 90, a 5-star rating.', 'Budget $2,500; 4 candidates interviewing.']) assert(stripPointsNote(t) === t, `25.1: left alone: "${t}"`)
  p = await run({ id: 3, title: 'Google Ads manager', description_full: 'Manage our campaigns.', hourly_rate_max: 60, payment_verified: true, interviewing: 4, proposals: '15 to 20' },
    ans({ score: 7, flags: ['Client already interviewing 4 candidates, funnel is filling: -2 points, score at most 7'] }))
  assert(p.verdict === 'MAYBE' && p.score === 6 && !p.flags.some((f) => /points|score at most/i.test(f)), `25.1: the 30568 shape is MAYBE 6 with plain flags: ${JSON.stringify(p.flags)}`)

  // the fit panel lives in ProposalColumn, which must be GIVEN the analysis (a bare `analysis` there crashed the job page)
  const jsx = require('fs').readFileSync(path.join(__dirname, '../frontend/src/components/JobDetail.jsx'), 'utf8')
  const sig = jsx.slice(jsx.indexOf('function ProposalColumn('), jsx.indexOf('function ProposalColumn(') + 400)
  assert(/analysis = null/.test(sig) && /<ProposalColumn[\s\S]{0,300}analysis=\{/.test(jsx), 'ProposalColumn receives the analysis')

  log(bad ? `\n${bad} FAILED` : '\nall passed')
  process.exit(bad ? 1 : 0)
})()
