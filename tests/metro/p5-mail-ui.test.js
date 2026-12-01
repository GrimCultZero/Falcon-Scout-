// Metro P5 Part A (1 Dec 2026), the Email Wizard's front-end rules that can be checked without a browser:
//   the campaign card line and the "Sending now N/M" bar, the Send label (what it will send; disabled with nothing due, a red
//   pre-flight line or no cap left), the confirm text (TEST MODE said plainly), the default schedule time (Kyiv), the review card's
//   link segments, the warm-up line; and the wiring (tab, Settings > Mailboxes, the Leads button, Stop never disabled while sending).
// Run: node tests/metro/p5-mail-ui.test.js
const fs = require('fs')
const path = require('path')
const { pathToFileURL } = require('url')
const M = path.join(__dirname, '..', '..', 'frontend', 'src', 'metro')
let bad = 0
const assert = (ok, msg) => { if (!ok) bad++; console.log(`${ok ? 'PASS' : 'FAIL'}  ${msg}`) }
const read = (...p) => fs.readFileSync(path.join(M, ...p), 'utf8')

;(async () => {
  const m = await import(pathToFileURL(path.join(M, 'lib', 'p5mail.js')).href)
  assert(m.cardLine({ sent: 12, due: 3, replies: 1, bounces: 0 }) === '12 sent · 3 due · 1 reply · 0 bounces', 'the card line')
  const sn = m.sendingNow({ sending: { sent: 2, total: 5 } })
  assert(sn.text === 'Sending now 2/5' && sn.frac === 0.4 && m.sendingNow({}) === null, 'Sending now N/M with its bar')
  assert(m.sendLabel({ due: 4, cap_left: 3, ok: true }).label === 'Send due now (3 of 4 due)' && !m.sendLabel({ due: 4, cap_left: 3, ok: true }).disabled,
    'the Send label says how many will go')
  assert(m.sendLabel({ due: 0, cap_left: 3, ok: true }).disabled && m.sendLabel({ due: 2, cap_left: 0, ok: true }).disabled && m.sendLabel({ due: 2, cap_left: 5, ok: false }).disabled,
    'Send is disabled with nothing due, no cap left or a red pre-flight line')
  assert(/TEST MODE is ON/.test(m.confirmText({ due: 2, cap_left: 5, test_mode: true }, 'X')) && /REAL people/.test(m.confirmText({ due: 2, cap_left: 5, test_mode: false }, 'X')),
    'the confirm says whether test mode is on')
  assert(m.defaultScheduleAt(new Date('2026-12-01T21:30:00Z')) === '2026-12-02T08:00', 'default schedule: tomorrow 08:00 Kyiv (23:30 Kyiv on 1 Dec -> 2 Dec)')
  const parts = m.segmentsToParts([{ text: 'Here\'s a similar case: ' }, { link: 'Google Ads for a repair service', href: 'https://itforce.ua/en/cases/x/' }, { text: '.' }])
  assert(parts[1].link && parts[1].href.startsWith('https://itforce.ua/') && parts[0].text, 'review segments: the case is a link part')
  assert(m.capLine({ source: 'warm-up', warmup_day: 3, cap: 8 }) === 'Warm-up day 3 of 14: 8 a day', 'the warm-up line')

  const wiz = read('components', 'EmailWizard.jsx')
  assert(/data-testid="stop-send"/.test(wiz) && !/stop-send"[^>]*disabled/.test(wiz), 'Stop is shown while a send runs and is never disabled')
  assert(/window\.confirm\(confirmText/.test(wiz) && /confirm: true/.test(wiz), 'Send asks first and the request carries the confirm')
  assert(/type="password"/.test(wiz) && /autoComplete="new-password"/.test(wiz) && !/value=\{m\.password/.test(wiz), 'the password field never shows a saved password')
  assert(/Turn TEST MODE OFF\?/.test(wiz), 'turning test mode off asks first')
  assert(/textDecoration: 'underline'/.test(wiz), 'the email as it will look: the link is underlined')
  assert(/MailboxSettings/.test(read('components', 'SettingsTab.jsx')), 'Settings has the mailboxes')
  assert(/CreateEmailCampaign/.test(read('components', 'LeadsTab.jsx')) && /Create email campaign \(\$\{n\} approved\)/.test(read('components', 'LeadsTab.jsx')),
    'the Leads Send step has "Create email campaign (N approved)"')
  assert(/EmailText segments=\{t\.preview\}/.test(read('components', 'ReviewChains.jsx')), 'Review chains shows the email as it will look')
  console.log(bad ? `\n${bad} FAILED` : '\nALL PASSED')
  process.exit(bad ? 1 : 0)
})()
