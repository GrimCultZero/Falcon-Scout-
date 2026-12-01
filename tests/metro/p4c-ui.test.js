// Metro P4c (30 Nov 2026), the front-end rules that can be checked without a browser:
//   Part A  the chips (six, exactly one active, default Ready to review), the list per chip, Approve and next (the next lead of the
//           list as it was; the approved one leaves the list), the keys (Down / Up / A / E, never while typing), the cards left to
//           right in send order (L1-L3, then Email 1..n dashed "only if no reply"), a flagged card, a locked (approved) card;
//   Part C  the steps (Import · Enrich · Shortlist · Chains · Send) with their counts, remembered per campaign; the Leads Chain filter;
//           the Chain column on the shortlist and the Chain pill open Review chains; the lead panel's "Open in Review chains";
//   Part D  the metro line: passed / current / later stations, the step that needs Oleh next, the running segment, no red.
// Run: node tests/metro/p4c-ui.test.js
const fs = require('fs')
const path = require('path')
const { pathToFileURL } = require('url')
const ROOT = path.join(__dirname, '..', '..')
const M = path.join(ROOT, 'frontend', 'src', 'metro')
let bad = 0
const assert = (ok, msg) => { if (!ok) bad++; console.log(`${ok ? 'PASS' : 'FAIL'}  ${msg}`) }
const read = (...p) => fs.readFileSync(path.join(M, ...p), 'utf8')
const imp = (...p) => import(pathToFileURL(path.join(M, ...p)).href)

class Mem { constructor() { this.m = {} } getItem(k) { return this.m[k] ?? null } setItem(k, v) { this.m[k] = String(v) } }

