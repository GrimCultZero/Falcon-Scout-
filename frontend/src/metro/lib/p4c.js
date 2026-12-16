// Metro P4c (Oleh, 30 Nov): the Review chains screen and the steps instead of one long Leads page. Pure helpers, tested in Node
// (tests/metro/p4c-ui.test.js). The backend decides the chain states (api/metro/chains.py chain_status) and groups them into the
// chips (routes_p3.CHIP_OF); the Write card's states line and the chips come from the same read.

// ── Part A: the chips (exactly one active; default Ready to review) ──
export const CHIPS = [
  ['review', 'Ready to review'], ['flagged', 'Flagged'], ['approved', 'Approved'],
  ['held', 'Held (same company)'], ['waiting', 'Waiting for a channel'], ['not_written', 'Not written'],
]
export const CHIP_KEYS = CHIPS.map(([k]) => k)
export const DEFAULT_CHIP = 'review'
export const chipLabel = (k) => (CHIPS.find(([x]) => x === k) || [k, k])[1]

// The leads of one chip, in the order the backend sent them (best fit first)
export function listFor(rows, chip) {
  return (Array.isArray(rows) ? rows : []).filter((r) => r.chip === chip)
}

// Approve and next: the lead that came after `id` in the list as it WAS, if it is still in the list as it is now; else the one before
// it; else the first one left; null when the list is empty.
export function nextAfter(oldIds, newIds, id) {
  const now = new Set(newIds || [])
  const old = oldIds || []
  const i = old.indexOf(id)
  if (i >= 0) {
    for (let k = i + 1; k < old.length; k++) if (now.has(old[k]) && old[k] !== id) return old[k]
    for (let k = i - 1; k >= 0; k--) if (now.has(old[k]) && old[k] !== id) return old[k]
  }
  const rest = (newIds || []).filter((x) => x !== id)
  if (now.has(id)) return id           // it is still here (another chip took it back): stay on it
  return rest.length ? rest[0] : null
}

// The screen's keys: Down / Up = next / previous lead, A = approve and next, E = edit the first card. Never while typing in a field
// (Esc inside the editor cancels the edit; the editor handles it itself).
export function reviewKey(e) {
  const tag = String(e?.target?.tagName || '').toLowerCase()
  if (e?.target?.isContentEditable || tag === 'input' || tag === 'textarea' || tag === 'select') return null
  if (e?.altKey || e?.ctrlKey || e?.metaKey) return null
  if (e?.key === 'ArrowDown') return 'next'
  if (e?.key === 'ArrowUp') return 'prev'
  if (e?.key === 'a' || e?.key === 'A') return 'approve'
  if (e?.key === 'e' || e?.key === 'E') return 'edit'
  if (e?.key === 'r' || e?.key === 'R') return 'rewrite'          // P9 Part A: rewrite the chain on the card
  return null
}

// The cards of a chain, left to right in send order, each with its label: LinkedIn L1, L2, L3, then Email 1..n; the email wave after a
// LinkedIn wave is "only if no reply on LinkedIn" (dashed).
export function cardsOf(touches = []) {
  const ts = [...(touches || [])].sort((a, b) => a.step - b.step)
  const hasLi = ts.some((t) => t.channel === 'linkedin')
  let li = 0
  let em = 0
  return ts.map((t) => {
    const linkedin = t.channel === 'linkedin'
    const label = linkedin ? `L${++li}` : `Email ${++em}`
    const day = t.wd != null ? `day ${t.wd}` : `day ${t.day ?? 0}`
    const ifNoReply = !linkedin && hasLi && (t.only_if_no_reply || t.wave === 'email')
    return { t, label, day, date: t.date || null, ifNoReply, flagged: !t.checks_passed, locked: !!t.approved_at }
  })
}

// ── Part C: the steps (1 Import · 2 Enrich · 3 Shortlist · 4 Chains · 5 Send) ──
export const STEPS = [['import', 'Import'], ['enrich', 'Enrich'], ['shortlist', 'Shortlist'], ['chains', 'Chains'], ['send', 'Send']]
export const STEP_KEYS = STEPS.map(([k]) => k)

