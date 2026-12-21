// Metro P12 (METRO_TASK.md, 21 Dec 2026), the screens, under node.
//   Part A  "Enrich all (N)" is a visible button next to "Enrich next 20 / 50" with a time estimate and a confirm above 50; ONE
//           visible "Fix missing websites (N)" replaces "Retry website scan" and "Retry domain", with one plain line under it.
//   Part D  the Shortlist row: Hunter's credits inside its label (no line under it); station rows never break a label.
//   Part C  the Restart dialog's error text wraps inside the dialog (portal to body; Metro and Falcon Scout).
// Run: node tests/metro/p12-ui.test.js
const fs = require('fs')
const path = require('path')
const { pathToFileURL } = require('url')
const ROOT = path.join(__dirname, '..', '..')
const SRC = path.join(ROOT, 'frontend', 'src')
let bad = 0
const assert = (ok, msg) => { if (!ok) bad++; console.log(`${ok ? 'PASS' : 'FAIL'}  ${msg}`) }
const read = (p) => fs.readFileSync(path.join(SRC, p), 'utf8');

(async () => {
  const P = await import(pathToFileURL(path.join(SRC, 'metro', 'lib', 'p12.js')).href)
  // ── A 1 ──
  assert(P.durationText(30) === 'under a minute' && P.durationText(40 * 60) === 'about 40 min', 'short estimates')
  assert(P.durationText(2 * 3600 + 7 * 60) === 'about 2 h 10 min' && P.durationText(3 * 3600 + 2 * 60) === 'about 3 h', `long estimates (${P.durationText(2 * 3600 + 7 * 60)})`)
  assert(P.enrichAllButton({ companies: 50 }, { seconds: 100 }) === null, '50 or fewer left: no Enrich all ("Enrich the N left" already is all)')
  const b = P.enrichAllButton({ companies: 330 }, { seconds: 330 * 25, measured: false })
  assert(b && b.label === 'Enrich all (330)' && b.kind === 'primary' && b.est === 'about 2 h 20 min' && b.confirm, `Enrich all (330) · about 2 h 20 min, primary, asks first (${b && b.est})`)
  assert(/stopped from the strip/.test(b.title) && /usage limit it pauses/.test(b.title), 'its tooltip says it can be stopped and pauses at the limit')
  assert(/Enrich all 330 companies/.test(P.enrichAllConfirm(330, 'about 2 h')) && /about 2 h/.test(P.enrichAllConfirm(330, 'about 2 h')), 'the confirm names the count and the estimate')
  const tab = read('metro/components/LeadsTab.jsx')
  assert(!/<MoreMenu testid="enrich-more">/.test(tab), 'nothing on the Enrich card is hidden under More')
  const row = tab.slice(tab.indexOf("cur === 'enrich'"), tab.indexOf("cur === 'chains'"))
  assert(/enrichBtns\.map[\s\S]*data-testid="enrich-all"[\s\S]*data-testid="fix-sites"/.test(row), 'Enrich next 20 / 50, then Enrich all, then Fix missing websites, in one row')
  assert(/n > 50 && !confirmAll/.test(tab) && /enrichNext\(n\)/.test(tab), 'Enrich all asks above 50, then runs the whole pool through enrich-next')
  assert(/mt-btn-aside/.test(row) && /\.mt-btn-aside/.test(read('metro/metro.css')), 'the estimate sits inside the button, on the same line')
  // ── A 3 ──
  assert(P.fixSitesButton({ companies: 167 }).label === 'Fix missing websites (167)' && !P.fixSitesButton({ companies: 167 }).disabled, 'Fix missing websites (N)')
  assert(P.fixSitesButton({ companies: 0 }).disabled && P.fixSitesButton({ companies: 5, running: true }).disabled, 'greyed at 0 or while a run is going')
  assert(P.fixSitesButton({ companies: 5 }, 3).label === 'Fix missing websites (3 ticked)', 'ticked rows')
  assert(P.missingLine({ no_website: 122, did_not_answer: 45, browser_queued: 44 }) === '122 companies have no website, 45 sites did not answer (44 waiting for the browser)', 'the plain line, as the task words it')
  assert(P.missingLine({ no_website: 1, did_not_answer: 0 }) === '1 company has no website', 'singular')
  assert(!/Retry website scan \(/.test(tab) && !/Retry domain \(/.test(tab) && !/data-testid="retry-scan"/.test(tab), 'the two old buttons are gone')
  assert(/\/fix-sites/.test(tab) && /\/missing-sites/.test(tab) && /data-testid="missing-sites"/.test(tab), 'one button, one route, one line')
  assert(/finder again/.test(P.FIX_SITES_TIP) && /did not answer/.test(P.FIX_SITES_TIP) && /browser reading/.test(P.FIX_SITES_TIP), 'its tooltip says both halves')

  // ── Part C: the Restart dialog's error text stays inside the dialog (both headers use this one component) ──
  const rb = fs.readFileSync(path.join(SRC, 'components', 'RestartButton.jsx'), 'utf8')
  assert(/import \{ createPortal \} from 'react-dom'/.test(rb) && /inBody\(\s*<div data-testid="restart-confirm"/.test(rb) && /inBody\(\s*<div data-testid="restart-overlay"/.test(rb),
    'the dialog and the overlay are drawn in document.body: they never inherit the header\'s nowrap')
  assert(/whiteSpace: 'normal', overflowWrap: 'anywhere'/.test(rb) && /boxSizing: 'border-box'/.test(rb) && /maxHeight: '85vh', overflowY: 'auto'/.test(rb), 'the box wraps every line and scrolls when tall')
  const err = rb.slice(rb.indexOf('data-testid="restart-error"'), rb.lastIndexOf('Could not restart:'))
  assert(/whiteSpace: 'pre-wrap'/.test(err) && /overflowWrap: 'anywhere'/.test(err) && /maxHeight: '30vh'/.test(err), 'the error line wraps (a long path or JSON breaks anywhere) and a very long one scrolls')
  assert(/<RestartButton tone="metro" \/>/.test(read('metro/MetroApp.jsx')) && /metro: '#F2711C'/.test(rb), 'on Metro the error is deep orange, never red')
  assert(/<RestartButton \/>/.test(read('App.jsx')), 'Falcon Scout\'s header keeps its own look')

  // ── Part D: the Shortlist station's buttons line up ──
  const A = await import(pathToFileURL(path.join(SRC, 'metro', 'lib', 'p4a.js')).href)
  const hb = A.hunterButton({ key: true, companies: 66, people: 70, max_credits: 66, account: { ok: true, credits_left: 23 } })
  assert(hb.label === 'Find work emails (Hunter) · 66 companies · 23 credits left' && hb.sub === '', `the credits are inside the label, as the task words it ("${hb.label}")`)
  assert(/66 companies · 70 people · up to 23 credits/.test(hb.title), 'what it may spend is in its tooltip')
  const ep = read('metro/components/EnrichPanel.jsx')
  assert(!/hunter-credits/.test(ep) && !/flexDirection: 'column'/.test(ep.slice(ep.indexOf('Enrichment and shortlist') - 300, ep.indexOf('</MoreMenu>'))),
    'no line under the Hunter button, no column wrapper in the row')
  assert(/className="mt-btnrow"[\s\S]{0,200}Enrichment and shortlist/.test(ep), 'the Shortlist row is a button row')
  const css = read('metro/metro.css')
  assert(/\.mt-btnrow > \.mt-btn, \.mt-btnrow > span > \.mt-btn \{ white-space: nowrap; \}/.test(css) && /\.mt-btnrow \{ align-items: center; \}/.test(css),
    'a label never breaks inside its button (the row wraps whole buttons), one height, one baseline')
  const lt = read('metro/components/LeadsTab.jsx')
  assert((lt.match(/className="mt-btnrow"/g) || []).length >= 3, 'the Enrich, Write chains and Send rows use it too')
  assert(/className="mt-btn mt-btn--ghost mt-btn--small"/.test(read('metro/components/ui.jsx')), 'More is a small button of the same size')

  console.log(bad ? `\n${bad} FAILED` : '\nALL PASSED')
  process.exit(bad ? 1 : 0)
})()
