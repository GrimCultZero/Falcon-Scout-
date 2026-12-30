// Client-risk and competition rules for the analyser (owner, 2026-11-24). Pure functions, no I/O:
// the analyser prompt states these rules, and applyClientRiskGuards() enforces them in code
// because prompt rules alone get ignored (see the audit-job override in JobDetail.jsx).
//
// 1. UNVERIFIED PAYMENT is not junk by itself. Upwork's own guidance calls it a weak signal: a client
//    who has not added a card is usually just new (1 in 5 postings), and the real cost is that Upwork
//    gives no payment protection until a method is verified. Artem never accepts a contract before the
//    client verifies, so it is a flag, not a deduction. It is treated as junk / likely fraud ONLY when the
//    client is in a high-risk country. The list is the owner's call ("Pakistan, Nigeria, anything generally
//    considered high risk; you name it"). No public source ranks countries by fake Upwork clients (checked
//    2026-11-24), so it rests on our own data (Pakistan 43% and Bangladesh 64% of postings unverified, against
//    about 11% for the US) plus the two countries most often named for advance-fee and impersonation fraud.
//    Deliberately NOT listed: Turkey and Belgium look high but on 9-10 postings, and are ordinary markets.
//    Extend or trim the list here; the prompt and the tests read it from this constant.
// 2. COMPETITION: a client who is already interviewing anyone (even one or two), or a pool of 50+ applicants,
//    caps the score. Our own reply rate at 50+ applicants is about 2%, against about 20% at 20-49.
//    Task 25.1 (owner, 2026-12-29): a shortlist (3+) or a crowd (50+) is never APPLY. Job 30568 stayed APPLY 7 with 4
//    interviewing because the old ceiling was 7 and 7 is already APPLY. Ceilings: 1-2 -> 8, 3-4 -> 6, 5-9 -> 5, 10+ -> 4,
//    50+ applicants -> 6, 50+ AND 3+ interviewing -> 4. A ceiling of 6 or lower turns APPLY into MAYBE; 4 or lower is a SKIP.

export const HIGH_RISK_UNVERIFIED_COUNTRIES = ['pakistan', 'nigeria', 'bangladesh', 'ghana']

/** "Pakistan, Nigeria, Bangladesh, Ghana" -- the list as it is written into the analyser prompt. */
export function highRiskCountriesLabel() {
  return HIGH_RISK_UNVERIFIED_COUNTRIES.map(c => c.charAt(0).toUpperCase() + c.slice(1)).join(', ')
}

const _COUNTRY_CODES = { pk: 'pakistan', pak: 'pakistan', ng: 'nigeria', nga: 'nigeria', bd: 'bangladesh', bgd: 'bangladesh', gh: 'ghana', gha: 'ghana' }

function _countryKey(c) {
  const s = String(c == null ? '' : c).trim().toLowerCase()
  return _COUNTRY_CODES[s] || s
}

/** @returns {{unverified: boolean, country: string, highRisk: boolean}}
 *  `unverified` is true ONLY for an explicit false: null/undefined means the client panel was not read. */
export function paymentRisk(job) {
  const unverified = !!job && job.payment_verified === false
  const key = _countryKey(job && job.client_country)
  return { unverified, country: key, highRisk: unverified && HIGH_RISK_UNVERIFIED_COUNTRIES.includes(key) }
}

/** Lower bound of Upwork's applicants band: "Less than 5" -> 0, "5 to 10" -> 5, "20 to 50" -> 20, "50+" -> 50,
 *  a bare number -> itself. Unreadable -> null. */
export function applicantsLowerBound(raw) {
  if (raw == null) return null
  const s = String(raw).trim().toLowerCase()
  if (!s) return null
  if (/less than/.test(s)) return 0
  const m = s.match(/\d+/)
  return m ? Number(m[0]) : null
}

/** The competition read for a job: how many are being interviewed, the applicants band, and the score
 *  ceiling they imply (null = no ceiling) with the human reasons behind it. */
