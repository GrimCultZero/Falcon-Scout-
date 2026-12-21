// Metro P11 Part B, app safety (DevScout items 42a, 42b, 42d, the Restart button), under node.
//   * a crash in one side shows a panel ("Metro hit an error") instead of a blank page; both sides are wrapped;
//   * page errors, rejected promises, React errors and freezes over 5 s go to POST /metro/client-log; addresses are scrubbed;
//     at most 20 a minute, the same message once per 10 s;
//   * the Restart button sits in Metro's header too; the CRM card's "Their answer was a no: archive?" and the bounce override exist.
// Run: node tests/metro/p11b-ui.test.js
const fs = require('fs')
const path = require('path')
const { pathToFileURL } = require('url')
const ROOT = path.join(__dirname, '..', '..')
const SRC = path.join(ROOT, 'frontend', 'src')
let bad = 0
const assert = (ok, msg) => { if (!ok) bad++; console.log(`${ok ? 'PASS' : 'FAIL'}  ${msg}`) }
const read = (p) => fs.readFileSync(path.join(SRC, p), 'utf8');

(async () => {
  const L = await import(pathToFileURL(path.join(SRC, 'metro', 'lib', 'clientLog.js')).href)
  assert(L.scrub('mail ann@x.test at https://example.com/a') === 'mail <email> at <url>', 'addresses and web links are scrubbed')
  assert(L.scrub('http://localhost:5180/src/x.js') === 'http://localhost:5180/src/x.js', 'our own code paths are kept (the stack says where)')
  const calls = []
  const f = (url, opt) => { calls.push({ url, body: JSON.parse(opt.body) }); return Promise.resolve() }
  const t0 = 1e12
  assert(L.sendClientLog({ kind: 'react', message: 'boom ann@x.test' }, { fetchFn: f, now: t0 }) && calls[0].url === '/metro/client-log' && calls[0].body.message === 'boom <email>', 'an entry goes to /metro/client-log')
  assert(!L.sendClientLog({ kind: 'react', message: 'boom ann@x.test' }, { fetchFn: f, now: t0 + 5000 }), 'the same message again within 10 s is dropped')
  let n = 0
  for (let i = 0; i < 30; i++) if (L.sendClientLog({ kind: 'error', message: `m${i}` }, { fetchFn: f, now: t0 + 20000 + i })) n++
  assert(n === 19, `at most 20 a minute (${n + 1} in all)`)

  const shell = read('metro/SideShell.jsx')
  assert(/<SideBoundary name="Falcon Scout"><App /.test(shell) && /<SideBoundary name="Metro"><MetroApp /.test(shell), 'both sides are wrapped in a boundary')
  const b = read('metro/components/SideBoundary.jsx')
  assert(/getDerivedStateFromError/.test(b) && /componentDidCatch/.test(b) && /hit an error/.test(b) && /Reload/.test(b) && /Copy details/.test(b), 'the panel: message, Reload, Copy details')
  assert(/installClientLog\(\)/.test(read('main.jsx')), 'the window listeners and the freeze watch are installed at start')
  const cl = read('metro/lib/clientLog.js')
  assert(/unhandledrejection/.test(cl) && /'freeze'/.test(cl) && /> 6000/.test(cl), 'rejected promises and freezes over 5 s are logged')
  assert(/<RestartButton tone="metro" \/>/.test(read('metro/MetroApp.jsx')), 'Restart in Metro\'s header (P12 C: tone metro)')
  assert(/crm-ask-archive/.test(read('metro/components/CrmTab.jsx')) && /after_no: 'keep'/.test(read('metro/components/CrmTab.jsx')), 'CRM: Archive / Keep after a no')
  assert(/bounce-override/.test(read('metro/components/EmailWizard.jsx')), 'Email Wizard: Send anyway (I cleaned the list)')
  console.log(bad ? `\n${bad} FAILED` : '\nALL PASS')
  process.exit(bad ? 1 : 0)
})()
