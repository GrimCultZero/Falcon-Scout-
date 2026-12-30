// Task 25 (owner, 2026-12-29): scan window, owner's work first, competition on the row, the applied job, the client's budget,
// prices that add up, the client's order, proof that is not on record, the Restart button on the first press.
// Run: node tests/task25.test.js      (25.1 and 25.4 are in client-risk, task24-analyser, fit-and-spend, test_letter_cleanup.py)
const fs = require('fs')
const path = require('path')
const { pathToFileURL } = require('url')
const ROOT = path.join(__dirname, '..')
const LIB = (f) => import(pathToFileURL(path.join(ROOT, 'frontend', 'src', 'lib', f)).href)
const read = (...p) => fs.readFileSync(path.join(ROOT, ...p), 'utf8').replace(/\r\n/g, '\n')
let bad = 0
const assert = (ok, msg) => { if (!ok) bad++; console.log(`${ok ? 'PASS' : 'FAIL'}  ${msg}`) }
const is = (a, b, msg) => assert(JSON.stringify(a) === JSON.stringify(b), `${msg}${JSON.stringify(a) === JSON.stringify(b) ? '' : `\n      got  ${JSON.stringify(a)}\n      want ${JSON.stringify(b)}`}`)
const res = (status, body) => ({ ok: status >= 200 && status < 300, status, json: async () => body, text: async () => (typeof body === 'string' ? body : JSON.stringify(body)) })
const tick = (ms = 5) => new Promise(r => setTimeout(r, ms))
const P30612 = `Google Ads Specialist for a roofing company
Budget: $750 audit; up to $2,500 total specialist fee.
Phase 1: independent audit of the account and a written plan. If the plan passes review, a 60-Day Growth Pilot follows (February - March).
Please include:
1. One post-migration case study
2. What you would do in the first 10 days
3. Your pricing for the audit and the pilot`
const L148 = `1. Closest home-services case:

FridgeFix (attached in profile highlights): Local PMax and Search for an appliance repair business.

2. In days 1-2, the audit below goes to you for review. Days 3-7, conversion tracking and campaign fixes go in, keeping raw conversions apart from qualified leads. Days 8-10, calls in Dialpad and records in HubSpot get matched back to campaigns.

3. For the February - March pilot, the audit fee is credited, so the first month is $550 and the second is $600. That's $1,300 in total including the audit, with weekly and monthly reports.

I can run a full audit of your Google Ads account within 1 working day for $150 flat, done entirely by hand.

Artem`

