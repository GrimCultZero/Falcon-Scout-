// Catch-up scan (Task 12, owner design 2026-12-08). After a night or a few hours away the feed holds
// dozens of unread jobs; the scan scores them with the SAME analyser as the "Analyse this job" button
// (lib/analyseJob.js) and ranks the results, best first.
//
// Hard limits, all deliberate:
//   * MANUAL only: two buttons (Overnight = 12 h, Quick = 3 h). No timer, no schedule, no auto-start.
//   * Reads only what is already stored on each job (GET /jobs, GET /jobs/{id}) and calls /kb,
//     /feed-config, /claude and POST /jobs/{id}/analysis. It NEVER opens an Upwork page and never asks
//     the extension to enrich or to "Update bids" (automated browsing of Upwork is the open ToS question,
//     T19). tests/catch-up-scan.test.js records every URL the scan touches and every window event.
//   * One job at a time. Stop finishes the job in flight (its score is kept), then stops.
//   * Every score is saved exactly like a manual analysis, plus scored_by: 'catch_up_scan', so the job
//     page can say the score came from feed data only.
//
// This file has no React in it: components/CatchUpScan.jsx is the thin UI over createCatchUpStore().
import { runJobAnalysis, analysisSaveBody } from './analyseJob.js'
import { applicantsBand, parseTs } from './bidSignals.js'
import { applicantsLowerBound } from './clientRisk.js'

export const CATCH_UP_SOURCE = 'catch_up_scan'
export const SCAN_KINDS = {
  overnight: { label: 'Overnight scan', hours: 12 },
  quick: { label: 'Quick scan', hours: 3 },
}
export const MIN_TOP_SCORE = 5
export const BID_WARN_CONNECTS = 80
// Used only when no analysis call has been timed yet (GET /analysis-timing count 0). Said so in the text.
export const FALLBACK_SECONDS_PER_JOB = 40
export const STORAGE_KEY = 'falconCatchUpScan'

export const SKIP_REASONS = {
  analysed: 'already analysed',
  opened: 'opened',
  hidden: 'hidden',
  applied: 'applied',
  starred: 'starred (done)',
  limit: 'over the scan limit',
}

// ── selection ─────────────────────────────────────────────────────────────────

export function inWindow(job, hours, now = Date.now()) {
  const t = parseTs(job && job.captured_at)
  if (Number.isNaN(t)) return false
  return t <= now + 60000 && now - t <= hours * 3600000
}

/** Why a job is not scored, or null when it should be. Order matters: the first reason that applies is the one shown. */
export function skipReason(job) {
  if (!job) return SKIP_REASONS.hidden
  if (job.hidden_at) return SKIP_REASONS.hidden
  if (job.proposal_status) return SKIP_REASONS.applied
  if (job.starred || job.starred_at) return SKIP_REASONS.starred
  if (job.opened_at) return SKIP_REASONS.opened
  if (job.last_analysis_at || job.last_analysis) return SKIP_REASONS.analysed
  return null
}

const _postedMs = (j) => {
  const p = parseTs(j && j.posted_date)
  return Number.isNaN(p) ? parseTs(j && j.captured_at) : p
}

/**
 * Split the jobs captured in the last `hours` into: the queue to score (newest posting first), the jobs that
 * already carry an analysis (their score is REUSED in the results, never re-scored), and the skipped ones with
 * a reason. `visible` is the normal feed (GET /jobs); `hidden` is GET /jobs?filter_type=hidden, counted only so
 * the "N skipped" line can say how many were hidden. `max` caps the queue (the rest is skipped as over the limit).
 */
export function selectScanJobs(visible, hidden = [], { hours, now = Date.now(), max = null } = {}) {
  const queue = []
  const reused = []
  const skipped = []
  const seen = new Set()
  for (const j of visible || []) {
    if (!j || seen.has(j.id) || !inWindow(j, hours, now)) continue
    seen.add(j.id)
    const why = skipReason(j)
    if (!why) { queue.push(j); continue }
    skipped.push({ id: j.id, title: j.title, reason: why })
    if (why === SKIP_REASONS.analysed && j.last_analysis && Number.isFinite(Number(j.last_analysis.score))) reused.push(j)
  }
  for (const j of hidden || []) {
    if (!j || seen.has(j.id) || !inWindow(j, hours, now)) continue
    seen.add(j.id)
    skipped.push({ id: j.id, title: j.title, reason: SKIP_REASONS.hidden })
  }
  queue.sort((a, b) => _postedMs(b) - _postedMs(a))
  let capped = queue
  if (Number.isFinite(max) && max >= 0 && queue.length > max) {
    capped = queue.slice(0, max)
    for (const j of queue.slice(max)) skipped.push({ id: j.id, title: j.title, reason: SKIP_REASONS.limit })
  }
  return { queue: capped, reused, skipped }
}

