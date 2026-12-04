// Metro P7 (Oleh's 3 Dec answers, METRO_PLAN 34; the pre-campaign spam test; the mini-audit draft). Pure helpers, tested in Node
// (tests/metro/p7-ui.test.js).

// Part A item 1: "Agency" / "Not an agency" in the lead panel. Shown when the rules cannot tell ("Agency? Check by hand"), and on
// any line-checked lead so a rule mistake can be corrected. A pick is stored with its date and beats the rules.
const PICK_STATES = ['agency_unclear', 'agency_rejected', 'direct_candidate', 'direct_unmeasured', 'excluded_pending', 'moved']
export function agencyPick(lead) {
  const line = lead?.line || {}
  const pick = line.agency_pick || null
  const show = lead?.campaign_type === 'agency' ? PICK_STATES.includes(line.state) || !!pick
    : line.state === 'moved' || !!pick
  return {
    show,
    ask: line.state === 'agency_unclear',
    current: pick?.value || null,
    picked: pick ? `${pick.value === 'agency' ? 'You marked it an agency' : 'You marked it not an agency'} (${String(pick.at || '').slice(0, 10)})` : '',
    why: line.kind_why || '',
  }
}

// Part A item 3: a catch-all address is not a channel until "I verified it" (who and when shown once verified)
export const CATCH_ALL_PANEL = 'Catch-all: not used until verified'
export function verifiedLine(lead) {
  if (!lead?.email_verified_by) return ''
  return `Verified by hand: ${lead.email_verified_by}${lead.email_verified_at ? `, ${String(lead.email_verified_at).slice(0, 10)}` : ''}`
}

// Part A item 2: the Prospect card's default next step
export function stepOrigin(card) {
  if (card?.next_step_origin === 'default') return card.next_step_held ? `Default step · ${card.next_step_held}` : 'Default step (Metro moves its date while a wave or rest runs; edit it to make it yours)'
  return ''
}
