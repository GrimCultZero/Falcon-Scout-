// Words and colours for the Phase 3 cells of the Leads table and the lead panel (Channels, Chain). Pure, tested in Node
// (tests/metro/phase3-ui.test.js). The backend decides the states (api/metro/chains.py chain_status, routes_p3.channels_of).

// Channels cell: { email: 'business'|'personal'|'none', email_sendable, linkedin: 'connected'|'invited'|'not', open_profile }
// P13 Part E: what an empty chain says. A lead the run leaves out says why (never "Write chains writes it").
export function noChainText(status) {
  if (status?.state === 'too_few') {
    const why = String(status.label || '').replace(/^not written:\s*/, '')
    return `No chain: ${why || 'too few facts, or no fitting case'}. “Write chains” leaves this lead out until a new read of its sources finds more.`
  }
  if (status?.state === 'waiting' || status?.state === 'not_fit') return ''
  return 'No chain yet. “Write chains” on the Write card writes it.'
}

export function channelsText(ch) {
  if (!ch) return { email: 'email: none', linkedin: 'LinkedIn: not', extra: '' }
  const email = ch.email === 'none' ? 'email: none'
    : `email: ${ch.email}${ch.email_sendable ? '' : ` (${ch.email_status === 'invalid' ? 'invalid' : ch.email_status === 'catch_all' ? 'catch-all' : 'not checked'})`}${ch.email_source === 'hunter' ? ' · Hunter' : ''}`
  const linkedin = `LinkedIn: ${ch.linkedin === 'not' ? 'not invited' : ch.linkedin}`
  return { email, linkedin, extra: ch.open_profile ? 'Open Profile' : '' }
}

export const CHAIN_COLORS = { none: '#7a8a8e', written: '#1a9d5c', issues: '#F2711C', approved: '#005669', sending: '#7a5af8',
  held: '#8a6d00', stopped: '#8a3c08',      // P3b #7: no red anywhere (issues and stopped are orange / brown)
  waiting: '#9aa7ab', ready: '#0a8fb0',      // P4a fix 14: no channel yet (grey) / a channel, not written yet (blue)
  resting: '#5b7f8a', due: '#0a8fb0',        // P6: the wave is over and the lead rests / a re-read found new facts
  replied: '#1a9d5c', excluded: '#5b6b70' }  // P11: a reply or a contact done by hand (green: good news) / excluded from sending (grey)

export function chainPill(chain) {
  const state = chain?.state || 'none'
  return { state, label: chain?.label || 'not written', color: CHAIN_COLORS[state] || CHAIN_COLORS.none }
}

// P3b: what each message of a wave is FOR (DevScout's WAVE_JOBS; api/metro/writing.py)
// P6: every wave is 3 messages: L1-L3 on LinkedIn, E1-E3 by email
export const JOB_LABEL = {
  intro: 'L1 · intro (LinkedIn, built by code)', hook: 'E1 · a new fact and the offer (new thread)', approach: 'E2 · how it works, the case (reply in the thread)',
  value: 'E3 · short close (new thread)', value4: 'Tip for their clients (new thread, old shape)', pointer: 'LinkedIn pointer to the email (built by code, old shape)',
  close: 'Close (reply in the thread, old shape)',
  li_hook: 'L2 · observation and offer (LinkedIn)', li_close: 'L3 · short close (LinkedIn)',
}
// P4d: the AGENCY line has no tip email; its Email 3 carries a second case (or a short follow-up when no second case exists)
export const VALUE_VARIANT_LABEL = {
  case2: 'E3 · second case, short close (new thread)', fact: 'E3 · short close on another fact (new thread)', callback: 'E3 · short close (new thread)',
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
  const p = notes?.plan || {}
  if (p.version >= 4) {                                   // P6: waves of 3 (working days 0 / 4 / 9), then the rest
    if (p.shape === 'linkedin_first') return p.email_part ? 'LinkedIn wave of 3, then the email wave of 3 only if no reply'
      : `LinkedIn wave of 3; no email wave${p.email_blocked ? ' (no 2 facts left for it)' : ''}`
    return 'Email wave of 3 (not connected on LinkedIn)'
  }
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
  const hasLi = touches.some((t) => t.wave === 'linkedin')
  for (const t of touches) {
    const w = t.wave || null
    const last = out[out.length - 1]
    // P6: an email wave with no LinkedIn wave before it is just "the email wave"
    const heading = w === 'email' && !hasLi ? 'Email wave' : (w ? WAVE_HEADING[w] : null)
    if (last && last.wave === w) last.touches.push(t)
    else out.push({ wave: w, heading, touches: [t] })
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
  add(states.too_few, 'not written (too few facts, or no fitting case)')
  add(states.waiting, 'waiting for a channel')
  add(states.none, 'not written yet')
  add(states.due, 'due for a new wave')
  add(states.resting, 'resting after their wave')
  return parts.join(', ')
}
