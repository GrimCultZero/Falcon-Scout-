// METRO P5 Part B: DevScout's tests/li-sender/verify-limits.mjs, run against metro-linkedin/li-limits.js (Metro's 3/hour pinned).
// LinkedIn message sender: the rules in extension/li-limits.js, tested without a
// browser. Run with `node tests/li-sender/verify-limits.mjs`.
//
// What each group protects:
//  - config can never be raised past the hard maximums
//  - the daily/weekly/total caps stop the run, and weeks roll over correctly
//  - working hours, weekends and pacing
//  - input validation (merge leftovers, duplicates, batch ceilings)
//  - the send decision: ANY earlier message holds the lead
//  - the reply classifier

import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import path from 'node:path'

// The extension file is a classic script (importScripts), not an ES module, and
// package.json says "type": "module", so load it the way the service worker does.
const here = path.dirname(fileURLToPath(import.meta.url))
const scope = {}
new Function('self', readFileSync(path.join(here, '../../../metro-linkedin/li-limits.js'), 'utf8'))(scope)
const L = scope.BLLimits

let pass = 0, fail = 0
const eq = (label, got, want) => {
  const ok = JSON.stringify(got) === JSON.stringify(want)
  if (ok) pass++; else { fail++; console.error(`FAIL  ${label}\n   got  ${JSON.stringify(got)}\n   want ${JSON.stringify(want)}`) }
}
const yes = (label, v) => eq(label, !!v, true)

// ── config ──────────────────────────────────────────────────────────────────
eq('defaults', [L.DEFAULTS.visitCapDay, L.DEFAULTS.msgCapDay, L.DEFAULTS.msgCapWeek, L.DEFAULTS.msgPerHour], [40, 20, 60, 3])   // METRO: 3 an hour (decision 26); DevScout uses 15
let c = L.sanitizeConfig({ visitCapDay: 500, msgCapDay: 999, msgCapWeek: 9999, totalCapDay: 1e6, msgPerHour: 60 })
eq('hard maximums hold', [c.visitCapDay, c.msgCapDay, c.msgCapWeek, c.totalCapDay, c.msgPerHour], [80, 25, 80, 80, 15])
c = L.sanitizeConfig({ visitCapDay: -5, msgCapDay: 0, msgPerHour: 0, pauseMinSec: 1 })
eq('floors hold', [c.visitCapDay, c.msgCapDay, c.msgPerHour, c.pauseMinSec], [1, 1, 1, 20])
c = L.sanitizeConfig({ visitCapDay: 'abc', msgCapDay: null, hourFrom: 20, hourTo: 3, enforceHours: true })
eq('junk falls back to defaults', [c.visitCapDay, c.msgCapDay], [40, 20])
yes('no working-hours settings exist any more', !('hourFrom' in c) && !('hourTo' in c) && !('enforceHours' in c) && !('weekdaysOnly' in c))
yes('the hours helpers are gone', L.isWorkingTime === undefined && L.nextWorkingStart === undefined)
eq('garbage object', L.sanitizeConfig('x').msgCapDay, 20)
eq('pauseMax never below pauseMin', L.sanitizeConfig({ pauseMinSec: 90, pauseMaxSec: 30 }).pauseMaxSec, 90)

// ── week key ────────────────────────────────────────────────────────────────
eq('week key mid-year', L.weekKey(new Date(2026, 10, 2)), '2026-W45')       // Mon 2 Nov 2026
eq('same week Sun', L.weekKey(new Date(2026, 10, 8)), '2026-W45')
eq('next week Mon', L.weekKey(new Date(2026, 10, 9)), '2026-W46')
eq('year straddle: 1 Jan 2027 is ISO week 53 of 2026', L.weekKey(new Date(2027, 0, 1)), '2026-W53')
eq('day key local', L.dayKey(new Date(2026, 0, 5, 23, 59)), '2026-01-05')

