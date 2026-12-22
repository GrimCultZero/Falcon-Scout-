// Metro P4a (28 Nov 2026), the front-end rules that can be checked without a browser:
//   Part A  the Hunter button says companies, people, the most credits it may spend and the credits left; no key = says so, off;
//           a catch-all address is amber with the plain tooltip; "I verified it" for any address not verified and not invalid;
//   Part B  Settings has "Linked Helper connection" (URL masked until Show, Copy, Test, calls today); the Import card lists the
//           people Linked Helper sent who are in no campaign, never added by themselves;
//   fix 11  campaign cards when no campaign is open, "All campaigns" back to them, the campaign list asked again after a failure;
//   fix 12  every hooks count opens the lead panel at Hooks; a shortlist row opens it; "Shortlist" / "Fit" carry the tooltip;
//   fix 13  ONE lead panel (Summary · Hooks · Chain, Prev / Next, arrow keys, Esc); the old inline evidence block is gone;
//   fix 14  "Write chains (3 with a channel · 12 waiting)", off at 0;
//   fix 16  "Enrich the 7 left" as ONE button;
//   fix 19  "Write hooks" counts only the shortlisted WITHOUT hooks and greys out at 0.
// Run: node tests/metro/p4a-ui.test.js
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
  const p = await imp('lib', 'p4a.js')
  const cv = await imp('lib', 'chainView.js')

  // ── P13 Part E: an empty chain says why; it never promises that the run writes a lead it leaves out ──
  const nt = cv.noChainText({ state: 'too_few', label: 'not written: 0 usable facts' })
  assert(/0 usable facts/.test(nt) && !/writes it/.test(nt) && /leaves this lead out/.test(nt), `a lead left out says why ("${nt}")`)
  assert(/writes it/.test(cv.noChainText({ state: 'ready' })) && cv.noChainText({ state: 'waiting' }) === '', 'a lead the run will write says so; a waiting one has its own reason')

  // ── Part A: the Hunter button ──
  const noKey = p.hunterButton({ key: false })
  assert(noKey.disabled && /no API key/.test(noKey.label), `no key: the button says so and is off ("${noKey.label}")`)
  const ok = p.hunterButton({ key: true, companies: 9, people: 12, max_credits: 9, account: { ok: true, credits_left: 43 } })
  // P12 Part D: the credits left are INSIDE the label; people and the credits it may spend are in the tooltip
  assert(ok.label === 'Find work emails (Hunter) · 9 companies · 43 credits left' && !ok.disabled, `the label counts companies and the credits left ("${ok.label}")`)
  assert(ok.sub === '' && /9 companies · 12 people · up to 9 credits/.test(ok.title), `no line under it; the spend is in its tooltip ("${ok.title.slice(0, 60)}")`)
  const few = p.hunterButton({ key: true, companies: 9, people: 12, max_credits: 9, account: { ok: true, credits_left: 4 } })
  assert(/up to 4 credits/.test(few.title) && few.spend === 4, 'never promises more credits than are left')
  assert(p.hunterButton({ key: true, companies: 3, people: 3, max_credits: 3, account: { ok: true, credits_left: 0 } }).disabled, 'no credits left: off')
  assert(p.hunterButton({ key: true, companies: 0, people: 0, max_credits: 0, account: { ok: true, credits_left: 50 } }).disabled, 'nobody to ask: off')
  assert(p.hunterButton({ key: true, companies: 2, people: 2, max_credits: 2, running: true, account: {} }).disabled, 'running: off')
  assert(p.hunterButton(null).disabled, 'before the plan is read: off')

  // ── Part A: the email chip ──
  const ca = p.emailChip({ email: 'a@b.com', email_status: 'catch_all', email_source: 'hunter', email_type: 'business' })
  assert(ca.color === p.AMBER && ca.title.includes(p.CATCH_ALL_TIP) && /catch-all/.test(ca.label), 'catch-all is amber with the plain tooltip')
  assert(p.CATCH_ALL_TIP === "the company's server accepts any address, so this one could not be confirmed", 'the tooltip words Oleh asked for')
  assert(/from Hunter/.test(ca.title), 'the source is named')
  assert(p.emailChip({ email: 'a@b.com', email_status: 'verified' }).color === p.GREEN, 'verified is green')
  assert(/personal/.test(p.emailChip({ email: 'a@gmail.com', email_status: 'verified', email_type: 'personal' }).label), 'a personal address says personal')
  assert(p.canMarkVerified({ email: 'a@b.com', email_status: 'catch_all' }) && !p.canMarkVerified({ email: 'a@b.com', email_status: 'verified' })
    && !p.canMarkVerified({ email: 'a@b.com', email_status: 'invalid' }) && !p.canMarkVerified({}), '"I verified it" for catch-all / unchecked only')

  // ── fix 14 / 19 / 16 ──
  const wc = p.chainsButton({ with_channel: 3, waiting: 12 })
  assert(wc.label === 'Write chains (3 with a channel · 12 waiting)' && !wc.disabled, `Write chains counts leads with a channel ("${wc.label}")`)
  assert(p.chainsButton({ with_channel: 0, waiting: 15 }).disabled, 'no lead with a channel: off')
  // P13 Part E: with the backend's to_write the button counts only the leads it will really write
  const wr = p.chainsButton({ with_channel: 77, to_write: 49, too_few: 28, waiting: 59 })
  assert(wr.label === 'Write chains (49 to write · 59 waiting)' && !wr.disabled, `P13: only the leads it will write ("${wr.label}")`)
  assert(p.chainsButton({ with_channel: 5, to_write: 0, too_few: 5, waiting: 0 }).disabled, 'P13: five leads with a channel and nothing to write: off')
  const p6 = await imp('lib', 'p6.js')
  assert(p6.stateParts({ too_few: 23 })[0].chip === 'not_written' && /no fitting case/.test(p6.stateParts({ too_few: 23 })[0].text), 'P13: the count of leads not written opens Not written')
  assert(p.chainsButton({ with_channel: 0 }, 2, 1).label === 'Write chains (2 ticked · 1 company)' && !p.chainsButton({}, 2, 1).disabled, 'ticked rows are their own scope')
  const wh = p.hooksButton({ shortlisted: 16, shortlisted_no_hooks: 13, no_hooks_companies: 9 })
  assert(wh.label === 'Write hooks (13 shortlisted without hooks · 9 companies)' && !wh.disabled && wh.missingOnly, `Write hooks counts only those without hooks ("${wh.label}")`)
  const allDone = p.hooksButton({ shortlisted: 8, shortlisted_no_hooks: 0, no_hooks_companies: 0 })
  assert(allDone.label === 'All shortlisted have hooks' && allDone.disabled, 'greys out at 0 with "All shortlisted have hooks"')
  assert(!p.hooksButton({ shortlisted: 8, shortlisted_no_hooks: 0 }, 2, 2).disabled, 'ticked rows can be written again')
  const e7 = p.enrichButtons(7)
  assert(e7.length === 1 && e7[0].label === 'Enrich the 7 left' && e7[0].take === 7, 'fewer than a batch left: ONE "Enrich the 7 left"')
  const e37 = p.enrichButtons(37)
  assert(e37.length === 2 && e37[0].label === 'Enrich next 20' && e37[1].label === 'Enrich the 37 left', 'between the batches: next 20 + the 37 left')
  const e80 = p.enrichButtons(80)
  assert(e80.map((b) => b.label).join('|') === 'Enrich next 20|Enrich next 50', 'plenty left: next 20 + next 50')
  assert(p.enrichButtons(0)[0].disabled, 'nothing left: off')
  assert(p.enrichButtons(20).length === 1 && p.enrichButtons(20)[0].label === 'Enrich the 20 left', 'exactly a batch left: one button')

  // ── fix 13: Prev / Next and the keys ──
  const nb = p.neighbours([4, 7, 9], 7)
  assert(nb.prev === 4 && nb.next === 9 && nb.pos === 2 && nb.total === 3, 'Prev / Next in the list it was opened from')
  assert(p.neighbours([4, 7, 9], 4).prev === null && p.neighbours([4, 7, 9], 9).next === null, 'no Prev at the top, no Next at the bottom')
  assert(p.panelKey({ key: 'ArrowDown', target: { tagName: 'DIV' } }) === 'next' && p.panelKey({ key: 'ArrowUp', target: { tagName: 'TR' } }) === 'prev', 'arrow keys move')
  assert(p.panelKey({ key: 'ArrowDown', target: { tagName: 'TEXTAREA' } }) === null && p.panelKey({ key: 'ArrowUp', target: { tagName: 'INPUT' } }) === null, 'never while typing in a message')

  // ── fix 11: the cards ──
  assert(p.cardStage({ leads: 495, stage: { shortlisted: 15, with_email: 12, chains: 9, approved: 0 } }) === '15 shortlisted · 12 with an email · 9 chains', 'a card\'s stage summary')
  assert(p.cardStage({ leads: 0, stage: {} }) === 'no leads yet', 'an empty campaign')
  const now = new Date('2026-11-30T12:00:00Z')
  assert(p.lastActivity('2026-11-30T08:00:00', now) === 'active today' && p.lastActivity('2026-11-27T08:00:00', now) === 'active 3 days ago', 'last activity in words')
  assert(p.retryDelay(0) === 1500 && p.retryDelay(99) === 12000, 'the campaign list is asked again, slower each time')

  // ── chain cells ──
  assert(cv.chainPill({ state: 'waiting', label: 'waiting for an email' }).color === cv.CHAIN_COLORS.waiting && cv.CHAIN_COLORS.ready, 'waiting / ready have their colours')
  assert(cv.chainStatesLine({ written: 2, ready: 3, waiting: 4 }) === '2 ready to review, 3 ready to write, 4 waiting for a channel', 'the Write card line names ready and waiting')
  assert(/catch-all/.test(cv.channelsText({ email: 'business', email_sendable: false, email_status: 'catch_all', linkedin: 'not' }).email), 'the Channels cell says catch-all')

  // ── the components use them ──
  const leads = read('components', 'LeadsTab.jsx')
  const enrich = read('components', 'EnrichPanel.jsx')
  const panel = read('components', 'LeadPanel.jsx')
  const settings = read('components', 'SettingsTab.jsx')
  const sources = read('components', 'EmailSources.jsx')
  assert(/<CampaignCards /.test(leads) && /data-testid="all-campaigns"/.test(leads) && !/Choose a campaign\.\.\./.test(leads), 'fix 11: cards, "All campaigns", no dropdown as the way in')
  assert(/retryDelay\(/.test(leads) && /setTimeout\(\(\) => loadCampaigns\(\), retryDelay/.test(leads), 'fix 11: a failed campaign list is asked again (the restore bug)')
  assert(/openPanel\(l\.id, 'hooks', tableIds\)/.test(leads) && /openRow\(l, 'hooks'\)/.test(enrich) && /data-testid="shortlist-row"/.test(enrich), 'fix 12: hooks counts and shortlist rows open the panel')
  assert(/SHORTLIST_TIP/.test(leads) && /SHORTLIST_TIP/.test(enrich), 'fix 12: the Shortlist / Fit tooltip')
  assert(!/data-testid="evidence"/.test(enrich) && !/Hooks and the stored evidence behind them/.test(enrich), 'fix 13: the inline evidence block is gone')
  assert(/panel-tab-/.test(panel) && /panel-prev/.test(panel) && /panel-next/.test(panel) && /'Escape'/.test(panel) && /panelKey\(e\)/.test(panel), 'fix 13: tabs, Prev / Next, keys, Esc')
  assert(/chainsButton\(/.test(leads) && /hooksButton\(/.test(leads) && /enrichButtons\(/.test(leads), 'fixes 14, 19, 16 wired into the Leads tab')
  assert(/missing_only: !ticked/.test(enrich), 'fix 19: the click writes only the leads without hooks')
  assert(/hunter-btn/.test(enrich) && /\/hunter`/.test(enrich) && /hunter-import-btn/.test(enrich), 'Part A: the Hunter button and "Import Hunter results"')
  assert(/<LinkedHelperConnection \/>/.test(settings) && /lh-url-copy/.test(sources) && /lh-test/.test(sources) && /calls_today/.test(sources), 'Part B: Settings > Linked Helper connection')
  assert(/masked\(info\.url\)/.test(sources), 'Part B: the URL (it carries the secret) is masked until Show')
  assert(/lh-pending-link/.test(leads) && /lh-pending\/add/.test(read('components', 'LhPendingDialog.jsx')), 'Part B: the people waiting under Import, added only by a click')
  assert(!/#e6261f/i.test(read('lib', 'p4a.js') + sources + read('components', 'CampaignCards.jsx') + read('components', 'LhPendingDialog.jsx')), 'no red in the new files')

  console.log(`\n${bad ? `${bad} FAILED` : 'all passed'}`)
  process.exit(bad ? 1 : 0)
})()
