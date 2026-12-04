// Metro P6 Part E: the CRM and the reminders. Pure helpers (no React, no clock, no storage), tested in Node
// (tests/metro/test_metro_p6e.py). Rules copied from DevScout where they fit: dueModal.js (the pop-up), desktopNotify.js (the alert).

// Temperature: a chip with a symbol AND a word (never colour alone); no red anywhere in Metro (hot = the deep orange).
export const TEMPS = [
  { key: 'hot', label: 'Hot', symbol: '▲', color: '#F2711C', text: '#A8460A' },
  { key: 'warm', label: 'Warm', symbol: '●', color: '#c98a00', text: '#7a5200' },
  { key: 'cold', label: 'Cold', symbol: '▼', color: '#37bbd5', text: '#005669' },
]
export const tempOf = (key) => TEMPS.find((t) => t.key === key) || null

// The chip a row shows: Oleh's own temperature, else the suggestion ("suggested: warm", accepted with a click), else nothing.
export function tempChip(card) {
  const own = tempOf(card?.temperature)
  if (own) return { ...own, suggested: false, text: `${own.symbol} ${own.label}` }
  const sug = tempOf(card?.suggested)
  if (sug && card?.stage === 'replied') return { ...sug, suggested: true, text: `${sug.symbol} suggested: ${sug.label.toLowerCase()}` }
  return null
}

export const VIEWS = [
  { key: 'replied', label: 'Replied', hint: 'Every company that replied on any channel (auto-replies never count; an opt-out gets no card)' },
  { key: 'prospects', label: 'Prospects', hint: 'The top 15% of each campaign by fit score that have 2 or more hooks: worth a personal look, no message needed' },
  { key: 'archived', label: 'Archived', hint: 'No reply for 12 months, an opt-out, or the lead was excluded later: hidden, history kept, never deleted' },
]
export function viewTabs(counts = {}) {
  const n = { replied: counts.replied || 0, prospects: counts.prospect || 0, archived: counts.archived || 0 }
  return VIEWS.map((v) => ({ ...v, n: n[v.key], text: `${v.label} (${n[v.key]})` }))
}

export const lineLabel = (line) => (line === 'agency' ? 'Agency line' : line === 'direct' ? 'Direct line' : '')

// The row's second line: the next step and its day ("Next: send the audit · due today / overdue since 3 Dec").
export function nextLine(card, today) {
  if (!card?.next_step && !card?.next_due) return ''
  const step = card.next_step || 'next step'
  if (!card.next_due) return card.next_step_held ? `Next: ${step} · held while a wave runs` : `Next: ${step}`
  if (card.next_due < today) return `Next: ${step} · overdue since ${card.next_due}`
  if (card.next_due === today) return `Next: ${step} · due today`
  return `Next: ${step} · ${card.next_due}`
}

// ── the "due today" pop-up (DevScout dueModal.js) ──
export const REMIND_LATER_MS = 2 * 3600_000
export const CHECK_EVERY_MS = 30 * 60_000
export const isWeekendDay = (iso) => [0, 6].includes(new Date(`${iso}T00:00:00Z`).getUTCDay())

// Show it? Only while something is due; not on a Saturday or Sunday unless a next step is dated that day; hidden by "Dismiss for
// today" until the next day, and by "Remind me later" for 2 hours.
export function shouldShowDue({ due, today, now, state = {} }) {
  if (!due || !due.total) return false
  if (isWeekendDay(today) && !due.weekend_dated) return false
  if (state.dismissedDay === today) return false
  if (state.remindAt && now < state.remindAt) return false
  return true
}
export const afterRemindLater = (state, now) => ({ ...state, remindAt: now + REMIND_LATER_MS })
export const afterDismissToday = (state, today) => ({ ...state, dismissedDay: today, remindAt: 0 })

// The pop-up's lines, each with the tab it opens.
export function dueLines(due) {
  const out = []
  if (!due) return out
  const steps = due.next_steps || []
  if (steps.length) {
    const late = steps.filter((x) => x.overdue).length
    out.push({ key: 'steps', tab: 'crm', text: `${steps.length} next ${steps.length === 1 ? 'step' : 'steps'} due${late ? ` (${late} overdue)` : ''}` })
  }
  if (due.emails) out.push({ key: 'emails', tab: 'email', text: `${due.emails} ${due.emails === 1 ? 'email' : 'emails'} ready to send: open the Email Wizard to preview and send` })
  if (due.waves) out.push({ key: 'waves', tab: 'leads', text: `${due.waves} ${due.waves === 1 ? 'lead' : 'leads'} due for a new wave` })
  if (due.unseen_replies) out.push({ key: 'replies', tab: 'crm', text: `${due.unseen_replies} ${due.unseen_replies === 1 ? 'reply' : 'replies'} not opened yet` })
  return out
}

// ── the desktop alert on a new reply (DevScout desktopNotify.js + Task 34: several replies in one check make ONE alert) ──
export function replyAlert(replies = []) {
  if (!replies.length) return null
  const who = (r) => `${r.person || 'someone'}${r.company ? ` (${r.company})` : ''}`
  if (replies.length === 1) return { title: `New reply from ${who(replies[0])}`, body: `By ${replies[0].channel}. Open Metro > CRM.` }
  return { title: `${replies.length} new replies`, body: replies.slice(0, 3).map(who).join(', ') + (replies.length > 3 ? ' ...' : '') + '. Open Metro > CRM.' }
}

// The conversation's lines: who, when, the channel; ours are "us", theirs "them" (an auto-reply is tagged).
export function convoLabel(m) {
  const who = m.who === 'us' ? 'We wrote' : m.kind === 'auto_reply' ? 'Auto-reply' : m.kind === 'opt_out' ? 'Opted out' : `${m.person || 'They'} wrote`
  return `${who} · ${m.channel === 'linkedin' ? 'LinkedIn' : 'email'}${m.at ? ` · ${String(m.at).slice(0, 10)}` : ''}${m.who === 'us' && m.step ? ` · wave ${m.wave || 1}, message ${m.step}` : ''}`
}

// The daily reminder email's state line in plain words.
export function reminderLine(r) {
  if (!r) return ''
  if (!r.mailbox) return 'Off until a mailbox exists (add one in the Email Wizard).'
  if (!r.on) return 'Off. When on, it goes once a day, only when something is due, to your own address.'
  const to = r.to || r.default_to
  if (!to) return 'On, but there is no address: type your own address.'
  if (r.test_mode && !(r.test_addresses || []).includes(to)) return `On, but TEST MODE is on and ${to} is not a test address of the mailbox: it will not go.`
  return `On: to ${to}, once a day after ${String(r.hour).padStart(2, '0')}:00 Kyiv, only when something is due${r.last_day ? ` (last sent ${r.last_day})` : ''}.`
}
