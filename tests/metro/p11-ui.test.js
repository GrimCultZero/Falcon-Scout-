// Metro P11 Part A: "They replied" / "I answered by hand" and "Exclude from sending" on the lead panel and the Review chains card.
// Pure helpers (frontend/src/metro/lib/p11.js) + the wiring. Run: node tests/metro/p11-ui.test.js
const assert = require('node:assert')
const fs = require('node:fs')
const path = require('node:path')
const { pathToFileURL } = require('node:url')

const ROOT = path.resolve(__dirname, '..', '..')
const src = (p) => fs.readFileSync(path.join(ROOT, 'frontend/src/metro', p), 'utf8')

;(async () => {
  const p11 = await import(pathToFileURL(path.join(ROOT, 'frontend/src/metro/lib/p11.js')).href)
  const p9 = await import(pathToFileURL(path.join(ROOT, 'frontend/src/metro/lib/p9.js')).href)
  const cv = await import(pathToFileURL(path.join(ROOT, 'frontend/src/metro/lib/chainView.js')).href)

  // the form's body: a channel, a date not in the future; the text is optional
  assert.deepStrictEqual(p11.markBody({ kind: 'replied', channel: 'linkedin', at: '2026-12-18', text: '  Thanks for connecting  ' }, '2026-12-18'),
    { kind: 'replied', channel: 'linkedin', at: '2026-12-18', text: 'Thanks for connecting' })
  assert.strictEqual(p11.markBody({ kind: 'replied', channel: 'fax', at: '2026-12-18' }, '2026-12-18'), null)
  assert.strictEqual(p11.markBody({ kind: 'replied', channel: 'email', at: '2026-12-19' }, '2026-12-18'), null, 'a future date is refused')
  assert.strictEqual(p11.markBody({ kind: 'answered', channel: 'email', at: '' }, '2026-12-18').at, '2026-12-18', 'no date = today')
  assert.strictEqual(p11.markBody({ kind: 'other', channel: 'email' }), null)
  // Exclude: a reason is required, one of the five
  assert.deepStrictEqual(p11.EXCLUDE_REASONS, ['replied', 'asked not to', 'client', 'not a fit', 'other'])
  assert.strictEqual(p11.excludeBody({ reason: '' }), null)
  assert.deepStrictEqual(p11.excludeBody({ reason: 'client', note: ' an IT Force client ' }), { reason: 'client', note: 'an IT Force client' })
  // the lines
  assert.strictEqual(p11.handLine({ kind: 'replied', channel: 'linkedin', at: '2026-12-17T12:00:00' }), 'Replied (by hand) · LinkedIn · 17 Dec')
  assert.strictEqual(p11.handLine({ kind: 'answered', channel: 'email', at: '2026-12-02T12:00:00' }), 'You answered by hand · email · 2 Dec')
  assert.strictEqual(p11.excludedLine({ reason: 'replied', note: 'wrote first after connecting, 18 Dec', at: '2026-12-18T12:00:00' }),
    'Excluded from sending: replied (wrote first after connecting, 18 Dec) · since 18 Dec')
  assert.match(p11.markNotice({ kind: 'replied', stopped: { leads: [1, 2], touches_cancelled: 6 }, card_made: true }),
    /every channel stopped for the whole company \(6 unsent messages cancelled\); a CRM card made/)
  assert.match(p11.excludeNotice({ leads: [1, 9], touches_cancelled: 1 }), /2 rows of this person, in every campaign\); 1 unsent message cancelled/)
  assert.match(p11.todayIso(new Date(2026, 11, 8)), /^2026-12-08$/)

  // a lead stopped by hand is neither rewritten nor approved
  const lead = { id: 7, status: 'new', account_role: 'primary' }
  assert.strictEqual(p9.canRewrite(lead, { status: { state: 'replied' } }), false)
  assert.strictEqual(p9.canRewrite(lead, { status: { state: 'excluded' } }), false)
  assert.ok(cv.CHAIN_COLORS.replied && cv.CHAIN_COLORS.excluded, 'the Chain cell has colours for the two new states')
  assert.ok(!/#(?:e|f)[0-4][0-4]{4}\b|\bred\b/i.test(cv.CHAIN_COLORS.replied + cv.CHAIN_COLORS.excluded), 'no red')

  // wiring: the one component on the panel and on the card; its keys never reach the card's A / E / R
  const hm = src('components/HandMark.jsx')
  for (const s of ['/hand`', '/hand/undo`', '/exclude`', '/include`', 'They replied', 'I answered by hand', 'Exclude from sending', 'Include again', 'Undo',
    'onKeyDown={stopKeys}']) assert.ok(hm.includes(s), `HandMark has ${s}`)
  assert.ok(src('components/LeadPanel.jsx').includes('<HandMark leadId={lead.id} hand={d.hand}'), 'the lead panel shows it')
  const rc = src('components/ReviewChains.jsx')
  assert.ok(rc.includes('<HandMark compact leadId={sel} hand={lead.hand}') && rc.includes("['sending', 'stopped', 'replied', 'excluded']"),
    'the Review chains card shows it, and no Approve for a lead stopped by hand')
  console.log('p11-ui: all passed')
})().catch((e) => { console.error(e); process.exit(1) })
