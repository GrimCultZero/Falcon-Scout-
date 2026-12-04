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

// Part B: the pre-campaign spam test (METRO_PLAN Phase 4 item 6). The backend decides; these only word it.
export const SPAM_FOLDERS = [
  { folder: 'inbox', label: 'Inbox' },
  { folder: 'promotions', label: 'Promotions' },
  { folder: 'spam', label: 'Spam' },
  { folder: 'not_arrived', label: 'Not arrived' },
]
const VERDICT = {
  sending: { label: 'Spam test: sending', tone: 'warn' },
  pending: { label: 'Spam test: tell Metro where it landed', tone: 'warn' },
  warning: { label: 'Spam test: Promotions, confirm to start', tone: 'warn' },
  refuse: { label: 'Spam test: refused, fix and test again', tone: 'bad' },
  pass: { label: 'Spam test: passed', tone: 'ok' },
}
export function spamBadge(test, gate) {
  if (!test) return { label: 'No spam test yet: sending is locked', tone: 'bad' }
  if (gate?.ok) return { label: `Spam test valid until ${String(test.valid_until || '').slice(0, 10)}`, tone: 'ok' }
  if (['pass', 'warning'].includes(test.verdict) && (test.verdict === 'pass' || test.confirmed_at)) return { label: 'Spam test no longer valid: run it again', tone: 'bad' }
  return VERDICT[test.verdict] || { label: `Spam test: ${test.verdict}`, tone: 'warn' }
}
export function authLine(auth) {
  if (!auth) return ''
  const parts = ['spf', 'dkim', 'dmarc'].map((k) => `${k.toUpperCase()} ${auth[k] || 'not reported'}`)
  return parts.join(' · ')
}
export function landedChoices(row, minutes = 30) {
  return SPAM_FOLDERS.map((f) => ({
    ...f,
    current: row?.folder === f.folder,
    disabled: !row?.message_id || (f.folder === 'not_arrived' && !row?.not_arrived_ok),
    title: f.folder === 'not_arrived' && !row?.not_arrived_ok ? `Give it ${minutes} minutes and look in every folder, Spam too` : '',
  }))
}
export function spamConfirmText(e1, addresses) {
  return `Send ${e1?.lead || 'the first'}'s E1 ("${e1?.subject || ''}"), exactly as it will go out, to your check addresses `
    + `${(addresses || []).join(' and ')}? Each test email is logged and counts toward the mailbox's daily cap. The lead gets nothing.`
}

// Part C: the mini-audit draft (METRO_PLAN Phase 6 item 3). Direct line only; the backend drafts it by rule from stored facts.
export const AUDIT_STATUS = { draft: 'Draft', finished: 'Finished', sent: 'Sent' }
export function auditLabel(info) {
  if (!info) return ''
  if (!info.id) return 'Mini-audit draft'
  return info.status === 'sent' ? `Mini-audit: sent ${info.sent_on || ''}`.trim() : `Mini-audit: ${(AUDIT_STATUS[info.status] || info.status).toLowerCase()}`
}
export function auditAsked(info) {
  return info?.asked ? (info.status === 'sent' ? 'They asked for the audit (sent)' : 'They asked for the audit: open the draft') : ''
}
export function lineSource(line) {
  if (!line || ['added', 'orphan'].includes(line.kind)) return line?.kind === 'orphan' ? line.source : ''
  return `${line.source}${line.at ? `, ${line.at}` : ''}`
}
export function auditCounts(v) {
  const found = (v?.lines?.found || []).filter((l) => !l.removed && ['finding', 'info', 'hook', 'added', 'orphan'].includes(l.kind)).length
  const missing = (v?.lines?.checked || []).filter((l) => l.kind === 'missing').length
  const edited = Object.values(v?.lines || {}).flat().filter((l) => l.edited).length
  return { found, missing, edited }
}