// ── counters and caps ───────────────────────────────────────────────────────
const cfg = L.sanitizeConfig({})
const mon = new Date(2026, 10, 2, 10, 0)
let ctr = L.rollCounters(null, mon)
eq('fresh counters', [ctr.visits, ctr.msgs, ctr.msgsWeek], [0, 0, 0])
ctr = { ...ctr, msgs: 7, msgsWeek: 30 }
eq('same day keeps counts', L.rollCounters(ctr, new Date(2026, 10, 2, 17, 0)).msgs, 7)
let r = L.rollCounters(ctr, new Date(2026, 10, 3, 9, 30))
eq('next day resets day, keeps week', [r.msgs, r.msgsWeek], [0, 30])
r = L.rollCounters(ctr, new Date(2026, 10, 9, 9, 30))
eq('next week resets both', [r.msgs, r.msgsWeek], [0, 0])

eq('ok when under every cap', L.canOpenProfile({ msgs: 0, msgsWeek: 0 }, 5, cfg, 'send'), { ok: true })
eq('a dry run is NOT blocked by the profile-visit cap (it opens no profiles)', L.canOpenProfile({ msgs: 0, msgsWeek: 0, convos: 0 }, 40, cfg, 'dry').ok, true)
eq('a dry run spends the conversation cap', L.canOpenProfile({ msgs: 0, msgsWeek: 0, convos: 60 }, 0, cfg, 'dry').reason, 'convo-cap-day')
eq('a reply check is NOT blocked by the profile-visit cap', L.canOpenProfile({ msgs: 0, msgsWeek: 0, convos: 0 }, 40, cfg, 'replies').ok, true)
eq('reply check has its own daily cap', L.canOpenProfile({ msgs: 0, msgsWeek: 0, convos: 60 }, 0, cfg, 'replies').reason, 'convo-cap-day')
eq('convo cap default and hard max', [L.DEFAULTS.convoCapDay, L.sanitizeConfig({ convoCapDay: 999 }).convoCapDay], [60, 100])
eq('convos reset each day', L.rollCounters({ day: '2026-11-02', convos: 9, msgs: 1, visits: 1 }, new Date(2026, 10, 3, 9)).convos, 0)
eq('visit cap reached by scraping blocks a send run', L.canOpenProfile({ msgs: 0, msgsWeek: 0 }, 40, cfg, 'send').reason, 'visit-cap-day')
eq('total cap (visits + msgs) binds when the visit cap is raised', L.canOpenProfile({ msgs: 19, msgsWeek: 19 }, 41, L.sanitizeConfig({ visitCapDay: 50 }), 'send').reason, 'total-cap-day')
eq('msg day cap blocks send', L.canOpenProfile({ msgs: 20, msgsWeek: 20 }, 10, cfg, 'send').reason, 'msg-cap-day')
eq('msg day cap does not block a reply check', L.canOpenProfile({ msgs: 20, msgsWeek: 20 }, 10, cfg, 'replies').ok, true)
eq('msg week cap blocks send', L.canOpenProfile({ msgs: 3, msgsWeek: 60 }, 10, cfg, 'send').reason, 'msg-cap-week')
eq('every reason has a sentence', ['visit-cap-day', 'total-cap-day', 'msg-cap-day', 'msg-cap-week', 'auth-wall', 'unusual-activity', 'stopped-by-user', 'too-many-errors'].every(k => L.REASON_TEXT[k]), true)

// ── pacing ────────────────────────────────────────────────
eq('METRO: send gap at 3/hour averages 20 min', L.sendGapMs(cfg, () => 0.5), 20 * 60000)
yes('send gap stays within +/-25%', L.sendGapMs(cfg, () => 0) === 15 * 60000 && L.sendGapMs(cfg, () => 1) === 25 * 60000)
eq('reply-check gap 30..45 s', [L.replyGapMs(() => 0), L.replyGapMs(() => 1)], [30000, 45000])
eq('pause gap 30..120 s', [L.pauseGapMs(cfg, () => 0), L.pauseGapMs(cfg, () => 1)], [30000, 120000])

