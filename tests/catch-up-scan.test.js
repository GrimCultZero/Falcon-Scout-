// Catch-up scan (Task 12, owner design 2026-12-08): job selection, ranking, the 50+ tag, the bid warning, stop/resume,
// failure handling, and that the scan path never enriches or touches an Upwork page.
// See frontend/src/lib/catchUpScan.js and frontend/src/lib/analyseJob.js.
// Run: node tests/catch-up-scan.test.js
const fs = require('fs')
const path = require('path')
const { pathToFileURL } = require('url')
const ROOT = path.join(__dirname, '..')
const LIB = (f) => pathToFileURL(path.join(ROOT, 'frontend', 'src', 'lib', f)).href
let bad = 0
const assert = (ok, msg) => { if (!ok) bad++; console.log(`${ok ? 'PASS' : 'FAIL'}  ${msg}`) }

const NOW = Date.parse('2026-12-08T22:00:00Z')
const hAgo = (h) => new Date(NOW - h * 3600000).toISOString().replace('T', ' ').replace('Z', '')   // DB style: UTC, no zone
const job = (id, o = {}) => ({ id, title: `Google Ads job ${id}`, captured_at: hAgo(1), posted_date: new Date(NOW - 3600000).toISOString(),
  description_full: 'Manage our Google Ads search campaigns.', proposals: '5 to 10', client_country: 'Canada', payment_verified: true,
  hourly_rate_min: 30, hourly_rate_max: 50, client_total_spent_detail: '$12K total spent', ...o })

