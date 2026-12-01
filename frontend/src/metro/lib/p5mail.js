// P5 Part A (Email Wizard): the pure bits of the screens, testable under node (tests/metro/p5-mail-ui.test.js).

// Row status -> label and colour on the workspace table
export const ROW_STATUS = {
  sent: { label: 'sent', color: '#1a9d5c' },
  due: { label: 'due now', color: '#005669' },
  not_due: { label: 'later', color: 'rgba(0,12,14,0.55)' },
  waiting: { label: 'waiting', color: 'rgba(0,12,14,0.55)' },
  blocked: { label: 'skipped', color: '#F2711C' },
  unconfirmed: { label: 'unconfirmed', color: '#F2711C' },
}
export const rowStatus = (s) => ROW_STATUS[s] || { label: s || '?', color: 'rgba(0,12,14,0.55)' }

// The campaign card's numbers line: "12 sent · 3 due · 1 reply · 0 bounces"
export function cardLine(c) {
  const p = (n, one, many) => `${n} ${n === 1 ? one : many}`
  return [p(c.sent || 0, 'sent', 'sent'), p(c.due || 0, 'due', 'due'), p(c.replies || 0, 'reply', 'replies'), p(c.bounces || 0, 'bounce', 'bounces')].join(' · ')
}

// "Sending now 2/5" and the bar fraction (0..1); null when this campaign is not sending
export function sendingNow(c) {
  if (!c?.sending) return null
  const total = Math.max(1, c.sending.total || 0)
  return { text: `Sending now ${c.sending.sent || 0}/${c.sending.total || 0}`, frac: Math.min(1, (c.sending.sent || 0) / total) }
}

// The Send button's label says what it will do: "Send due now (3)"; disabled when nothing is due or the pre-flight has a red line
export function sendLabel(pf) {
  const n = pf?.due || 0
  return { label: n ? `Send due now (${Math.min(n, pf.cap_left ?? n)} of ${n} due)` : 'Nothing due now', disabled: !n || !pf?.ok || !(pf?.cap_left > 0) }
}

// The confirm text before a send: who gets what, and whether test mode is on
export function confirmText(pf, campaignName) {
  const n = Math.min(pf?.due || 0, pf?.cap_left ?? 0)
  return pf?.test_mode
    ? `Send up to ${n} due email(s) of "${campaignName}"? TEST MODE is ON: only the mailbox's test addresses can receive; the rest are skipped.`
    : `Send up to ${n} due email(s) of "${campaignName}" to the REAL people now? 60-180 s between emails; Stop works at any time.`
}

// Default "Schedule at" value: tomorrow 08:00 (Kyiv wall time, as the backend reads it)
export function defaultScheduleAt(now = new Date()) {
  const f = new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Kyiv', year: 'numeric', month: '2-digit', day: '2-digit' })
  const t = new Date(now.getTime() + 24 * 3600 * 1000)
  return `${f.format(t)}T08:00`
}

// The review card's email "as it will look": the case is an underlined link inside the message
export function segmentsToParts(segments) {
  return (segments || []).map((s, i) => (s.link ? { key: i, link: s.link, href: s.href } : { key: i, text: s.text || '' }))
}

// Mailbox warm-up line: "Warm-up day 3 of 14: 8 a day" / "Cap 25 a day" / "Cap 12 a day (your setting)"
export function capLine(cap) {
  if (!cap) return ''
  if (cap.source === 'warm-up') return `Warm-up day ${cap.warmup_day} of 14: ${cap.cap} a day`
  if (cap.source === 'setting') return `Cap ${cap.cap} a day (your setting)`
  return `Cap ${cap.cap} a day`
}
