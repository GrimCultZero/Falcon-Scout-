// Metro P4b (30 Nov 2026), the front-end rules that can be checked without a browser:
//   Part A  the lead panel's Chain tab groups a LinkedIn-first plan into "LinkedIn first" and "Email, only if no reply on LinkedIn",
//           each message with its working day and date; the track line says what the waves are; an old mixed wave says why it
//           keeps its shape; L2 / L3 are counted in words (90 / 50), the built intro in characters;
//   Part D  "N sites did not answer - Retry" + "Retry website scan (N)" on the Enrich card; the row says "site did not answer";
//           the Fit cell shows "not scored: no website data" instead of a blank or 0; the "site did not answer" filter.
// Run: node tests/metro/p4b-ui.test.js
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
  const p = await imp('lib', 'p4b.js')

  // ── Part A: two waves with dates ──
  const touches = [
    { step: 1, job: 'intro', channel: 'linkedin', wave: 'linkedin', wd: 0, date: '2026-11-30' },
    { step: 2, job: 'li_hook', channel: 'linkedin', wave: 'linkedin', wd: 4, date: '2026-12-04' },
    { step: 3, job: 'li_close', channel: 'linkedin', wave: 'linkedin', wd: 9, date: '2026-12-11' },
    { step: 4, job: 'hook', channel: 'email', wave: 'email', wd: 12, date: '2026-12-16', only_if_no_reply: true },
    { step: 5, job: 'approach', channel: 'email', wave: 'email', wd: 16, date: '2026-12-22', only_if_no_reply: true },
  ]
  const g = cv.waveGroups(touches)
  assert(g.length === 2 && g[0].heading === 'LinkedIn first' && g[1].heading === 'Email, only if no reply on LinkedIn',
    `two waves, in send order, with Oleh's headings (${g.map((x) => x.heading).join(' / ')})`)
  assert(g[0].touches.length === 3 && g[1].touches.length === 2, 'L1-L3 in the first, the emails in the second')
  assert(g[0].range === 'Mon 30 Nov to Fri 11 Dec' && g[1].range === 'Wed 16 Dec to Tue 22 Dec', `each wave shows its dates (${g[0].range}; ${g[1].range})`)
  assert(cv.waveGroups([{ step: 1, job: 'hook', channel: 'email' }])[0].heading === null, 'an email-only wave has no wave heading')
  assert(cv.touchHead(touches[1]) === 'Step 2 · LinkedIn · working day 4 · Fri 4 Dec · L2 · observation and offer (LinkedIn)', `the message head (${cv.touchHead(touches[1])})`)
  assert(cv.shortDate('2026-12-16') === 'Wed 16 Dec' && cv.shortDate('') === '', 'dates read "Wed 16 Dec"')
  assert(cv.trackText('linkedin_first', { plan: { shape: 'linkedin_first', email_part: true } }) === 'LinkedIn first (3 messages), then 3 emails only if no reply',
    'the track line: LinkedIn first, then email only if no reply')
  assert(/no email wave yet/.test(cv.trackText('linkedin_first', { plan: { shape: 'linkedin_first', email_part: false } })), 'no email: says there is no email wave yet')
  assert(/earlier mixed shape/.test(cv.trackText('linkedin_first', { plan: { version: 2 } })), 'an old mixed wave is named as such')
  const long = Array(95).fill('word').join(' ')
  assert(cv.sizeNote('linkedin', long, 'li_hook').over && cv.sizeNote('linkedin', long, 'li_hook').unit === 'words', 'L2 is counted in words (90 at most)')
  assert(!cv.sizeNote('linkedin', Array(45).fill('w').join(' '), 'li_close').over && cv.sizeNote('linkedin', Array(55).fill('w').join(' '), 'li_close').over, 'L3: 50 words at most')
  assert(cv.sizeNote('linkedin', 'x'.repeat(301), 'intro').unit === 'characters' && cv.sizeNote('linkedin', 'x'.repeat(301), 'intro').over, 'the built intro keeps its 300 characters')
  const panel = read('components', 'LeadPanel.jsx')
  assert(/waveGroups\(chain\?\.touches/.test(panel) && /data-testid="wave-heading"/.test(panel) && /if L1 goes today/.test(panel), 'the panel draws the waves with their dates')
  assert(/chain-shape-note/.test(panel) && /sizeNote\(t\.channel, body, t\.job\)/.test(panel), 'the panel shows why an old wave keeps its shape, and counts L2 / L3 in words')

  // ── Part D: failed website scans ──
  assert(p.retryLine({ companies: 5 }) === '5 sites did not answer - Retry', `the Enrich card's line (${p.retryLine({ companies: 5 })})`)
  assert(p.retryLine({ companies: 1, browser_queued: 1 }).startsWith('1 site did not answer - Retry (1 waiting for the browser reading'), 'waiting browser readings are named')
  assert(p.retryLine({ companies: 0 }) === '', 'nothing failed: no line')
  assert(p.fitText({ fit_score: 0 }) === '0' && p.fitText({ fit_score: null, fit_note: 'not scored: no website data' }) === 'not scored: no website data'
    && p.fitText({}) === '-', 'the Fit cell: the score, else the note, never a silent blank')
  const tab = read('components', 'LeadsTab.jsx')
  // P12 A 3: the Retry website scan button became part of ONE "Fix missing websites (N)" (tests/metro/p12-ui.test.js)
  assert(/fixSitesButton\(missing/.test(tab) && /\/fix-sites/.test(tab) && /\/missing-sites/.test(tab), 'the sites that did not answer are re-read by Fix missing websites (N)')
  assert(/data-testid="site-failed"/.test(tab) && /data-testid="fit-note"/.test(tab), 'the row says "site did not answer"; the Fit cell shows the note')
  assert(/<option value="failed">site did not answer<\/option>/.test(tab), 'the Enriched filter has "site did not answer"')
  assert(/gets LinkedIn first/.test(tab), 'the Write chains tooltip says connected leads get LinkedIn first')

  console.log(`\n${bad ? `${bad} FAILED` : 'all passed'}`)
  process.exit(bad ? 1 : 0)
})()
