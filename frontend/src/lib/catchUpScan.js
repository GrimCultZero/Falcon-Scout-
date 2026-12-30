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
import { applicantsLowerBound, recapText } from './clientRisk.js'
import { isApplied } from './appliedState.js'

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
  title: 'title not SEO / GEO / Google Ads',
}

// Per-run cap (Task 13.2, owner 2026-12-09): one run scores at most this many jobs, newest posting first; the rest
// wait for "Score next 60". localStorage.falconCatchUpMax, when set, overrides it (dev knob, owner OK'd).
export const SCAN_CAP = 60

// ── title lane (Task 13.1, owner "option 3") ──────────────────────────────────
// The focus filter keeps a job when its DESCRIPTION strongly mentions SEO / Google Ads / AI search, so the feed
// also shows "B2B Phone Sales Representative" or "Need Wix Designer". Those stay visible; the scan just does not
// spend a CLI call on them. A job is scored only when its TITLE names one of the owner's lanes. Whole words, so
// "geo" never matches "geometry", "sem" never "semester", "seo" never the inside of another word.
const LANE_PATTERNS = [
  /\bseos?\b/, /\bgeo\b/, /\baeo\b/,
  /\bsearch engine (optimi[sz]\w*|marketing)\b/, /\bgenerative engine optimi[sz]\w*/, /\banswer engine optimi[sz]\w*/,
  /\bai[\s-]*(search|visibility)\b/, /\bllm[\s-]*(visibility|search|seo)\b/,
  /\bgoogle[\s-]*ads?\b/, /\badwords\b/, /\bad[\s-]*grants?\b/, /\badgrants?\b/,
  // "Paid Media Manager for Google and Meta Ads": Google named next to ad words anywhere in the title; also Google
  // listed beside another ad platform ("Meta, Google, LegitScript") or with marketing ("Social, Google ... Marketing").
  /\bgoogle\b.*\b(ads?|ppc|paid|advertis\w*|campaigns?|media[\s-]*buy\w*|marketing)\b/,
  /\b(ads?|ppc|paid|advertis\w*|media[\s-]*buy\w*)\b.*\bgoogle\b/,
  /\bgoogle\b.*\b(meta|facebook|tiktok|bing|microsoft|linkedin)\b/, /\b(meta|facebook|tiktok|bing|microsoft|linkedin)\b.*\bgoogle\b/,
  /\bppc\b/, /\bsem\b/, /\bpaid[\s-]+search\b/, /\bsearch[\s-]+ads?\b/,
  /\bgoogle[\s-]+shopping\b/, /\bmerchant[\s-]+cent(er|re)\b/, /\bperformance[\s-]+max\b/, /\bp[\s-]?max\b/,
  /\bgoogle[\s-]+business[\s-]+profile\b/, /\bgbp\b/, /\bgoogle[\s-]+my[\s-]+business\b/, /\bgmb\b/,
  // Google Maps in the ranking / local SEO sense, not a Maps API build or a Maps scraping job.
  /\bgoogle[\s-]+maps\b(?![\s-]*(api|platform|sdk|javascript|integrations?|scrap\w*|data|extract\w*|leads?)\b)/,
  /\blink[\s-]*build\w*/, /\bbacklinks?\b/, /\bguest[\s-]*post\w*/,
  /\bsearch[\s-]+console\b/, /\bga4\b/, /\bgoogle[\s-]+analytics\b/, /\bgoogle[\s-]+tag[\s-]+manager\b/, /\bconversion[\s-]+tracking\b/,
  /\blocal[\s-]+search\b/,
]
// Not the owner's lane: marketplace and social ad buying, unless the title also names Google or SEO.
const NOT_LANE_PHRASES = /\b(amazon|tiktok|meta|facebook)[\s-]+(ppc|ads?|advertising|sem)\b/g
const GOOGLE_OR_SEO = /\bgoogle\b|\bseos?\b|\bsearch engine\b/

/** True when the job TITLE names one of the owner's lanes (SEO / GEO / AEO / AI search / Google Ads / PPC ...). */
export function titleInLane(title) {
  let t = String(title || '').toLowerCase().replace(/\s+/g, ' ').trim()
  if (!t) return false
  if (!GOOGLE_OR_SEO.test(t)) {
    t = t.replace(NOT_LANE_PHRASES, ' ')
    // "Amazon Seller Central and PPC Manager": on an Amazon title the ad words mean Amazon's ads too.
    if (/\bamazon\b/.test(t)) t = t.replace(/\b(ppc|sem|ads?|advertising)\b/g, ' ')
  }
  return LANE_PATTERNS.some(re => re.test(t))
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
  if (!titleInLane(job.title)) return SKIP_REASONS.title
  return null
}

