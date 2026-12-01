// Metro P5 Part B (1 Dec 2026), the LinkedIn Wizard's front-end rules without a browser: the budget line per account, the launch
// confirmation (the FIRST launch says ONE message), the wiring (tab, the campaign menu, launch per step + dry run, Check for replies,
// Stop, the week switch per account with its plain line, the Leads button).
// Run: node tests/metro/p5-li-ui.test.js
const fs = require('fs')
const path = require('path')
const { pathToFileURL } = require('url')
const M = path.join(__dirname, '..', '..', 'frontend', 'src', 'metro')
let bad = 0
const assert = (ok, msg) => { if (!ok) bad++; console.log(`${ok ? 'PASS' : 'FAIL'}  ${msg}`) }
const read = (...p) => fs.readFileSync(path.join(M, ...p), 'utf8')
;(async () => {
  const m = await import(pathToFileURL(path.join(M, 'lib', 'p5li.js')).href)
  const a = { role: 'messenger', msgs_today: 3, msgs_week: 9, visits_today: 12, visit_cap: 40, caps: { msg_day: 20, msg_week: 60, hour_start: 9, hour_end: 18, tz: 'Europe/Kyiv' }, within_hours: true }
  assert(m.budgetLine(a) === 'Messages 3/20 today · 9/60 this week · visits 12/40 · 9-18 (Europe/Kyiv)', `the budget line (${m.budgetLine(a)})`)
  assert(m.budgetLine({ role: 'scraper', visits_today: 5, visit_cap: 60 }) === 'visits 5/60', 'a scraper shows its visit budget only')
  assert(/FIRST launch[\s\S]*ONE message/.test(m.launchConfirm({ due: { L1: 7 }, first_launch: true, account: 'Artem' }, 'L1', 'send')) && /to 1 lead/.test(m.launchConfirm({ due: { L1: 7 }, first_launch: true }, 'L1', 'send')),
    'the first launch confirm says ONE message')
  assert(/Nothing is sent/.test(m.launchConfirm({ due: { L2: 2 } }, 'L2', 'dry')), 'a dry run says nothing is sent')
  const w = read('components', 'LinkedInWizard.jsx')
  assert(/data-testid="li-campaign-menu"/.test(w) && /data-testid="li-budget"/.test(w) && /data-testid="li-rows"/.test(w), 'campaign menu on the left, the budget strip, the L1-L3 table')
  assert(/window\.confirm\(launchConfirm/.test(w) && /confirm: mode === 'send'/.test(w), 'one confirmation per launch, carried in the request')
  assert(/data-testid="li-stop"/.test(w) && !/li-stop"[^>]*disabled/.test(w), 'Stop is shown while a launch is open and never disabled')
  assert(/data-testid="li-reply-check"/.test(w) && /One tool per account per week/.test(w), 'Check for replies; the week switch explains the rule in one line')
  const snd = read('components', 'SendersTab.jsx')
  assert(/AccountWeekAndCaps/.test(snd) && /Up to 3 accounts are messengers/.test(snd), 'Senders: week and caps per account, up to 3 messengers')
  assert(/CreateLiCampaign/.test(read('components', 'LeadsTab.jsx')) && /export-lh/.test(read('components', 'LeadsTab.jsx')), 'Leads > Send: "Create LinkedIn campaign (N connected)"; the Linked Helper CSV stays')
  console.log(bad ? `\n${bad} FAILED` : '\nALL PASSED')
  process.exit(bad ? 1 : 0)
})()
