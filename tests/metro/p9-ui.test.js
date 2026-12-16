// Metro P9 Part A: "Rewrite chain" on the Review chains card (and the R key). Pure helpers + wiring. Run: node tests/metro/p9-ui.test.js
const assert = require('node:assert')
const fs = require('node:fs')
const path = require('node:path')
const { pathToFileURL } = require('node:url')

const ROOT = path.resolve(__dirname, '..', '..')
const src = (p) => fs.readFileSync(path.join(ROOT, 'frontend/src/metro', p), 'utf8')

;(async () => {
  const p9 = await import(pathToFileURL(path.join(ROOT, 'frontend/src/metro/lib/p9.js')).href)
  const p4c = await import(pathToFileURL(path.join(ROOT, 'frontend/src/metro/lib/p4c.js')).href)

  // the button shows only where the panel's Rewrite would write: never for an approved / sending / stopped chain, a held lead
  const lead = { id: 7, status: 'new', account_role: 'primary' }
  const chain = (state, touches = []) => ({ status: { state }, touches })
  assert.strictEqual(p9.canRewrite(lead, chain('written')), true)
  assert.strictEqual(p9.canRewrite(lead, chain('flagged')), true)
  assert.strictEqual(p9.canRewrite(lead, chain('approved')), false)
  assert.strictEqual(p9.canRewrite(lead, chain('sending')), false)
  assert.strictEqual(p9.canRewrite(lead, chain('stopped')), false)
  assert.strictEqual(p9.canRewrite({ ...lead, account_role: 'held' }, chain('written')), false)
  assert.strictEqual(p9.canRewrite({ ...lead, status: 'replied' }, chain('written')), false)
  assert.strictEqual(p9.canRewrite(null, chain('written')), false)

  // a hand-edited draft is replaced by a rewrite: the card asks first
  assert.strictEqual(p9.rewriteLosesEdits(chain('written', [{ status: 'draft', edited: false }])), false)
  assert.strictEqual(p9.rewriteLosesEdits(chain('written', [{ status: 'draft', edited: true }])), true)
  assert.strictEqual(p9.rewriteLosesEdits(null), false)

  // the progress shows on the card of the lead it was started for only
  const pending = { leadId: 7, rid: 'r1', at: 1000 }
  assert.strictEqual(p9.rewritingHere(pending, 7), true)
  assert.strictEqual(p9.rewritingHere(pending, 8), false)
  assert.strictEqual(p9.rewritingHere(null, 7), false)

  // the state, read from GET /metro/progress by the run's id
  assert.strictEqual(p9.rewriteState([], null, 1000), null)
  let st = p9.rewriteState([], pending, 1002)
  assert.strictEqual(st.running, true)
  assert.match(st.text, /one call through \/claude/)
  st = p9.rewriteState([{ id: 'r1', status: 'running', started_at: 1000, elapsed_s: 41.6, step: 'checking' }], pending, 1042)
  assert.strictEqual(st.running, true)
  assert.match(st.text, /\(42s\), checking/)
  st = p9.rewriteState([{ id: 'r1', status: 'done', result: 'Chain written for Bram: passes the checks', failed: 0 }], pending, 1060)
  assert.deepStrictEqual(st, { running: false, text: 'Chain written for Bram: passes the checks', failed: false })
  st = p9.rewriteState([{ id: 'r1', status: 'done', result: '0 written, 1 failed', failed: 1 }], pending, 1060)
  assert.strictEqual(st.failed, true)
  st = p9.rewriteState([{ id: 'r1', status: 'failed', result: 'Failed: the model did not answer' }], pending, 1060)
  assert.strictEqual(st.failed, true)
  st = p9.rewriteState([{ id: 'other', status: 'running', started_at: 0 }], pending, 1700)
  assert.deepStrictEqual([st.running, st.failed], [false, true])
  assert.match(st.text, /did not report back/)

  // the R key
  assert.strictEqual(p4c.reviewKey({ key: 'r' }), 'rewrite')
  assert.strictEqual(p4c.reviewKey({ key: 'R' }), 'rewrite')
  assert.strictEqual(p4c.reviewKey({ key: 'r', target: { tagName: 'TEXTAREA' } }), null)

  // wiring: the card's button next to Approve, the same call as the panel's Rewrite, the progress, the keys line
  const rc = src('components/ReviewChains.jsx')
  assert.match(rc, /data-testid="review-rewrite"/)
  assert.match(rc, /Rewrite chain/)
  assert.match(rc, /\/leads\/\$\{[^}]+\}\/chain`/)
  assert.match(rc, /useProgress\(/)
  assert.match(rc, /data-testid="review-rewriting"/)
  assert.match(rc, /data-testid="review-rewrite-confirm"/)
  assert.match(rc, /R rewrite/)
  assert.match(rc, /canRewrite\(/)
  assert.ok(rc.indexOf('review-rewrite"') > rc.indexOf('review-approve'), 'the button sits after Approve / Send anyway on the card')
  const lp = src('components/LeadPanel.jsx')
  assert.match(lp, /\/leads\/\$\{[^}]+\}\/chain`/, "the panel's Rewrite is the same POST")
  assert.match(src('metro.css'), /\.mt-cards\.is-rewriting/)

  console.log('p9-ui: all pass')
})().catch((e) => { console.error('FAIL', e); process.exit(1) })
