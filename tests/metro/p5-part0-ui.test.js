// Metro P5 Part 0 (1 Dec 2026), the front-end side of the two small fixes:
//   1  a hook that is not about their clients or work: struck through with "not used: <why>" in the lead panel; the hooks the checks
//      threw away at the hook stage are listed with their reasons ("Thrown away by the checks");
//   2  a second case left out as too far from their clients: the card and the panel say which case and why.
// Run: node tests/metro/p5-part0-ui.test.js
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
  const panel = read('components', 'LeadPanel.jsx')
  const review = read('components', 'ReviewChains.jsx')

  assert(/h\.not_usable &&/.test(panel) && /line-through/.test(panel) && /data-testid="hook-not-usable"/.test(panel),
    'a stored hook that is not about clients or work is struck through with "not used: <why>"')
  assert(/d\.hooks_dropped/.test(panel) && /Thrown away by the checks/.test(panel) && /x\.why/.test(panel),
    'the hooks thrown away at the hook stage are listed with their reasons')

  const t = { job: 'value', variant: 'fact', case2_far: { title: 'Comprehensive promotion of an Irish pub in Switzerland from scratch', why: 'a local business, their clients are brands' } }
  const txt = cv.case2FarText(t)
  assert(txt.includes('Irish pub') && txt.includes('their clients are brands') && txt.startsWith('Second case left out'), `the left-out case and why: "${txt}"`)
  assert(cv.case2FarText({ job: 'value', variant: 'case2' }) === '', 'nothing is said when no case was left out')
  assert(cv.jobLabel(t) === 'E3 · short close on another fact (new thread)', 'Email 3 is labelled as the short follow-up')
  assert(/t\.case2_far &&/.test(panel) && /t\.case2_far &&/.test(review), 'both the lead panel and Review chains show it')

  console.log(bad ? `\n${bad} FAILED` : '\nALL PASSED')
  process.exit(bad ? 1 : 0)
})()
