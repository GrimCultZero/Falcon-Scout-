// P12 (METRO_TASK.md, 21 Dec 2026): words and buttons of the Enrich station. Pure, tested in Node (tests/metro/p12-ui.test.js).

// "about 40 min", "about 2 h 10 min", "under a minute"
export function durationText(seconds) {
  const s = Math.max(0, Math.round(Number(seconds) || 0))
  if (s < 60) return 'under a minute'
  const m = Math.round(s / 60)
  if (m < 60) return `about ${m} min`
  const h = Math.floor(m / 60), r = m % 60
  const rr = Math.round(r / 10) * 10
  return rr === 0 ? `about ${h} h` : rr === 60 ? `about ${h + 1} h` : `about ${h} h ${rr} min`
}

// A1: "Enrich all (N)" next to "Enrich next 20 / 50", visible (never under More). It shows only when more companies are left than
// the largest batch: with 50 or fewer left, "Enrich the N left" already is "all". Above 50 the click asks first (confirm).
export function enrichAllButton(pool, estimate, largest = 50) {
  const n = Number(pool?.companies) || 0
  if (n <= largest) return null
  const est = estimate?.seconds != null ? durationText(estimate.seconds) : ''
  return {
    take: n, label: `Enrich all (${n})`, kind: 'primary', est, confirm: n > 50,
    title: `Every company in this view that is not enriched yet: ${n}${est ? `, ${est}` : ''}${estimate?.measured ? ' (the pace of your last runs)' : ''}. ` +
      'Companies with a website first. It can be stopped from the strip; at the Claude usage limit it pauses and goes on by itself after the reset.',
  }
}

export function enrichAllConfirm(n, est) {
  return `Enrich all ${n} companies not enriched yet in this view? It runs paced${est ? `, ${est}` : ''}. You can stop it from the strip; ` +
    'if the Claude usage limit is reached it pauses and goes on by itself after the reset.'
}

// A3: ONE "Fix missing websites (N)" instead of "Retry domain" + "Retry website scan" (Oleh, 19 Dec)
export function fixSitesButton(m, tickedN = 0) {
  const n = Number(m?.companies) || 0
  if (tickedN) return { label: `Fix missing websites (${tickedN} ticked)`, disabled: !!m?.running }
  return { label: n ? `Fix missing websites (${n})` : 'No missing websites', disabled: !n || !!m?.running }
}

export const FIX_SITES_TIP = 'For the companies with no website: the website finder again (name patterns, then an AI lookup with web search), ' +
  'and a website it finds is read at once. For the sites that did not answer (including the ones just found): read again with a ' +
  'browser-like user agent and a longer timeout; a site still blocked gets the browser reading (the Metro extension opens its home ' +
  'page in your Chrome). The fit score is worked out after.'

// The plain line under the button (the backend sends it; this is the same wording when it does not)
export function missingLine(m) {
  if (!m) return ''
  if (m.line) return m.line
  const a = Number(m.no_website) || 0, b = Number(m.did_not_answer) || 0, q = Number(m.browser_queued) || 0
  if (!a && !b) return 'Every company tried so far has a website that answered'
  const out = []
  if (a) out.push(`${a} compan${a === 1 ? 'y has' : 'ies have'} no website`)
  if (b) out.push(`${b} site${b === 1 ? ' did' : 's did'} not answer${q ? ` (${q} waiting for the browser)` : ''}`)
  return out.join(', ')
}
