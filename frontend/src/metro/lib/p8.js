// Metro P8 (Oleh, 8-15 Dec): the Cases list in Settings and "Rewrite flagged". Pure helpers, tested in Node (tests/metro/p8-ui.test.js).

// "Rewrite flagged (17)" on the Chains station: GET /campaigns/{cid}/chains/summary -> flagged_rewrite. Null = no button.
export function rewriteButton(sum) {
  const n = Number(sum?.flagged_rewrite) || 0
  if (!n) return null
  const flagged = Number(sum?.chips?.flagged) || 0
  const kept = flagged > n ? ` ${flagged - n} flagged ${flagged - n === 1 ? 'chain is' : 'chains are'} left out (you edited them).` : ''
  return { label: `Rewrite flagged (${n})`,
    title: `Writes the ${n} flagged ${n === 1 ? 'chain' : 'chains'} again with today's rules, one call through /claude each. Never an approved, sending or hand-edited chain. A lead with fewer than 2 new facts loses its old draft and gets none.${kept}` }
}

// The Cases list's filters
export const CASE_FILTERS = [['all', 'All'], ['check', 'Check the wording'], ['same', 'Same case twice'], ['excluded', 'Excluded']]

// A row that needs Oleh's eye: no description, one code made from the title, or a title that reads as a translation and whose
// description he has not edited yet.
export function needsCheck(c) {
  if (!c || c.excluded) return false
  if (!c.description) return true
  return c.description_source !== 'edited' && (!!c.translated_title || c.description_source === 'from the title')
}

export function filterCases(rows, filter, q = '') {
  const words = String(q || '').toLowerCase().split(/\s+/).filter(Boolean)
  return (Array.isArray(rows) ? rows : []).filter((c) => (filter === 'check' ? needsCheck(c) : filter === 'same' ? (c.same_as || []).length > 0
    : filter === 'excluded' ? c.excluded : true)
    && words.every((w) => `${c.id} ${c.title} ${c.description || ''} ${c.client_name || ''} ${(c.sectors || []).join(' ')} ${(c.services || []).join(' ')}`.toLowerCase().includes(w)))
}

export function filterCounts(rows) {
  return Object.fromEntries(CASE_FILTERS.map(([k]) => [k, filterCases(rows, k).length]))
}

const SERVICE = { ppc: 'Google Ads', seo: 'SEO', social: 'social ads', email: 'email', web: 'web', aso: 'ASO' }

// The small line under a case: what it proves, the fact a message states, and its marks
export function caseMeta(c) {
  return [(c.sectors || []).join(', '), (c.services || []).map((x) => SERVICE[x] || x).join(' + '), c.country, c.fact].filter(Boolean).join(' · ')
}

export function caseMarks(c) {
  const out = []
  if (c.excluded) out.push({ key: 'excluded', text: `Excluded ${c.excluded_at || ''}${c.excluded_reason ? `: ${c.excluded_reason}` : ''}`.trim(), tone: 'brown' })
  if (c.translated_title) out.push({ key: 'translated', text: 'title reads as a translation', tone: 'amber' })
  if (c.english_url === false) out.push({ key: 'url', text: 'address not in English: never on LinkedIn', tone: 'grey' })
  if ((c.same_as || []).length) out.push({ key: 'same', text: `same case as ${c.same_as.map((i) => `#${i}`).join(', ')}`, title: c.same_why, tone: 'teal' })
  return out
}

// What an edit or an exclusion did to the stored chains
export function patchNotice(what, r) {
  const n = r?.chains || 0
  if (!n) return `${what}. No unapproved chain links this case`
  const f = r?.flagged || 0
  return `${what}. ${n} ${n === 1 ? 'chain links' : 'chains link'} it${f ? `, ${f} now flagged: use Rewrite flagged on the Chains station` : ''}`
}
