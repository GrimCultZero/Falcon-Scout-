// Words and colours for the Phase 3 cells of the Leads table and the lead panel (Channels, Chain). Pure, tested in Node
// (tests/metro/phase3-ui.test.js). The backend decides the states (api/metro/chains.py chain_status, routes_p3.channels_of).

// Channels cell: { email: 'business'|'personal'|'none', email_sendable, linkedin: 'connected'|'invited'|'not', open_profile }
export function channelsText(ch) {
  if (!ch) return { email: 'email: none', linkedin: 'LinkedIn: not', extra: '' }
  const email = ch.email === 'none' ? 'email: none'
    : `email: ${ch.email}${ch.email_sendable ? '' : ` (${ch.email_status === 'invalid' ? 'invalid' : ch.email_status === 'catch_all' ? 'catch-all' : 'not checked'})`}${ch.email_source === 'hunter' ? ' · Hunter' : ''}`
  const linkedin = `LinkedIn: ${ch.linkedin === 'not' ? 'not invited' : ch.linkedin}`
  return { email, linkedin, extra: ch.open_profile ? 'Open Profile' : '' }
}

export const CHAIN_COLORS = { none: '#7a8a8e', written: '#1a9d5c', issues: '#F2711C', approved: '#005669', sending: '#7a5af8',
  held: '#8a6d00', stopped: '#8a3c08',      // P3b #7: no red anywhere (issues and stopped are orange / brown)
  waiting: '#9aa7ab', ready: '#0a8fb0' }     // P4a fix 14: no channel yet (grey) / a channel, not written yet (blue)

export function chainPill(chain) {
  const state = chain?.state || 'none'
  return { state, label: chain?.label || 'not written', color: CHAIN_COLORS[state] || CHAIN_COLORS.none }
}

// P3b: what each message of a wave is FOR (DevScout's WAVE_JOBS; api/metro/writing.py)
export const JOB_LABEL = {
  intro: 'LinkedIn intro (built by code)', hook: 'Hook email (new thread)', approach: 'Approach (reply in the thread)',
  value: 'Tip for their clients (new thread)', value4: 'Tip for their clients (new thread)', pointer: 'LinkedIn pointer to the email (built by code)',
  close: 'Close (reply in the thread)',
  li_hook: 'L2 · observation and offer (LinkedIn)', li_close: 'L3 · short close (LinkedIn)',
}
// P4d: the AGENCY line has no tip email; its Email 3 carries a second case (or a short follow-up when no second case exists)
export const VALUE_VARIANT_LABEL = {
  case2: 'Second case (new thread)', fact: 'Short follow-up on another fact (new thread)', callback: 'Short follow-up (new thread)',
}
// P5 Part 0: the second case was left out because it is far from their clients; the card says which and why
export function case2FarText(t) {
  return t?.case2_far ? `Second case left out: "${t.case2_far.title}" is far from their clients (${t.case2_far.why})` : ''
}
export function jobLabel(t) {
  if ((t?.job === 'value' || t?.job === 'value4') && VALUE_VARIANT_LABEL[t.variant]) return VALUE_VARIANT_LABEL[t.variant]
  return JOB_LABEL[t?.job]
}
// P4d (Part E2): the model's "a fact may contradict the angle" is a NOTE (amber), never a block; chain checks are flags (orange)
export function chainNotesText(notes) {
  return (notes?.chain_notes || []).map((f) => f.text).join('; ')
}
// P4b: a date as "Fri 4 Dec" (the ISO date the backend worked out in working days)
const DOW = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']
const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
export function shortDate(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(iso || ''))
  if (!m) return ''
  const d = new Date(Date.UTC(+m[1], +m[2] - 1, +m[3]))
  return `${DOW[d.getUTCDay()]} ${d.getUTCDate()} ${MON[d.getUTCMonth()]}`
}
// "Step 2 · Email · day 0 · Hook email (new thread)"; the pointer says its working days, a late intro "on acceptance"
export function touchHead(t) {
  const when = t.on_accept ? 'on acceptance'
    : t.wd != null ? `working day ${t.wd}${t.date ? ` · ${shortDate(t.date)}` : ''}`                 // P4b: LinkedIn first, in working days
    : t.job === 'pointer' && t.after_step != null ? `${t.working_days_after || 2} working days after step ${t.after_step}` : `day ${t.day ?? 0}`
  return [`Step ${t.step}`, t.channel === 'linkedin' ? 'LinkedIn' : 'Email', when, jobLabel(t)].filter(Boolean).join(' · ')
}
// The panel's track line: what the wave is made of
export function trackText(track, notes = {}) {
  const four = notes?.plan?.four
  const emails = four ? '4 emails' : '3 emails'
  if (notes?.plan?.shape === 'linkedin_first') {          // P4b
    if (notes.plan.no_facts) return 'LinkedIn first: the intro (L2 and L3 need hooks)'
    return notes.plan.email_part ? `LinkedIn first (3 messages), then ${emails} only if no reply` : 'LinkedIn first (3 messages); no email wave yet'
  }
  if (track === 'linkedin_first') return `LinkedIn intro + ${emails} + LinkedIn pointer (the earlier mixed shape)`
  return notes?.plan?.intro_on_accept ? `${emails}; the LinkedIn intro after the acceptance` : `${emails} (not connected on LinkedIn)`
}