// ── typing ──────────────────────────────────────────────────────────────────
{
  const msg = 'Thanks for connecting, Mike.\n\nCame across iniBuilds among the FlightSimExpo exhibitors.\n\nNo ask, just putting it on your radar.'
  const rebuild = plan => plan.map(st => st.k === 'p' ? '\n' : st.s).join('')
  const rnd = (() => { let a = 42; return () => { a = (a * 1664525 + 1013904223) % 4294967296; return a / 4294967296 } })()
  const plan = L.typingPlan(msg, 100, rnd)
  eq('the plan spells the message exactly, paragraphs included', rebuild(plan), msg)
  yes('one character per step', plan.filter(s => s.k === 't').every(s => Array.from(s.s).length === 1))
  const ms = L.typingMs(plan)
  yes('a short message takes about 10 to 60 seconds', ms > 10000 && ms < 60000)
  yes('every pause is positive', plan.every(s => s.wait > 0))
  eq('speed 0 pastes each line at once, no pauses', [L.typingPlan('a b\nc', 0).map(s => s.k + (s.s || '')), L.typingMs(L.typingPlan('a b\nc', 0))], [['ta b', 'p', 'tc'], 0])
  eq('emoji and accents stay whole', rebuild(L.typingPlan('Hi \u00e9\u{1F600}!', 100, rnd)), 'Hi \u00e9\u{1F600}!')
  eq('windows line ends are one paragraph break', rebuild(L.typingPlan('a\r\nb', 100, rnd)), 'a\nb')
  yes('a long message is capped at 90 s', L.typingMs(L.typingPlan('word '.repeat(600), 40, rnd)) <= L.TYPE_MAX_MS + 600)
  yes('faster speed is shorter', L.typingMs(L.typingPlan(msg, 160, () => 0.5)) < L.typingMs(L.typingPlan(msg, 60, () => 0.5)))
  eq('config default', L.sanitizeConfig({}).typeWpm, 100)
  eq('config 0 means paste', L.sanitizeConfig({ typeWpm: 0 }).typeWpm, 0)
  eq('config is clamped', [L.sanitizeConfig({ typeWpm: 5 }).typeWpm, L.sanitizeConfig({ typeWpm: 900 }).typeWpm], [40, 160])
}

