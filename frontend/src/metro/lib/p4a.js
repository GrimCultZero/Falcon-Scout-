// Metro P4a (METRO_TASK.md, 28 Nov 2026): the words and small decisions of the new buttons and cells. Pure (no React), so
// tests/metro/p4a-ui.test.js runs them in Node. The backend decides the numbers; this only says them.

const plural = (n, one, many) => `${Number(n) || 0} ${Number(n) === 1 ? one : (many || `${one}s`)}`

// ── Part A: email addresses ──
export const CATCH_ALL_TIP = "the company's server accepts any address, so this one could not be confirmed"
export const AMBER = '#b36b00'
export const GREEN = '#1a9d5c'
export const GREY = '#7a8a8e'
const SOURCE_WORD = { hunter: 'Hunter', linkedhelper: 'Linked Helper', csv: 'the CSV', apollo: 'Apollo', manual: 'by hand' }

// The email chip: { label, color, title }. Status words in plain English; catch-all is amber with its plain tooltip.
export function emailChip({ email, email_status: st, email_source: src, email_type: type } = {}) {
  if (!email) return { label: 'no email', color: GREY, title: 'No email address yet' }
  const kind = type === 'personal' ? 'personal' : 'work'
  const from = SOURCE_WORD[src] ? ` · from ${SOURCE_WORD[src]}` : ''
  if (st === 'verified') return { label: `${kind} · verified`, color: GREEN, title: `Verified${from}. Sendable.` }
  if (st === 'domain_ok') return { label: `${kind} · domain accepts mail`, color: GREEN, title: `The domain accepts mail (free check), the mailbox itself is not confirmed${from}. Sendable by the 25 Nov rule.` }
  if (st === 'catch_all') return { label: `${kind} · catch-all`, color: AMBER, title: `Catch-all: ${CATCH_ALL_TIP}. Not sendable until you mark it "I verified it"${from}.` }
  if (st === 'invalid') return { label: `${kind} · invalid`, color: '#A8460A', title: `Invalid${from}. Never sent to.` }
  return { label: `${kind} · not checked`, color: AMBER, title: `Not checked yet${from}. "Check the domains (free)" or "I verified it" makes it sendable.` }
}

// "I verified it" is offered for any address that is not verified and not invalid.
export const canMarkVerified = (l) => !!l?.email && !['verified', 'invalid'].includes(l.email_status)

// The Hunter button: "Find work emails (Hunter): 9 companies · 12 people · up to 9 credits" and the credits line.
// plan = GET /campaigns/{cid}/hunter/plan. Returns { label, sub, disabled, title }.
export function hunterButton(plan) {
  // P12 Part D (Oleh, 21 Dec): the credits are INSIDE the label (never a line under the button), so every button in the Shortlist
  // row has the same height and baseline. What the run may spend (people, "up to N credits") is in the tooltip. `sub` stays empty.
  const name = 'Find work emails (Hunter)'
  if (!plan) return { label: name, sub: '', disabled: true, title: 'Reading what Hunter would do ...' }
  if (!plan.key) {
    return { label: `${name} · no API key`, sub: '', disabled: true,
      title: 'Hunter needs its API key in the .env file (HUNTER_API_KEY): add it and restart Falcon Scout. Nothing breaks without it; this button just stays off.' }
  }
  const acc = plan.account || {}
  const left = acc.ok ? acc.credits_left : null
  const credits = left == null ? (acc.error ? 'credits unknown' : '') : `${plural(left, 'credit')} left`
  const creditsWhy = left == null && acc.error ? ` Hunter's credit count could not be read (${acc.error}).` : left != null ? ` ${plural(left, 'credit')} left this month.` : ''
  const withCredits = (head) => [head, credits].filter(Boolean).join(' · ')
  if (plan.running) return { label: withCredits(`${name} · running`), sub: '', disabled: true, title: `A Hunter run is going; the header strip shows it.${creditsWhy}` }
  if (!plan.companies) {
    return { label: withCredits(`${name} · nobody to ask`), sub: '', disabled: true,
      title: `Every shortlisted company already has a work email, has no website, or Hunter found nothing for its people in the last 30 days.${creditsWhy}` }
  }
  if (left === 0) return { label: `${name} · no credits left`, sub: '', disabled: true, title: 'This month\'s Hunter credits are used up.' }
  const most = left == null ? plan.max_credits : Math.min(plan.max_credits, left)
  return {
    label: withCredits(`${name} · ${plural(plan.companies, 'company', 'companies')}`),
    sub: '', disabled: false, spend: most,
    title: `${plural(plan.companies, 'company', 'companies')} · ${plural(plan.people, 'person', 'people')} · up to ${plural(most, 'credit')}.${creditsWhy} ` +
      'Shortlisted companies with no work email yet, best fit first. ONE person per company (the decision-maker first); if Hunter finds nothing for them (free) it asks the next person, and stops at the first work email. One credit per email found.',
  }
}