export function competitionSignal(job) {
  const interviewing = Number(job && job.interviewing) || 0
  const applicants = applicantsLowerBound(job && job.proposals)
  const reasons = []
  let ceiling = null
  const cap = (n, why) => { ceiling = ceiling == null ? n : Math.min(ceiling, n); reasons.push(why) }

  if (interviewing >= 10) cap(4, `client is already interviewing ${interviewing} candidates, the shortlist is closing`)
  else if (interviewing >= 5) cap(5, `client is already interviewing ${interviewing} candidates, the funnel is heavily shortlisted`)
  else if (interviewing >= 3) cap(6, `client is already interviewing ${interviewing} candidates, the funnel is filling`)
  else if (interviewing >= 1) cap(8, `client is already interviewing ${interviewing} candidate${interviewing === 1 ? '' : 's'}`)

  const crowded = applicants != null && applicants >= 50
  if (crowded) cap(6, 'a crowded pool of 50+ applicants')
  if (crowded && interviewing >= 3) cap(4, '50+ applicants AND an interview shortlist already forming')

  return { interviewing, applicants, crowded, ceiling, reasons }
}

/** The deductions the prompt asks the model to make. Deterministic, from the data. Task 24.3: each item is
 *  { show, note } -- `show` is the one plain line the owner reads, `note` is the instruction for the model only. */
export function competitionFlags(job) {
  const sig = competitionSignal(job)
  const out = []
  const n = sig.interviewing
  const add = (show, note) => out.push({ show, note })
  const interviewing = `Client is already interviewing ${n} candidate${n === 1 ? '' : 's'}.`
  if (n >= 10) add(interviewing, 'The shortlist is closing: verdict SKIP, -4 points, score at most 4')
  else if (n >= 5) add(interviewing, 'The funnel is heavily shortlisted: cap verdict at MAYBE, -3 points, score at most 5')
  else if (n >= 3) add(interviewing, 'The funnel is filling: cap verdict at MAYBE, -2 points, score at most 6')
  else if (n >= 1) add(interviewing, 'Someone is already ahead: -1 point, score at most 8')
  if (sig.crowded) add('Crowded: 50+ applicants (your reply rate there is about 2%).', 'Cap verdict at MAYBE, -1 point, score at most 6 (our own reply rate at 50+ is about 2%, against about 20% at 20-49)')
  if (sig.crowded && n >= 3) add('50+ applicants and a shortlist already forming.', 'Verdict SKIP, score at most 4')
  return out
}

/** The verdict a ceiling allows: 4 or lower is a SKIP, 6 or lower is never an APPLY (Task 25.1). A SKIP stays a SKIP. */
export function verdictUnderCeiling(verdict, ceiling) {
  if (ceiling == null) return verdict
  if (ceiling <= 4) return 'SKIP'
  return ceiling <= 6 && String(verdict || '').toUpperCase() === 'APPLY' ? 'MAYBE' : verdict
}

/** "4 candidates interviewing", "50+ applicants": the short reasons for the "was 7, now 6" line (Task 25.2). */
export function competitionShort(job) {
  const sig = competitionSignal(job)
  const out = []
  if (sig.interviewing >= 1) out.push(`${sig.interviewing} candidate${sig.interviewing === 1 ? '' : 's'} interviewing`)
  if (sig.crowded) out.push('50+ applicants')
  return out.join(', ')
}

/** Task 25.2: the ceiling of the CURRENT stored counts applied to an already stored score, without an AI call.
 *  Returns the changed analysis (with `recap`: was / now / why), or null when nothing changes. Never raises a score.
 *  `was` stays the first score when a second refresh lowers it again. */
export function recapScore(analysis, job, now = new Date()) {
  if (!analysis || typeof analysis !== 'object' || !job) return null
  const score = Number(analysis.score)
  const sig = competitionSignal(job)
  if (sig.ceiling == null || analysis.score == null || !Number.isFinite(score)) return null
  const next = Math.min(score, sig.ceiling)
  const verdict = verdictUnderCeiling(analysis.verdict, sig.ceiling)
  if (next === score && verdict === analysis.verdict) return null
  const prev = analysis.recap && typeof analysis.recap === 'object' ? analysis.recap : null
  const recap = { was: prev ? prev.was : score, was_verdict: prev ? prev.was_verdict : (analysis.verdict || null), now: next, verdict,
    why: competitionShort(job), interviewing: sig.interviewing, applicants: (job && job.proposals) ?? null, at: now.toISOString() }
  return { ...analysis, score: next, verdict, recap }
}

