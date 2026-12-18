// Metro P5 Part B: the extension's limit logic under node (no Chrome).
//   1. DevScout's own tests, ported: tests/metro/li-devscout/verify-limits.mjs (caps, hard maxima, ISO weeks, pacing, input checks,
//      "ANY earlier message holds the lead", the employer match, the reply classifier) and verify-tally.mjs (the monthly tally),
//      run against Metro's copies in metro-linkedin/;
//   2. Metro's own rules: 9-18 on weekdays in the account's time zone (withinHours), 3 an hour, the engine pauses a send outside
//      the hours, the bridge reports SENDING before typing and never sends message text back, background.js imports the engine.
// Run: node tests/metro/li-limits.test.js
const fs = require('fs')
const path = require('path')
const { spawnSync } = require('child_process')
const ROOT = path.join(__dirname, '..', '..')
const EXT = path.join(ROOT, 'metro-linkedin')
let bad = 0
const assert = (ok, msg) => { if (!ok) bad++; console.log(`${ok ? 'PASS' : 'FAIL'}  ${msg}`) }

for (const f of ['verify-limits.mjs', 'verify-tally.mjs']) {
  const r = spawnSync(process.execPath, [path.join(__dirname, 'li-devscout', f)], { encoding: 'utf8' })
  const out = (r.stdout || '') + (r.stderr || '')
  const m = out.match(/(\d+) passed, (\d+) failed/)
  assert(r.status === 0 && m && m[2] === '0', `DevScout's ${f} on Metro's copy: ${m ? `${m[1]} passed, ${m[2]} failed` : 'no summary'}`)
  if (r.status !== 0) console.log(out.split('\n').filter((l) => /FAIL/.test(l)).slice(0, 5).join('\n'))
}

const scope = {}
new Function('self', fs.readFileSync(path.join(EXT, 'li-limits.js'), 'utf8'))(scope)
const L = scope.BLLimits
const cfg = L.sanitizeConfig({})
assert(cfg.msgCapDay === 20 && cfg.msgCapWeek === 60 && cfg.msgPerHour === 3 && cfg.hourStart === 9 && cfg.hourEnd === 18, 'Metro defaults: 20 a day, 60 a week, 3 an hour, 9-18')
assert(L.sanitizeConfig({ msgCapDay: 500, msgCapWeek: 500, msgPerHour: 99 }).msgCapDay === 25 && L.sanitizeConfig({ msgCapWeek: 500 }).msgCapWeek === 80 && L.sanitizeConfig({ msgPerHour: 99 }).msgPerHour === 15,
  "DevScout's hard maxima hold (25 / 80 / 15)")
assert(L.withinHours(new Date('2026-12-02T08:00:00Z'), cfg), 'Wednesday 10:00 Kyiv: inside the hours')
assert(!L.withinHours(new Date('2026-12-02T06:30:00Z'), cfg) && !L.withinHours(new Date('2026-12-02T16:00:00Z'), cfg), '08:30 and 18:00 Kyiv: outside')
assert(!L.withinHours(new Date('2026-12-05T10:00:00Z'), cfg) && !L.withinHours(new Date('2026-12-06T10:00:00Z'), cfg), 'Saturday and Sunday: outside')
const ny = L.sanitizeConfig({ tz: 'America/New_York' })
assert(L.withinHours(new Date('2026-12-02T15:00:00Z'), ny) && !L.withinHours(new Date('2026-12-02T08:00:00Z'), ny), "the account's own time zone decides (New York 10:00 in, 03:00 out)")
assert(L.decideSend({ hasMessageButton: true, degree: '1st', topCardFound: true, currentCompany: 'Acme' }, { readable: true, messages: [{ from: 'them', text: 'hi', time: 'Nov 1' }] }, 'Acme', { type: 'new' }).status === 'HOLD_THREAD',
  'a new campaign never sends into a thread with an earlier message')
assert(L.decideSend({ hasMessageButton: true, degree: '2nd', topCardFound: true }, { readable: true, messages: [] }, 'Acme', {}).status === 'NOT_CONNECTED', 'not 1st degree: nothing is sent')
assert(L.decideSend({ hasMessageButton: true, degree: '1st', topCardFound: true, currentCompany: 'Other Inc' }, { readable: true, messages: [] }, 'Acme Marketing', {}).status === 'LEFT_COMPANY',
  'the employer does not match: nothing is sent')
assert(L.decideSend({ hasMessageButton: true, degree: '1st', topCardFound: true }, { readable: false, messages: [] }, 'Acme', {}).status === 'REVIEW', 'an unreadable thread: nothing is sent')

const sender = fs.readFileSync(path.join(EXT, 'li-sender.js'), 'utf8')
const bridge = fs.readFileSync(path.join(EXT, 'li-bridge.js'), 'utf8')
const bg = fs.readFileSync(path.join(EXT, 'background.js'), 'utf8')
const man = JSON.parse(fs.readFileSync(path.join(EXT, 'manifest.json'), 'utf8'))
assert(/run\.mode === 'send' && !BLLimits\.withinHours\(now, cfg\)/.test(sender) && /'outside-hours'/.test(sender), 'the engine pauses a send outside the hours')
assert(/item\.status === 'SENDING'[\s\S]{0,200}UNCONFIRMED/.test(sender), 'the engine: an item left SENDING becomes UNCONFIRMED, never retried')
assert(/status: it\.status, detail: it\.detail/.test(bridge) && !/text: it\.text/.test(bridge), 'the bridge reports statuses back, never the message text')
assert(/campaignType: 'new'/.test(bridge) && /confirm: b\.mode === 'send'/.test(bridge), 'the bridge starts only "new" runs; a send carries the confirm Oleh gave on the page')
assert(/importScripts\('limits\.js', 'parsers\.js', 'li-limits\.js', 'li-tally\.js', 'li-cdp\.js', 'li-sender\.js', 'li-bridge\.js'\)/.test(bg) && /metroLiTick\(\)/.test(bg) && /LIMS_ALARM/.test(bg),
  'background.js imports the engine, asks for launches first, and wakes the engine on its alarm')
assert(man.name === 'Metro LinkedIn' && ['0.3.0', '0.4.0', '0.5.0', '0.5.1'].includes(man.version), 'renamed "Metro LinkedIn", version 0.3.0 (0.4.0 since P6 Part F: the Jobs page and posts)')
console.log(bad ? `\n${bad} FAILED` : '\nALL PASSED')
process.exit(bad ? 1 : 0)
