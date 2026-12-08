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
const job = (id, o = {}) => ({ id, title: `Job ${id}`, captured_at: hAgo(1), posted_date: new Date(NOW - 3600000).toISOString(),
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
  assert(sel.queue.length === 2 && sel.skipped.filter(s => s.reason === 'over the scan limit').length === 2, 'a max caps the queue; the rest are listed as over the limit')
  assert(S.skipReason(job(1, { proposal_status: 'sent', opened_at: hAgo(1), last_analysis_at: hAgo(1) })) === 'applied', 'applied wins over opened and analysed')
  assert(S.skippedSummary([{ reason: 'opened' }, { reason: 'opened' }, { reason: 'hidden' }]) === '2 opened, 1 hidden', 'skipped summary counts per reason')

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
        const score = { 'Job 1': 8, 'Job 2': 3, 'Job 3': 6 }[title] ?? 5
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
    const be = makeBackend(baseJobs, { failOn: 'Job 2' })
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
  assert(!/setInterval\([^)]*(prepare|start)\(|setTimeout\([^)]*(prepare|start)\(/.test(cs + ui), 'no timer starts a scan: manual only')
  assert(/markOpened\(id\)/.test(app) && !/if \(data\.length > 0 && !selectedId\) \{?[^\n]*markOpened/.test(app), 'opened is recorded on owner clicks, not on the auto-selected first job')

  console.log(bad ? `\n${bad} FAILURES` : '\nall pass')
  process.exit(bad ? 1 : 0)
})().catch((e) => { console.log('FAIL  test crashed: ' + (e && e.stack || e)); process.exit(1) })