/** The cap for one run: the falconCatchUpMax knob when set (a whole number, 0 or more), else SCAN_CAP. */
export function scanCap(knob = null) {
  const n = Number(knob)
  return knob != null && knob !== '' && Number.isInteger(n) && n >= 0 ? n : SCAN_CAP
}

/** What the scan state keeps of a job that is waiting for "Score next N" (the full job is re-read then). */
export const waitingEntry = (j, why = 'cap') => ({ id: j.id, title: j.title || 'Untitled', postedAt: j.posted_date || j.captured_at || null, why })

const _postedMs = (j) => {
  const p = parseTs(j && j.posted_date)
  return Number.isNaN(p) ? parseTs(j && j.captured_at) : p
}

/**
 * Split the jobs captured in the last `hours` into: the queue to score now (newest posting first, at most `max`),
 * the jobs waiting over the cap (`remainder`, newest first: "Score next 60" scores them), the jobs that already carry
 * an analysis (their score is REUSED in the results, never re-scored), and the skipped ones with a reason. `visible`
 * is the normal feed (GET /jobs); `hidden` is GET /jobs?filter_type=hidden, counted only so the "N skipped" line can
 * say how many were hidden. `only` (ids) restricts the selection to those jobs and ignores the window: "Score next 60"
 * passes the previous run's remainder, which was inside the window when that run began.
 */
export function selectScanJobs(visible, hidden = [], { hours, now = Date.now(), max = null, only = null } = {}) {
  const queue = []
  const reused = []
  const skipped = []
  const seen = new Set()
  const want = only ? new Set([...only].map(String)) : null
  const take = (j) => j && !seen.has(j.id) && (want ? want.has(String(j.id)) : inWindow(j, hours, now))
  for (const j of visible || []) {
    if (!take(j)) continue
    seen.add(j.id)
    const why = skipReason(j)
    if (!why) { queue.push(j); continue }
    skipped.push({ id: j.id, title: j.title, reason: why })
    if (why === SKIP_REASONS.analysed && j.last_analysis && Number.isFinite(Number(j.last_analysis.score))) reused.push(j)
  }
  for (const j of hidden || []) {
    if (!take(j)) continue
    seen.add(j.id)
    skipped.push({ id: j.id, title: j.title, reason: SKIP_REASONS.hidden })
  }
  queue.sort((a, b) => _postedMs(b) - _postedMs(a))
  const cap = Number.isFinite(max) && max >= 0 ? max : Infinity
  return { queue: queue.slice(0, cap), remainder: queue.slice(cap), reused, skipped }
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
    // Task 25.2: what the score was based on, and when it was read (the extension's read, else the feed's capture)
    interviewing: job.interviewing ?? null,
    readAt: job.enriched_at || job.captured_at || null,
    recap: (analysis && analysis.recap && recapText(analysis.recap)) || null,
    applied: isApplied(job.proposal_status),
    postedAt: job.posted_date || job.captured_at || null,
    origin,
    seconds,
  }
}

// ── competition on the row (25.2) ─────────────────────────────────────────────
export const STALE_READ_MS = 2 * 3600000

/** "just now" / "35 min" / "1 h 35 min" / "3 days" (no "ago"). '' when the time is unknown. */
export function readAgeText(readAt, now = Date.now()) {
  const t = parseTs(readAt)
  if (Number.isNaN(t)) return ''
  const min = Math.max(0, Math.floor((now - t) / 60000))
  if (min < 1) return 'just now'
  if (min < 60) return `${min} min`
  if (min < 48 * 60) return `${Math.floor(min / 60)} h${min % 60 ? ` ${min % 60} min` : ''}`
  return `${Math.floor(min / 1440)} days`
}

/** "interviewing 4, applicants 15 to 20, read 1 h 35 min ago"; older than 2 h adds "(may be out of date)". */
export function competitionLine(row, now = Date.now()) {
  const age = readAgeText(row && row.readAt, now)
  const t = parseTs(row && row.readAt)
  const stale = !Number.isNaN(t) && now - t > STALE_READ_MS
  return { stale, text: [`interviewing ${row && row.interviewing != null ? row.interviewing : 'unknown'}`,
    `applicants ${(row && row.applicants) || 'unknown'}`,
    age ? `read ${age}${age === 'just now' ? '' : ' ago'}` : 'read time unknown'].join(', ') + (stale ? ' (may be out of date)' : '') }
}

