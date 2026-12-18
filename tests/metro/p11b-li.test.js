// Metro P11 Part B (18 Dec 2026): DevScout's LinkedIn sending fixes ported, under node (no Chrome).
//   * item 38: the thread date reader reads numeric ("1/3/25", "03.01.2025"; an ambiguous one takes the LATER date), day-first
//     ("3 Jan 2025"), relative ("2y", "8mo", "3 years ago"), "Yesterday" and weekdays; their last message older than 30 days is an old
//     chat (sent as usual, with a line saying so); a last message with no readable date is held with its own wording;
//   * item 38f: "Bret Jordan, MS, CISSP", "Dr. Anna Smith, PhD", "José Pérez (he/him)" match their plain names; a group stays a group;
//   * item 55d: the second Messages search spells the name in plain letters ("Pražma" -> "Prazma");
//   * the page gets li-limits.js before li-page-actions.js (the cleaned names are used there); manifest 0.5.1.
// Run: node tests/metro/p11b-li.test.js
const fs = require('fs')
const path = require('path')
const ROOT = path.join(__dirname, '..', '..')
const EXT = path.join(ROOT, 'metro-linkedin')
let bad = 0
const assert = (ok, msg) => { if (!ok) bad++; console.log(`${ok ? 'PASS' : 'FAIL'}  ${msg}`) }

const scope = {}
new Function('self', fs.readFileSync(path.join(EXT, 'li-limits.js'), 'utf8'))(scope)
const L = scope.BLLimits
const NOW = Date.UTC(2026, 11, 18, 12)
const day = t => new Date(L.threadDate(t, NOW)).toISOString().slice(0, 10)

assert(day('JAN 3, 2025 1:12 AM') === '2025-01-03', 'month name with year')
assert(day('3 Jan 2025') === '2025-01-03', 'day first with a month name')
assert(day('1/3/25') === '2025-03-01', 'an ambiguous numeric date takes the LATER reading (1 Mar, not 3 Jan)')
assert(day('03.01.2025') === '2025-03-01', 'dotted numeric date, the later reading')
assert(day('12/25/2025') === '2025-12-25', 'only one reading possible')
assert(day('2y') === '2024-12-18' && day('8mo') === '2026-04-22' && day('3 years ago') === '2023-12-19', 'relative dates (a year is 365 days, as DevScout)')
assert(day('Yesterday') === '2026-12-17', 'yesterday')
assert(day('Monday') === '2026-12-12', 'a weekday = at most 6 days ago')
assert(day('3:28 AM') === '2026-12-18', 'a bare time = today')
assert(L.threadDate('soon', NOW) === 0, 'nothing readable = 0')

const them = (time) => ({ from: 'them', text: 'See you then', time })
const me = (time) => ({ from: 'me', text: 'Thanks', time })
const g1 = L.threadGate('existing', true, [me('Jan 2, 2025'), them('1/3/25')], NOW)
assert(g1 === null, 'their last message months ago (numeric date) = an old chat, sent')
assert(/old chat, sent as usual/.test(L.oldChatNote([me('Jan 2, 2025'), them('1/3/25')], NOW)), 'the old-chat line')
const g2 = L.threadGate('existing', true, [me('Dec 10'), them('Dec 16')], NOW)
assert(g2 && g2.status === 'HOLD_THREAD' && g2.waitingForUs && /2026-12-16/.test(g2.detail), 'a recent last message from them holds, with its date')
const g3 = L.threadGate('existing', true, [me('Dec 10'), them('')], NOW)
assert(g3 && g3.status === 'HOLD_THREAD' && g3.undated && /could not be read/.test(g3.detail), 'no readable date: held, with its own wording')

assert(L.samePerson('Bret Jordan, MS, CISSP', 'Bret Jordan'), 'credentials after a comma')
assert(L.samePerson('Dr. Anna Smith, PhD', 'Anna Smith'), 'a title and a degree')
assert(L.samePerson('José Pérez (he/him)', 'Jose Perez'), 'accents and a pronoun tag')
assert(L.samePerson('Anna Smith PhD', 'Anna Smith'), 'a degree without a comma')
assert(L.cleanPersonName('Anna Smith, John Doe') === 'Anna Smith, John Doe', 'a group chat stays a group')
assert(!L.samePerson('Anna Smith', 'Anna Jones'), 'a different last name is not the same person')
assert(L.asciiName('Miroslav Pražma') === 'Miroslav Prazma' && L.asciiName('Łukasz Øster') === 'Lukasz Oster', 'plain letters for the second search')

const sender = fs.readFileSync(path.join(EXT, 'li-sender.js'), 'utf8')
assert(!/files: \['li-page-actions\.js'\]/.test(sender) && /files: \['li-limits\.js', 'li-page-actions\.js'\]/.test(sender), 'li-limits.js is injected before li-page-actions.js')
assert(/BLLimits\.asciiName\(item\.name\)/.test(sender) && /limsInboxLookup\(plainName\)/.test(sender), 'the plain-letter second search')
const page = fs.readFileSync(path.join(EXT, 'li-page-actions.js'), 'utf8')
assert(/BLLimits\.cleanPersonName/.test(page) && /nameTokens\(cleanName|String\(cleanName\(s\)/.test(page), 'the page compares cleaned names')
const man = JSON.parse(fs.readFileSync(path.join(EXT, 'manifest.json'), 'utf8'))
assert(man.version === '0.5.1', 'manifest 0.5.1 (reload the extension)')

console.log(bad ? `\n${bad} FAILED` : '\nALL PASS')
process.exit(bad ? 1 : 0)