// ── Part C, fix 14: the Write chains label counts only leads with a channel ──
// sum = GET /campaigns/{cid}/chains/summary ({ with_channel, to_write, too_few, waiting, ready, ... })
export function chainsButton(sum, tickedN = 0, tickedCompanies = 0) {
  if (tickedN) {
    const co = tickedCompanies && tickedCompanies !== tickedN ? ` · ${plural(tickedCompanies, 'company', 'companies')}` : ''
    return { label: `Write chains (${tickedN} ticked${co})`, disabled: false }
  }
  // P13 Part E: `to_write` = the leads the rules will really write (a lead with too few facts is under "Not written", with its reason)
  const real = sum?.to_write != null
  const w = (real ? sum.to_write : sum?.with_channel) ?? 0, wait = sum?.waiting ?? 0
  const parts = [real ? `${w} to write` : `${w} with a channel`]
  if (wait) parts.push(`${wait} waiting`)
  return { label: `Write chains (${parts.join(' · ')})`, disabled: w === 0 }
}

// ── fix 19: Write hooks counts only the shortlisted leads WITHOUT hooks, and greys out at 0 ──
// sc = GET /leads/scope ({ shortlisted, shortlisted_no_hooks, no_hooks_companies })
export function hooksButton(sc, tickedN = 0, tickedCompanies = 0) {
  if (tickedN) {
    const co = tickedCompanies && tickedCompanies !== tickedN ? ` · ${plural(tickedCompanies, 'company', 'companies')}` : ''
    return { label: `Write hooks (${tickedN} ticked${co})`, disabled: false, missingOnly: false }
  }
  if (!sc) return { label: 'Write hooks', disabled: true, missingOnly: true }
  if (!sc.shortlisted) return { label: 'Write hooks (nobody shortlisted yet)', disabled: true, missingOnly: true }
  const n = sc.shortlisted_no_hooks ?? sc.shortlisted
  if (!n) return { label: 'All shortlisted have hooks', disabled: true, missingOnly: true }
  const co = sc.no_hooks_companies ?? null
  return { label: `Write hooks (${n} shortlisted without hooks${co != null && co !== n ? ` · ${plural(co, 'company', 'companies')}` : ''})`, disabled: false, missingOnly: true }
}

// ── fix 16: one button when fewer companies are left than the smaller batch ──
// left = companies not enriched yet in this view (enrich-next's pool.companies). Returns the buttons to show: [{ take, label, kind }].
export function enrichButtons(left, sizes = [20, 50]) {
  const n = Number(left) || 0
  if (n === 0) return [{ take: sizes[0], label: `Enrich next ${sizes[0]}`, kind: 'ghost', disabled: true }]
  const out = []
  for (const size of sizes) {
    if (n <= size) { out.push({ take: n, label: `Enrich the ${n} left`, kind: out.length ? 'secondary' : 'primary' }); break }
    out.push({ take: size, label: `Enrich next ${size}`, kind: out.length ? 'secondary' : 'primary' })
  }
  return out
}

// ── fix 13: Prev / Next in the lead panel move through the list it was opened from ──
export function neighbours(list, id) {
  const ids = Array.isArray(list) ? list : []
  const i = ids.indexOf(id)
  if (i < 0) return { prev: null, next: null, pos: null, total: ids.length }
  return { prev: i > 0 ? ids[i - 1] : null, next: i < ids.length - 1 ? ids[i + 1] : null, pos: i + 1, total: ids.length }
}

// Keys that move the panel, unless the person is typing in a field
export function panelKey(e) {
  const tag = String(e?.target?.tagName || '').toLowerCase()
  if (e?.target?.isContentEditable || tag === 'input' || tag === 'textarea' || tag === 'select') return null
  if (e?.altKey || e?.ctrlKey || e?.metaKey) return null
  if (e?.key === 'ArrowUp' || e?.key === 'ArrowLeft') return 'prev'
  if (e?.key === 'ArrowDown' || e?.key === 'ArrowRight') return 'next'
  return null
}

// ── fix 11: the campaign cards ──
export function cardStage(c) {
  const st = c?.stage || {}
  const bits = []
  if (st.shortlisted) bits.push(`${st.shortlisted} shortlisted`)
  if (st.with_email) bits.push(`${st.with_email} with an email`)
  if (st.chains) bits.push(plural(st.chains, 'chain'))
  if (st.approved) bits.push(`${st.approved} approved`)
  return bits.join(' · ') || (c?.leads ? 'not enriched yet' : 'no leads yet')
}

export function lastActivity(iso, now = new Date()) {
  if (!iso) return ''
  const t = new Date(/Z$|[+-]\d\d:?\d\d$/.test(iso) ? iso : `${iso}Z`)
  if (Number.isNaN(t.getTime())) return ''
  const days = Math.floor((now - t) / 86400000)
  if (days <= 0) return 'active today'
  if (days === 1) return 'active yesterday'
  if (days < 30) return `active ${days} days ago`
  return `active on ${t.toISOString().slice(0, 10)}`
}

// fix 12: the plain-words tooltip on "Shortlist" and "Fit"
export const SHORTLIST_TIP = 'Shortlisted = enriched leads whose fit score is 50 or more; only they get hooks and chains.'

// fix 11 (the restore bug of 28 Nov): the campaign list failed once while the backend was still starting, and nothing asked again,
// so the remembered campaign had no option to show and the picker read "Choose a campaign...". Ask again, slower each time.
export const RETRY_MS = [1500, 3000, 5000, 8000, 12000]
export const retryDelay = (attempt) => RETRY_MS[Math.min(attempt, RETRY_MS.length - 1)]
