// Restart button, page side (Task 13.3): the dialog's busy lines, the overlay's reload rule, the token request.
// See frontend/src/lib/restart.js and frontend/src/components/RestartButton.jsx. Backend side: tests/test_restart_button.py.
// Run: node tests/restart-button.test.js
const fs = require('fs')
const path = require('path')
const { pathToFileURL } = require('url')
const ROOT = path.join(__dirname, '..')
const read = (...p) => fs.readFileSync(path.join(ROOT, ...p), 'utf8')
let bad = 0
const assert = (ok, msg) => { if (!ok) bad++; console.log(`${ok ? 'PASS' : 'FAIL'}  ${msg}`) }

;(async () => {
  const R = await import(pathToFileURL(path.join(ROOT, 'frontend', 'src', 'lib', 'restart.js')).href)

  // the dialog
  assert(R.CONFIRM_TEXT === "Restart Falcon Scout's backend and page server? About 30 seconds. The CLI bridge is not restarted.", 'confirm text is the owner\'s wording')
  assert(R.busyLines({}).length === 0 && R.busyLines({ scan: { phase: 'done', done: 5, total: 5 }, health: { busy: { claude_calls: 0 } } }).length === 0, 'nothing running: no warning')
  let b = R.busyLines({ scan: { phase: 'running', done: 12, total: 60 } })
  assert(b.length === 1 && /catch-up scan is running \(12 of 60 done\)/.test(b[0]) && /kept/.test(b[0]), `a running scan is named first: "${b[0]}"`)
  b = R.busyLines({ health: { busy: { claude_calls: 1 } } })
  assert(b.length === 1 && /1 Claude call is in progress \(a letter, an analysis or a scan step\)/.test(b[0]), `a letter / analysis in flight is named: "${b[0]}"`)
  assert(R.busyLines({ scan: { phase: 'stopping', done: 3, total: 9 }, health: { busy: { claude_calls: 2 } } }).length === 2, 'both at once: two lines')

  // the overlay's reload rule
  const t0 = 1_000_000
  const H = (boot) => ({ admin: { boot_id: boot } })
  assert(R.pollVerdict({ startedAt: t0, now: t0 + 3000, prevBoot: 'old', health: H('old'), pageOk: true }) === 'wait', 'the OLD backend still answering is not "back" (no early reload)')
  assert(R.pollVerdict({ startedAt: t0, now: t0 + 6000, prevBoot: 'old', health: null, pageOk: false }) === 'wait', 'backend down: keep waiting')
  assert(R.pollVerdict({ startedAt: t0, now: t0 + 30000, prevBoot: 'old', health: H('new'), pageOk: false }) === 'wait', 'new backend but the page server not serving yet: keep waiting')
  assert(R.pollVerdict({ startedAt: t0, now: t0 + 31000, prevBoot: 'old', health: H('new'), pageOk: true }) === 'reload', 'new backend AND page server: reload')
  assert(R.pollVerdict({ startedAt: t0, now: t0 + 120000, prevBoot: 'old', health: H('old'), pageOk: true }) === 'timeout', 'after 120 s: timeout')
  assert(R.RESTART_POLL_MS === 3000 && R.RESTART_TIMEOUT_MS === 120000, 'polls every 3 s, gives up after 120 s')
  assert(R.TIMEOUT_TEXT === 'Restart did not finish - check restart.log' && R.RESTART_LOG_PATH === 'C:\\Users\\syzov\\Scripts\\falconscout-logs\\restart.log', 'the timeout text names restart.log and its path')

  // requests
  const calls = []
  const mk = (map) => async (url, opts = {}) => {
    calls.push(`${opts.method || 'GET'} ${url.replace(/\?.*$/, '')} ${JSON.stringify(opts.headers || {})}`)
    const h = map(url, opts)
    if (h instanceof Error) throw h
    return h
  }
  const res = (status, body) => ({ ok: status >= 200 && status < 300, status, json: async () => body, text: async () => (typeof body === 'string' ? body : JSON.stringify(body)) })
  let r = await R.requestRestart(mk(() => res(202, { ok: true })), null)
  assert(!r.ok && /Stream Deck/.test(r.error) && calls.length === 0, 'no token from /health: nothing is sent, the owner is told to use the Stream Deck button')
  r = await R.requestRestart(mk(() => res(202, { ok: true, boot_id: 'b1' })), 'tok')
  assert(r.ok && r.status === 202 && calls[0] === 'POST /admin/restart {"X-Falcon-Admin-Token":"tok"}', `the token goes in the X-Falcon-Admin-Token header (${calls[0]})`)
  r = await R.requestRestart(mk(() => res(403, { detail: 'refused: wrong admin token' })), 'tok')
  assert(!r.ok && r.status === 403 && /wrong admin token/.test(r.error), 'a refusal shows the backend\'s reason')
  r = await R.requestRestart(mk(() => new Error('Failed to fetch')), 'tok')
  assert(!r.ok && /did not answer/.test(r.error), 'a dead backend is said plainly')
  r = await R.readHealth(mk(() => new Error('Failed to fetch')))
  assert(r.ok === false && r.health === null, 'readHealth never throws while the backend is down')
  r = await R.readHealth(mk(() => res(502, {})))
  assert(r.ok === false && r.status === 502, 'a proxy 502 (vite up, backend down) is "not back"')
  assert(await R.pageServes(mk(() => res(200, '<div id="root"></div>'))) === true && await R.pageServes(mk(() => res(200, 'Bad gateway'))) === false
    && await R.pageServes(mk(() => new Error('refused'))) === false, 'the page server counts as back only when it serves the app\'s page')

  // wiring
  const app = read('frontend', 'src', 'App.jsx')
  assert(/<HealthStrip \/>\s*<BackupChip \/>\s*<RestartButton \/>/.test(app), 'the button sits in the header next to the health chips')
  const ui = read('frontend', 'src', 'components', 'RestartButton.jsx')
  assert(/⟳ Restart/.test(ui) && /data-testid="restart-overlay"/.test(ui) && /Restarting Falcon Scout\.\.\./.test(ui), 'button "⟳ Restart" and the full-page "Restarting Falcon Scout..." overlay')
  assert(/Wait, then restart/.test(ui) && /Restart anyway/.test(ui), 'when something runs: wait, or restart anyway')
  assert(/catchUpScanState\(\)\.scan/.test(ui) && /export const catchUpScanState/.test(read('frontend', 'src', 'components', 'CatchUpScan.jsx')), 'the dialog reads the catch-up scan state')
  assert(/window\.location\.reload\(\)/.test(ui) && /pollVerdict\(/.test(ui), 'the overlay reloads through pollVerdict')
  assert(!/upwork\.com|:27184|27183/.test(ui + read('frontend', 'src', 'lib', 'restart.js').replace(/\/\/.*$/gm, '')), 'the page side never names Upwork or the bridge ports')

  console.log(bad ? `\n${bad} FAILURES` : '\nall pass')
  process.exit(bad ? 1 : 0)
})().catch((e) => { console.log('FAIL  test crashed: ' + (e && e.stack || e)); process.exit(1) })
