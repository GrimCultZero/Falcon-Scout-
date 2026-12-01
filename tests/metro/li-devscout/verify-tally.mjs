// METRO P5 Part B: DevScout's tests/li-sender/verify-tally.mjs, the PURE part only (metro-linkedin/li-tally.js); the display and
 // DevScout-file checks are left out (they test DevScout's own src/ and background.js).
// Task 26: the monthly LinkedIn visit tally (extension/li-tally.js) and its display side (src/utils/liTally.js).
// Plain Node, no browser. Run: node tests/li-sender/verify-tally.mjs
import fs from 'node:fs'
import { fileURLToPath } from 'node:url'

// a classic script (importScripts) in a type:module package: load it the way the service worker does
const scope = {}
new Function('self', fs.readFileSync(fileURLToPath(new URL('../../../metro-linkedin/li-tally.js', import.meta.url)), 'utf8'))(scope)
const T = scope.BLTally
let pass = 0, fail = 0
const ok = (n, c, e = '') => { c ? pass++ : fail++; console.log(`${c ? 'PASS' : 'FAIL'}  ${n}${e ? `  [${e}]` : ''}`) }
const read = p => fs.readFileSync(fileURLToPath(new URL('../../' + p, import.meta.url)), 'utf8').replaceAll('\r\n', '\n')

// ── Pacific month boundary (winter: PST = UTC-8, so midnight 1 Dec Pacific is 08:00 UTC)
ok('2026-12-01 07:59 UTC is still November (Pacific)', T.monthKey(new Date('2026-12-01T07:59:00Z')) === '2026-11')
ok('2026-12-01 08:00 UTC is December', T.monthKey(new Date('2026-12-01T08:00:00Z')) === '2026-12')
// summer: PDT = UTC-7, so midnight 1 Jul Pacific is 07:00 UTC
ok('summer: 2026-07-01 06:59 UTC is still June, 07:00 UTC is July', T.monthKey(new Date('2026-07-01T06:59:00Z')) === '2026-06' && T.monthKey(new Date('2026-07-01T07:00:00Z')) === '2026-07')
ok('a Kyiv evening of the 1st is still the old month in Pacific', T.monthKey(new Date('2026-12-01T20:00:00+02:00')) === '2026-12' && T.monthKey(new Date('2026-12-01T01:00:00+02:00')) === '2026-11')
ok('year end rolls the year', T.monthKey(new Date('2027-01-01T07:59:00Z')) === '2026-12' && T.monthKey(new Date('2027-01-01T08:00:00Z')) === '2027-01')
ok('the Pacific day string', T.pacificDay(new Date('2026-11-20T03:00:00Z')) === '2026-11-19')

// ── URL classification
const C = T.classifyUrl
ok('people search', C('https://www.linkedin.com/search/results/people/?keywords=cto&origin=GLOBAL_SEARCH_HEADER') === 'search')
ok('profile by direct URL, with a trailing slash and a details sub-page', C('https://www.linkedin.com/in/anna-l/') === 'profile' && C('https://www.linkedin.com/in/anna-l/details/experience/') === 'profile')
ok('company page', C('https://www.linkedin.com/company/acme/') === 'company' && C('https://www.linkedin.com/company/acme/about/') === 'company')
ok('company People tab', C('https://www.linkedin.com/company/acme/people/?keywords=qa') === 'companyPeople')
ok('anything else, and no URL, is other', C('https://www.linkedin.com/feed/') === 'other' && C('') === 'other' && C(undefined) === 'other' && C('https://www.linkedin.com/messaging/') === 'other')
ok('a path without the scheme still classifies', C('/in/bo/') === 'profile' && C('/search/results/people/') === 'search')
ok('case does not matter', C('https://WWW.LinkedIn.com/IN/Anna/') === 'profile')
ok('a company named "people" is not the People tab', C('https://www.linkedin.com/company/people/') === 'company')

// ── counting
const t0 = T.emptyTally(new Date('2026-11-20T10:00:00Z'))
ok('empty storage: a fresh tally with its start day and no months', t0.v === 1 && t0.since === '2026-11-20' && Object.keys(t0.months).length === 0)
const NOW = new Date('2026-11-20T12:00:00Z')
let t = T.addVisit(null, { account: 'Oleh', url: 'https://www.linkedin.com/in/a/', now: NOW })
ok('addVisit on null storage creates the tally and counts 1 profile', t.months['2026-11'].Oleh.profile === 1 && T.totalOf(t.months['2026-11'].Oleh) === 1)
t = T.addVisit(t, { account: 'Oleh', url: 'https://www.linkedin.com/search/results/people/?k=x', now: NOW })
t = T.addVisit(t, { account: 'Oleh', url: 'https://www.linkedin.com/company/acme/', now: NOW })
t = T.addVisit(t, { account: 'Oleh', url: 'https://www.linkedin.com/company/acme/people/', now: NOW })
t = T.addVisit(t, { account: 'Oleh', url: '', now: NOW })
const c = t.months['2026-11'].Oleh
ok('each kind is counted in its own bucket', c.search === 1 && c.profile === 1 && c.company === 1 && c.companyPeople === 1 && c.other === 1 && T.totalOf(c) === 5)
const before = JSON.stringify(t)
const t2 = T.addVisit(t, { account: 'Oleh', url: 'https://www.linkedin.com/in/b/', now: NOW })
ok('the input tally is not modified (no hidden double count)', JSON.stringify(t) === before && T.totalOf(t2.months['2026-11'].Oleh) === 6)
ok('one call is one visit: two calls are two', T.totalOf(T.addVisit(T.addVisit(null, { account: 'A', now: NOW }), { account: 'A', now: NOW }).months['2026-11'].A) === 2)
const two = T.addVisit(t, { account: 'Oleg', url: 'https://www.linkedin.com/in/c/', now: NOW })
ok('accounts are tallied separately', two.months['2026-11'].Oleg.profile === 1 && two.months['2026-11'].Oleh.profile === 1)
ok('no account name is "unknown", not lost', T.addVisit(null, { url: '/in/x/', now: NOW }).months['2026-11'].unknown.profile === 1)
const dec = T.addVisit(t, { account: 'Oleh', url: '/in/z/', now: new Date('2026-12-01T08:00:00Z') })
ok('a visit after the Pacific month end goes to the next month, November is unchanged', dec.months['2026-12'].Oleh.profile === 1 && T.totalOf(dec.months['2026-11'].Oleh) === 5)

// ── pruning
let long = null
for (let m = 1; m <= 9; m++) long = T.addVisit(long, { account: 'A', url: '/in/x/', now: new Date(Date.UTC(2026, m - 1, 15, 12)) })
ok('only the last 6 months are kept', JSON.stringify(Object.keys(long.months)) === JSON.stringify(['2026-04', '2026-05', '2026-06', '2026-07', '2026-08', '2026-09']))
ok('pruning an empty tally is safe', Object.keys(T.prune({ months: {} }).months).length === 0 && Object.keys(T.prune({ months: undefined }).months).length === 0)


console.log(`
${pass} passed, ${fail} failed`)
process.exit(fail ? 1 : 0)