// The count under each station ("Shortlist · 79")
export function stepCounts(pipe, chainSum) {
  return {
    import: pipe?.import?.leads ?? null,
    enrich: pipe?.enrich?.ready ?? null,
    shortlist: chainSum?.shortlisted ?? pipe?.write?.ready ?? null,
    chains: chainSum?.chips ? (chainSum.chips.review + chainSum.chips.flagged) : null,
    send: pipe?.send?.ready ?? null,
  }
}

// Part D: the step that needs Oleh next, for a campaign opened with no remembered step: chains waiting for review first, then
// shortlisted leads without hooks or a channel, then enrichment left, else Import (an empty campaign), else Send.
export function stepNeeded(pipe, chainSum, sc) {
  const chips = chainSum?.chips
  if (!pipe) return null
  if (!pipe.import?.leads) return 'import'
  if (chips && (chips.review + chips.flagged) > 0) return 'chains'
  if ((sc?.shortlisted_no_hooks || 0) > 0 || (chainSum?.ready || 0) > 0) return 'shortlist'
  if (chainSum && chainSum.shortlisted > 0 && (chainSum.waiting || 0) > 0 && !(pipe.send?.ready)) return 'shortlist'
  if ((pipe.enrich?.ready || 0) > 0 && !chainSum?.shortlisted) return 'enrich'
  if (pipe.send?.ready) return 'send'
  return chainSum?.shortlisted ? 'shortlist' : 'enrich'
}

// The step a campaign opens on: the remembered one (Oleh opens where he left it), else the one that needs him
export function stepToOpen(remembered, needed) {
  return STEP_KEYS.includes(remembered) ? remembered : (STEP_KEYS.includes(needed) ? needed : 'import')
}

// Part D: a station is passed (filled), current (the big ring with the wagon) or later (hollow)
export function stationState(step, current) {
  const i = STEP_KEYS.indexOf(step)
  const c = STEP_KEYS.indexOf(current)
  return i < c ? 'passed' : i === c ? 'current' : 'later'
}

// The run kinds that move along a segment of the line (between which stations the wagon "travels" while it runs)
const RUN_SEGMENT = { import: 0, 'email-import': 2, enrich: 1, domain: 1, rescan: 1, logos: 1, score: 2, rescore: 1, hooks: 2, hunter: 2,
  deep: 2, linkedin: 2, 'mx-check': 2, chains: 3, cases: 3 }
export function runningSegments(runs = [], campaignId = null) {
  const out = new Set()
  for (const r of runs || []) {
    if (r?.status !== 'running') continue
    if (campaignId && r.campaign_id && r.campaign_id !== campaignId) continue
    const seg = RUN_SEGMENT[r.kind]
    if (seg != null) out.add(seg)        // segment k joins station k-1 and station k (0-based: 1 = Import-Enrich ... 3 = Shortlist-Chains)
  }
  return out
}

// ── step memory, per campaign (falconscout.metro.state, next to the Leads filters) ──
export const STEP_STATE_KEY = 'falconscout.metro.step'
export function readStep(storage, campaignId) {
  try {
    const v = JSON.parse(storage?.getItem(STEP_STATE_KEY) || '{}')
    const s = v && typeof v === 'object' ? v[String(campaignId)] : null
    return STEP_KEYS.includes(s) ? s : null
  } catch { return null }
}
export function writeStep(storage, campaignId, step) {
  if (!campaignId || !STEP_KEYS.includes(step)) return
  try {
    const v = JSON.parse(storage?.getItem(STEP_STATE_KEY) || '{}') || {}
    v[String(campaignId)] = step
    storage?.setItem(STEP_STATE_KEY, JSON.stringify(v))
  } catch { /* private mode / quota: not remembered */ }
}

// The Leads table's Chain filter (Part C.3): the same keys as the chips
export const CHAIN_FILTER = [['', 'Chain: any'], ['review', 'ready to review'], ['flagged', 'flagged'], ['approved', 'approved'],
  ['held', 'held'], ['waiting', 'waiting'], ['not_written', 'not written']]
