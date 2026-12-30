// "Applied" on the open job (Task 25.7, owner, 2026-12-29, job 30556: proposal #542 had been sent and the page still offered
// Generate and "Apply on Upwork"). Pure functions; components/AppliedBanner.jsx draws them.
import { parseTs } from './bidSignals.js'

/** Any recorded proposal counts except a draft that was never sent. */
export const isApplied = (status) => !!status && String(status).toLowerCase() !== 'draft'

/** The proposal the open job shows: the newest one that was sent, or null. */
export function sentProposal(list) {
  const at = (p) => { const t = parseTs(p.submitted_at || p.sent_at || p.created_at); return Number.isNaN(t) ? 0 : t }
  return (Array.isArray(list) ? list : []).filter(p => p && isApplied(p.status)).sort((a, b) => at(b) - at(a) || (b.id || 0) - (a.id || 0))[0] || null
}

/** "29 Dec, 21:14" in Kyiv time; the year only when it is not the current one. */
export function kyivStamp(ts, now = Date.now()) {
  const t = parseTs(ts)
  if (Number.isNaN(t)) return ''
  const parts = (ms) => Object.fromEntries(new Intl.DateTimeFormat('en-GB', { timeZone: 'Europe/Kyiv', day: 'numeric', month: 'short', year: 'numeric',
    hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).formatToParts(new Date(ms)).map(p => [p.type, p.value]))
  const p = parts(t)
  return `${p.day} ${p.month}${p.year !== parts(now).year ? ` ${p.year}` : ''}, ${p.hour}:${p.minute}`
}

/** Connects spent on the proposal, or null when it is not recorded. bid_amount counts only in Connects, never dollars. */
export function connectsOf(p) {
  if (!p) return null
  if (p.connects_bid != null) return Number(p.connects_bid)
  return p.bid_amount != null && /connect/i.test(String(p.bid_currency || '')) ? Number(p.bid_amount) : null
}

/** "APPLIED 29 Dec, 21:14 - 16 Connects - status: sent" */
export function appliedLine(p, now = Date.now()) {
  if (!p) return ''
  const when = kyivStamp(p.submitted_at || p.sent_at, now)
  const c = connectsOf(p)
  return [`APPLIED${when ? ` ${when}` : ''}`, c != null ? `${c} Connect${c === 1 ? '' : 's'}` : null, `status: ${p.status}`].filter(Boolean).join(' - ')
}

/** The body of the hand-made record ("Mark as applied"), for POST /proposal-submitted. */
export function markAppliedBody(jobId, connects, now = new Date()) {
  const n = Math.round(Number(connects))
  return { job_id: jobId, bid_amount: String(Number.isFinite(n) && n > 0 ? n : 0), bid_currency: 'Connects', submitted_at: now.toISOString() }
}