export function skippedSummary(skipped) {
  const counts = {}
  for (const s of skipped || []) counts[s.reason] = (counts[s.reason] || 0) + 1
  return Object.entries(counts).sort((a, b) => b[1] - a[1]).map(([reason, n]) => `${n} ${reason}`).join(', ')
}

// ── rows and ranking ──────────────────────────────────────────────────────────

/** First sentence of the analysis summary (a "$1.5K" or "e.g." does not end it). */
export function firstSentence(text) {
  const s = String(text || '').replace(/\s+/g, ' ').trim()
  if (!s) return ''
  const m = s.match(/^(.+?[.!?])(?=\s+["'(\[]?[A-Z0-9]|$)/)
  return m ? m[1] : s
}

export function budgetText(job) {
  if (!job) return ''
  const lo = job.hourly_rate_min, hi = job.hourly_rate_max
  if (lo != null || hi != null) return lo != null && hi != null && lo !== hi ? `$${lo}-$${hi}/hr` : `$${hi ?? lo}/hr`
  if (job.fixed_budget != null && String(job.fixed_budget).trim()) return `${job.fixed_budget} fixed`
  return 'rate not stated'
}

/** One results row: everything the panel shows, snapshotted when the score lands (the panel must outlive the feed). */
export function scanRow(job, analysis, { origin = 'scan', seconds = null } = {}) {
  const band = applicantsBand(job && job.proposals)
  return {
    id: job.id,
    title: job.title || 'Untitled',
    score: Number(analysis && analysis.score),
    verdict: (analysis && analysis.verdict) || '',
    reason: firstSentence(analysis && analysis.summary),
    budget: budgetText(job),
    spend: job.client_total_spent_detail || (job.client_spend ? `${job.client_spend} spent` : null),
    paymentVerified: job.payment_verified ?? null,
    country: job.client_country || null,
    applicants: band,
    applicantsLow: applicantsLowerBound(job && job.proposals),
    crowded: band === '50+',
    postedAt: job.posted_date || job.captured_at || null,
    origin,
    seconds,
  }
}

/** Top list (score >= 5): score high to low; at the same score a 50+ applicant job goes BELOW the others; then fewer
 *  applicants first (unknown last); then the newer posting first. Under-5 rows are returned separately, best first. */
export function rankResults(rows) {
  const cmp = (a, b) => {
    if (b.score !== a.score) return b.score - a.score
    if (a.crowded !== b.crowded) return a.crowded ? 1 : -1
    const al = a.applicantsLow == null ? Infinity : a.applicantsLow
    const bl = b.applicantsLow == null ? Infinity : b.applicantsLow
    if (al !== bl) return al - bl
    return (_rowPostedMs(b) || 0) - (_rowPostedMs(a) || 0)
  }
  const ok = (rows || []).filter(r => Number.isFinite(r.score))
  return {
    top: ok.filter(r => r.score >= MIN_TOP_SCORE).sort(cmp),
    under: ok.filter(r => r.score < MIN_TOP_SCORE).sort(cmp),
  }
}
const _rowPostedMs = (r) => { const t = parseTs(r && r.postedAt); return Number.isNaN(t) ? null : t }

// ── bid warning (12.6) ────────────────────────────────────────────────────────

/**
 * Owner rule: if the 4th visible boost bid is 80 connects or more, skip the job. boost_bids_json holds
 * [{rank, connects, age}] for the visible ladder. With fewer than 4 bids visible, the lowest visible bid is used and
 * the text says so. null when no ladder was read. Display only: nothing is hidden.
 */
export function bidWarning(bids) {
  const rows = (Array.isArray(bids) ? bids : [])
    .filter(b => b && Number.isFinite(Number(b.rank)) && Number.isFinite(Number(b.connects)))
    .sort((a, b) => Number(a.rank) - Number(b.rank))
  if (!rows.length) return null
  if (rows.length >= 4) {
    const c = Number(rows[3].connects)
    return { warn: c >= BID_WARN_CONNECTS, connects: c, basis: 'fourth', visible: rows.length,
      text: `Bids too high (4th bid: ${c} connects). Owner rule: skip.` }
  }
  const c = Math.min(...rows.map(b => Number(b.connects)))
  return { warn: c >= BID_WARN_CONNECTS, connects: c, basis: 'lowest', visible: rows.length,
    text: `Bids too high (only ${rows.length} bid${rows.length === 1 ? '' : 's'} visible, so the lowest visible bid is used: ${c} connects). Owner rule: skip.` }
}

// ── estimate (12.3) ───────────────────────────────────────────────────────────

export function durationText(seconds) {
  const s = Math.max(0, Math.round(seconds))
  if (s < 60) return 'under a minute'
  const min = Math.round(s / 60)
  if (min < 90) return `about ${min} minute${min === 1 ? '' : 's'}`
  const h = Math.floor(min / 60), m = min % 60
  return `about ${h} h${m ? ` ${m} min` : ''}`
}

/** "31 jobs to score, about 15 minutes (via CLI)". timing = GET /analysis-timing ({provider, count, avg_seconds}). */
export function confirmText(count, timing, hours) {
  if (!count) return `Nothing to score in the last ${hours} hours.`
  const measured = timing && timing.count > 0 && Number(timing.avg_seconds) > 0
  const per = measured ? Number(timing.avg_seconds) : FALLBACK_SECONDS_PER_JOB
  const via = timing && timing.provider ? ` (via ${String(timing.provider).toUpperCase()})` : ''
  const basis = measured
    ? `Based on the average of the last ${timing.count} analysis call${timing.count === 1 ? '' : 's'}: ${Math.round(per)} s each.`
    : `No analysis call has been timed yet, so this assumes ${per} s per job.`
  return `${count} job${count === 1 ? '' : 's'} to score, ${durationText(count * per)}${via}. ${basis}`
}

// ── the run (12.4) ────────────────────────────────────────────────────────────

/**
 * Score one job for the scan: re-read it (GET /jobs/{id}: the backend's stored copy, not Upwork), re-check the skip
 * rules (the owner may have opened, analysed, hidden or applied while the scan ran), run the shared analyser and
 * save the result exactly like a manual analysis plus the scored_by marker. Returns {skipped} or {row, analysis}.
 */
export async function scoreOneJob(job, deps, { now = () => new Date() } = {}) {
  const fetch = deps.fetch || globalThis.fetch
  let fresh = job
  const r = await fetch(`/jobs/${job.id}`)
  if (r.status === 404) return { skipped: { id: job.id, title: job.title, reason: SKIP_REASONS.hidden } }
  if (r.ok) fresh = await r.json()
  const why = skipReason(fresh)
  if (why) return { skipped: { id: fresh.id, title: fresh.title, reason: why }, job: fresh }
  const t0 = Date.now()
  const { parsed } = await runJobAnalysis(fresh, { adjustments: '', deps })
  const body = analysisSaveBody(parsed, { scored_by: CATCH_UP_SOURCE, scored_from: 'feed data only' }, now())
  const s = await fetch(`/jobs/${fresh.id}/analysis`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  })
  if (!s.ok) throw new Error(`the score for job ${fresh.id} could not be saved (HTTP ${s.status})`)
  const seconds = Math.round((Date.now() - t0) / 100) / 10
  return { analysis: body, row: scanRow(fresh, body, { origin: 'scan', seconds }), job: fresh }
}

const _errText = (e) => {
  const m = String((e && e.message) || e || 'unknown error')
  return /usage limit|rate limit|limit reached|quota/i.test(m) ? `Claude usage limit reached: ${m}` : m
}

/**
 * The scan state, outside React so it survives the 10-second feed refresh, switching jobs and switching views.
 * `storage` (localStorage in the app) keeps the last scan so the results panel stays available until the next one;
 * a scan that was running when the page reloaded comes back as stopped, keeping every score already saved.
 */
export function createCatchUpStore({ storage = null } = {}) {
  const subs = new Set()
  let stopRequested = false
  let state = { plan: null, scan: _load(storage), busy: false }
  if (state.scan && (state.scan.phase === 'running' || state.scan.phase === 'stopping')) {
    state.scan = { ...state.scan, phase: 'stopped', current: null,
      error: 'The page was reloaded while the scan was running. Every score finished before that is kept.' }
    _save(storage, state.scan)
  }
  const emit = () => subs.forEach(f => { try { f() } catch { /* a bad listener never breaks the scan */ } })
  const setState = (patch) => { state = { ...state, ...patch }; emit() }
  const setScan = (patch) => { state = { ...state, scan: { ...state.scan, ...patch } }; _save(storage, state.scan); emit() }

  return {
    getState: () => state,
    subscribe(f) { subs.add(f); return () => subs.delete(f) },

    /** Step 1 (12.3): count and estimate; nothing is scored until start(). */
    async prepare(kind, { fetch = globalThis.fetch, now = Date.now(), max = null, feedLimit = 800 } = {}) {
      const def = SCAN_KINDS[kind]
      if (!def) throw new Error(`unknown scan kind ${kind}`)
      if (state.scan && (state.scan.phase === 'running' || state.scan.phase === 'stopping')) return
      setState({ busy: true })
      try {
        const get = async (url) => { const r = await fetch(url); if (!r.ok) throw new Error(`${url} returned HTTP ${r.status}`); return r.json() }
        const [visible, hidden, timing] = await Promise.all([
          get(`/jobs?limit=${feedLimit}`),
          get(`/jobs?filter_type=hidden&limit=${feedLimit}`),
          get('/analysis-timing').catch(() => null),
        ])
        const sel = selectScanJobs(visible, hidden, { hours: def.hours, now, max })
        setState({ busy: false, plan: { kind, label: def.label, hours: def.hours, queue: sel.queue, reused: sel.reused,
          skipped: sel.skipped, timing, text: confirmText(sel.queue.length, timing, def.hours), max } })
      } catch (e) {
        setState({ busy: false, plan: { kind, label: def.label, hours: def.hours, queue: [], reused: [], skipped: [], error: _errText(e) } })
      }
    },

    cancel() { setState({ plan: null }) },

    /** Step 2 (12.4): the owner pressed Start. Sequential; deps = {fetch, rulesForAnalyser, friendlyApiError, recordViolations}. */
    async start(deps) {
      const plan = state.plan
      if (!plan || !plan.queue || !plan.queue.length) { setState({ plan: null }); return }
      stopRequested = false
      const reusedRows = plan.reused.map(j => scanRow(j, j.last_analysis, { origin: 'earlier' }))
      state = { ...state, plan: null, scan: {
        kind: plan.kind, label: plan.label, hours: plan.hours, phase: 'running', startedAt: new Date().toISOString(),
        finishedAt: null, total: plan.queue.length, done: 0, current: null, rows: reusedRows,
        skipped: [...plan.skipped], error: null, estimate: plan.text, timings: [],
      } }
      _save(storage, state.scan); emit()
      for (const job of plan.queue) {
        if (stopRequested) break
        setScan({ current: { id: job.id, title: job.title } })
        try {
          const res = await scoreOneJob(job, deps)
          const sc = state.scan
          if (res.skipped) {
            const rows = res.skipped.reason === SKIP_REASONS.analysed && res.job && res.job.last_analysis
              ? [...sc.rows, scanRow(res.job, res.job.last_analysis, { origin: 'earlier' })] : sc.rows
            setScan({ done: sc.done + 1, skipped: [...sc.skipped, res.skipped], rows })
          } else {
            setScan({ done: sc.done + 1, rows: [...sc.rows, res.row],
              timings: [...sc.timings, { id: job.id, title: res.row.title, score: res.row.score, verdict: res.row.verdict, seconds: res.row.seconds }] })
          }
        } catch (e) {
          setScan({ phase: 'failed', current: null, finishedAt: new Date().toISOString(),
            error: `Stopped at job ${state.scan.done + 1} of ${state.scan.total} ("${job.title}"): ${_errText(e)}. Every score before it is kept.` })
          return
        }
      }
      setScan({ phase: stopRequested ? 'stopped' : 'done', current: null, finishedAt: new Date().toISOString() })
    },

    /** Stop: the job in flight finishes (its score is kept, it already cost a call), then the scan stops. */
    stop() {
      if (!state.scan || state.scan.phase !== 'running') return
      stopRequested = true
      setScan({ phase: 'stopping' })
    },
  }
}

/** The scan's analyser telemetry: the same POST /rule-violations the manual analyse makes, with the job id always
 *  given. Deliberately NOT JobDetail's _recordViolations, which also feeds the letter generator's per-run list: a
 *  scan running in the background must not leak analyser events into a letter being generated meanwhile. */
export function telemetryPoster(fetch) {
  return (surface, jobId, checks) => {
    const list = (checks || []).filter(Boolean)
    if (!list.length) return
    try {
      fetch('/rule-violations', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ surface, job_id: jobId ?? null, checks: list }) }).catch(() => {})
    } catch { /* telemetry never blocks a score */ }
  }
}

function _load(storage) {
  if (!storage) return null
  try { const v = JSON.parse(storage.getItem(STORAGE_KEY) || 'null'); return v && typeof v === 'object' ? v : null } catch { return null }
}
function _save(storage, scan) {
  if (!storage) return
  try { storage.setItem(STORAGE_KEY, JSON.stringify(scan)) } catch { /* quota: the in-memory state still works */ }
}