// ── progress and endings (25.3) ───────────────────────────────────────────────

/** "40 s" / "4 min 10 s" / "1 h 5 min": the ticking clocks. */
export function clockText(seconds) {
  const s = Math.max(0, Math.round(Number(seconds) || 0))
  if (s < 60) return `${s} s`
  if (s < 3600) return `${Math.floor(s / 60)} min${s % 60 ? ` ${s % 60} s` : ''}`
  return `${Math.floor(s / 3600)} h${Math.floor((s % 3600) / 60) ? ` ${Math.floor((s % 3600) / 60)} min` : ''}`
}

/** Everything the progress bar shows. The average is this run's own once a job is scored, before that the average the
 *  confirmation used. `slow`: the current job has run for more than 3 times the average. */
export function scanProgress(scan, now = Date.now()) {
  if (!scan) return null
  const total = scan.total || 0
  const done = Math.min(scan.done || 0, total)
  const live = scan.phase === 'running' || scan.phase === 'stopping'
  const times = (scan.timings || []).filter(t => t.run === scan.runStartedAt || t.run == null).map(t => Number(t.seconds)).filter(n => n > 0)
  const avg = times.length ? times.reduce((a, b) => a + b, 0) / times.length : Number(scan.avgBefore) > 0 ? Number(scan.avgBefore) : FALLBACK_SECONDS_PER_JOB
  const cur = live && scan.current && scan.current.startedAt ? Math.max(0, (now - scan.current.startedAt) / 1000) : null
  const n = live ? Math.min(done + 1, total) : done
  const jobsLeft = scan.phase === 'stopping' ? (scan.current ? 1 : 0) : total - done
  return {
    n, done, total, live, avg,
    pct: total ? Math.round((done / total) * 100) : 0,
    currentSeconds: cur,
    leftSeconds: live && jobsLeft > 0 ? Math.max(0, avg * jobsLeft - Math.min(cur || 0, avg)) : 0,
    slow: cur != null && cur > 3 * avg,
    waitingFor: (live && scan.waitingFor) || null,
  }
}

/** Why a scan ended on an error, in the owner's words. code: login | limit | bridge | backend | reload | other. */
export function scanErrorReason(message) {
  const m = String(message || '').replace(/^Stopped at job \d+ of \d+ \("[\s\S]*?"\): /, '')   // the job's title is not the reason
  if (/page was (?:reloaded|closed)/i.test(m)) return { code: 'reload', reason: 'the page was reloaded or closed', fix: '' }
  if (/login expired|\/login|not logged in|sign[-\s]?in expired|oauth|authentication|invalid api key|api key error/i.test(m)) {
    return { code: 'login', reason: 'the Claude sign-in expired', fix: 'Open a terminal, run claude, type /login, then press "Score next".' }
  }
  if (/usage limit|rate limit|limit reached|hit your limit|quota|credits? (?:balance|exhausted)|out of credits/i.test(m)) {
    return { code: 'limit', reason: 'the Claude usage limit was reached', fix: 'Press "Score next" after the limit resets.' }
  }
  if (/bridge/i.test(m)) return { code: 'bridge', reason: 'the CLI bridge is down or not answering', fix: 'Check the CLI bridge window, then press "Score next".' }
  if (/failed to fetch|networkerror|load failed|HTTP 50[0234]|API error 50[0234]|did not answer/i.test(m)) {
    return { code: 'backend', reason: 'the Falcon Scout backend did not answer', fix: 'Check that the backend is running, then press "Score next".' }
  }
  return { code: 'other', reason: 'an error', fix: '' }
}

