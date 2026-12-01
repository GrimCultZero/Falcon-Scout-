// P5 Part B (LinkedIn Wizard): the pure bits of the screen, testable under node (tests/metro/p5-li-ui.test.js).

export const LI_STATUS = {
  sent: { label: 'sent', color: '#1a9d5c' },
  due: { label: 'due now', color: '#005669' },
  not_due: { label: 'later', color: 'rgba(0,12,14,0.55)' },
  waiting: { label: 'waiting', color: 'rgba(0,12,14,0.55)' },
  blocked: { label: 'skipped', color: '#F2711C' },
  unconfirmed: { label: 'unconfirmed', color: '#F2711C' },
}
export const liStatus = (s) => LI_STATUS[s] || { label: s || '?', color: 'rgba(0,12,14,0.55)' }

// The budget strip: "Messages 3/20 today · 9/60 this week · visits 12/40 · 9-18 (Europe/Kyiv)"
export function budgetLine(a) {
  const caps = a.caps || {}
  const parts = []
  if (a.role === 'messenger') parts.push(`Messages ${a.msgs_today ?? 0}/${caps.msg_day ?? 20} today`, `${a.msgs_week ?? 0}/${caps.msg_week ?? 60} this week`)
  parts.push(`visits ${a.visits_today ?? 0}/${a.visit_cap ?? 60}`)
  if (a.role === 'messenger') parts.push(`${caps.hour_start ?? 9}-${caps.hour_end ?? 18} (${caps.tz || 'Europe/Kyiv'})${a.within_hours === false ? ', outside the hours now' : ''}`)
  return parts.join(' · ')
}

// The one confirmation of a launch: what goes, to how many, from which account
export function launchConfirm(c, step, mode) {
  const n = c?.due?.[step] || 0
  if (mode !== 'send') return `Dry run of ${step} for ${n} lead(s)? The extension reads Messages in ${c?.account || 'the messenger'}'s Chrome and says what it would send. Nothing is sent.`
  const first = c?.first_launch ? ' This is the FIRST launch of the campaign: ONE message goes, so you can watch it.' : ''
  return `Send ${step} from ${c?.account || 'the messenger'} to ${c?.first_launch ? 1 : n} lead(s)?${first} Each message is checked on the page first (no earlier message, still at the company, 1st degree).`
}