;(async () => {
  const S = await import(LIB('catchUpScan.js'))
  const A = await import(LIB('analyseJob.js'))
  const origLog = console.log
  const quiet = (fn) => async (...a) => { console.log = (m, ...r) => { if (/^(PASS|FAIL)/.test(String(m))) origLog(m, ...r) }; try { return await fn(...a) } finally { console.log = origLog } }

  // ── 12.2 selection: window, skip rules, reuse ──────────────────────────────
  const visible = [
    job(1, { captured_at: hAgo(0.5) }),
    job(2, { captured_at: hAgo(2.9) }),
    job(3, { captured_at: hAgo(3.1) }),                          // outside 3 h, inside 12 h
    job(4, { captured_at: hAgo(13) }),                           // outside 12 h
    job(5, { proposal_status: 'sent' }),                         // applied
    job(6, { starred: true, starred_at: hAgo(1) }),              // starred = done
    job(7, { opened_at: hAgo(0.2) }),                            // the owner opened it
    job(8, { last_analysis: { verdict: 'APPLY', score: 8, summary: 'Good. More.' }, last_analysis_at: hAgo(0.3) }),  // analysed
    job(9, { proposals: '50+' }),                                // 50+ is NOT a skip reason
  ]
  const hidden = [job(10, { hidden_at: hAgo(0.1) }), job(11, { hidden_at: hAgo(0.1), captured_at: hAgo(20) })]
  let sel = S.selectScanJobs(visible, hidden, { hours: 3, now: NOW })
  const ids = (xs) => xs.map(x => x.id).sort((a, b) => a - b).join(',')
  assert(ids(sel.queue) === '1,2,9', `Quick scan (3 h) queues the unread, unanalysed jobs only: got ${ids(sel.queue)}`)
  const reasons = Object.fromEntries(sel.skipped.map(s => [s.id, s.reason]))
  assert(reasons[5] === 'applied' && reasons[6] === 'starred (done)' && reasons[7] === 'opened' && reasons[8] === 'already analysed' && reasons[10] === 'hidden',
    'skip reasons: applied / starred / opened / already analysed / hidden')
  assert(!(3 in reasons) && !(4 in reasons) && !(11 in reasons), 'jobs outside the window are neither scored nor counted as skipped')
  assert(ids(sel.reused) === '8', 'an already-analysed job is reused (its score goes into the results), not re-scored')
  sel = S.selectScanJobs(visible, hidden, { hours: 12, now: NOW })
  assert(ids(sel.queue) === '1,2,3,9', 'Overnight scan (12 h) adds the 3.1 h-old job and still not the 13 h-old one')
  assert(sel.queue[0].id === 1, 'the queue starts with the newest posting')
  sel = S.selectScanJobs(visible, hidden, { hours: 12, now: NOW, max: 2 })
  assert(sel.queue.length === 2 && sel.remainder.length === 2 && !sel.skipped.some(s => /limit|cap/.test(s.reason)),
    'a max caps the queue; the rest wait in the remainder (not counted as skipped)')
  assert(S.skipReason(job(1, { proposal_status: 'sent', opened_at: hAgo(1), last_analysis_at: hAgo(1) })) === 'applied', 'applied wins over opened and analysed')
  assert(S.skippedSummary([{ reason: 'opened' }, { reason: 'opened' }, { reason: 'hidden' }]) === '2 opened, 1 hidden', 'skipped summary counts per reason')

  // ── 13.1 title lane: the scan scores only titles in the owner's lanes ─────
  const junk = ['B2B Phone Sales Representative – AI Technology for the Construction Industry | Base + Performance', 'Need Wix Designer / Wix Website Designer / Wix Expert for Wix Studio Audit & Wix Website Redesign',
    'WordPress Developer Needed', 'Ecommerce management, ebay , etsy, amazon', 'Customer Success Manager - – Multiple Agency Opportunities',
    'US based PR Specialist for Kitchen, Home & Beauty Brands (part-time)', 'B2B Phone Sales Representative', 'Need Wix Designer', 'Customer Success Manager', 'US based PR Specialist']
  for (const t of junk) assert(!S.titleInLane(t) && S.skipReason(job(1, { title: t })) === 'title not SEO / GEO / Google Ads', `junk title skipped: "${t}"`)
  // 20 real titles from the live feed's last 12 h (DB copy, 2026-12-09)
  const real = ['Google Ads Media Buyer', 'Local Search Optimization | Google Maps & Organic SEO', 'Senior AI Search Optimisation Specialist — GEO, AEO & Technical SEO.',
    'Fix Google Ads Advertiser Verification & Launch Initial Campaign', 'Backlink Building for Website', 'SEM and PPC Advertising Specialist',
    'Paid Media Manager for Google and Meta Ads', 'Framer Website Improvements and Local SEO', 'WordPress Technical SEO, GA4 Analytics, Conversion Tracking and MemberPress Optimisation',
    'AEO / Technical SEO Consultant: Markdown (.md) Page Versions + llms.txt for an HTML Website', 'Local SEO & Google Maps Heatmap Specialist – Geo-Grid Audit and Ranking Strategy',
    'Google Ads Specialist (Shopping/PMax) - E-commerce, 20h/week', 'Get My Management Privileges Back on my Google Business Profile', 'Google Business Profile (GMB) Specialist – USA Market',
    'Off-Page SEO: Looking For Link Building + Brand Mentions', 'WordPress SEO Fix for WooCommerce Store — Search Console, Rank Math & Indexing (79 Products)',
    'Written review of a Google Search Ads setup for therapy practices (fixed USD 275, no call)', 'Google Ad Management - PPC', 'SEO/PPC Specialist for Ads', 'Google Ads  Manager']
  assert(real.length === 20, '20 real titles in the list')
  for (const t of real) assert(S.titleInLane(t) && S.skipReason(job(1, { title: t })) === null, `real lane title scored: "${t}"`)
  for (const t of ['Senior Amazon PPC Specialist', 'Senior Amazon PPC Specialist - Proven Brand Scaling Experience', 'Amazon PPC Management Specialist',
    'Amazon Ads manager', 'Amazon Seller Central and PPC Manager for Luxury Skincare Brand (Part-Time, Ongoing)', 'TikTok PPC expert', 'Meta Ads Specialist / Media Buyer', 'Facebook PPC campaign'])
    assert(!S.titleInLane(t), `marketplace / social ad title skipped: "${t}"`)
  for (const t of ['Amazon PPC and Google Ads manager', 'Amazon SEO and Google Shopping', 'Meta, Google & TikTok Ads Specialist', 'Guest Posting Expert Needed', 'Medical Weight Loss & Telehealth Growth Expert — Meta, Google, LegitScript & GoHighLevel'])
    assert(S.titleInLane(t), `a Google/SEO word or a link-building word keeps it: "${t}"`)
  for (const t of ['Geometry tutor', 'Semester planner app', 'Museo website', 'Geography teacher', 'Google Maps API integration for a delivery app', 'Google Maps scraper for leads', 'Google Sheets automation expert', 'Seoul travel blog writer'])
    assert(!S.titleInLane(t), `whole words only, no false match: "${t}"`)
  for (const t of ['GEO specialist', 'AEO + GEO audit', 'seo', 'Search Engine Optimization for a dentist', 'AI visibility audit', 'LLM visibility', 'Google Ad Grants manager', 'AdGrants nonprofit', 'Performance Max fix', 'Merchant Centre suspension', 'Google Tag Manager setup', 'Local search ranking', 'paid search lead'])
    assert(S.titleInLane(t), `lane word recognised: "${t}"`)
  assert(S.skipReason(job(1, { title: 'Customer Success Manager', last_analysis: { score: 6 }, last_analysis_at: hAgo(1) })) === 'already analysed',
    'an already-analysed off-lane job is still reused (the title rule only stops NEW calls)')
  sel = S.selectScanJobs([job(1), job(2, { title: 'WordPress Developer Needed' }), job(3, { title: 'Senior Amazon PPC Specialist' })], [], { hours: 3, now: NOW })
  assert(ids(sel.queue) === '1' && sel.skipped.filter(s => s.reason === 'title not SEO / GEO / Google Ads').length === 2 && S.skippedSummary(sel.skipped) === '2 title not SEO / GEO / Google Ads',
    'off-lane titles are skipped with the reason and counted in the "Not scored" summary')

  // ── 13.2 per-run cap: 60, newest first, "Score next 60" ───────────────────
  const many = Array.from({ length: 112 }, (_, i) => job(100 + i, { captured_at: hAgo(1), posted_date: new Date(NOW - (i + 1) * 60000).toISOString() }))
  const shuffled = [...many].sort((a, b) => (a.id * 7919) % 113 - (b.id * 7919) % 113)
  assert(S.SCAN_CAP === 60 && S.scanCap(null) === 60 && S.scanCap('') === 60 && S.scanCap(10) === 10 && S.scanCap(0) === 0 && S.scanCap('abc') === 60 && S.scanCap(-3) === 60,
    'the cap is 60; a whole-number falconCatchUpMax overrides it; junk values fall back to 60')
  sel = S.selectScanJobs(shuffled, [], { hours: 12, now: NOW, max: S.scanCap(null) })
  assert(sel.queue.length === 60 && sel.remainder.length === 52, `112 jobs: 60 now, 52 wait (got ${sel.queue.length} / ${sel.remainder.length})`)
  assert(sel.queue.map(j => j.id).join(',') === many.slice(0, 60).map(j => j.id).join(','), 'the cap takes the 60 NEWEST postings, newest first')
  assert(sel.remainder.map(j => j.id).join(',') === many.slice(60).map(j => j.id).join(','), 'the 52 older ones are the remainder, newest first')
  assert(S.confirmText(60, { provider: 'cli', count: 20, avg_seconds: 14 }, 12, { more: 52 })
    .startsWith("60 of 112 jobs will be scored now, about 14 minutes (via CLI). 52 more can be scored after with 'Score next 60'."), 'the confirmation states the cap (owner wording)')
  assert(/^5 jobs to score/.test(S.confirmText(5, null, 3)), 'under the cap the confirmation is the plain count')
  assert(S.waitingText([{ why: 'cap' }, { why: 'cap' }], 60) === '2 not scored yet (over the 60 cap)', 'the folded line: N not scored yet (over the 60 cap)')
  assert(S.waitingText([{ why: 'stopped' }, { why: 'cap' }], 60) === '2 not scored yet (1 over the 60 cap, 1 left when the scan stopped)', 'jobs left by a Stop are named in the same line')
  sel = S.selectScanJobs(shuffled, [], { hours: 12, now: NOW, max: S.scanCap(10) })
  assert(sel.queue.length === 10 && sel.remainder.length === 102, 'the knob (falconCatchUpMax = 10) overrides the 60')
  sel = S.selectScanJobs([job(1, { captured_at: hAgo(30) }), job(2), job(3)], [], { hours: 3, now: NOW, only: [1, 3] })
  assert(ids(sel.queue) === '1,3', '"only" picks just the waiting ids, even when they have aged out of the window')

  // ── 12.5 ranking ───────────────────────────────────────────────────────────
  const row = (id, score, o = {}) => S.scanRow(job(id, o), { score, verdict: score >= 7 ? 'APPLY' : score >= 5 ? 'MAYBE' : 'SKIP', summary: `Summary ${id}. Second sentence.` })
  const rows = [
    row(1, 6, { proposals: '20 to 50' }),
    row(2, 8, { proposals: '50+' }),                     // 50+ at 8
    row(3, 8, { proposals: '20 to 50' }),                // fewer applicants at 8
    row(4, 8, { proposals: 'Less than 5', posted_date: new Date(NOW - 5 * 3600000).toISOString() }),
    row(5, 8, { proposals: 'Less than 5', posted_date: new Date(NOW - 1 * 3600000).toISOString() }),   // newer, same band
    row(6, 4), row(7, 2), row(8, 5, { proposals: '73' }),  // a numeric 73 is 50+ too
    row(9, 5, { proposals: null }),                       // applicants unknown
  ]
  const { top, under } = S.rankResults(rows)
  assert(top.map(r => r.id).join(',') === '5,4,3,2,1,9,8', `order: score, then fewer applicants, then newer, 50+ last at its score: got ${top.map(r => r.id).join(',')}`)
  assert(top.find(r => r.id === 2).crowded && top.find(r => r.id === 8).crowded && !top.find(r => r.id === 3).crowded, 'the 50+ tag is set for "50+" and for a numeric count of 50 or more')
  assert(top.findIndex(r => r.id === 2) > top.findIndex(r => r.id === 3) && top.findIndex(r => r.id === 2) < top.findIndex(r => r.id === 1),
    'a 50+ job keeps its score position (above lower scores) but sits below same-score jobs without the tag')
  assert(under.map(r => r.id).join(',') === '6,7', 'scores under 5 go to the folded list, best first')
  assert(rows[0].reason === 'Summary 1.', 'the one-line reason is the summary\'s first sentence')
  assert(S.firstSentence('Client spent $1.5K on Ads. Then more.') === 'Client spent $1.5K on Ads.', 'a "$1.5K" does not end the sentence')
  assert(S.budgetText(job(1)) === '$30-$50/hr' && S.budgetText({ fixed_budget: '$300' }) === '$300 fixed' && S.budgetText({}) === 'rate not stated', 'budget text: hourly, fixed, none')

  // ── 12.6 bid warning ───────────────────────────────────────────────────────
  const ladder = (...c) => c.map((connects, i) => ({ rank: i + 1, connects, age: '1 hour ago' }))
  let w = S.bidWarning(ladder(150, 120, 90, 79))
  assert(w && !w.warn && w.connects === 79 && w.basis === 'fourth', '4th bid 79 connects: no warning')
  w = S.bidWarning(ladder(150, 120, 90, 80, 10))
  assert(w && w.warn && w.connects === 80 && w.text === 'Bids too high (4th bid: 80 connects). Owner rule: skip.', '4th bid 80 connects: the warning, worded as the owner asked')
  w = S.bidWarning([{ rank: 4, connects: 85 }, { rank: 1, connects: 200 }, { rank: 3, connects: 90 }, { rank: 2, connects: 100 }])
  assert(w.warn && w.connects === 85, 'the ladder is read by rank, not by array order')
  w = S.bidWarning(ladder(120, 95, 81))
  assert(w.warn && w.basis === 'lowest' && w.connects === 81 && /only 3 bids visible/.test(w.text) && /lowest visible bid is used: 81 connects/.test(w.text),
    'fewer than 4 bids: the lowest visible one is used, and the warning says so')
  assert(!S.bidWarning(ladder(120, 79)).warn, 'fewer than 4 bids, lowest 79: no warning')
  assert(S.bidWarning(null) === null && S.bidWarning([]) === null, 'no ladder read: no warning')

  // ── 12.3 estimate text ─────────────────────────────────────────────────────
  assert(S.confirmText(31, { provider: 'cli', count: 12, avg_seconds: 29 }, 12).startsWith('31 jobs to score, about 15 minutes (via CLI).'),
    'confirmation: "31 jobs to score, about 15 minutes (via CLI)" from the measured average')
  assert(/No analysis call has been timed yet, so this assumes 40 s per job/.test(S.confirmText(3, { provider: 'cli', count: 0, avg_seconds: null }, 3)),
    'with no measured call it says the estimate is an assumption')
  assert(S.confirmText(0, null, 3) === 'Nothing to score in the last 3 hours.', 'nothing to score: says so')
  assert(S.durationText(200 * 45) === 'about 2 h 30 min', 'long scans are shown in hours')

  // ── 12.4 the run, end to end, with the REAL shared analyser and a recording fetch ──
  const makeBackend = (jobs, { failOn = null, failText = 'CLI bridge error: Claude AI usage limit reached' } = {}) => {
    const db = new Map(jobs.map(j => [j.id, { ...j }]))
    const urls = []
    const claudeBodies = []
    const ok = (v) => ({ ok: true, status: 200, json: async () => v })
    const fetch = async (url, opts = {}) => {
      urls.push(`${opts.method || 'GET'} ${url}`)
      if (url.startsWith('/jobs?filter_type=hidden')) return ok([])
      if (url.startsWith('/jobs?')) return ok([...db.values()])
      if (url === '/analysis-timing') return ok({ provider: 'cli', count: 4, avg_seconds: 30 })
      let m = url.match(/^\/jobs\/(\d+)$/)
      if (m) return db.has(+m[1]) ? ok(db.get(+m[1])) : { ok: false, status: 404, json: async () => ({}) }
      m = url.match(/^\/jobs\/(\d+)\/analysis$/)
      if (m && opts.method === 'POST') { const j = db.get(+m[1]); j.last_analysis = JSON.parse(opts.body); j.last_analysis_at = new Date().toISOString(); return ok({ ok: true }) }
      if (url.startsWith('/kb?type=rule')) return ok([{ id: 1, content: 'Analyser rule', tags: 'scope:analyser' }])
      if (url.startsWith('/kb?')) return ok([])
      if (url === '/feed-config') return ok({})
      if (url === '/rule-violations') return ok({})
      if (url === '/claude') {
        const body = JSON.parse(opts.body); claudeBodies.push(body)
        const title = body.messages[0].content.match(/Title: (.*)/)[1]
        if (failOn && title === failOn) return { ok: false, status: 502, json: async () => ({ detail: failText }) }
        const score = { 'Google Ads job 1': 8, 'Google Ads job 2': 3, 'Google Ads job 3': 6 }[title] ?? 5
        return ok({ content: [{ text: JSON.stringify({ verdict: score >= 7 ? 'APPLY' : score >= 5 ? 'MAYBE' : 'SKIP', score, summary: `${title} summary. More.`, reasons: ['r'], flags: [], key_points: [] }) }] })
      }
      throw new Error(`UNEXPECTED fetch ${url}`)
    }
    return { db, urls, claudeBodies, fetch }
  }
  const events = []
  globalThis.window = { dispatchEvent: (e) => { events.push(e && e.type) }, addEventListener() {}, removeEventListener() {} }
  globalThis.CustomEvent = class { constructor(type, init) { this.type = type; this.detail = init && init.detail } }
  const mem = () => { const m = {}; return { getItem: (k) => (k in m ? m[k] : null), setItem: (k, v) => { m[k] = String(v) }, _m: m } }
  const deps = (fetch) => ({ fetch, rulesForAnalyser: (rs) => rs, friendlyApiError: (d, s) => d || `API error ${s}`, recordViolations: S.telemetryPoster(fetch) })
  const baseJobs = [job(1, { captured_at: hAgo(0.5) }), job(2, { captured_at: hAgo(1) }), job(3, { captured_at: hAgo(2), proposals: '50+' })]

  await quiet(async () => {
    const be = makeBackend(baseJobs)
    const storage = mem()
    const store = S.createCatchUpStore({ storage })
    await store.prepare('quick', { fetch: be.fetch, now: NOW })
    const plan = store.getState().plan
    assert(plan && plan.queue.length === 3 && plan.text.startsWith('3 jobs to score, about 2 minutes (via CLI).'), `confirmation before anything runs: "${plan && plan.text}"`)
    assert(be.claudeBodies.length === 0, 'nothing is scored before Start')
    const seen = []
    const unsub = store.subscribe(() => { const sc = store.getState().scan; if (sc) seen.push(`${sc.phase}:${sc.done}`) })
    await store.start(deps(be.fetch))
    unsub()
    const sc = store.getState().scan
    assert(sc.phase === 'done' && sc.done === 3 && sc.total === 3, 'the scan runs every queued job, one at a time')
    assert(seen.includes('running:1') && seen.includes('running:2'), 'progress is reported as it goes (1 of 3, 2 of 3 ...)')
    const { top, under } = S.rankResults(sc.rows)
    assert(top.map(r => r.id).join(',') === '1,3' && under.map(r => r.id).join(',') === '2', 'results fill in: 8 and 6 on top, the 3 folded')
    assert(top[1].crowded, 'the 50+ job carries the tag in the results')
    const saved = be.db.get(1).last_analysis
    assert(saved && saved.scored_by === 'catch_up_scan' && saved.scored_from === 'feed data only' && saved.model && saved.ran_at && saved.score === 8,
      'each score is saved like a manual analysis (model, ran_at) plus scored_by: catch_up_scan')
    const manualKeys = Object.keys(A.analysisSaveBody({ verdict: 'APPLY', score: 8, summary: 's', reasons: [], flags: [], key_points: [] })).sort().join(',')
    const scanKeys = Object.keys(saved).filter(k => k !== 'scored_by' && k !== 'scored_from').sort().join(',')
    assert(manualKeys === scanKeys, 'the scan body has exactly the manual body\'s fields, plus only the two marker fields')
    assert(be.claudeBodies.every(b => b._kind === 'analysis'), 'the scan calls /claude with _kind "analysis", exactly like the button (same server-side stats injection)')
    // the never-enrich proof (12.4 / 12.7)
    const allowed = /^(GET \/jobs\?|GET \/jobs\?filter_type=hidden|GET \/analysis-timing$|GET \/jobs\/\d+$|POST \/jobs\/\d+\/analysis$|GET \/kb\?|GET \/feed-config$|POST \/claude$|POST \/rule-violations$)/
    const stray = be.urls.filter(u => !allowed.test(u))
    assert(stray.length === 0, `the scan touched only the backend's stored data, the KB, /claude and the save route (stray: ${stray.join(', ') || 'none'})`)
    assert(!be.urls.some(u => /upwork\.com|enrich|update-bids|\/apply/i.test(u)), 'no Upwork URL, no enrich route, no bids route was called')
    assert(events.length === 0, `no window event was dispatched (no cockpit:enrich, no cockpit:update-bids): ${events.join(',') || 'none'}`)
    // results survive a reload; a second scan reuses the scores instead of re-scoring
    const again = S.createCatchUpStore({ storage })
    assert(again.getState().scan && again.getState().scan.rows.length === 3, 'the results panel comes back after a page reload (kept until the next scan)')
    const before = be.claudeBodies.length
    await again.prepare('quick', { fetch: be.fetch, now: NOW })
    const p2 = again.getState().plan
    assert(p2.queue.length === 0 && p2.reused.length === 3 && be.claudeBodies.length === before, 'a later scan finds the three already scored and reuses them: no new call')
  })()

  // stop keeps results; the in-flight job finishes and is kept
  await quiet(async () => {
    const be = makeBackend(baseJobs)
    const store = S.createCatchUpStore({ storage: mem() })
    await store.prepare('quick', { fetch: be.fetch, now: NOW })
    const unsub = store.subscribe(() => { const sc = store.getState().scan; if (sc && sc.phase === 'running' && sc.done === 1) store.stop() })
    await store.start(deps(be.fetch))
    unsub()
    const sc = store.getState().scan
    assert(sc.phase === 'stopped' && sc.done === 1 && sc.rows.length === 1 && be.claudeBodies.length === 1, 'Stop: the scan ends after the job in flight; the score already done is kept')
    assert(be.db.get(1).last_analysis && !be.db.get(2).last_analysis, 'the stopped scan saved job 1 and never touched job 2')
    // resume = run again: job 1 is reused, only 2 and 3 are scored
    await store.prepare('quick', { fetch: be.fetch, now: NOW })
    const p = store.getState().plan
    assert(p.queue.map(j => j.id).sort().join(',') === '2,3' && p.reused.map(j => j.id).join(',') === '1', 'after a stop, the next scan queues only the jobs not yet scored')
    await store.start(deps(be.fetch))
    assert(be.claudeBodies.length === 3 && store.getState().scan.rows.length === 3, 'resume: 2 more calls, 3 results (1 reused + 2 new)')
  })()

  // a failure (CLI usage limit) stops cleanly and keeps what is done
  await quiet(async () => {
    const be = makeBackend(baseJobs, { failOn: 'Google Ads job 2' })
    const store = S.createCatchUpStore({ storage: mem() })
    await store.prepare('quick', { fetch: be.fetch, now: NOW })
    await store.start(deps(be.fetch))
    const sc = store.getState().scan
    assert(sc.phase === 'failed' && sc.done === 1 && sc.rows.length === 1, 'a failed call stops the scan; the earlier score is kept')
    assert(/usage limit/i.test(sc.error) && /job 2 of 3/.test(sc.error) && /kept/.test(sc.error), `the reason is shown: "${sc.error}"`)
    assert(!be.db.get(3).last_analysis, 'nothing after the failure was attempted')
  })()

  // a job the owner opens while the scan runs is skipped at its turn (re-checked from the stored copy)
  await quiet(async () => {
    const be = makeBackend(baseJobs)
    const store = S.createCatchUpStore({ storage: mem() })
    await store.prepare('quick', { fetch: be.fetch, now: NOW })
    be.db.get(2).opened_at = new Date().toISOString()
    await store.start(deps(be.fetch))
    const sc = store.getState().scan
    assert(be.claudeBodies.length === 2 && sc.skipped.some(s => s.id === 2 && s.reason === 'opened'), 'a job opened mid-scan is skipped at its turn, not scored')
  })()

  // 13.2 "Score next N" runs the same scan on the remainder only (cap 2 here through the knob, 6 jobs)
  await quiet(async () => {
    const six = [1, 2, 3, 4, 5, 6].map(i => job(i, { captured_at: hAgo(1), posted_date: new Date(NOW - i * 60000).toISOString() }))
    const be = makeBackend(six)
    const storage = mem()
    const store = S.createCatchUpStore({ storage })
    await store.prepare('quick', { fetch: be.fetch, now: NOW, max: 2 })
    let p = store.getState().plan
    assert(ids(p.queue) === '1,2' && p.remainder.map(w => w.id).join(',') === '3,4,5,6' && p.knob === 2 && p.cap === 2,
      'first run: the 2 newest now, 4 waiting (knob 2 overrides 60)')
    assert(/^2 of 6 jobs will be scored now, .* 4 more can be scored after with 'Score next 2'\./.test(p.text), `confirmation with the knob: "${p.text}"`)
    await store.start(deps(be.fetch))
    let sc = store.getState().scan
    assert(sc.phase === 'done' && sc.waiting.map(w => w.id).join(',') === '3,4,5,6' && be.claudeBodies.length === 2, 'after the run the 4 wait in the folded line; only 2 calls were made')
    // meanwhile: a new job arrives (newest of all), and the owner opens job 3
    be.db.set(99, job(99, { captured_at: hAgo(0.01), posted_date: new Date(NOW).toISOString() }))
    be.db.get(3).opened_at = new Date().toISOString()
    await store.prepareNext({ fetch: be.fetch, now: NOW, max: 2 })
    p = store.getState().plan
    assert(p.next && ids(p.queue) === '4,5' && p.remainder.map(w => w.id).join(',') === '6', `"Score next 2" picks only the remainder, newest first (got ${ids(p.queue)}; waiting ${p.remainder.map(w => w.id)})`)
    assert(!p.queue.some(j => j.id === 99) && !p.remainder.some(w => w.id === 99), 'a job that arrived after the first run is not pulled into "Score next"')
    assert(p.skipped.some(s => s.id === 3 && s.reason === 'opened'), 'same skip rules: the job opened meanwhile is skipped')
    await store.start(deps(be.fetch))
    sc = store.getState().scan
    assert(sc.rows.map(r => r.id).sort().join(',') === '1,2,4,5' && be.claudeBodies.length === 4, 'the results keep the first run\'s scores and add the new ones (4 calls in all, nothing re-scored)')
    assert(sc.waiting.map(w => w.id).join(',') === '6', 'one job still waits')
    // a Stop leaves the unprocessed jobs waiting too, first in line
    await store.prepareNext({ fetch: be.fetch, now: NOW, max: 60 })
    assert(ids(store.getState().plan.queue) === '6' && store.getState().plan.remainder.length === 0, 'the last waiting job is the whole next run')
    store.cancel()
    assert(store.getState().scan.waiting.length === 1, 'Cancel keeps the waiting line')
  })()

  await quiet(async () => {
    const five = [1, 2, 3, 4, 5].map(i => job(i, { captured_at: hAgo(1), posted_date: new Date(NOW - i * 60000).toISOString() }))
    const be = makeBackend(five)
    const storage = mem()
    const store = S.createCatchUpStore({ storage })
    await store.prepare('quick', { fetch: be.fetch, now: NOW, max: 3 })
    const unsub = store.subscribe(() => { const sc = store.getState().scan; if (sc && sc.phase === 'running' && sc.done === 1) store.stop() })
    await store.start(deps(be.fetch))
    unsub()
    const sc = store.getState().scan
    assert(sc.phase === 'stopped' && sc.waiting.map(w => `${w.id}:${w.why}`).join(',') === '2:stopped,3:stopped,4:cap,5:cap',
      `Stop: the jobs not reached wait first, then the over-cap ones (got ${sc.waiting.map(w => `${w.id}:${w.why}`)})`)
    assert(S.waitingText(sc.waiting, sc.cap) === '4 not scored yet (2 over the 3 cap, 2 left when the scan stopped)', 'the folded line names both')
    const reloaded = S.createCatchUpStore({ storage })
    assert(reloaded.getState().scan.waiting.length === 4, 'the waiting line survives a page reload')
  })()

  // a reload while running comes back stopped, keeping the scores
  {
    const storage = mem()
    storage.setItem(S.STORAGE_KEY, JSON.stringify({ phase: 'running', done: 4, total: 9, rows: [{ id: 1, score: 7 }], skipped: [] }))
    const sc = S.createCatchUpStore({ storage }).getState().scan
    assert(sc.phase === 'stopped' && sc.rows.length === 1 && /reloaded/.test(sc.error), 'a page reload mid-scan: shown as stopped, scores kept')
  }

  // ── one analyser, no fork; no enrichment anywhere in the scan path (static) ──
  const read = (...p) => fs.readFileSync(path.join(ROOT, ...p), 'utf8')
  const jd = read('frontend', 'src', 'components', 'JobDetail.jsx')
  const an = read('frontend', 'src', 'lib', 'analyseJob.js')
  const cs = read('frontend', 'src', 'lib', 'catchUpScan.js')
  const ui = read('frontend', 'src', 'components', 'CatchUpScan.jsx')
  assert(!/You are analyzing Upwork jobs for Artem/.test(jd) && (an.match(/You are analyzing Upwork jobs for Artem/g) || []).length === 1, 'the analyser prompt exists once, in lib/analyseJob.js')
  assert(/await runJobAnalysis\(job, \{/.test(jd) && /await runJobAnalysis\(fresh, \{/.test(cs), 'the button and the scan both call runJobAnalysis')
  assert(/analysisSaveBody\(parsed\)/.test(jd) && /analysisSaveBody\(parsed, \{ scored_by: CATCH_UP_SOURCE/.test(cs), 'both save through analysisSaveBody')
  for (const [name, src] of [['analyseJob.js', an], ['catchUpScan.js', cs], ['CatchUpScan.jsx', ui]]) {
    assert(!/cockpit:enrich|cockpit:update-bids|onEnrich\(|upwork\.com|\/apply\//.test(src.replace(/\/\/.*$/gm, '')), `${name}: no enrich event, no bids event, no Upwork URL in the code`)
  }
  assert(/if \(!hasEnrichment\) \{[\s\S]{0,300}onEnrich\(\)[\s\S]{0,300}return\s*\}[\s\S]{0,1600}await runJobAnalysis\(job, \{/.test(jd), 'the enrich-first step stays in the BUTTON wrapper, before the shared analyser')
  assert(/data-testid="bid-warning"/.test(jd) && /bidWarning\(job\.boost_bids\)/.test(jd), 'the job page shows the bid warning from bidWarning()')
  assert(/data-testid="catchup-scored-note"/.test(jd) && /Enrich & re-analyse/.test(jd), 'the job page says a score came from the scan and offers Enrich & re-analyse')
  const app = read('frontend', 'src', 'App.jsx')
  assert(/'\/analysis-timing': 'http:\/\/localhost:8000'/.test(read('frontend', 'vite.config.js')), 'the Vite proxy forwards /analysis-timing (without it the estimate silently fell back to the assumption)')
  assert(/<CatchUpButtons \/>/.test(app) && /<CatchUpPanel onOpenJob=/.test(app), 'App mounts the buttons and the panel')
  assert(/data-testid="catchup-waiting"/.test(ui) && /data-testid="catchup-next"/.test(ui) && /store\.prepareNext\(/.test(ui) && /waitingText\(waiting/.test(ui),
    'the panel shows the folded "not scored yet" line with the Score next button, which asks first (prepareNext)')
  assert(/falconCatchUpMax/.test(ui) && /max: _maxJobs\(\)/.test(ui), 'the falconCatchUpMax knob still reaches both prepare calls')
  assert((cs.match(/function titleInLane/g) || []).length === 1 && !/titleInLane|LANE_PATTERNS/.test(ui), 'one shared title function, in catchUpScan.js only')
  assert(!/setInterval\([^)]*(prepare|start)\(|setTimeout\([^)]*(prepare|start)\(/.test(cs + ui), 'no timer starts a scan: manual only')
  assert(/markOpened\(id\)/.test(app) && !/if \(data\.length > 0 && !selectedId\) \{?[^\n]*markOpened/.test(app), 'opened is recorded on owner clicks, not on the auto-selected first job')

  console.log(bad ? `\n${bad} FAILURES` : '\nall pass')
  process.exit(bad ? 1 : 0)
})().catch((e) => { console.log('FAIL  test crashed: ' + (e && e.stack || e)); process.exit(1) })
