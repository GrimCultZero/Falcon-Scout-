// Metro P6 (Oleh, 2 Dec: "make Metro match the story"). Pure helpers, tested in Node (tests/metro/p6-ui.test.js).
// Part A: every wave is 3 messages; after it the lead rests 60-90 days; a new wave only after a re-read finds 2+ new facts.

import { shortDate } from './chainView.js'

// The Chains station's Waves box (GET /metro/campaigns/{cid}/waves): its lines, in plain words. Nothing here writes or sends.
export function wavesLines(w) {
  const c = w?.counts || {}
  const out = []
  if (c.due) out.push({ key: 'due', text: `Waves due: ${c.due}`, hint: 'A re-read found 2 or more new facts: Write chains writes their next wave' })
  if (c.reread_needed) out.push({ key: 'reread_needed', text: `Rest over: ${c.reread_needed} ${c.reread_needed === 1 ? 'lead needs' : 'leads need'} a re-read`, hint: 'Prepare next wave reads their company again (website + hooks); nothing is written or sent' })
  if (c.resting) out.push({ key: 'resting', text: `Resting: ${c.resting}${w.next_rest_end ? ` (the first rest ends ${shortDate(w.next_rest_end)})` : ''}`, hint: `After a wave a lead gets nothing for ${w.rest_days || 75} days` })
  if (c.nothing_new) out.push({ key: 'nothing_new', text: `Nothing new, skipped: ${c.nothing_new}`, hint: 'The re-read found fewer than 2 new facts: no message (nothing new = no message)' })
  if (c.year_limit) out.push({ key: 'year_limit', text: `Yearly limit reached: ${c.year_limit}`, hint: `At most ${w.max_a_year || 3} waves a year per lead` })
  return out
}

export function prepareLabel(w) {
  const n = w?.counts?.reread_needed || 0
  return { label: n ? `Prepare next wave (${n} ${n === 1 ? 'lead' : 'leads'})` : 'Prepare next wave', disabled: n === 0 }
}

export function wavesEmptyText(w) {
  return `No wave is over yet. After its 3 messages a lead rests ${w?.rest_days || 75} days; a new wave comes only with new facts, at most ${w?.max_a_year || 3} a year.`
}

// Part C (METRO_PLAN 15): the two-line check. A lead the AGENCY line rejects is checked for the DIRECT line (rule-based) before
// any drop. `lineNote` = the Leads table's line under the fit: which line rejected it and why.
export function lineNote(line) {
  const st = line?.state
  if (!st || st === 'agency') return line?.moved_back ? { text: line.moved_back.why, tone: 'brown' } : null
  if (st === 'needs_company') return { text: `Needs a company: ${line.why}`, tone: 'grey' }
  if (st === 'direct_candidate') return { text: `Agency line: no (${line.agency_why}) · direct fit ${line.niche_score}: a Direct candidate`, tone: 'cyan' }
  if (st === 'direct_unmeasured') return { text: `Agency line: no (${line.agency_why}) · direct ${line.niche_score} so far, up to ${line.niche_possible} once measured`, tone: 'grey' }
  if (st === 'excluded_pending') return { text: `Under 50 on both lines: agency (${line.agency_why}), direct fit ${line.niche_score}`, tone: 'brown' }
  if (st === 'excluded') return { text: `Excluded for good: under 50 on both lines (agency ${line.agency_score}, direct ${line.niche_score})`, tone: 'brown' }
  if (st === 'moved') {
    if (line.wrong_line) return { text: `On the direct line, but: ${line.wrong_line}`, tone: 'brown' }
    return { text: `From the agency line (agency ${line.agency_score}; direct fit ${line.niche_score})`, tone: 'cyan' }
  }
  // P7 Part A item 1: only leads that are clearly NOT marketing agencies go to the direct line
  if (st === 'agency_rejected') return { text: `Agency line: no (${line.agency_why}) · a marketing agency, so never the direct line`, tone: 'grey' }
  if (st === 'agency_unclear') return { text: `Agency? Check by hand: ${line.kind_why}`, tone: 'brown' }
  return null
}
export const LINE_TONE = { cyan: '#0a8fb0', grey: 'rgba(0,12,14,0.6)', brown: '#8a3c08' }

