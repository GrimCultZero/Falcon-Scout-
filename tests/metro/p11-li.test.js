// Metro P11 Part A 3 (18 Dec 2026): the LinkedIn rules the extension applies on the page, under node (no Chrome).
//   * DevScout 9c2d85f: a chat that holds ONLY the steps Metro already sent (L1) never holds the next step (L2);
//   * DevScout item 50, widened for Metro: ANY message from them is a reply, after our steps or before any (they wrote first after
//     connecting: Michael Murphy, Next Level SEM, 18 Dec) - nothing is sent and the reply text goes back to the backend;
//   * a message of ours that is NOT a Metro step (Artem wrote by hand) and no message from them still holds, as before;
//   * the send path (li-sender.js) passes `ours` and `metro` to the gate and carries the reply in the result's fields.
// Run: node tests/metro/p11-li.test.js
const fs = require('fs')
const path = require('path')
const ROOT = path.join(__dirname, '..', '..')
const EXT = path.join(ROOT, 'metro-linkedin')
let bad = 0
const assert = (ok, msg) => { if (!ok) bad++; console.log(`${ok ? 'PASS' : 'FAIL'}  ${msg}`) }

const scope = {}
new Function('self', fs.readFileSync(path.join(EXT, 'li-limits.js'), 'utf8'))(scope)
const L = scope.BLLimits

const L1 = 'Hi Mark,\n\nGlad we are connected. I run IT Force, a Google Ads and SEO agency; for other agencies we work behind the scenes.'
const me = (text, time = 'Dec 10') => ({ from: 'me', text, time })
const them = (text, time = 'Dec 12') => ({ from: 'them', text, time })
const M = { ours: [L1], metro: true }

// own steps
assert(L.onlyOurSteps([me(L1)], [L1]) && L.threadGate('new', false, [me(L1)], Date.now(), M) === null,
  '9c2d85f: a chat with only our sent L1 does not hold L2')
assert(L.onlyOurSteps([me(L1.replace(/\n+/g, ' '))], [L1]), 'the match ignores spaces and line breaks (LinkedIn shows paragraphs without them)')
assert(!L.onlyOurSteps([me('Hey, saw your post about Google Ads.')], [L1]), 'a message of ours that is not a step is not "only our steps"')

// item 50: their answer after our step
let g = L.threadGate('new', false, [me(L1), them('Thanks Artem, maybe next month.')], Date.now(), M)
assert(g && g.status === 'REPLIED' && g.replied && !g.wroteFirst && g.reply === 'Thanks Artem, maybe next month.' && /after our step/.test(g.detail),
  'item 50: their message after our step = REPLIED with their text')

// widened: they wrote first (Michael's case), no Metro step sent at all
g = L.threadGate('new', false, [them('Thanks for connecting, Artem - appreciate it. Looking forward to staying in touch.', 'Dec 18')], Date.now(), { ours: [], metro: true })
assert(g && g.status === 'REPLIED' && g.wroteFirst && /wrote first/.test(g.detail) && g.replyTime === 'Dec 18',
  'P11 A3: they wrote first after connecting, no Metro step = REPLIED (wroteFirst)')
g = L.threadGate('new', false, [them('Hello there'), me('Hi! Nice to meet you.'), them('Likewise')], Date.now(), M)
assert(g && g.status === 'REPLIED' && g.wroteFirst && g.reply === 'Likewise', 'an older chat Metro did not start, with their messages = REPLIED, their newest message')
g = L.threadGate('new', false, [me(L1), me('Quick note from me by hand.'), them('Sure, call me.')], Date.now(), M)
assert(g && g.status === 'REPLIED' && !g.wroteFirst, 'our step, a hand message of ours, then theirs = REPLIED (the chat is a conversation now)')

// still held: our hand message, nothing from them
g = L.threadGate('new', false, [me('Hey, saw your post about Google Ads.')], Date.now(), M)
assert(g && g.status === 'HOLD_THREAD', 'a hand message of ours and nothing from them still holds (read the thread first)')
// without metro (DevScout's own engine semantics are kept for its tests): no wrote-first reply
g = L.threadGate('new', false, [them('Hello')], Date.now(), {})
assert(g && g.status === 'HOLD_THREAD', 'without the metro flag the old hold stays (the DevScout tests keep their meaning)')

// the full decision on the page
const profile = { topCardFound: true, hasMessageButton: true, degree: '1st', experience: { loaded: true, jobs: [{ company: 'Next Level SEM' }] } }
let d = L.decideSend(profile, { readable: true, messages: [them('Thanks for connecting!')] }, 'Next Level SEM', { type: 'new', ours: [], metro: true })
assert(d.status === 'REPLIED' && d.reply === 'Thanks for connecting!', 'decideSend: they wrote first = REPLIED, nothing sent')
d = L.decideSend(profile, { readable: true, messages: [me(L1)] }, 'Next Level SEM', { type: 'new', ours: [L1], metro: true })
assert(d.status === 'OK', 'decideSend: only our L1 in the chat, employer matches = OK (L2 goes)')
assert(L.classifyInbox(1, { readable: true, messages: [them('Thanks for connecting!')] }).status === 'THEY_WROTE',
  'the reply check says THEY_WROTE for a chat Metro never wrote in (the backend stores it as a reply)')

// the sender passes the gate options and returns the reply in the fields
const sender = fs.readFileSync(path.join(EXT, 'li-sender.js'), 'utf8')
assert(sender.includes('thread.messages, Date.now(), { ours: item.ours, metro: item.metro === true })') && sender.includes('approvedThread: item.approvedThread === true, ours: item.ours, metro: item.metro === true })'),
  'li-sender.js passes ours + metro to the gate (dry run and real send)')
assert((sender.match(/reply: limsShort\((g|d)\.reply, 600\)/g) || []).length === 2, 'li-sender.js carries the reply text back in both places')
const man = JSON.parse(fs.readFileSync(path.join(EXT, 'manifest.json'), 'utf8'))
assert(['0.5.0', '0.5.1'].includes(man.version), 'manifest 0.5.0+ (reload the extension)')

console.log(bad ? `\n${bad} FAILED` : '\nall passed')
process.exit(bad ? 1 : 0)