// ── validation ──────────────────────────────────────────────────────────────
const good = (i, extra) => ({ id: 'a' + i, url: `https://www.linkedin.com/in/person-${i}/`, name: 'P' + i, company: 'Co', text: 'Hi there, a real message.', ...extra })
let v = L.validateItems([good(1), good(2)], 'send', cfg)
eq('two good items pass', [v.items.length, v.rejected.length], [2, 0])
eq('items start PENDING', v.items[0].status, 'PENDING')
v = L.validateItems([good(1, { url: 'https://www.linkedin.com/company/x' })], 'send', cfg)
eq('non-profile URL rejected', v.rejected[0].reason, 'not-a-profile-url')
v = L.validateItems([good(1, { url: 'http://evil.example/in/x' })], 'send', cfg)
eq('wrong host rejected', v.rejected[0].reason, 'not-a-profile-url')
v = L.validateItems([good(1, { url: 'https://www.linkedin.com.evil.example/in/x' })], 'send', cfg)
eq('look-alike host rejected', v.rejected[0].reason, 'not-a-profile-url')
v = L.validateItems([good(1), good(1, { id: 'zz', url: 'https://linkedin.com/in/PERSON-1?x=1' })], 'send', cfg)
eq('same profile twice is deduplicated (case, host, query)', [v.items.length, v.rejected[0].reason], [1, 'duplicate-profile'])
v = L.validateItems([good(1, { text: 'Hi <field_First Name>,' })], 'send', cfg)
eq('merge leftover rejected', v.rejected[0].reason, 'unfilled-placeholder')
v = L.validateItems([good(1, { text: 'Hi {{name}}' })], 'send', cfg)
eq('mustache leftover rejected', v.rejected[0].reason, 'unfilled-placeholder')
v = L.validateItems([good(1, { text: 'TBC wording' })], 'send', cfg)
eq('TBC rejected', v.rejected[0].reason, 'unfilled-placeholder')
v = L.validateItems([good(1, { text: '   ' })], 'send', cfg)
eq('empty message rejected', v.rejected[0].reason, 'empty-message')
v = L.validateItems([good(1, { text: 'x'.repeat(2000) })], 'send', cfg)
eq('overlong message rejected', v.rejected[0].reason, 'message-too-long')
v = L.validateItems([good(1, { id: '' })], 'send', cfg)
eq('missing id rejected', v.rejected[0].reason, 'missing-id')
v = L.validateItems(Array.from({ length: 30 }, (_, i) => good(i)), 'send', cfg)
eq('send batch is capped at 25', [v.items.length, v.rejected.length, v.rejected[0].reason], [25, 5, 'over-batch-limit'])
v = L.validateItems(Array.from({ length: 70 }, (_, i) => good(i, { text: '', name: 'Pat Lee' })), 'replies', cfg)
eq('reply batch is capped at 60 and needs no text', [v.items.length, v.rejected.length], [60, 10])
v = L.validateItems(Array.from({ length: 3 }, (_, i) => good(i, { text: '' })), 'dry', cfg)
eq('dry run needs no text either', v.items.length, 3)
eq('send mode never carries text into replies mode', L.validateItems([good(1, { name: 'Pat Lee' })], 'replies', cfg).items[0].text, '')
eq('not an array', L.validateItems('nope', 'send', cfg).items.length, 0)
eq('profileKey', L.profileKey('https://www.linkedin.com/in/Fabio-Sotgiu-123/?miniProfile=1'), 'fabio-sotgiu-123')

// ── company matching ────────────────────────────────────────────────────────
eq('exact', L.companyMatches('Cube Controls', 'Cube Controls'), true)
eq('suffix and case', L.companyMatches('Cube Controls S.r.l.', 'cube controls'), true)
eq('GmbH', L.companyMatches('Fanatec', 'Fanatec GmbH'), true)
eq('tag in brackets', L.companyMatches('Orbx (FSNews)', 'Orbx'), true)
eq('contained name', L.companyMatches('Volanta', 'Volanta (Orbx)'), true)
eq('different company', L.companyMatches('Cube Controls', 'Logitech G'), false)
eq('unknown found is null, not false', L.companyMatches('Cube Controls', ''), null)
eq('unknown expected is null', L.companyMatches('', 'Anything'), null)

