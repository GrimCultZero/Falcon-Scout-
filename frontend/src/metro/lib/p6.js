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
