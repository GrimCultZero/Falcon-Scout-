// Metro LinkedIn - li-bridge.js (P5 Part B)
// The link between DevScout's message engine (li-sender.js + li-limits.js + li-page-actions.js + li-cdp.js + li-tally.js, copied
// from baba-leada with their tests) and Metro's backend. It gives the engine the globals DevScout's background.js gave it (dbg,
// notify, sleep, the visit counter and cap) and:
//   * metroLiTick(): asks the backend for the launch waiting for THIS account (/metro/li/next), starts it in the engine (one step,
//     already confirmed by Oleh on the page), resumes a run paused only by the working hours;
//   * notify(BL_LIMS_UPDATE): reports the run, item by item, to /metro/li/report (SENDING is reported before the first keystroke,
//     so a crash leaves the touch UNCONFIRMED in Metro too). The backend may answer "stop" (Stop on the page).
// The engine itself refuses to send on any earlier message, not 1st degree, the employer not matching, anything unreadable, the
// wrong signed-in account; it pauses at a cap, outside 9-18 on weekdays, and stops on a login wall or an unusual-activity notice.
const LI_DAILY_DEFAULT_CAP = 40
const METRO_BASE = 'http://127.0.0.1:8000/metro'

async function dbg(...args) {
  try {
    const line = `[${new Date().toISOString().slice(11, 19)}] ${args.map(a => typeof a === 'string' ? a : JSON.stringify(a)).join(' ')}`
    console.log('[metro li]', ...args)
    const d = await chrome.storage.session.get('metroLiLog')
    const log = d.metroLiLog || []
    log.push(line)
    if (log.length > 200) log.splice(0, log.length - 200)
    await chrome.storage.session.set({ metroLiLog: log })
  } catch (_) { /* the log never stops a run */ }
}

function sleep(ms) { return new Promise(r => setTimeout(r, ms)) }

async function metroState() { return (await chrome.storage.local.get('metro')).metro || {} }

async function getLiDailyCap() {
  const st = await metroState()
  const cap = typeof st.visit_cap === 'number' ? st.visit_cap : LI_DAILY_DEFAULT_CAP
  return Math.min(BLLimits.HARD_MAX.visitCapDay, Math.max(1, cap))
}

// The engine's own visits today (Experience page, account check) plus the visits the backend already handed out for scraping, so
// the two share one budget like in DevScout.
async function getLiVisitsToday() {
  const today = new Date().toISOString().slice(0, 10)
  const d = await chrome.storage.local.get('bl_li_visits')
  const rec = d.bl_li_visits || {}
  const st = await metroState()
  return (rec.date === today ? (rec.count || 0) : 0) + (st.backend_visits_day === today ? (st.backend_visits || 0) : 0)
}

async function incLiVisitsToday(why, url) {
  const today = new Date().toISOString().slice(0, 10)
  const d = await chrome.storage.local.get(['bl_li_visits', 'bl_li_tally', 'metro'])
  const rec = d.bl_li_visits || {}
  const count = (rec.date === today ? (rec.count || 0) : 0) + 1
  const account = ((d.metro || {}).account_label) || 'unknown'
  const next = { bl_li_visits: { date: today, count } }
  try { next.bl_li_tally = BLTally.addVisit(d.bl_li_tally, { account, url, now: new Date() }) } catch (_) { /* the tally never stops a run */ }
  await chrome.storage.local.set(next)
  await dbg(`visit ${count}: ${why}`)
  return count
}

async function metroApi(path, opts) {
  const r = await fetch(METRO_BASE + path, { headers: { 'Content-Type': 'application/json' }, ...opts })
  let body = null
  try { body = await r.json() } catch (_) { /* empty */ }
  return { ok: r.ok, status: r.status, body }
}

// The engine calls notify() for every change; only its run updates go to Metro (no message text is sent back, only statuses).
function notify(msg) {
  if (!msg || msg.type !== 'BL_LIMS_UPDATE') return
  metroReport(msg).catch(e => dbg(`report failed: ${e && e.message}`))
}

async function metroReport(msg) {
  const st = await metroState()
  if (!st.sender_id) return
  const run = msg.run ? {
    runId: msg.run.runId, mode: msg.run.mode, status: msg.run.status, stopReason: msg.run.stopReason, pauseReason: msg.run.pauseReason, idx: msg.run.idx,
    items: (msg.run.items || []).map(it => ({ id: it.id, status: it.status, detail: it.detail, reply: it.reply || '', replyTime: it.replyTime || '' })),
  } : null
  const tally = (await chrome.storage.local.get('bl_li_tally')).bl_li_tally || null
  const r = await metroApi(`/li/report?sender_id=${encodeURIComponent(st.sender_id)}`, { method: 'POST',
    body: JSON.stringify({ run, counters: msg.counters, visits: msg.visits, accounts: msg.accounts, tally, error: msg.error || null }) })
  if (r.ok && r.body && r.body.stop && run && (run.status === 'running' || run.status === 'paused')) await limsStop()
}

// Called from background.js's tick. Returns true when a message run owns this tick (no scrape job then: one thing at a time).
async function metroLiTick() {
  const st = await metroState()
  if (!st.enabled || !st.sender_id) return false
  const run = await limsLoad()
  if (run && (run.status === 'running' || run.status === 'paused')) {
    if (run.status === 'paused' && run.pauseReason === 'outside-hours') {
      const cfg = await limsGetCfg()
      if (BLLimits.withinHours(new Date(), cfg)) await limsResume()
    }
    return true
  }
  const nx = await metroApi(`/li/next?sender_id=${encodeURIComponent(st.sender_id)}`)
  if (!nx.ok || !nx.body || !nx.body.batch) return false
  const b = nx.body.batch
  await limsSetCfg(b.cfg || {})
  if (run) await limsClear()
  await dbg(`Metro launch ${b.id}: ${b.mode}, ${b.items.length} item(s)`)
  // one step, one confirmation: Oleh confirmed it on the Metro page; the batch carries only what the backend allowed
  await limsStart({ mode: b.mode, items: b.items, confirm: b.mode === 'send', runId: b.run_id, campaignType: 'new', source: 'metro', label: `Metro ${b.id}` })
  return true
}
