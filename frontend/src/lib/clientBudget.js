// Use the client's own budget (Task 25.5, owner, 2026-12-29, job 30612: "$750 audit; up to $2,500 total specialist fee",
// answered with the $150 audit and a price paragraph nobody could follow). Pure functions, no I/O.
//
//   clientAuditBudget()    the budget the posting states for an audit Artem sells at a fixed price, when it is HIGHER
//   applyAuditPrice()      the owner's choice in the letter. The generator, its guards and its checks work with the standard
//                          price; the choice is swapped in at the very end, in code. The price is never raised without him.
//   pricesBlock()          two or more prices = separate lines with a total that adds up, the credit included
//   priceMathWrong()       record-only: the prices in a letter do not add up to its total
//   postingGatesChanges()  audit -> the client's review -> pilot: nothing changes in the account before his approval
//   proofNotOnRecord()     the posting asks for a kind of case study no case on record is
import { PPC_AUDIT_PRICE, PPC_AUDIT_PRICE_OLD, PPC_FIRST_MONTH, PPC_MONTHLY } from './lettersV2.js'
import { CASE_LEDGER } from './caseLedger.js'

export const SEO_AUDIT_PRICE = 700
export const usd = (n) => `$${Number(n).toLocaleString('en-US')}`

const _AMOUNT = String.raw`(?<cur>US\$|A\$|AU\$|C\$|CA\$|NZ\$|\$|£|€|USD\s?|EUR\s?|GBP\s?)(?<lo>\d[\d,]*(?:\.\d+)?)\s?(?<lok>k\b)?(?:\s*(?:-|–|—|to)\s*(?:US\$|A\$|AU\$|C\$|\$|£|€)?\s?(?<hi>\d[\d,]*(?:\.\d+)?)\s?(?<hik>k\b)?)?`
const _AUDIT_NP = String.raw`(?:(?:the|an?|our|your|this|initial|one[-\s]time|paid|full|independent|comprehensive|complete|detailed|first|fixed|flat|account|site|website|technical|seo|google|ads?|adwords|ppc|campaign)[\s-]+){0,6}audit\b`
const _BEFORE_RE = new RegExp(String.raw`${_AMOUNT}(?:\s*(?:usd|dollars))?\s*(?:\(?(?:fixed|flat)(?:[-\s](?:price|fee))?\)?\s*)?(?:for|on|towards?)?\s*${_AUDIT_NP}`, 'gi')
const _AFTER_RE = new RegExp(String.raw`\b${_AUDIT_NP}(?:\s+(?:budget|fee|price|cost|phase|project))?\**\s*(?:is|of|at|for|:|=|-|–|—|\()\**\s*(?:(?:about|around|up\s+to|approximately|approx\.?|max(?:imum)?|budget(?:ed)?(?:\s+(?:is|of|at))?)\s*:?\s*)?${_AMOUNT}`, 'gi')
// what the client SELLS, pays a closer, or already paid is not his budget for the audit
const _NOT_BUDGET_RE = /\b(?:we\s+(?:sell|charge|offer\s+(?:our\s+)?clients)|our\s+offer|what\s+we\s+sell|commission|per\s+closed|closed\s+(?:deal|\w+\s+audit)|pitch(?:ing)?|upsell|we(?:['’]ve|\s+have)?\s+(?:already\s+)?paid|previous(?:ly)?|last\s+(?:agency|freelancer)|fix\s+pack|milestone)\b/i

const _val = (n, k) => (n == null ? null : Number(String(n).replace(/,/g, '')) * (k ? 1000 : 1))

/** { kind: 'ppc'|'seo', amount, label, standard, phrase } or null. `amount` is the top of a stated range. Only a budget
 *  ABOVE the standard price is returned: a lower one is the owner's normal case and changes nothing. */
export function clientAuditBudget(postingText) {
  const t = String(postingText || '')
  for (const re of [_BEFORE_RE, _AFTER_RE]) {
    for (const m of t.matchAll(re)) {
      const from = Math.max(t.lastIndexOf('\n', m.index) + 1, m.index - 90)
      const around = t.slice(from, m.index + m[0].length + 30).split('\n')[0]
      if (_NOT_BUDGET_RE.test(around) || /\b(?:month|monthly)\b/i.test(m[0]) || /^\s*(?:\/|per\b|a\s+month|monthly)/i.test(t.slice(m.index + m[0].length))) continue
      const g = m.groups
      const lo = _val(g.lo, g.lok || (g.hi && g.hik)), hi = _val(g.hi, g.hik)
      const amount = hi && hi > lo ? hi : lo
      if (!Number.isFinite(amount)) continue
      const cur = g.cur.trim().toUpperCase().replace(/^US\$$|^USD$/, '$').replace(/^EUR$/, '€').replace(/^GBP$/, '£')
      const lane = /\b(?:seo|technical|site|website)\b/i.test(m[0]) ? 'seo'
        : /\b(?:google|ads?|adwords|ppc|campaign)\b/i.test(m[0]) ? 'ppc'
          : /\b(?:google\s+ads?|adwords|ppc|performance\s+max|pmax|paid\s+search)\b/i.test(t) ? 'ppc' : /\bseo\b/i.test(t) ? 'seo' : null
      if (!lane) continue
      const standard = lane === 'ppc' ? PPC_AUDIT_PRICE : SEO_AUDIT_PRICE
      if (amount <= standard) continue
      const fmt = (n) => `${cur}${Number(n).toLocaleString('en-US')}`
      return { kind: lane, amount, currency: cur, label: hi && hi > lo ? `${fmt(lo)}-${Number(hi).toLocaleString('en-US')}` : fmt(lo), standard, phrase: m[0].replace(/\s+/g, ' ').trim() }
    }
  }
  return null
}

/** "Client's audit budget: $750. Your standard price: $150. Which price should the letter use?" */
export function clientBudgetNote(b) {
  return b ? `Client's audit budget: ${b.label}. Your standard price: ${usd(b.standard)}. Which price should the letter use?` : ''
}

/** The owner's typed price, or the standard one when the box is empty or not a sensible amount. */
export function chosenAuditPrice(budget, typed) {
  const std = budget ? budget.standard : PPC_AUDIT_PRICE
  const n = Math.round(Number(typed))
  return typed != null && String(typed).trim() !== '' && Number.isFinite(n) && n > 0 && n <= 20000 ? n : std
}

// ── prices that add up ────────────────────────────────────────────────────────

/** The management months with the audit credited in full: 150 -> [550, 600]; a credit above the first month's fee carries on. */
export function monthsAfterAudit(auditPrice, months = 1) {
  let credit = Math.max(0, Number(auditPrice) || 0)
  return Array.from({ length: Math.max(1, months) }, (_, i) => {
    const fee = i === 0 ? PPC_FIRST_MONTH : PPC_MONTHLY
    const used = Math.min(credit, fee)
    credit -= used
    return fee - used
  })
}

const _ORD = ['First', 'Second', 'Third', 'Fourth', 'Fifth', 'Sixth']
/** How many management months the posting names ("60-Day Growth Pilot" -> 2); 1 when it names none (or an odd length). */
export function pilotMonths(postingText) {
  const t = String(postingText || '')
  let m = t.match(/\b(\d{2,3})[\s-]*day\b[^.\n]{0,40}\b(?:pilot|trial|engagement|test|project|period)\b/i)
  if (m && Number(m[1]) % 30 === 0) return Math.min(6, Math.max(1, Number(m[1]) / 30))
  m = t.match(/\b(\d|one|two|three|four|five|six)[\s-]*month\b[^.\n]{0,40}\b(?:pilot|trial|engagement|test|project|period)\b/i)
  if (m) return { one: 1, two: 2, three: 3, four: 4, five: 5, six: 6 }[m[1].toLowerCase()] || Math.min(6, Math.max(1, Number(m[1])))
  return 1
}

/** The price lines, computed: "Google Ads audit: $150 / First month (audit fee credited): $550 / ... / Total: $1,300".
 *  openEnded = no pilot length in the posting: the total covers the audit and the first month, later months are named after it. */
export function pricesBlock({ auditPrice = PPC_AUDIT_PRICE, months = 1, openEnded = false } = {}) {
  const fees = monthsAfterAudit(auditPrice, months)
  const credited = (i) => fees[i] !== (i === 0 ? PPC_FIRST_MONTH : PPC_MONTHLY)
  const lines = [`Google Ads audit: ${usd(auditPrice)}`,
    ...fees.map((f, i) => `${_ORD[i] || `Month ${i + 1}`} month${credited(i) ? ' (audit fee credited)' : ''}: ${usd(f)}`)]
  const total = auditPrice + fees.reduce((a, b) => a + b, 0)
  const later = openEnded ? monthsAfterAudit(auditPrice, 2)[1] : null
  const text = [...lines, `${openEnded ? 'Total for the audit and the first month' : 'Total'}: ${usd(total)}`,
    ...(later == null ? [] : later === PPC_MONTHLY ? [`Each month after that: ${usd(PPC_MONTHLY)}`]
      : [`Second month (rest of the audit fee credited): ${usd(later)}`, `Each month after that: ${usd(PPC_MONTHLY)}`])].join('\n')
  return { lines, total, text }
}

/** The prompt note. Only when the posting asks for pricing AND work after the audit is on the table. */
export function pricesNote(postingText, { asksRate = false, ongoing = false } = {}) {
  const t = String(postingText || '')
  if (!asksRate || !/\baudit/i.test(t) || !/\b(?:google\s+ads?|adwords|ppc|pmax|performance\s+max|paid\s+search)\b/i.test(t)) return ''
  const pilot = /\b(?:pilot|trial)\b/i.test(t)
  if (!ongoing && !pilot) return ''
  const b = pricesBlock({ months: pilotMonths(t), openEnded: !pilot })
  return `PRICES (Task 25.5, owner, mandatory; overrides every other instruction on how to phrase prices): this letter gives more than one price, so write them as separate lines with a total, never as a sentence. Copy these lines exactly, each on its own line, once, where the letter answers pricing, and write no other dollar figure for your own work anywhere in the letter (the audit paragraph names the audit without repeating its price; do not compare the price with the client's budget):\n${b.text}`
}

const _MONEY_RE = /([-−–]\s?)?\$\s?(\d[\d,]*(?:\.\d+)?)(\s?k\b)?/gi
const _amounts = (s) => [...String(s).matchAll(_MONEY_RE)].map((m) => _val(m[2], m[3]) * (m[1] && /[-−]/.test(m[1]) ? -1 : 1))
const _OPEN_ENDED_RE = /\b(?:each|every|per|any|further|additional|ongoing)\s+(?:further\s+|additional\s+|extra\s+|following\s+)?month\b|\bmonth(?:ly)?\s+(?:after|from\s+then)\b|\bafter\s+that\b|\/\s*mo(?:nth)?\b|\bper\s+(?:hour|hr)\b|\/\s*h(?:ou)?r\b|\boptional\b|\binstead\b/i

/**
 * Record-only: the letter's prices do not add up to the total it states. Three shapes:
 *   lines     "Label: $150" lines closed by a "Total: $1,300" line: strict sum (a credit line may be negative)
 *   equation  "150 + 550 + 600 = 1,300"
 *   prose     "$1,300 in total": wrong only when no selection of the letter's other figures reaches it (a monthly figure up to 6 times)
 * Returns null, or { stated, sum }.
 */
export function priceMathWrong(letter) {
  const t = String(letter || '')
  for (const m of t.matchAll(/((?:\$?\s?\d[\d,]*(?:\.\d+)?\s*[+−-]\s*)+\$?\s?\d[\d,]*(?:\.\d+)?)\s*=\s*\$?\s?(\d[\d,]*(?:\.\d+)?)/g)) {
    const parts = m[1].replace(/[$,\s]/g, '').match(/[+−-]?\d+(?:\.\d+)?/g) || []
    const sum = parts.reduce((a, p) => a + Number(p.replace('−', '-')), 0)
    const stated = _val(m[2])
    if (Math.abs(sum - stated) > 0.5) return { stated, sum }
  }
  const lines = t.split('\n').map((l) => l.trim())
  let checkedLines = false
  let run = []
  for (const l of lines) {
    if (!l) continue
    const bare = l.replace(/\([^)]*\)/g, ' ')
    const a = _amounts(bare)
    const isLine = a.length === 1 && l.length <= 110 && /^[^$]{0,80}[:\-–—]\s*[-−]?\s?\$/.test(bare)
    if (isLine && /^\W*(?:grand\s+|project\s+)?total\b/i.test(bare)) {
      if (run.length >= 2) {
        checkedLines = true
        const sum = run.reduce((x, y) => x + y, 0)
        if (Math.abs(sum - a[0]) > 0.5) return { stated: a[0], sum }
      }
      run = []
    } else if (isLine) {
      if (!_OPEN_ENDED_RE.test(l)) run.push(a[0])
    } else run = []
  }
  if (checkedLines) return null
  const TOTAL_RE = /\$\s?(\d[\d,]*(?:\.\d+)?)(\s?k\b)?\s+(?:in\s+total|total\b|all\s+in\b|altogether)|\btotal(?:s|ing|\s+(?:of|is|comes\s+to|fee))?\s*:?\s*\$\s?(\d[\d,]*(?:\.\d+)?)(\s?k\b)?/gi
  for (const m of t.matchAll(TOTAL_RE)) {
    const stated = m[1] ? _val(m[1], m[2]) : _val(m[3], m[4])
    const rest = t.slice(0, m.index) + ' ' + t.slice(m.index + m[0].length)
    const figs = [...new Set(_amounts(rest).filter((n) => n > 0 && n < stated))].slice(0, 8)
    if (figs.length < 2) continue
    const monthly = new Set([...rest.matchAll(/\$\s?(\d[\d,]*(?:\.\d+)?)\s*(?:USD\s*)?(?:\/\s*mo|per\s+month|a\s+month|monthly|each\b)/gi)].map((x) => _val(x[1])))
    let sums = new Set([0])
    for (const f of figs) {
      const next = new Set(sums)
      for (const s of sums) for (let k = 1; k <= (monthly.has(f) ? 6 : 1); k++) if (s + f * k <= stated) next.add(s + f * k)
      sums = next
    }
    if (!sums.has(stated)) return { stated, sum: figs.reduce((a, b) => a + b, 0) }
  }
  return null
}

/** Record-only: two or more of Artem's prices sit in prose instead of separate lines with a total. */
export function pricesInProse(letter) {
  const t = String(letter || '')
  if (/^\W*total\s*:\s*\$/im.test(t)) return false
  return t.split(/\n\s*\n/).some((p) => /\b(?:audit|first\s+month|second|month|total)\b/i.test(p)
    && new Set(_amounts(p.replace(/\b(?:cpc|cpa|roas|revenue|spend|cost\s+per)\b[^.\n]*/gi, ' '))).size >= 2
    && /\$\s?(?:150|300|550|600|700|1,?050)\b/.test(p) && !/\n.*\$.*\n.*\$/.test(p))
}

/**
 * The owner's audit price in the finished letter. $150 becomes his price wherever it is the audit's price, the credited
 * months are recomputed, and a total that holds both stays right (audit + credited months is the same sum). Unchanged when
 * the choice is the standard price. SEO: the $700 audit only, in a sentence about the audit.
 */
export function applyAuditPrice(letter, { kind = 'ppc', price = null } = {}) {
  const src = String(letter || '')
  const p = Math.round(Number(price))
  if (!Number.isFinite(p) || p <= 0) return src
  if (kind === 'seo') {
    if (p === SEO_AUDIT_PRICE) return src
    return src.replace(/[^.!?\n]+/g, (s) => (/\baudit/i.test(s) && !/\bfirst\s+month\b/i.test(s) ? s.replace(/\$\s?700\b(?!\s*(?:\/|per\b|a\s+month))/g, usd(p)) : s))
  }
  if (p === PPC_AUDIT_PRICE || !/\$\s?150\b/.test(src) || !/\baudit/i.test(src)) return src
  const [m1, m2] = monthsAfterAudit(p, 2)
  const NOT_FEE = String.raw`(?!\s*(?:\/|per\b|a\s+(?:mo|month|day|week)\b|monthly|(?:in\s+)?(?:ad\s+)?(?:spend|budget)))`
  let out = src
  const done = []                                            // finished lines, out of reach of the swaps below
  // the computed price lines are replaced as a whole, so the total is computed again too
  for (const openEnded of [false, true]) for (let months = 1; months <= 6; months++) {
    out = out.replace(pricesBlock({ months, openEnded }).text, () => { done.push(pricesBlock({ auditPrice: p, months, openEnded }).text); return `\u0001${done.length - 1}\u0001` })
  }
  out = out.replace(new RegExp(String.raw`\$\s?150\b${NOT_FEE}`, 'g'), usd(p))
  // $550 exists only as "the first month after the credited audit"
  out = out.replace(/\$\s?550\b/g, usd(m1))
  // a credit above the first month's $700 reaches into the second one
  if (m2 !== PPC_MONTHLY) out = out.replace(/(\bsecond\b[^.\n$]{0,40})\$\s?600\b/gi, (_m, a) => a + usd(m2))
  return out.replace(/\u0001(\d+)\u0001/g, (_m, i) => done[Number(i)])
}

/** The same choice inside a prompt fragment (the chat's fixed-fees line), so a later chat edit keeps his price. */
export function feesWithAuditPrice(text, price) {
  const p = Math.round(Number(price))
  if (!Number.isFinite(p) || p <= 0 || p === PPC_AUDIT_PRICE) return String(text || '')
  return String(text || '').replace(/\s*Never write \$300 for the audit: that was the old price\./, '').replace(/\$150\b/g, usd(p)).replace(/\$550\b/g, usd(monthsAfterAudit(p, 1)[0]))
    + ` (Artem set the audit price to ${usd(p)} for THIS job.)`
}

// ── the client's own sequence ─────────────────────────────────────────────────
const _GATE_RES = [
  /\bif\s+(?:the\s+|your\s+|this\s+|our\s+)?(?:plan|audit|proposal|review|findings|recommendations?|results?|phase\s+(?:1|one))\b[^.\n]{0,40}\b(?:pass(?:es)?|approved|accepted|goes?\s+well|successful|satisf\w+|look\s+good)\b/i,
  /\b(?:audit|review|plan)\b[^.\n]{0,60}\b(?:followed\s+by|before|then|leading\s+to|prior\s+to)\b[^.\n]{0,60}\b(?:pilot|implementation|management|engagement|any\s+changes?|making\s+changes|launch)\b/i,
  /\b(?:after|upon|once|pending|subject\s+to|following)\s+(?:our\s+|my\s+|client\s+|the\s+client['’]s\s+|written\s+|we\s+)?(?:review|approv\w+|sign[-\s]?off)\b/i,
  /\b(?:no|without)\s+changes?\b[^.\n]{0,40}\b(?:without|before|until|prior)\b[^.\n]{0,30}\b(?:approv\w+|review|sign[-\s]?off|permission|consent)\b/i,
  /\b(?:we|i)\s+(?:will\s+|must\s+|need\s+to\s+|want\s+to\s+)?(?:review|approve)\b[^.\n]{0,40}\bbefore\b/i,
]
/** The words that set the order (audit, then the client's review, then the work), or ''. */
export function postingGatesChanges(postingText) {
  const t = String(postingText || '')
  if (!/\b(?:audit|pilot)\b/i.test(t)) return ''
  for (const re of _GATE_RES) { const m = t.match(re); if (m) return m[0].replace(/\s+/g, ' ').trim() }
  return ''
}

export function sequenceNote(postingText) {
  const g = postingGatesChanges(postingText)
  if (!g) return ''
  return `THE CLIENT SETS THE ORDER (Task 25.5, owner, mandatory): the posting puts the audit first, then the client's review, then the work ("${g}"). Any plan or first-days answer follows exactly that order: the audit, handing over the findings and the written plan, the client's review and approval. NOTHING changes in the account before the client approves: no fixes, no tracking set-up, no campaign edits on a day that comes before the approval; say in one clause that changes start after their approval. If they ask for the first N days, fill those days with audit, findings, plan and review only.`
}

const _CHANGE_RE = /\b(?:fix(?:es|ed|ing)?|implement\w*|launch\w*|rebuil\w+|restructur\w+|set(?:ting)?\s+up|install\w*|go(?:es)?\s+(?:in|live)|apply|applying|roll(?:ed|ing)?\s+out|adjust\w*|pause|pausing|optimi[sz](?:e|es|ing)|edit(?:s|ing)?|corrected)\b/i
const _DAY_RE = /\b(?:days?|week)\s+(?:\d+|one|two|three)\b/i
const _PROPOSED_RE = /\b(?:prioriti[sz]ed|proposed|recommended|list\s+of|plan\s+(?:of|for)|which|what\s+to|written)\b[^.\n]{0,40}\b(?:fix(?:es)?|changes|edits)\b|\b(?:no|nothing|without)\b[^.\n]{0,40}\b(?:change[sd]?|edits?|fix(?:es)?)\b/gi
const _APPROVED_RE = /\b(?:approv\w+|sign[-\s]?off|signed\s+off|(?:once|after|when)\s+you(?:['’]ve|\s+have)?\s+(?:review\w*|confirm\w*|agree\w*|accept\w*|ok(?:ay)?)|go[-\s]ahead|green\s+light|pass(?:es)?\s+(?:your\s+)?review)\b/i
/** Record-only: on a posting that sets the order, the letter's plan changes the account on a day before the approval. */
export function changesBeforeApproval(letter, postingText) {
  if (!postingGatesChanges(postingText)) return ''
  const t = String(letter || '')
  for (const s of t.split(/(?<=[.!?])\s+|\n+/)) {
    if (_APPROVED_RE.test(s)) return ''            // from here on the work is approved
    if (_DAY_RE.test(s) && _CHANGE_RE.test(s.replace(_PROPOSED_RE, ' '))) return s.trim()
  }
  return ''
}

// ── a kind of proof that is not on record ─────────────────────────────────────
const _PROOF_ASK_RE = /\b(?:include|share|provide|send|attach|show(?:\s+us)?|submit|need|require[sd]?|must\s+(?:have|include)|with)\b[^.\n:;]{0,30}?\b((?:an?|one|two|three|\d|at\s+least\s+\w+)\s+)?((?:[\w-]+\s+){1,5}?)(case\s+stud(?:y|ies))\b/gi
// the same ask as a list item: "Please include: 1. One post-migration case study"
const _PROOF_ITEM_RE = /^\s*(?:\d{1,2}[.)]|[-•*])\s*((?:an?|one|two|three|\d|at\s+least\s+\w+)\s+)((?:[\w-]+\s+){1,4}?)(case\s+stud(?:y|ies))\b/gim
const _GENERIC = new Set(('a an one two three four at least relevant recent similar past previous specific real concrete detailed brief short quick good strong best comparable your our any some of the and or '
  + 'client clients us me with please also most own related applicable successful proven work project projects marketing digital campaign campaigns google ads ad ppc seo paid search local organic performance data driven data-driven results '
  + 'result-driven anonymized anonymised written full documented verifiable portfolio couple few examples example samples sample links link to minimum more than relevant, recent, before after '
  + 'screenshot screenshots experience strongest genuine this that these those in on with as to for is are have has been where which what screenshot-based video pdf key top great customer customers verified first new teams develop accurate actual honest full-funnel '
  + 'ecommerce e-commerce shopify wordpress website websites links/case results/case profile resume cv rates testimonials references pricing 1-2 2-3 1 2 3').split(/\s+/))
const _stem = (w) => w.toLowerCase().replace(/^(?:post|pre|non)-/, '').replace(/(?:ations?|ating|ated|ate|ions?|ing|ed|ies|es|s|y)$/, '')
let _recordText = null
/** [{ ask, words }] for each kind of case study the posting asks for that no case on record matches; [] when none. */
export function proofNotOnRecord(postingText) {
  const t = String(postingText || '').replace(/[ \t]+/g, ' ')
  if (_recordText == null) _recordText = JSON.stringify(CASE_LEDGER).toLowerCase()
  const out = []
  for (const m of [...t.matchAll(_PROOF_ASK_RE), ...t.matchAll(_PROOF_ITEM_RE)]) {
    const words = m[2].trim().split(/\s+/).filter((w) => !_GENERIC.has(w.toLowerCase().replace(/[^\w-/]/g, '')))
    const miss = words.filter((w) => { const s = _stem(w.replace(/[^\w-]/g, '')); return s.length >= 3 && !_recordText.includes(s) })
    if (!miss.length || words.length > 3) continue
    const count = (m[1] || '').trim()
    const ask = `${count && !/^an?$/i.test(count) ? `${count} ` : /^an?$/i.test(count) ? 'one ' : ''}${words.join(' ')} ${m[3]}`.replace(/\s+/g, ' ').toLowerCase()
    if (!out.some((o) => o.ask === ask)) out.push({ ask, words: miss })
  }
  return out.slice(0, 3)
}

/** "The client asks for: one post-migration case study. None on record." */
export const proofNotOnRecordText = (list) => (list && list.length ? `The client asks for: ${list.map((x) => x.ask).join('; ')}. None on record.` : '')

export function proofNote(postingText) {
  const list = proofNotOnRecord(postingText)
  if (!list.length) return ''
  return `PROOF THAT IS NOT ON RECORD (Task 25.5, owner, mandatory): the posting asks for ${list.map((x) => x.ask).join('; ')}. Artem has no such case and already knows it. Do NOT answer that request as if there were one: never call a case ${list.map((x) => `"${x.words.join(' ')}"`).join(' or ')}, never number or label another case as the answer to it ("Closest case", "1. Case study"). You may still cite one real case for what it is, on its own terms, and write nothing about the missing one.`
}

/** Record-only: the posting asks for a kind of case that is not on record and the letter presents one as the answer. */
export function claimsProofNotOnRecord(letter, postingText) {
  const list = proofNotOnRecord(postingText)
  if (!list.length) return ''
  const words = list.flatMap((x) => x.words).map((w) => _stem(w.replace(/[^\w-]/g, ''))).filter((w) => w.length >= 3)
  for (const s of String(letter || '').split(/(?<=[.!?])\s+|\n+/)) {
    if (/\b(?:closest|nearest|most\s+similar|comparable)\b[^.\n]{0,40}\b(?:case|example|project)\b/i.test(s)) return s.trim()
    if (words.some((w) => s.toLowerCase().includes(w)) && /\b(?:case(?:\s+stud(?:y|ies))?|example|result)s?\b/i.test(s)) return s.trim()
  }
  return ''
}

/** The Task 25.5 record-only codes, added to lettersV2Checks at every place a letter lands. `priceLines` = the posting got the
 *  PRICES note, so prices left in a sentence are reported. */
export function budgetChecks(letter, { postingText = '', priceLines = false } = {}) {
  const codes = []
  if (priceMathWrong(letter)) codes.push('priceMathWrong')
  if (priceLines && pricesInProse(letter)) codes.push('pricesNotItemised')
  if (postingText && changesBeforeApproval(letter, postingText)) codes.push('changesBeforeApproval')
  if (postingText && claimsProofNotOnRecord(letter, postingText)) codes.push('proofNotOnRecordClaimed')
  return codes
}

/** A $300 the owner chose for this client is not the stale $300. */
export const dropChosenPrice = (codes, auditPrice) => codes.filter((c) => !(c === 'staleAuditPrice' && Number(auditPrice) === PPC_AUDIT_PRICE_OLD))