;(async () => {
  const p = await imp('lib', 'p4c.js')
  const cv = await imp('lib', 'chainView.js')
  const st = await imp('lib', 'metroState.js')

  // ── Part A: chips and lists ──
  assert(p.CHIPS.map(([k]) => k).join(',') === 'review,flagged,approved,held,waiting,not_written' && p.DEFAULT_CHIP === 'review',
    'six chips in Oleh\'s order, Ready to review by default')
  assert(p.CHIPS.map(([, l]) => l).join(' · ') === 'Ready to review · Flagged · Approved · Held (same company) · Waiting for a channel · Not written', 'chip labels')
  const rows = [{ id: 1, chip: 'review' }, { id: 2, chip: 'flagged' }, { id: 3, chip: 'review' }, { id: 4, chip: 'review' }, { id: 5, chip: 'approved' }]
  assert(p.listFor(rows, 'review').map((r) => r.id).join() === '1,3,4' && p.listFor(null, 'review').length === 0, 'the list of a chip keeps the backend order')
  // Approve and next: 3 approved -> it leaves the Ready list, the next one (4) opens; the last one falls back to the one before
  assert(p.nextAfter([1, 3, 4], [1, 4], 3) === 4, 'approve and next: the lead after it in the list as it was')
  assert(p.nextAfter([1, 3, 4], [1, 3], 4) === 3, 'the last lead approved: the one before it')
  assert(p.nextAfter([1], [], 1) === null, 'the list emptied: nothing selected')
  assert(p.nextAfter([1, 3, 4], [9], 3) === 9, 'nothing of the old list left: the first of the new one')

  // keys: never while typing
  const ev = (key, tag = 'body', extra = {}) => ({ key, target: { tagName: tag }, ...extra })
  assert(p.reviewKey(ev('ArrowDown')) === 'next' && p.reviewKey(ev('ArrowUp')) === 'prev' && p.reviewKey(ev('a')) === 'approve'
    && p.reviewKey(ev('A')) === 'approve' && p.reviewKey(ev('e')) === 'edit', 'Down / Up / A / E')
  assert(['input', 'textarea', 'select'].every((t) => p.reviewKey(ev('a', t)) === null && p.reviewKey(ev('ArrowDown', t)) === null)
    && p.reviewKey(ev('a', 'div', { target: { tagName: 'div', isContentEditable: true } })) === null, 'no key acts while typing in a field')
  assert(p.reviewKey(ev('a', 'body', { ctrlKey: true })) === null && p.reviewKey(ev('x')) === null, 'Ctrl+A and other keys are left alone')

  // cards left to right
  const touches = [
    { id: 13, step: 3, channel: 'linkedin', wd: 9, date: '2026-12-11', checks_passed: true, wave: 'linkedin' },
    { id: 11, step: 1, channel: 'linkedin', wd: 0, date: '2026-11-30', checks_passed: true, wave: 'linkedin' },
    { id: 12, step: 2, channel: 'linkedin', wd: 4, date: '2026-12-04', checks_passed: false, wave: 'linkedin' },
    { id: 14, step: 4, channel: 'email', wd: 12, date: '2026-12-16', checks_passed: true, wave: 'email', only_if_no_reply: true, subject: 'Search for X' },
    { id: 15, step: 5, channel: 'email', wd: 16, checks_passed: true, wave: 'email', only_if_no_reply: true, approved_at: '2026-12-01T10:00:00' },
  ]
  const cards = p.cardsOf(touches)
  assert(cards.map((c) => c.label).join(',') === 'L1,L2,L3,Email 1,Email 2', `send order, left to right (${cards.map((c) => c.label)})`)
  assert(cards[2].day === 'day 9' && cards[2].date === '2026-12-11', 'each card: its working day and date')
  assert(cards[1].flagged && !cards[0].flagged, 'a flagged card is marked')
  assert(cards[3].ifNoReply && cards[4].ifNoReply && !cards[0].ifNoReply, 'the email wave after LinkedIn is "only if no reply"')
  assert(cards[4].locked && !cards[3].locked, 'an approved message is locked')
  const emailOnly = p.cardsOf([{ id: 1, step: 1, channel: 'email', day: 0, checks_passed: true }, { id: 2, step: 2, channel: 'email', day: 5, checks_passed: true }])
  assert(emailOnly.map((c) => `${c.label}/${c.day}/${c.ifNoReply}`).join() === 'Email 1/day 0/false,Email 2/day 5/false', 'an email-only chain: no "if no reply" (no LinkedIn wave)')

  // the Write card's states line uses the chips' words
  assert(cv.chainStatesLine({ written: 3, issues: 2, approved: 1 }) === '3 ready to review, 2 flagged, 1 approved', 'the Write card line says "ready to review" / "flagged"')

  // ── Part C: steps and their memory ──
  assert(p.STEPS.map(([, n]) => n).join(' · ') === 'Import · Enrich · Shortlist · Chains · Send', 'five steps')
  const pipe = { import: { leads: 495 }, enrich: { ready: 120 }, write: { ready: 79 }, send: { ready: 4 } }
  const sum = { shortlisted: 79, chips: { review: 23, flagged: 2, approved: 4, held: 21, waiting: 3, not_written: 26 }, ready: 0, waiting: 3 }
  const c = p.stepCounts(pipe, sum)
  assert(c.import === 495 && c.enrich === 120 && c.shortlist === 79 && c.chains === 25 && c.send === 4, `counts under the stations (${JSON.stringify(c)})`)
  const mem = new Mem()
  assert(p.readStep(mem, 7) === null, 'nothing remembered: no step')
  p.writeStep(mem, 7, 'shortlist'); p.writeStep(mem, 8, 'send'); p.writeStep(mem, 7, 'bogus')
  assert(p.readStep(mem, 7) === 'shortlist' && p.readStep(mem, 8) === 'send', 'the step is remembered per campaign (an unknown step is ignored)')
  assert(p.stepToOpen('shortlist', 'chains') === 'shortlist' && p.stepToOpen(null, 'chains') === 'chains' && p.stepToOpen(null, null) === 'import',
    'opens where Oleh left it, else on the step that needs him')
  // Part D: the step that needs Oleh next
  assert(p.stepNeeded(pipe, sum, { shortlisted_no_hooks: 5 }) === 'chains', 'chains waiting for review: Chains')
  assert(p.stepNeeded(pipe, { ...sum, chips: { ...sum.chips, review: 0, flagged: 0 } }, { shortlisted_no_hooks: 5 }) === 'shortlist', 'hooks missing: Shortlist')
  assert(p.stepNeeded({ ...pipe, import: { leads: 0 } }, null, null) === 'import', 'an empty campaign: Import')
  assert(p.stepNeeded(pipe, { shortlisted: 0, chips: { review: 0, flagged: 0 } }, {}) === 'enrich', 'nothing shortlisted, leads to enrich: Enrich')
  assert(['passed', 'passed', 'current', 'later', 'later'].join() === p.STEP_KEYS.map((k) => p.stationState(k, 'shortlist')).join(), 'passed / current / later stations')
  const seg = p.runningSegments([{ status: 'running', kind: 'chains', campaign_id: 7 }, { status: 'running', kind: 'enrich', campaign_id: 9 },
    { status: 'done', kind: 'hooks', campaign_id: 7 }], 7)
  assert(seg.has(3) && seg.size === 1, 'only a running run of this campaign animates its segment (chains: Shortlist to Chains)')
  // the Leads Chain filter
  assert(p.CHAIN_FILTER.map(([v]) => v).join() === ',review,flagged,approved,held,waiting,not_written', 'Chain: any / ready to review / flagged / approved / held / waiting / not written')
  assert(st.DEFAULT_FILTERS.chain === '', 'the Chain filter is remembered with the other filters')
  const s2 = new Mem(); st.writeLeadsView(s2, 3, { filters: { ...st.DEFAULT_FILTERS, chain: 'flagged' } })
  assert(st.readLeadsView(s2, 3).filters.chain === 'flagged', 'the Chain filter is remembered per campaign')

  // ── wiring (source checks) ──
  const leads = read('components', 'LeadsTab.jsx')
  assert(leads.includes('<MetroLine') && leads.includes("cur === 'chains' && <ReviewChains") && leads.includes("cur === 'shortlist' && <EnrichPanel"),
    'Leads: the metro line, then ONE step screen (Shortlist = the shortlist box, Chains = the Write card + Review chains)')
  assert(/data-testid="filter-chain"/.test(leads) && leads.includes("'enriched', 'chain']"), 'the Chain filter is sent with the other filters (table, ids, buttons)')
  assert(leads.includes('data-testid="chain-pill"') && leads.includes('openReview(l.id)'), 'a Chain pill in the Leads table opens Review chains at that lead')
  const enr = read('components', 'EnrichPanel.jsx')
  assert(enr.includes('<th>Chain</th>') && enr.includes('onOpenChain?.(l.id)'), 'the Shortlist step has a CHAIN column; a click opens Review chains')
  const lp = read('components', 'LeadPanel.jsx')
  assert(lp.includes('data-testid="open-in-review"') && lp.includes('export function CasePicker'), 'the lead panel\'s Chain tab: "Open in Review chains"; Change case is shared')
  const rc = read('components', 'ReviewChains.jsx')
  assert(rc.includes('/chains/review') && rc.includes('/chain/approve') && rc.includes('`/touches/${t.id}`'),
    'Review chains: one read for chips and lists; the lead panel\'s approve and save paths')
  assert(rc.includes('setConfirm(true)') && rc.includes('review-confirm-yes'), 'Send anyway asks first (A on a flagged chain only opens the confirm)')
  assert(rc.includes("e.key === 'Escape'") && rc.includes('if (paused) return'), 'Esc cancels an edit; the keys pause while the lead panel is open')
  const line = read('components', 'MetroLine.jsx')
  const css = read('metro.css')
  assert(line.includes('lineColor(type)') && line.includes('<Wagon') && line.includes("Step {i + 1}") && line.includes('station-count-'),
    'the line in the campaign colour, the wagon over the current station, a platform sign with the count')
  const p4cCss = css.slice(css.indexOf('P4c Part A'))
  assert(!/#e6261f|#ff0000|\bred\b/i.test(p4cCss), 'no red in the new styles')
  assert(/@keyframes mt-seg-run \{ from \{ transform: translateX/.test(p4cCss) && /prefers-reduced-motion[\s\S]*mt-line-seg\.is-run::after \{ animation: none/.test(p4cCss),
    'the running segment moves by transform only, and not at all under prefers-reduced-motion')

  console.log(`\n${bad ? bad + ' FAILED' : 'all passed'}`)
  process.exit(bad ? 1 : 0)
})()
