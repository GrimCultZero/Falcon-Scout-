// ─────────────────────────────────────────────────────────────────────────────
//  li-tally.js - the MONTHLY LinkedIn visit tally (Task 26, 20 Nov 2026). Counting and storage only: it changes no cap,
//  pause, batch size, queue or send/scrape behaviour and never blocks anything.
//
//  Pure, no chrome.* and no DOM, so tests/li-sender/verify-tally.mjs runs it in plain Node. background.js loads it with
//  importScripts() and calls addVisit() from the ONE place a visit is counted (incLiVisitsToday), so every counted visit is
//  tallied exactly once.
//
//  Why monthly: LinkedIn's free "commercial use limit" on people search is monthly and resets on the 1st at midnight Pacific
//  time. LinkedIn publishes no number and shows no counter; this is DevScout's own count of the pages the extension opened. It
//  does not include Linked Helper or manual browsing.
//
//  Shape (chrome.storage.local key bl_li_tally, one per Chrome profile):
//    { v: 1, since: 'YYYY-MM-DD' (Pacific day the tally began), months: { 'YYYY-MM': { '<account>': { search, profile, company,
//      companyPeople, other } } } }
// ─────────────────────────────────────────────────────────────────────────────
(function (root) {
  const TYPES = ['search', 'profile', 'company', 'companyPeople', 'other']
  const KEEP_MONTHS = 6
  const ZONE = 'America/Los_Angeles'   // LinkedIn resets at midnight Pacific; the offset (PST/PDT) is the zone's own rule

  function pacificParts(date) {
    const d = date instanceof Date ? date : new Date(date)
    const parts = new Intl.DateTimeFormat('en-US', { timeZone: ZONE, year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(d)
    const g = t => parts.find(p => p.type === t).value
    return { y: g('year'), m: g('month'), d: g('day') }
  }
  // 'YYYY-MM' of the Pacific calendar month the instant falls in
  const monthKey = date => { const p = pacificParts(date); return `${p.y}-${p.m}` }
  const pacificDay = date => { const p = pacificParts(date); return `${p.y}-${p.m}-${p.d}` }

  // What kind of LinkedIn page a visit opened, from its URL (path only; a query string is ignored). Anything else, or no URL, is 'other'.
  function classifyUrl(url) {
    let path
    try { path = new URL(String(url)).pathname } catch { path = String(url || '').replace(/^https?:\/\/(www\.)?linkedin\.com/i, '').replace(/[?#].*$/, '') }
    path = path.toLowerCase()
    if (/^\/search\/results\/people(\/|$)/.test(path)) return 'search'
    if (/^\/company\/[^/]+\/people(\/|$)/.test(path)) return 'companyPeople'
    if (/^\/company\/[^/]+/.test(path)) return 'company'
    if (/^\/in\/[^/]+/.test(path)) return 'profile'
    return 'other'
  }

  const emptyTally = now => ({ v: 1, since: pacificDay(now || new Date()), months: {} })
  const emptyCounts = () => ({ search: 0, profile: 0, company: 0, companyPeople: 0, other: 0 })

  // The last KEEP_MONTHS month keys survive, older ones are dropped.
  function prune(tally) {
    const keys = Object.keys(tally.months || {}).sort()
    const months = {}
    for (const k of keys.slice(-KEEP_MONTHS)) months[k] = tally.months[k]
    return { ...tally, months }
  }

  // One counted visit -> a NEW tally (the input is not changed). opts: { account, url, now }
  function addVisit(tally, opts = {}) {
    const now = opts.now || new Date()
    const t = tally && tally.months ? tally : emptyTally(now)
    const month = monthKey(now), acct = String(opts.account || '').trim() || 'unknown'
    const type = classifyUrl(opts.url)
    const cur = (t.months[month] || {})[acct] || emptyCounts()
    const next = { ...t, months: { ...t.months, [month]: { ...(t.months[month] || {}), [acct]: { ...emptyCounts(), ...cur, [type]: (cur[type] || 0) + 1 } } } }
    return prune(next)
  }

  const totalOf = counts => TYPES.reduce((n, k) => n + (counts?.[k] || 0), 0)

  const api = { TYPES, KEEP_MONTHS, ZONE, monthKey, pacificDay, classifyUrl, emptyTally, addVisit, prune, totalOf }
  // eslint-disable-next-line no-undef
  if (typeof module !== 'undefined' && module.exports) module.exports = api
  root.BLTally = api
})(typeof self !== 'undefined' ? self : globalThis)
