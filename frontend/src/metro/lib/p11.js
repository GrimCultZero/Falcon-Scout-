// P11 Part A (Oleh, 18 Dec 2026): "They replied" / "I answered by hand" and "Exclude from sending" on the lead panel and the Review
// chains card. Pure helpers, tested in Node (tests/metro/p11-ui.test.js). The backend decides everything (api/metro/handmark.py).

export const CHANNELS = [['linkedin', 'LinkedIn'], ['email', 'Email']]
export const EXCLUDE_REASONS = ['replied', 'asked not to', 'client', 'not a fit', 'other']

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
export function shortDate(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(iso || ''))
  return m ? `${+m[3]} ${MONTHS[+m[2] - 1]}` : ''
}

// today as YYYY-MM-DD in the browser's own day (the default date of the form)
export function todayIso(now = new Date()) {
  const p = (n) => String(n).padStart(2, '0')
  return `${now.getFullYear()}-${p(now.getMonth() + 1)}-${p(now.getDate())}`
}

// the line the panel shows for a mark in force
export function handLine(hand) {
  if (!hand) return ''
  const ch = hand.channel === 'email' ? 'email' : 'LinkedIn'
  const what = hand.kind === 'answered' ? 'You answered by hand' : 'Replied (by hand)'
  return `${what} · ${ch}${hand.at ? ` · ${shortDate(hand.at)}` : ''}`
}

export function excludedLine(ex) {
  if (!ex) return ''
  return `Excluded from sending: ${ex.reason}${ex.note ? ` (${ex.note})` : ''}${ex.at ? ` · since ${shortDate(ex.at)}` : ''}`
}

// what the form sends; null = not ready (the reason for Exclude is required, the date must not be in the future)
export function markBody(form, today = todayIso()) {
  if (!form || !['replied', 'answered'].includes(form.kind)) return null
  if (!CHANNELS.some(([k]) => k === form.channel)) return null
  if (form.at && (!/^\d{4}-\d{2}-\d{2}$/.test(form.at) || form.at > today)) return null
  return { kind: form.kind, channel: form.channel, at: form.at || today, text: (form.text || '').trim() }
}

export function excludeBody(form) {
  if (!form || !EXCLUDE_REASONS.includes(form.reason)) return null
  return { reason: form.reason, note: (form.note || '').trim() }
}

// the notice after each action (what it changed, in Oleh's words)
export function markNotice(r) {
  const n = r?.stopped?.touches_cancelled || 0
  const who = (r?.stopped?.leads || []).length > 1 ? 'the whole company' : 'this person'
  return `${r?.kind === 'answered' ? 'Answered by hand' : 'Reply recorded'}: every channel stopped for ${who}` +
    (n ? ` (${n} unsent message${n === 1 ? '' : 's'} cancelled)` : '') + `; ${r?.card_made ? 'a CRM card made' : 'the CRM card updated'}`
}
export function excludeNotice(r) {
  const n = (r?.leads || []).length
  return `Excluded from sending${n > 1 ? ` (${n} rows of this person, in every campaign)` : ''}` +
    (r?.touches_cancelled ? `; ${r.touches_cancelled} unsent message${r.touches_cancelled === 1 ? '' : 's'} cancelled` : '')
}