// ── send decision ───────────────────────────────────────────────────────────
const prof = (o) => ({ hasMessageButton: true, topCardFound: true, degree: '1st', currentCompany: 'Cube Controls', headline: 'Co-founder at Cube Controls', ...o })
const empty = { readable: true, messages: [] }
eq('clean thread, matching employer: OK', L.decideSend(prof(), empty, 'Cube Controls').status, 'OK')
eq('no Message button', L.decideSend(prof({ hasMessageButton: false }), empty, 'Cube Controls').status, 'NO_MESSAGE_BUTTON')
eq('null profile', L.decideSend(null, empty, 'X').status, 'NO_MESSAGE_BUTTON')
eq('2nd-degree with a Message button is NOT sent to (real case: Massimo Cubeddu showed Connect + Message)', L.decideSend(prof({ degree: '2nd' }), empty, 'Cube Controls').status, 'NOT_CONNECTED')
eq('3rd degree not sent to', L.decideSend(prof({ degree: '3rd' }), empty, 'Cube Controls').status, 'NOT_CONNECTED')
eq('degree unreadable -> REVIEW, not send', L.decideSend(prof({ degree: '' }), empty, 'Cube Controls').status, 'REVIEW')
eq('header not found -> REVIEW and technical', [L.decideSend(prof({ topCardFound: false, hasMessageButton: false }), empty, 'X').status, L.decideSend(prof({ topCardFound: false, hasMessageButton: false }), empty, 'X').technical], ['REVIEW', true])
eq('unreadable thread never sends', L.decideSend(prof(), { readable: false, messages: [] }, 'Cube Controls').status, 'REVIEW')
eq('missing thread never sends', L.decideSend(prof(), null, 'Cube Controls').status, 'REVIEW')
eq('ANY earlier message from me holds', L.decideSend(prof(), { readable: true, messages: [{ from: 'me', text: 'hi' }] }, 'Cube Controls').status, 'HOLD_THREAD')
eq('ANY earlier message from them holds', L.decideSend(prof(), { readable: true, messages: [{ from: 'them', text: 'hi' }] }, 'Cube Controls').status, 'HOLD_THREAD')
eq('hold wins over a company mismatch', L.decideSend(prof({ currentCompany: 'Other' }), { readable: true, messages: [{ from: 'them', text: 'hi' }] }, 'Cube Controls').status, 'HOLD_THREAD')
eq('left the company', L.decideSend(prof({ currentCompany: 'Logitech G', headline: 'Engineer at Logitech G' }), empty, 'Cube Controls').status, 'LEFT_COMPANY')
eq('no employer shown and headline silent is REVIEW, not left', L.decideSend(prof({ currentCompany: '', headline: 'Growth & Marketing Leader' }), empty, 'Orbx').status, 'REVIEW')
eq('no employer shown is not a technical failure', L.decideSend(prof({ currentCompany: '', headline: 'Growth & Marketing Leader' }), empty, 'Orbx').technical, undefined)
eq('headline naming the company still counts with no chip', L.decideSend(prof({ currentCompany: '', headline: 'Head of Sales at Orbx' }), empty, 'Orbx').status, 'OK')
eq('employer unreadable -> REVIEW, not send', L.decideSend(prof({ currentCompany: '', headline: '' }), empty, 'Cube Controls').status, 'REVIEW')
eq('headline can confirm when the company badge is missing', L.decideSend(prof({ currentCompany: '', headline: 'CTO at Cube Controls' }), empty, 'Cube Controls').status, 'OK')
eq('no expected company -> OK but flagged unchecked', /not checked/.test(L.decideSend(prof(), empty, '').detail), true)

// ── reply classifier ────────────────────────────────────────────────────────
const msgs = (...a) => ({ readable: true, messages: a.map(([from, text]) => ({ from, text, time: '' })) })
eq('no Message button', L.classifyReply(prof({ hasMessageButton: false }), empty).status, 'NOT_CONNECTED')
eq('unreadable', L.classifyReply(prof(), { readable: false, messages: [] }).status, 'UNREADABLE')
eq('reply check on a 2nd-degree profile is NOT_CONNECTED', L.classifyReply(prof({ degree: '2nd' }), empty).status, 'NOT_CONNECTED')
eq('reply check, header not found', L.classifyReply(prof({ topCardFound: false }), empty).status, 'UNREADABLE')
eq('empty thread', L.classifyReply(prof(), empty).status, 'NO_THREAD')
eq('we wrote, no answer', L.classifyReply(prof(), msgs(['me', 'a'])).status, 'NO_REPLY')
eq('two of ours, no answer', L.classifyReply(prof(), msgs(['me', 'a'], ['me', 'b'])).status, 'NO_REPLY')
let rc = L.classifyReply(prof(), msgs(['me', 'a'], ['them', 'thanks, tell me more']))
eq('they answered', [rc.status, rc.reply], ['REPLIED', 'thanks, tell me more'])
rc = L.classifyReply(prof(), msgs(['me', 'a'], ['them', 'ok'], ['me', 'b']))
eq('answered earlier but not to the latest', rc.status, 'NO_REPLY')
rc = L.classifyReply(prof(), msgs(['me', 'a'], ['them', 'ok'], ['me', 'b'], ['them', 'now yes']))
eq('latest answered', [rc.status, rc.reply], ['REPLIED', 'now yes'])
rc = L.classifyReply(prof(), msgs(['them', 'hello from them']))
eq('they wrote first', [rc.status, rc.reply], ['THEY_WROTE', 'hello from them'])


