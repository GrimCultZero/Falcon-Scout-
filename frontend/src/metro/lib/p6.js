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
  if (!st || st === 'agency') return null
  if (st === 'needs_company') return { text: `Needs a company: ${line.why}`, tone: 'grey' }
  if (st === 'direct_candidate') return { text: `Agency line: no (${line.agency_why}) · direct fit ${line.niche_score}: a Direct candidate`, tone: 'cyan' }
  if (st === 'direct_unmeasured') return { text: `Agency line: no (${line.agency_why}) · direct ${line.niche_score} so far, up to ${line.niche_possible} once measured`, tone: 'grey' }
  if (st === 'excluded_pending') return { text: `Under 50 on both lines: agency (${line.agency_why}), direct fit ${line.niche_score}`, tone: 'brown' }
  if (st === 'excluded') return { text: `Excluded for good: under 50 on both lines (agency ${line.agency_score}, direct ${line.niche_score})`, tone: 'brown' }
  if (st === 'moved') return { text: `From the agency line (agency ${line.agency_score}; direct fit ${line.niche_score})`, tone: 'cyan' }
  return null
}
export const LINE_TONE = { cyan: '#0a8fb0', grey: 'rgba(0,12,14,0.6)', brown: '#8a3c08' }

// The Shortlist station's "Check for the direct line" box (GET /metro/campaigns/{cid}/line-check)
export function lineCheckLines(c) {
  const n = c?.counts || {}
  const out = []
  if (n.direct_candidate) out.push({ key: 'direct_candidate', text: `Direct candidates: ${n.direct_candidate}`, hint: `The agency line rejects them, the direct line scores them ${c.direct_min || 50} or more: a possible client itself` })
  if (n.direct_unmeasured) out.push({ key: 'direct_unmeasured', text: `Could fit the direct line once measured: ${n.direct_unmeasured}`, hint: 'Under 50 on the direct line so far, but rules not measured yet (PageSpeed, the Business Profile ...) could lift them: never excluded on missing data' })
  if (n.needs_company) out.push({ key: 'needs_company', text: `Needs a company: ${n.needs_company}`, hint: 'No company, a placeholder ("Stealth Startup"), no website or a site that never answered: neither line can read it, so it is not dropped' })
  if (n.excluded_pending) out.push({ key: 'excluded_pending', text: `Under 50 on both lines: ${n.excluded_pending}`, hint: 'Even if every unmeasured rule matched, the direct line stays under 50. "Exclude for good" puts them on the hard suppression list' })
  if (n.excluded) out.push({ key: 'excluded', text: `Excluded for good: ${n.excluded}`, hint: 'Never contacted, never re-imported' })
  if (n.moved) out.push({ key: 'moved', text: `Moved to the direct line: ${n.moved}`, hint: 'They kept their LinkedIn state and email' })
  return out
}

// "Move N to <Direct campaign>" / the "Direct candidates" pool (made on the first move when no Direct campaign exists)
export function moveTargets(c) {
  const t = (c?.targets || []).map((x) => ({ value: String(x.id), label: x.pool ? `${x.name} (pool)` : x.name }))
  if (!(c?.targets || []).some((x) => x.pool)) t.push({ value: 'pool', label: 'Direct candidates (pool, made now)' })
  return t
}
