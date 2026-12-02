// Metro P4d (1 Dec 2026), the front-end rules that can be checked without a browser:
//   E1  the metro-line stations: no rectangle on hover, click or focus; keyboard focus is shown by a thicker station ring;
//   E2  the model's angle remark is an amber NOTE on the "Whole chain" strip, never part of "Do not send as is";
//   B   the agency Email 3 is labelled by what it is (second case / short follow-up), not "Tip for their clients".
// Run: node tests/metro/p4d-ui.test.js
const fs = require('fs')
const path = require('path')
const { pathToFileURL } = require('url')
const ROOT = path.join(__dirname, '..', '..')
const M = path.join(ROOT, 'frontend', 'src', 'metro')
let bad = 0
const assert = (ok, msg) => { if (!ok) bad++; console.log(`${ok ? 'PASS' : 'FAIL'}  ${msg}`) }
const read = (...p) => fs.readFileSync(path.join(M, ...p), 'utf8')
const imp = (...p) => import(pathToFileURL(path.join(M, ...p)).href)

;(async () => {
  const cv = await imp('lib', 'chainView.js')
  const css = read('metro.css')

  // ── E1: the station frame ──
  const block = css.slice(css.indexOf('P4d (METRO_PLAN 30)'))
  assert(/\.mt-station:focus-visible[^{]*\{[^}]*outline:\s*none !important/.test(block) && /\.mt-station:hover[^{]*,/.test(block) && /box-shadow:\s*none !important/.test(block),
    'stations: no outline box and no hover ring on hover, click or focus (overrides the general Metro button rules)')
  assert(/\.mt-station:focus-visible \.mt-station-dot \{[^}]*border-width:\s*7px/.test(block) && /\.mt-station\.is-current:focus-visible \.mt-station-dot \{[^}]*border-width:\s*9px/.test(block),
    'keyboard focus stays visible: the station ring thickens (current station too)')
  const line = read('components', 'MetroLine.jsx')
  assert(/<button/.test(line) || /role="button"/.test(line) || /tabIndex/.test(line), 'the stations stay focusable (Tab still works)')

  // ── E2: the angle note ──
  assert(cv.chainNotesText({ chain_notes: [{ rule: 'angle', text: 'the model says a fact may contradict the angle: x' }] }).includes('contradict the angle'),
    'chainNotesText reads the chain notes')
  assert(cv.chainNotesText({}) === '' && cv.chainNotesText(null) === '', 'no notes = no strip')
  const rc = read('components', 'ReviewChains.jsx')
  const lp = read('components', 'LeadPanel.jsx')
  assert(rc.includes('className="mt-note" data-testid="review-chain-notes"') && rc.includes('does not block Approve'),
    'Review chains: the note shows on the Whole chain strip, amber, and says it does not block')
  assert(lp.includes('data-testid="chain-notes"'), 'the lead panel shows the same note')
  assert(/\.mt-note \{[^}]*#e0a800/.test(css) && !/\.mt-note \{[^}]*F2711C/i.test(css), 'the note is amber, never the orange of a flag')
  const failingLine = rc.split('\n').find((l) => l.includes('const failing'))
  assert(failingLine && !failingLine.includes('chain_notes'), 'a note never makes the chain "failing" (Send anyway is not asked for it)')

  // ── B: the agency Email 3 label ──
  assert(cv.jobLabel({ job: 'value', variant: 'case2' }) === 'E3 · second case, short close (new thread)', 'agency Email 3 with a second case: "second case" (P6: E3)')
  assert(cv.jobLabel({ job: 'value4', variant: 'fact' }).startsWith('E3 · short close'), 'agency Email 3 with no second case: "short close" (P6: E3)')
  assert(cv.jobLabel({ job: 'value' }) === 'E3 · short close (new thread)', 'P6: E3 is the short close')
  assert(cv.touchHead({ step: 3, channel: 'email', day: 14, job: 'value', variant: 'case2' }).endsWith('E3 · second case, short close (new thread)'), 'the panel heading uses it')

  console.log(bad ? `\n${bad} FAILED` : '\nall passed')
  process.exit(bad ? 1 : 0)
})()