;(async () => {
  const S = await LIB('catchUpScan.js'), O = await LIB('ownerWork.js'), A = await LIB('appliedState.js'), B = await LIB('clientBudget.js')
  const R = await LIB('restart.js'), C = await LIB('connectsToday.js'), K = await LIB('clientRisk.js'), G = await LIB('letterGuards.js')
  const NOW = Date.parse('2026-12-29T20:00:00Z')

  // ── 25.2 ───────────────────────────────────────────────────────────────────
  const job = (o = {}) => ({ id: 30568, title: 'Google Ads', interviewing: 4, proposals: '15 to 20', enriched_at: '2026-12-29 18:25:00', ...o })
  let row = S.scanRow(job(), { score: 6, verdict: 'MAYBE', summary: 'x' })
  is(S.competitionLine(row, NOW), { stale: false, text: 'interviewing 4, applicants 15-20, read 1 h 35 min ago' }, '25.2 the row names interviewing, applicants and how old the read is')
  is(S.competitionLine(row, NOW + 40 * 60000), { stale: true, text: 'interviewing 4, applicants 15-20, read 2 h 15 min ago (may be out of date)' }, '25.2 older than 2 h: "may be out of date"')
  row = S.scanRow(job({ interviewing: null, proposals: null, enriched_at: null, captured_at: '2026-12-29 19:59:40' }), { score: 6 })
  is(S.competitionLine(row, NOW).text, 'interviewing unknown, applicants unknown, read just now', '25.2 no figures: said plainly; the feed\'s own time is used when the page was never read')
  const old = { score: 7, verdict: 'APPLY', summary: 's', ran_at: 'keep' }
  const re = K.recapScore(old, job())
  assert(re.score === 6 && re.verdict === 'MAYBE' && re.ran_at === 'keep' && K.recapText(re.recap) === 'was 7, now 6: 4 candidates interviewing', '25.2 job 30568: "was 7, now 6: 4 candidates interviewing"')
  assert(K.recapScore(re, job()) === null && K.recapScore(re, job({ interviewing: 0 })) === null && K.recapScore({ score: 3, verdict: 'SKIP' }, job()) === null, '25.2 never raised, and applied once')

  // ── 25.3 progress ──────────────────────────────────────────────────────────
  const T0 = 1_000_000_000
  const scan = (o = {}) => ({ phase: 'running', total: 34, done: 4, runStartedAt: 'r', timings: [20, 30, 40, 30].map(s => ({ seconds: s, run: 'r' })), current: { id: 1, title: 'J', startedAt: T0 }, rows: [], ...o })
  let p = S.scanProgress(scan(), T0 + 10000)
  assert(p.n === 5 && p.total === 34 && p.pct === 12 && p.avg === 30 && p.currentSeconds === 10 && p.leftSeconds === 30 * 30 - 10 && !p.slow, `25.3 "Scoring 5 of 34", 12%, time left from the average so far (${JSON.stringify(p)})`)
  assert(!S.scanProgress(scan(), T0 + 90000).slow && S.scanProgress(scan(), T0 + 91000).slow, '25.3 more than 3 times the average: slow')
  assert(S.scanProgress(scan({ timings: [], avgBefore: 44 }), T0).avg === 44 && S.scanProgress(scan({ timings: [] }), T0).avg === S.FALLBACK_SECONDS_PER_JOB, '25.3 before the first score: the average the confirmation used')
  is(S.scanEnding(scan({ phase: 'done', done: 34, rows: [{ score: 7 }, { score: 5 }, { score: 2 }] })), { tone: 'ok', title: 'Scan finished: 34 of 34 scored or checked, 2 jobs at 5+.', detail: '' }, '25.3 ending: finished')
  assert(/^Stopped by you after 4 of 34/.test(S.scanEnding(scan({ phase: 'stopped' })).title) && S.scanEnding(scan({ phase: 'stopped' })).tone === 'stopped', '25.3 ending: stopped by you')
  for (const [msg, code] of [['login expired: run `claude` then /login', 'login'], ['Claude usage limit reached: resets 3am', 'limit'], ['CLI bridge was offline and could not auto-start (Node.js missing from PATH?)', 'bridge'],
    ['CLI bridge timed out (analyser)', 'bridge'], ['Failed to fetch', 'backend'], ['The page was reloaded or closed while the scan was running.', 'reload'], ['Unexpected token', 'other']]) {
    const e = S.scanEnding(scan({ phase: 'failed', error: `Stopped at job 5 of 34 ("J"): ${msg}` }))
    assert(S.scanErrorReason(msg).code === code && e.tone === 'error' && /^Stopped by an error after 4 of 34: /.test(e.title) && e.detail.includes(msg), `25.3 ending: error, ${code} ("${e.title}")`)
  }
  assert(S.scanErrorReason('Stopped at job 5 of 34 ("Fix our bridge company SEO"): login expired: run `claude` then /login').code === 'login', '25.3 the reason is read from the error, sign-in first')
  assert(S.scanErrorReason('Stopped at job 5 of 34 ("Bridge repair site SEO"): Unexpected token. Every score before it is kept.').code === 'other', '25.3 a word in the job title is not the reason')
  is([S.scanChipText(scan()), S.scanChipText(scan({ phase: 'done', done: 34, rows: Array(6).fill({ score: 5 }) }))], ['Scan 5/34', 'Scan done: 6 jobs at 5+'], '25.3 the header chip, running and at the end')

  // the owner's work goes first
  const mem = () => { const m = new Map(); return { get length() { return m.size }, key: i => [...m.keys()][i], getItem: k => m.get(k) ?? null, setItem: (k, v) => m.set(k, v), removeItem: k => m.delete(k) } }
  const shared = mem()
  const w1 = O.createOwnerWork({ storage: shared }), w2 = O.createOwnerWork({ storage: shared })
  const end = w1.begin('Generate')
  is([w1.active(), w2.active()], [['Generate'], ['Generate']], '25.3 a Generate in one tab is seen by the scan in the other')
  let waited = false, told = null
  const waiting = w2.waitIdle({ pollMs: 2, onWait: (x) => { told = x } }).then(() => { waited = true })
  await tick(10); assert(!waited && told === 'Generate', '25.3 the scan waits while it runs'); end(); await waiting; assert(waited, '25.3 and goes on when it ends')
  shared.setItem(`${O.KEY_PREFIX}x`, JSON.stringify({ what: 'Analyse', at: Date.now() - O.STALE_MS - 1 }))
  assert(w1.active().length === 0 && shared.length === 0, '25.3 work left behind by a closed tab expires')
  await w1.run('Analyse', async () => { throw new Error('x') }).catch(() => {}); assert(w1.active().length === 0, '25.3 a failed call never blocks the scan')

  // a real run of the store
  const hAgo = (h) => new Date(Date.now() - h * 3600000).toISOString()
  const jobs = [1, 2, 3].map(i => ({ id: i, title: `Google Ads job ${i}`, captured_at: hAgo(1), posted_date: hAgo(1 + i / 10), description_full: 'Manage Google Ads', proposals: '5 to 10', payment_verified: true }))
  const mk = (claude) => async (url, o = {}) => {
    if (url.startsWith('/jobs?filter_type=hidden')) return res(200, [])
    if (url.startsWith('/jobs?')) return res(200, jobs)
    if (url === '/analysis-timing') return res(200, { provider: 'cli', count: 3, avg_seconds: 44 })
    if (/^\/jobs\/\d+$/.test(url)) return res(200, jobs.find(j => `/jobs/${j.id}` === url))
    if (url === '/claude') return claude(o)
    return res(200, o.method === 'POST' ? {} : [])
  }
  const reply = () => res(200, { content: [{ text: JSON.stringify({ score: 6, verdict: 'MAYBE', summary: 'Fits.', reasons: [], flags: [], key_points: [] }) }], stop_reason: 'end_turn' })
  const depsOf = (fetch, extra = {}) => ({ fetch, rulesForAnalyser: () => [], friendlyApiError: (d) => String(d), recordViolations: () => {}, ...extra })
  const log = console.log; const hush = async (fn) => { console.log = () => {}; const w = console.warn; console.warn = () => {}; try { await fn() } finally { console.log = log; console.warn = w } }
  let st = S.createCatchUpStore(), calls = 0
  let f = mk(() => { calls++; return reply() })
  await st.prepare('quick', { fetch: f })
  const mine = O.createOwnerWork(); let endMine = null
  await hush(async () => {
    const run = st.start(depsOf(f, { waitForOwner: (o) => mine.waitIdle({ ...o, pollMs: 2 }) }))
    endMine = mine.begin('Generate')
    await tick(30)
    const s = st.getState().scan
    globalThis.__w = [calls, s.waitingFor, s.phase]
    st.setView('min'); endMine(); await run
  })
  assert(__w[0] <= 1 && __w[1] === 'Generate' && __w[2] === 'running', `25.3 the scan does not start its next job while his Generate runs (${__w})`)
  assert(st.getState().scan.phase === 'done' && calls === 3 && st.getState().view === 'min' && st.getState().seen === false, '25.3 it then scores every job; minimised, the result stays unseen')
  st.setView('open'); assert(st.getState().seen === true, '25.3 opening the panel marks the result as seen')
  assert(st.patchRow(1, { applied: true }) && st.getState().scan.rows.find(r => r.id === 1).applied && !st.patchRow(99, {}), '25.7 a sent job is marked in the scan results')
  st = S.createCatchUpStore(); await st.prepare('quick', { fetch: f }); const hold = mine.begin('Analyse')
  await hush(async () => { const run = st.start(depsOf(f, { waitForOwner: (o) => mine.waitIdle({ ...o, pollMs: 2 }) })); await tick(10); st.stop(); await run }); hold()
  assert(st.getState().scan.phase === 'stopped' && st.getState().scan.done === 0 && !st.getState().scan.error, '25.3 Stop works while the scan waits')
  st = S.createCatchUpStore(); f = mk(() => res(502, { detail: 'login expired: run `claude` then /login' })); await st.prepare('quick', { fetch: f })
  await hush(() => st.start(depsOf(f)))
  assert(st.getState().scan.phase === 'failed' && /the Claude sign-in expired/.test(S.scanEnding(st.getState().scan).title), `25.3 a real run that hits an expired sign-in says so: "${S.scanEnding(st.getState().scan).title}"`)

  // ── 25.7 ───────────────────────────────────────────────────────────────────
  const P542 = { id: 542, job_id: 30556, status: 'sent', submitted_at: '2026-12-29T19:14:05', bid_amount: '16', bid_currency: 'Connects', connects_bid: 16 }
  is(A.appliedLine(P542, NOW), 'APPLIED 29 Dec, 21:14 - 16 Connects - status: sent', '25.7 job 30556, proposal #542: the banner, Kyiv time')
  is(A.appliedLine({ ...P542, status: 'replied', connects_bid: null, bid_amount: '750', bid_currency: 'USD' }, NOW), 'APPLIED 29 Dec, 21:14 - status: replied', '25.7 the status follows; a dollar bid is never shown as Connects')
  is(A.appliedLine({ ...P542, submitted_at: '2025-12-29T19:14:05' }, NOW), 'APPLIED 29 Dec 2025, 21:14 - 16 Connects - status: sent', '25.7 another year is named')
  assert(A.isApplied('sent') && A.isApplied('ghosted') && !A.isApplied('draft') && !A.isApplied(null), '25.7 a draft is not applied')
  is(A.sentProposal([{ id: 1, status: 'draft' }, P542, { id: 3, status: 'viewed', submitted_at: '2026-12-01T10:00:00' }]).id, 542, '25.7 the newest sent proposal')
  is(A.markAppliedBody(5, '12', new Date(NOW)), { job_id: 5, bid_amount: '12', bid_currency: 'Connects', submitted_at: '2026-12-29T20:00:00.000Z' }, '25.7 "Mark as applied" sends the Connects typed by hand')
  let n = 0; const ct = C.createConnectsToday({ fetch: async () => { await tick(3); return res(200, { spent: ++n * 16, limit: 200 }) } })
  const seen = []; ct.subscribe(() => seen.push(['chip', ct.get().spent])); ct.subscribe(() => seen.push(['panel', ct.get().spent]))
  ct.load(); await ct.load()
  is(seen, [['chip', 16], ['panel', 16], ['chip', 32], ['panel', 32]], '25.7 chip and panel change together, and a load during a load reads again')
  const jd = read('frontend', 'src', 'components', 'JobDetail.jsx')
  assert(/\{!locked && proposal && hasEnrichment && \(\n        <div style=\{\{\n          display: 'flex', gap: 8, flexWrap: 'wrap', flexShrink: 0,/.test(jd) && /\{!locked && \(!proposal \|\| !hasEnrichment\)/.test(jd) && /useMemo\(\(\) => applied \? \[\]/.test(jd), '25.7 once applied: no Generate, no Apply / Redo / Short reply row, no crowded or must-have warning')
  assert(/const applied = !!appliedProposal \|\| isApplied\(job\?\.proposal_status\)/.test(jd), '25.7 Generate never flashes on an applied job while its proposal loads')
  assert(/keepText \? \{\} : \{ sent_text: _sendText \}/.test(jd), '25.7 saving a status from the applied view never touches the sent text')
  assert(!/fetch\('\/connects\/today'\)/.test(jd + read('frontend', 'src', 'App.jsx')), '25.7 one Connects figure for the whole page')

  // ── 25.5 budget and prices ─────────────────────────────────────────────────
  let b = B.clientAuditBudget(P30612)
  assert(b && b.kind === 'ppc' && b.amount === 750, '25.5 job 30612: the client\'s audit budget is read')
  is(B.clientBudgetNote(b), "Client's audit budget: $750. Your standard price: $150. Which price should the letter use?", '25.5 the note, word for word')
  is(B.clientAuditBudget('Google Ads audit needed.\n**Initial independent audit:** A$1,000–A$1,500, fixed price.')?.label, 'A$1,000-1,500', '25.5 a range in another currency')
  for (const t of ['We sell a $1,500 Google Ads audit to local shops. Need a closer.', 'Google Ads audit, budget $100 for the audit.', '$400 commission for each closed SEO audit', 'We paid $900 for an audit by our last agency. Google Ads.', 'Google Ads help. $2,500 total specialist fee.', '$2,000 per month Google Ads audit and management'])
    assert(B.clientAuditBudget(t) === null, `25.5 no question for: "${t}"`)
  is([B.chosenAuditPrice(b, '300'), B.chosenAuditPrice(b, ''), B.chosenAuditPrice(b, null), B.chosenAuditPrice(b, '-5')], [300, 150, 150, 150], '25.5 only his own number changes the price')
  is(B.pricesBlock({ months: B.pilotMonths(P30612) }).text, 'Google Ads audit: $150\nFirst month (audit fee credited): $550\nSecond month: $600\nTotal: $1,300', '25.5 the lines for a 60-day pilot')
  const block = (o) => B.pricesBlock(o).text
  const letter = `Hi.\n\n3. Pricing:\n${block({ months: 2 })}\n\nI can run the audit within 1 working day.`
  assert(B.applyAuditPrice(letter, { price: 150 }) === letter, '25.5 standard price chosen: nothing changes')
  is(B.applyAuditPrice(letter, { price: 300 }).match(/Google[\s\S]*?Total.*/)[0], 'Google Ads audit: $300\nFirst month (audit fee credited): $400\nSecond month: $600\nTotal: $1,300', '25.5 $300: the credit and the total follow')
  is(B.applyAuditPrice(letter, { price: 750 }).match(/Google[\s\S]*?Total.*/)[0], 'Google Ads audit: $750\nFirst month (audit fee credited): $0\nSecond month (audit fee credited): $550\nTotal: $1,300', '25.5 $750: the credit reaches the second month')
  is(B.applyAuditPrice('The audit is $150 flat. If we continue, the $150 is credited, so the first month is $550, then $600 a month. Your $150/day spend stays.', { price: 300 }), 'The audit is $300 flat. If we continue, the $300 is credited, so the first month is $400, then $600 a month. Your $150/day spend stays.', '25.5 the same in a sentence; ad spend is left alone')
  for (const months of [1, 2, 3, 6]) for (const auditPrice of [150, 300, 750, 1400]) for (const openEnded of [false, true])
    if (B.priceMathWrong(block({ months, auditPrice, openEnded }))) assert(false, `25.5 computed lines add up (${months}, ${auditPrice}, ${openEnded})`)
  assert(!B.priceMathWrong('150 + 550 + 600 = 1,300') && !!B.priceMathWrong('150 + 550 + 600 = 1,450'), '25.5 priceMathWrong: 1,300 passes, 1,450 fires (equation)')
  const lines = (t) => `Google Ads audit: $150\nFirst month (audit fee credited): $550\nSecond month: $600\nTotal: ${t}`
  is([B.priceMathWrong(lines('$1,300')), B.priceMathWrong(lines('$1,450'))], [null, { stated: 1450, sum: 1300 }], '25.5 priceMathWrong: 1,300 passes, 1,450 fires (lines)')
  assert(!B.priceMathWrong('Audit: $150\nFirst month: $700\nAudit credit: -$150\nSecond month: $600\nTotal: $1,300') && !!B.priceMathWrong('Audit: $150\nFirst month: $700\nSecond month: $600\nTotal: $1,300'), '25.5 the credit counts in the sum')
  assert(!B.priceMathWrong(L148) && !!B.priceMathWrong(L148.replace('$1,300', '$1,450')), '25.5 prose totals are checked too (the real 30612 letter)')
  assert(B.pricesInProse(L148) && !B.pricesInProse(letter), '25.5 prices left in a sentence are seen')
  assert(B.pricesNote(P30612, { asksRate: true }).includes('Total: $1,300') && B.pricesNote(P30612, { asksRate: false }) === '' && B.pricesNote('Google Ads audit, one time', { asksRate: true }) === '', '25.5 the price lines go into the prompt only when pricing is asked and more than one price is due')
  assert(/\$300 flat/.test(B.feesWithAuditPrice('Google Ads audit: $150 flat. first month is $550. Never write $300 for the audit: that was the old price.', 300)) && !/old price/.test(B.feesWithAuditPrice('x $150 Never write $300 for the audit: that was the old price.', 300)), '25.5 the chat keeps his price')
  is(B.dropChosenPrice(['staleAuditPrice', 'x'], 300), ['x'], '25.5 a chosen $300 is not the stale $300')
  const fee = 'After the audit ($300 flat), ongoing management is $400 a month for the first month.'
  assert(G.findOffStandardOngoingFee(fee, { postingText: 'Google Ads' }) && !G.findOffStandardOngoingFee(fee, { postingText: 'Google Ads', allowed: B.monthsAfterAudit(300, 2) }), '25.5 his own first-month figure is not flagged')
  // order
  assert(/plan passes/.test(B.postingGatesChanges(P30612)) && B.postingGatesChanges('We need Google Ads management and ongoing optimization.') === '' && /NOTHING changes in the account before the client approves/.test(B.sequenceNote(P30612)), '25.5 the client\'s order is read and put in the prompt')
  assert(/Days 3-7/.test(B.changesBeforeApproval(L148, P30612)), `25.5 the real 30612 letter fires: "${B.changesBeforeApproval(L148, P30612)}"`)
  assert(!B.changesBeforeApproval('Days 1-3: the audit. Days 4-6: findings and a written plan of proposed fixes. Days 7-10: your review and approval; nothing in the account changes before that. After you approve, week 3 the fixes go in.', P30612), '25.5 a plan in the client\'s order is quiet')
  // proof
  is(B.proofNotOnRecordText(B.proofNotOnRecord(P30612)), 'The client asks for: one post-migration case study. None on record.', '25.5 the missing proof, word for word')
  for (const t of ['Please include one relevant case study.', 'Share 2-3 Google Ads case studies with results', 'Send your strongest case study', 'Include an ecommerce case study'])
    is(B.proofNotOnRecord(t), [], `25.5 on record or generic, no note: "${t}"`)
  assert(B.claimsProofNotOnRecord(L148, P30612) && !B.claimsProofNotOnRecord('FridgeFix is a local appliance repair business: cost per conversion dropped 92%.', P30612), '25.5 "Closest home-services case" as the answer is recorded; a case on its own terms is not')
  is(B.budgetChecks(L148.replace('$1,300', '$1,450'), { postingText: P30612, priceLines: true }), ['priceMathWrong', 'pricesNotItemised', 'changesBeforeApproval', 'proofNotOnRecordClaimed'], '25.5 the four record-only codes')

  // ── 25.6 ───────────────────────────────────────────────────────────────────
  const H = (boot, last) => ({ admin: { boot_id: boot, token: 'tok', restart_last: last } })
  const never = () => new Promise(() => {})
  let log6 = []
  const F = (map) => async (url, o = {}) => { const k = `${o.method || 'GET'} ${url.replace(/\?t=\d+/, '')}`; log6.push(k); const v = map(k, log6.length); if (v instanceof Error) throw v; return v }
  let r = await R.pressRestart(F(k => (k.startsWith('POST') ? res(202, {}) : res(200, H('a')))))
  assert(r.ok && r.prevBoot === 'a' && log6.filter(k => k.startsWith('POST')).length === 1, '25.6 one press, one request')
  log6 = []; r = await R.pressRestart(F((k, i) => (k.startsWith('POST') ? (i < 3 ? new Error('Failed to fetch') : res(202, {})) : res(200, H('a')))))
  assert(r.ok && log6.filter(k => k.startsWith('POST')).length === 2, '25.6 a request lost on the way is sent once more')
  log6 = []; r = await R.pressRestart(F(k => (k.startsWith('POST') ? never() : res(200, H('a')))), { postMs: 10 })
  assert(!r.ok && /no answer in/.test(r.error), `25.6 a request that is never answered ends with a reason ("${r.error}")`)
  r = await R.pressRestart(F(never), { healthMs: 10 }); assert(!r.ok && /backend did not answer/.test(r.error), '25.6 a backend that never answers: said, not a silent dialog')
  r = await R.pressRestart(F(k => (k.startsWith('POST') ? res(409, { detail: 'only the live backend' }) : res(200, H('a'))))); assert(!r.ok && r.error === 'only the live backend', '25.6 a refusal is shown at once')
  const late = (o) => R.lateReason({ startedAt: 0, now: 61000, prevBoot: 'a', ...o })
  assert(R.lateReason({ startedAt: 0, now: 59000, prevBoot: 'a', health: null }) === '' && /not come back/.test(late({ health: null })) && /old backend is still running.*"STOP: x"/.test(late({ health: H('a', 'STOP: x') })) && /page server on :5180/.test(late({ health: H('b'), pageOk: false })), '25.6 after 60 s the page says why')
  const rb = read('frontend', 'src', 'components', 'RestartButton.jsx')
  assert(rb.indexOf('{BUTTONS}') < rb.indexOf('data-testid="restart-busy"') && /width: 130/.test(rb) && /The restart has not happened after 60 s/.test(rb), '25.6 what the check finds is drawn below the buttons, so they never move under the pointer')
  const cu = read('frontend', 'src', 'components', 'CatchUpScan.jsx')
  assert(/beforeunload/.test(cu) && /allowUnload\(\); window\.location\.reload\(\)/.test(rb), '25.3 reloading during a scan asks first; the Restart button has asked already')
  { const ap = read('frontend', 'src', 'App.jsx'); assert(ap.indexOf('<ScanHeaderChip />') > 0 && ap.indexOf('<ScanHeaderChip />') < ap.indexOf('{/* View tabs */}'), '25.3 the scan chip sits left of the tabs, where every window width shows it') }
  assert(!/upwork\.com/.test(cu + read('frontend', 'src', 'components', 'AppliedBanner.jsx')), 'nothing here opens Upwork')

  console.log(bad ? `\n${bad} FAILURES` : '\nall pass')
  process.exit(bad ? 1 : 0)
})().catch((e) => { console.log('FAIL  test crashed: ' + (e && e.stack || e)); process.exit(1) })
