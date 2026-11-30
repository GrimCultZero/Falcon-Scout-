// P4b (METRO_PLAN 23): words for the failed website scans. Pure, tested in Node (tests/metro/p4b-ui.test.js).

// The Enrich card's line: "5 sites did not answer - Retry" (+ the browser readings still waiting in Oleh's Chrome)
export function retryLine(sf) {
  const n = sf?.companies || 0
  if (!n) return ''
  const head = `${n} site${n === 1 ? '' : 's'} did not answer - Retry`
  const q = sf.browser_queued || 0
  return q ? `${head} (${q} waiting for the browser reading: keep the Metro extension on)` : head
}

// The Fit cell when there is no score: the backend's note ("not scored: no website data"), never 0 and never blank
export function fitText(l) {
  if (l?.fit_score != null) return String(l.fit_score)
  return l?.fit_note || '-'
}