// ── reply check from the Messages page ──────────────────────────────────────
{
  const mk = arr => ({ readable: true, messages: arr.map(([from, text]) => ({ from, text })) })
  eq('inbox: nobody by that name', L.classifyInbox(0, null).status, 'NO_THREAD')
  eq('inbox: two matches are never guessed', L.classifyInbox(2, mk([['them', 'x']])).status, 'AMBIGUOUS')
  eq('inbox: unreadable thread', L.classifyInbox(1, { readable: false, messages: [] }).status, 'UNREADABLE')
  eq('inbox: they replied after me', L.classifyInbox(1, mk([['me', 'hi'], ['them', 'thanks']])).status, 'REPLIED')
  eq('inbox: no reply yet', L.classifyInbox(1, mk([['me', 'hi']])).status, 'NO_REPLY')
  eq('inbox: they wrote first, I never did', L.classifyInbox(1, mk([['them', 'hello']])).status, 'THEY_WROTE')
  eq('inbox: empty readable thread', L.classifyInbox(1, mk([])).status, 'NO_THREAD')
  const v2 = L.validateItems([{ id: 'a', url: 'https://www.linkedin.com/in/x/', name: 'Cher' }], 'replies')
  eq('reply check needs a first and last name to search by', v2.rejected[0].reason, 'name-incomplete')
  const v3 = L.validateItems([{ id: 'a', url: '', name: 'Ann Lee', company: 'X' }, { id: 'b', url: 'https://www.linkedin.com/company/x/', name: 'Bo Ng' }, { id: 'c', name: 'Matt Matt' }], 'replies')
  eq('reply check needs no profile URL', v3.items.map(i => i.id), ['a', 'b'])
  eq('a repeated first name is incomplete', v3.rejected.map(r => r.reason), ['name-incomplete'])
  eq('sending still needs a profile URL', L.validateItems([{ id: 'a', url: '', name: 'Ann Lee', text: 'hi' }], 'send').rejected[0].reason, 'not-a-profile-url')
}

// ── confirming a sent message in the thread ────────────────────────────────
// The thread shows paragraphs as text with or without spaces between them (a message sent
// with its line breaks lost read "Cem.Saw ... Expo.If ..."), so the comparison ignores
// all spaces and line breaks.
const typed = 'Thanks for connecting, Cem.\n\nSaw Cube Controls at SimRacing Expo.\n\nIf you ever want to see how teams handle the HID layer across Windows'
eq('same text, paragraphs kept', L.sameStart(typed, 'Thanks for connecting, Cem. Saw Cube Controls at SimRacing Expo. If you ever want to see how teams handle the HID layer across Windows, macOS'), true)
eq('same text, paragraphs glued by LinkedIn', L.sameStart(typed, 'Thanks for connecting, Cem.Saw Cube Controls at SimRacing Expo.If you ever want to see how teams handle the HID layer across Windows, macOS'), true)
eq('a different message does not match', L.sameStart(typed, 'Thanks for connecting, Ann. We build things'), false)
eq('an empty message never matches', L.sameStart('', 'anything'), false)
eq('a longer thread text still matches by its start', L.sameStart('Hi Mike', 'Hi Mike, nice to connect. Second paragraph'), true)

console.log(`\n${pass} passed, ${fail} failed`)
process.exit(fail ? 1 : 0)