/** The ending: {tone:'ok'|'stopped'|'error', title, detail}, or null while the scan runs. */
export function scanEnding(scan) {
  if (!scan || scan.phase === 'running' || scan.phase === 'stopping') return null
  const top = rankResults(scan.rows).top.length
  const jobs = `${top} job${top === 1 ? '' : 's'} at ${MIN_TOP_SCORE}+`
  const count = `${scan.done} of ${scan.total}`
  if (scan.phase === 'done') return { tone: 'ok', title: `Scan finished: ${count} scored or checked, ${jobs}.`, detail: '' }
  const why = scan.error ? scanErrorReason(scan.error) : null
  if (scan.phase === 'stopped' && !scan.error) return { tone: 'stopped', title: `Stopped by you after ${count}. ${jobs}.`, detail: 'Every score so far is kept.' }
  return { tone: 'error', title: `Stopped by an error after ${count}: ${why.reason}. ${jobs}.`, detail: [why.fix, scan.error].filter(Boolean).join(' ') }
}

/** The header chip: "Scan 5/34" while running, "Scan done: 6 jobs at 5+" at the end. */
export function scanChipText(scan) {
  if (!scan) return ''
  const p = scanProgress(scan)
  if (p.live) return `Scan ${p.n}/${p.total}${scan.phase === 'stopping' ? ' (stopping)' : ''}`
  const top = rankResults(scan.rows).top.length
  const jobs = `${top} job${top === 1 ? '' : 's'} at ${MIN_TOP_SCORE}+`
  return scan.phase === 'done' ? `Scan done: ${jobs}` : scan.error ? `Scan stopped by an error: ${jobs}` : `Scan stopped: ${jobs}`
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

/** "31 jobs to score, about 15 minutes (via CLI)". timing = GET /analysis-timing ({provider, count, avg_seconds}).
 *  With jobs over the cap (`more`): "60 of 112 jobs will be scored now, about 14 minutes (via CLI). 52 more can be
 *  scored after with 'Score next 60'." */
export function confirmText(count, timing, hours, { more = 0, cap = SCAN_CAP } = {}) {
  if (!count) return `Nothing to score in the last ${hours} hours.`
  const measured = timing && timing.count > 0 && Number(timing.avg_seconds) > 0
  const per = measured ? Number(timing.avg_seconds) : FALLBACK_SECONDS_PER_JOB
  const via = timing && timing.provider ? ` (via ${String(timing.provider).toUpperCase()})` : ''
  const basis = measured
    ? `Based on the average of the last ${timing.count} analysis call${timing.count === 1 ? '' : 's'}: ${Math.round(per)} s each.`
    : `No analysis call has been timed yet, so this assumes ${per} s per job.`
  if (more > 0) {
    return `${count} of ${count + more} jobs will be scored now, ${durationText(count * per)}${via}. `
      + `${more} more can be scored after with '${nextLabel(cap)}'. ${basis}`
  }
  return `${count} job${count === 1 ? '' : 's'} to score, ${durationText(count * per)}${via}. ${basis}`
}

export const nextLabel = (cap = SCAN_CAP) => `Score next ${cap}`

/** The folded line under the results: "52 not scored yet (over the 60 cap)"; jobs left when a scan stopped are named too. */
export function waitingText(waiting, cap = SCAN_CAP) {
  const list = waiting || []
  if (!list.length) return ''
  const over = list.filter(w => w.why !== 'stopped').length
  const left = list.length - over
  const why = !left ? `over the ${cap} cap` : !over ? 'left when the scan stopped'
    : `${over} over the ${cap} cap, ${left} left when the scan stopped`
  return `${list.length} not scored yet (${why})`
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
  // view: the panel is 'open', 'min' (minimised to the header chip) or 'hidden' (X). seen: the ending has been looked at.
  let state = { plan: null, scan: _load(storage), busy: false, view: 'hidden', seen: true }
  if (state.scan && (state.scan.phase === 'running' || state.scan.phase === 'stopping')) {
    state.scan = { ...state.scan, phase: 'stopped', current: null, waiting: _leftOver(state.scan),
      error: 'The page was reloaded or closed while the scan was running. Every score finished before that is kept.' }
    _save(storage, state.scan)
  }
  const emit = () => subs.forEach(f => { try { f() } catch { /* a bad listener never breaks the scan */ } })
  const setState = (patch) => { state = { ...state, ...patch }; emit() }
  const setScan = (patch) => { state = { ...state, scan: { ...state.scan, ...patch } }; _save(storage, state.scan); emit() }
  const running = () => state.scan && (state.scan.phase === 'running' || state.scan.phase === 'stopping')
  // The ending is "seen" at once only when the panel is open in front of the owner; otherwise the header chip keeps it.
  const _ended = () => { state = { ...state, seen: state.view === 'open' } }

  // Count, cap and estimate; shared by the two scan buttons and "Score next 60". `only` = the waiting ids.
  async function plan(def, kind, { fetch, now, max, feedLimit, only = null, carry = null }) {
    setState({ busy: true })
    try {
      const get = async (url) => { const r = await fetch(url); if (!r.ok) throw new Error(`${url} returned HTTP ${r.status}`); return r.json() }
      const [visible, hidden, timing] = await Promise.all([
        get(`/jobs?limit=${feedLimit}`),
        get(`/jobs?filter_type=hidden&limit=${feedLimit}`),
        get('/analysis-timing').catch(() => null),
      ])
      const cap = scanCap(max)
      const sel = selectScanJobs(visible, hidden, { hours: def.hours, now, max: cap, only })
      if (only) {
        // A waiting job the feed no longer returns (pruned or hidden meanwhile) is still accounted for.
        const found = new Set([...sel.queue, ...sel.remainder, ...sel.skipped].map(j => String(j.id)))
        for (const id of only) if (!found.has(String(id))) {
          const w = (carry && carry.waiting || []).find(x => String(x.id) === String(id))
          sel.skipped.push({ id, title: w ? w.title : `job ${id}`, reason: SKIP_REASONS.hidden })
        }
      }
      setState({ busy: false, plan: { kind, label: def.label, hours: def.hours, queue: sel.queue,
        remainder: sel.remainder.map(j => waitingEntry(j, 'cap')), reused: sel.reused, skipped: sel.skipped, timing,
        text: only && !sel.queue.length
          ? 'Nothing left to score: every waiting job was opened, analysed, applied to or hidden meanwhile.'
          : confirmText(sel.queue.length, timing, def.hours, { more: sel.remainder.length, cap }),
        cap, knob: max != null && max !== '' && scanCap(max) === Number(max) ? Number(max) : null, next: !!only, carry } })
    } catch (e) {
      setState({ busy: false, plan: { kind, label: def.label, hours: def.hours, queue: [], remainder: [], reused: [], skipped: [],
        error: _errText(e), cap: scanCap(max), next: !!only, carry } })
    }
  }

  return {
    getState: () => state,
    subscribe(f) { subs.add(f); return () => subs.delete(f) },
    isRunning: () => !!running(),

    /** The panel: open | min | hidden. The scan itself never depends on it. */
    setView(view) {
      const ended = state.scan && !running()
      setState({ view, seen: view === 'open' && ended ? true : state.seen })
    },

    /** One results row changed outside the scan: a fresh read lowered the score (25.2) or a proposal was sent (25.7). */
    patchRow(id, patch) {
      const sc = state.scan
      if (!sc || !(sc.rows || []).some(r => String(r.id) === String(id))) return false
      setScan({ rows: sc.rows.map(r => (String(r.id) === String(id) ? { ...r, ...patch } : r)) })
      return true
    },

    /** Step 1 (12.3): count and estimate; nothing is scored until start(). `max` = the falconCatchUpMax knob or null. */
    async prepare(kind, { fetch = globalThis.fetch, now = Date.now(), max = null, feedLimit = 800 } = {}) {
      const def = SCAN_KINDS[kind]
      if (!def) throw new Error(`unknown scan kind ${kind}`)
      if (running()) return
      await plan(def, kind, { fetch, now, max, feedLimit })
    },

    /** "Score next 60" (13.2): the same scan on the jobs still waiting from the last run. Same skip rules (a job opened,
     *  analysed or hidden meanwhile is skipped or reused); the results so far stay in the panel. */
    async prepareNext({ fetch = globalThis.fetch, now = Date.now(), max = null, feedLimit = 800 } = {}) {
      const sc = state.scan
      if (!sc || running() || !(sc.waiting && sc.waiting.length)) return
      const def = SCAN_KINDS[sc.kind] || { label: sc.label, hours: sc.hours }
      await plan(def, sc.kind, { fetch, now, max, feedLimit, only: sc.waiting.map(w => w.id),
        carry: { rows: sc.rows || [], skipped: sc.skipped || [], startedAt: sc.startedAt, waiting: sc.waiting } })
    },

    cancel() {
      const p = state.plan
      setState({ plan: null })
      // "Score next" found nothing left: clear the waiting line so it does not offer the same empty run again.
      if (p && p.next && !p.error && !p.queue.length && !(p.remainder || []).length && state.scan) setScan({ waiting: [] })
    },

    /** Step 2 (12.4): the owner pressed Start. Sequential; deps = {fetch, rulesForAnalyser, friendlyApiError, recordViolations}. */
    async start(deps) {
      const plan = state.plan
      if (!plan || !plan.queue || !plan.queue.length) { setState({ plan: null }); return }
      stopRequested = false
      const carry = plan.carry || { rows: [], skipped: [] }
      const runStartedAt = new Date().toISOString()
      const avgBefore = plan.timing && plan.timing.count > 0 && Number(plan.timing.avg_seconds) > 0 ? Number(plan.timing.avg_seconds) : null
      const reusedRows = plan.reused.map(j => scanRow(j, j.last_analysis, { origin: 'earlier' }))
      state = { ...state, plan: null, view: 'open', seen: false, scan: {
        kind: plan.kind, label: plan.label, hours: plan.hours, phase: 'running',
        startedAt: (plan.next && carry.startedAt) || runStartedAt, runStartedAt, avgBefore, waitingFor: null,
        finishedAt: null, total: plan.queue.length, done: 0, current: null, rows: _mergeRows(carry.rows, reusedRows),
        skipped: [...carry.skipped, ...plan.skipped], error: null, estimate: plan.text, timings: [],
        cap: plan.cap, queued: plan.queue.map(j => waitingEntry(j, 'stopped')), waiting: plan.remainder || [],
      } }
      _save(storage, state.scan); emit()
      for (const job of plan.queue) {
        if (stopRequested) break
        // Task 25.3: the owner's own Analyse / Generate goes first. Only the NEXT job waits; Stop is honoured while waiting.
        if (deps.waitForOwner) {
          await deps.waitForOwner({ shouldStop: () => stopRequested, onWait: (what) => setScan({ current: null, waitingFor: what || 'your work' }) })
          if (state.scan.waitingFor) setScan({ waitingFor: null })
          if (stopRequested) break
        }
        setScan({ current: { id: job.id, title: job.title, startedAt: Date.now() } })
        try {
          const res = await scoreOneJob(job, deps)
          const sc = state.scan
          if (res.skipped) {
            const rows = res.skipped.reason === SKIP_REASONS.analysed && res.job && res.job.last_analysis
              ? _mergeRows(sc.rows, [scanRow(res.job, res.job.last_analysis, { origin: 'earlier' })]) : sc.rows
            setScan({ done: sc.done + 1, skipped: [...sc.skipped, res.skipped], rows })
          } else {
            setScan({ done: sc.done + 1, rows: _mergeRows(sc.rows, [res.row]),
              timings: [...sc.timings, { id: job.id, title: res.row.title, score: res.row.score, verdict: res.row.verdict, seconds: res.row.seconds, run: runStartedAt }] })
          }
        } catch (e) {
          _ended()
          setScan({ phase: 'failed', current: null, waitingFor: null, finishedAt: new Date().toISOString(), waiting: _leftOver(state.scan),
            error: `Stopped at job ${state.scan.done + 1} of ${state.scan.total} ("${job.title}"): ${_errText(e)}. Every score before it is kept.` })
          return
        }
      }
      _ended()
      // Stop pressed during the last job: everything was scored, so the scan finished
      setScan({ phase: stopRequested && state.scan.done < state.scan.total ? 'stopped' : 'done', current: null, waitingFor: null, finishedAt: new Date().toISOString(), waiting: _leftOver(state.scan) })
    },

    /** Stop: the job in flight finishes (its score is kept, it already cost a call), then the scan stops. */
    stop() {
      if (!state.scan || state.scan.phase !== 'running') return
      stopRequested = true
      setScan({ phase: 'stopping' })
    },
  }
}

// The jobs of this run not processed yet (stop, failure or reload) go first in the waiting list, then the over-cap ones.
function _leftOver(scan) {
  const queued = Array.isArray(scan && scan.queued) ? scan.queued : []
  const waiting = Array.isArray(scan && scan.waiting) ? scan.waiting : []
  const left = queued.slice(scan.done || 0)
  const ids = new Set(left.map(w => String(w.id)))
  return [...left, ...waiting.filter(w => !ids.has(String(w.id)))]
}

// One row per job: a newer score for the same job replaces the older one.
function _mergeRows(a, b) {
  const m = new Map()
  for (const r of [...(a || []), ...(b || [])]) m.set(String(r.id), r)
  return [...m.values()]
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