// The text limits the checks use (api/metro/chaincheck.py); the editor shows the count as you type.
export const LINKEDIN_MAX_CHARS = 300
export const EMAIL_MAX_WORDS = 120
export const LI_MAX_WORDS = { li_hook: 90, li_close: 50 }      // P4b: L2 / L3 are chat messages, counted in words
export function sizeNote(channel, text, job) {
  const t = String(text || '')
  const n = (t.match(/\b[\w'’-]+\b/g) || []).length
  if (channel === 'linkedin' && LI_MAX_WORDS[job]) return { n, max: LI_MAX_WORDS[job], unit: 'words', over: n > LI_MAX_WORDS[job] }
  if (channel === 'linkedin') return { n: t.length, max: LINKEDIN_MAX_CHARS, unit: 'characters', over: t.length > LINKEDIN_MAX_CHARS }
  return { n, max: EMAIL_MAX_WORDS, unit: 'words', over: n > EMAIL_MAX_WORDS }
}

// P4b: the chain tab groups a LinkedIn-first plan into its two waves, in send order, each with a heading and its dates.
export const WAVE_HEADING = { linkedin: 'LinkedIn first', email: 'Email, only if no reply on LinkedIn' }
export function waveGroups(touches = []) {
  const out = []
  for (const t of touches) {
    const w = t.wave || null
    const last = out[out.length - 1]
    if (last && last.wave === w) last.touches.push(t)
    else out.push({ wave: w, heading: w ? WAVE_HEADING[w] : null, touches: [t] })
  }
  for (const g of out) {
    const ds = g.touches.map((t) => t.date).filter(Boolean)
    g.range = ds.length ? (ds.length > 1 ? `${shortDate(ds[0])} to ${shortDate(ds[ds.length - 1])}` : shortDate(ds[0])) : ''
  }
  return out
}

// The Write card's small line: "5 ready to review, 2 flagged, 5 held (same company)" (P4c: the words of the Review chains chips)
export function chainStatesLine(states = {}) {
  const parts = []
  const add = (n, w) => { if (n > 0) parts.push(`${n} ${w}`) }
  add(states.written, 'ready to review')
  add(states.issues, 'flagged')
  add(states.approved, 'approved')
  add(states.held, 'held (same company)')
  add(states.ready, 'ready to write')
  add(states.waiting, 'waiting for a channel')
  add(states.none, 'not written yet')
  return parts.join(', ')
}