// The Shortlist station's "Check for the direct line" box (GET /metro/campaigns/{cid}/line-check)
export function lineCheckLines(c) {
  const n = c?.counts || {}
  const out = []
  if (n.direct_candidate) out.push({ key: 'direct_candidate', text: `Direct candidates: ${n.direct_candidate}`, hint: `The agency line rejects them, the direct line scores them ${c.direct_min || 50} or more: a possible client itself` })
  if (n.direct_unmeasured) out.push({ key: 'direct_unmeasured', text: `Could fit the direct line once measured: ${n.direct_unmeasured}`, hint: 'Under 50 on the direct line so far, but rules not measured yet (PageSpeed, the Business Profile ...) could lift them: never excluded on missing data' })
  if (n.agency_unclear) out.push({ key: 'agency_unclear', text: `Agency? Check by hand: ${n.agency_unclear}`, hint: 'The rules cannot tell if they are a marketing agency. They go nowhere until you pick Agency or Not an agency in the lead panel' })
  if (n.agency_rejected) out.push({ key: 'agency_rejected', text: `Agencies under ${c.direct_min || 50}: ${n.agency_rejected}`, hint: 'Marketing agencies the agency line rejects: dropped from the agency line, never offered to the direct line' })
  if (n.moved_back) out.push({ key: 'moved_back', text: `Moved back from the direct line: ${n.moved_back}`, hint: 'Moved to the direct line before 4 Dec, but they sell marketing themselves (or the rules cannot tell): back on the agency line, with the reason' })
  if (n.needs_company) out.push({ key: 'needs_company', text: `Needs a company: ${n.needs_company}`, hint: 'No company, a placeholder ("Stealth Startup"), no website or a site that never answered: neither line can read it, so it is not dropped' })
  if (n.excluded_pending) out.push({ key: 'excluded_pending', text: `Under 50 on both lines: ${n.excluded_pending}`, hint: 'Even if every unmeasured rule matched, the direct line stays under 50. "Exclude for good" puts them on the hard suppression list' })
  if (n.excluded) out.push({ key: 'excluded', text: `Excluded for good: ${n.excluded}`, hint: 'Never contacted, never re-imported' })
  if (n.moved) out.push({ key: 'moved', text: `Moved to the direct line: ${n.moved}`, hint: 'They kept their LinkedIn state and email' })
  return out
}

// Part D (item 1): "LinkedIn wave done (Linked Helper)". The LinkedIn wave of an APPROVED chain went out through Linked Helper
// (outside Metro): mark its messages sent today, so the email wave ("only if no reply") gets its dates. Hidden when nothing is left.
export function liDone(chain) {
  const open = (chain?.touches || []).filter((t) => t.channel === 'linkedin' && ['draft', 'scheduled'].includes(t.status))
  const approved = chain?.status?.state === 'approved'
  if (!open.length || !approved) return { show: false }
  const emails = (chain.touches || []).some((t) => t.channel === 'email')
  return {
    show: true, n: open.length, label: 'LinkedIn wave done (Linked Helper)',
    confirm: `Mark the ${open.length} LinkedIn ${open.length === 1 ? 'message' : 'messages'} as sent today through Linked Helper?`
      + (emails ? ' The email wave then follows on its dates, only if there is no reply.' : '')
      + ' If they replied on LinkedIn, record the reply instead: it stops everything.',
  }
}

// Part D (item 3, METRO_PLAN 28's leftover): the Write card's counts are clickable and open that Review chains chip. Same words as
// chainStatesLine; `chip` = the Review chains chip it opens (null = no chip shows these leads: due / resting are on the Waves box).
const STATE_PARTS = [['written', 'ready to review', 'review'], ['issues', 'flagged', 'flagged'], ['approved', 'approved', 'approved'],
  ['held', 'held (same company)', 'held'], ['ready', 'ready to write', 'not_written'], ['waiting', 'waiting for a channel', 'waiting'],
  ['none', 'not written yet', 'not_written'], ['too_few', 'not written (too few facts, or no fitting case)', 'not_written'], ['not_fit', 'not a fit (white-label vendor)', 'not_written'], ['due', 'due for a new wave', null], ['resting', 'resting after their wave', null]]
export function stateParts(states = {}) {
  return STATE_PARTS.filter(([k]) => (states[k] || 0) > 0).map(([k, words, chip]) => ({ key: k, text: `${states[k]} ${words}`, chip }))
}

// "Move N to <Direct campaign>" / the "Direct candidates" pool (made on the first move when no Direct campaign exists)
export function moveTargets(c) {
  const t = (c?.targets || []).map((x) => ({ value: String(x.id), label: x.pool ? `${x.name} (pool)` : x.name }))
  if (!(c?.targets || []).some((x) => x.pool)) t.push({ value: 'pool', label: 'Direct candidates (pool, made now)' })
  return t
}