/** "was 7, now 6: 4 candidates interviewing"; when only the verdict moved: "was APPLY 6, now MAYBE 6: ...". */
export function recapText(recap) {
  if (!recap) return ''
  const same = Number(recap.was) === Number(recap.now)
  const a = same ? `${recap.was_verdict || ''} ${recap.was}`.trim() : recap.was
  const b = same ? `${recap.verdict || ''} ${recap.now}`.trim() : recap.now
  return `was ${a}, now ${b}: ${recap.why}`
}

export const PAYMENT_UNVERIFIED_SHOW = 'Payment not verified: ask the client to verify before accepting a contract.'

/** The payment mandatory flag ({ show, note }), or null when payment is verified or unknown. */
export function paymentFlag(job) {
  const r = paymentRisk(job)
  if (!r.unverified) return null
  if (r.highRisk) {
    return { show: `Payment not verified and the client is in ${job.client_country}: treated as junk / likely fraud (hard disqualifier).`,
      note: 'PAYMENT NOT VERIFIED + CLIENT IN A HIGH-RISK COUNTRY: treat as junk / likely fraud. This is HARD DISQUALIFIER 3, score 0, verdict SKIP' }
  }
  return { show: PAYMENT_UNVERIFIED_SHOW,
    note: 'Most likely a new client who has not added a card yet. NOT a disqualifier and NO point deduction (Artem never accepts a contract before the client verifies; Upwork gives no payment protection until then). Include exactly one flag about payment: the SHOW line.' }
}

/** Enforce the rules above on the model's parsed answer. Returns { parsed, events } where events name each
 *  guard that changed something (fed to the violation telemetry). Never raises a score. */
export function applyClientRiskGuards(parsed, job, { skipCeiling = false } = {}) {
  const events = []
  if (!parsed || typeof parsed !== 'object') return { parsed, events }
  const flags = Array.isArray(parsed.flags) ? [...parsed.flags] : []
  const addFlag = (f) => { if (!flags.includes(f)) flags.push(f) }

  const pay = paymentRisk(job)
  if (pay.highRisk && !(parsed.verdict === 'SKIP' && (Number(parsed.score) || 0) <= 1)) {
    parsed = { ...parsed, verdict: 'SKIP', score: 0 }
    addFlag(`Payment not verified and the client is in ${job.client_country}: treated as junk / likely fraud (hard disqualifier).`)
    events.push('unverified-high-risk-country')
  }

  const sig = competitionSignal(job)
  const score = Number(parsed.score)
  if (!skipCeiling && sig.ceiling != null) {
    // 25.1: the verdict follows the ceiling even when the model already scored at or under it (APPLY 6 is a MAYBE).
    const over = Number.isFinite(score) && score > sig.ceiling
    const verdict = verdictUnderCeiling(parsed.verdict, sig.ceiling)
    if (over) {
      parsed = { ...parsed, score: sig.ceiling, verdict }
      addFlag(`Score capped at ${sig.ceiling}/10: ${sig.reasons.join('; ')}.`)
      events.push('competition-ceiling')
    } else if (verdict !== parsed.verdict) {
      parsed = { ...parsed, verdict }
      addFlag(`${verdict}: ${sig.reasons.join('; ')}.`)
      events.push('competition-verdict')
    }
  }
  return { parsed: { ...parsed, flags }, events }
}

/** Key points for the top of the analysis: the model's own `key_points` (string or {text, tone}),
 *  cleaned to at most 4 with a tone of good / warn / bad. */
export function cleanKeyPoints(raw) {
  if (!Array.isArray(raw)) return []
  const out = []
  for (const k of raw) {
    const text = String(k && typeof k === 'object' ? (k.text ?? '') : (k ?? '')).trim()
    if (!text) continue
    const tone = k && typeof k === 'object' && ['good', 'warn', 'bad'].includes(k.tone) ? k.tone : 'warn'
    out.push({ text: text.length > 140 ? text.slice(0, 139) + '…' : text, tone })
    if (out.length === 4) break
  }
  return out
}
