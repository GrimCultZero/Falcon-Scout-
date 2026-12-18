// ─────────────────────────────────────────────────────────────────────────────
// ─────────────────────────────────────────────────────────────────────────────
//  li-sender.js - LinkedIn message sender and reply checker (service worker).
//  METRO (P5 Part B): copied from DevScout (baba-leada extension/li-sender.js, 1 Dec 2026). Globals come from li-bridge.js
//  (dbg, notify, sleep, getLiVisitsToday, incLiVisitsToday, getLiDailyCap); runs are started by the bridge from Metro's backend.
//  Metro change: a send pauses outside 9-18 on weekdays (BLLimits.withinHours).
//
//  Loaded by background.js with importScripts(), so it shares that file's
//  globals: dbg, notify, sleep, getLiVisitsToday, incLiVisitsToday, getLiDailyCap.
//  The rules (caps, pacing, hours, decisions) are in li-limits.js and are tested
//  without a browser; this file is the part that drives tabs.
//
//  One engine, three modes, all over a list of LinkedIn profile URLs:
//    'replies'  read each conversation in the Messages page (no profile is opened),
//               report who answered. Spends the conversation counter, not visits.
//    'dry'      read the thread and the employer, say what WOULD be sent.
//    'send'     as 'dry', then send the message for items that pass.
//  The reply check takes any list of URLs, so DevScout can offer it from the
//  Leads tab, the Email Wizard, outreach and the LinkedIn campaigns alike.
//
//  Safety properties, each one deliberate:
//   - A run is a persisted queue (chrome.storage.local) advanced by one alarm
//     tick at a time, so the service worker sleeping or the browser restarting
//     does not lose it, and nothing runs in a tight loop.
//   - 'send' needs msg.confirm === true and at most HARD_MAX.sendBatch items.
//   - Any earlier message in either direction, a changed employer, an unreadable
//     thread or a missing Message button means NOTHING is sent for that lead.
//   - An item is saved as SENDING before the first keystroke. If the worker dies
//     after that, the item becomes UNCONFIRMED and is never retried: a possible
//     duplicate message is worse than a missed one.
//   - A login wall or an unusual-activity notice stops the whole run at once.
//     Three failures in a row stop it too (LinkedIn probably changed its page).
//   - Visits spend the same daily counter as scraping, so the two share a budget.
// ─────────────────────────────────────────────────────────────────────────────

const LIMS_ALARM = 'lims_tick'
const LIMS_RUN   = 'bl_lims_run'
const LIMS_CFG   = 'bl_lims_cfg'
const LIMS_CNT   = 'bl_lims_counters'
const LIMS_BUSY_MS = 300000   // a send now includes up to 90 s of typing
const LIMS_ACCOUNTS = 'bl_li_accounts'   // [{ id, name, seenAt }]; one entry today, a list because several are planned

const limsRand = () => Math.random()

async function limsGetCfg() {
  const d = await chrome.storage.local.get([LIMS_CFG, 'bl_lims_pace_v2'])
  // One time: the old pacing was 3 an hour and had no setting, so a saved config carries
  // that old value. Move it to the new default once; later changes are the user's own.
  if (!d.bl_lims_pace_v2) {
    if (d[LIMS_CFG]) d[LIMS_CFG] = { ...d[LIMS_CFG], msgPerHour: BLLimits.DEFAULTS.msgPerHour }
    await chrome.storage.local.set({ bl_lims_pace_v2: true, ...(d[LIMS_CFG] ? { [LIMS_CFG]: d[LIMS_CFG] } : {}) })
  }
  const cfg = BLLimits.sanitizeConfig(d[LIMS_CFG])
  // The visit cap has one home: the key scraping already uses.
  const cap = await getLiDailyCap()
  cfg.visitCapDay = Math.min(BLLimits.HARD_MAX.visitCapDay, Math.max(1, cap))
  return cfg
}

async function limsSetCfg(patch) {
  const cur = (await chrome.storage.local.get(LIMS_CFG))[LIMS_CFG] || {}
  const next = BLLimits.sanitizeConfig({ ...cur, ...patch })
  await chrome.storage.local.set({ [LIMS_CFG]: next })
  if (patch && patch.visitCapDay !== undefined) {
    await chrome.storage.local.set({ bl_li_daily_cap: next.visitCapDay })
  }
  return limsGetCfg()
}

async function limsCounters() {
  const d = await chrome.storage.local.get(LIMS_CNT)
  const c = BLLimits.rollCounters(d[LIMS_CNT], new Date())
  await chrome.storage.local.set({ [LIMS_CNT]: c })
  return c
}

const limsLoad = async () => (await chrome.storage.local.get(LIMS_RUN))[LIMS_RUN] || null
const limsSave = run => chrome.storage.local.set({ [LIMS_RUN]: run })

async function limsPublish(extra) {
  const run = await limsLoad()
  const counters = await limsCounters()
  const cfg = await limsGetCfg()
  const visits = await getLiVisitsToday()
  const accounts = (await chrome.storage.local.get(LIMS_ACCOUNTS))[LIMS_ACCOUNTS] || []
  notify({ type: 'BL_LIMS_UPDATE', caps: ['task47', 'cdp-send'], run, counters, cfg, visits, accounts, ...(extra || {}) })
}

// Open the feed once (counts as one visit), read who is signed in, store it.
// Refuses while a run is live (its pacing should not be disturbed) or when the
// visit cap is already reached.
async function limsDetectAccount() {
  const run = await limsLoad()
  if (run && (run.status === 'running' || run.status === 'paused')) return limsPublish({ error: 'run-active' })
  const cfg = await limsGetCfg()
  const visitsToday = await getLiVisitsToday()
  if (visitsToday >= cfg.visitCapDay) return limsPublish({ error: 'visit-cap-day' })
  await incLiVisitsToday('detect account', 'https://www.linkedin.com/feed/')
  const tab = await chrome.tabs.create({ url: 'https://www.linkedin.com/feed/', active: false })
  try {
    await limsWaitComplete(tab.id, 45000)
    await sleep(4000)
    const url = (await chrome.tabs.get(tab.id)).url || ''
    if (/linkedin\.com\/(login|checkpoint|authwall|uas\/)/i.test(url)) return limsPublish({ error: 'not-signed-in' })
    await chrome.scripting.executeScript({ target: { tabId: tab.id }, files: ['li-limits.js', 'li-page-actions.js'] })
    const me = await limsCall(tab.id, 'readMe')
    if (!me?.ok) return limsPublish({ error: `account-not-read:${me?.why || 'unknown'}` })
    const id = (me.slug || me.name).toLowerCase()
    const list = (await chrome.storage.local.get(LIMS_ACCOUNTS))[LIMS_ACCOUNTS] || []
    const next = [...list.filter(a => a.id !== id), { id, name: me.name, seenAt: Date.now() }]
    await chrome.storage.local.set({ [LIMS_ACCOUNTS]: next })
  } finally {
    try { await chrome.tabs.remove(tab.id) } catch (_) { /* already closed */ }
  }
  return limsPublish()
}

async function limsSchedule(whenMs) {
  const t = Math.max(Date.now() + 30000, whenMs)   // alarms below 30 s are not reliable
  await chrome.alarms.clear(LIMS_ALARM)
  await chrome.alarms.create(LIMS_ALARM, { when: t })
  return t
}

// ── Commands from DevScout ──────────────────────────────────────────────────
async function limsStart(msg) {
  const mode = ['replies', 'dry', 'send'].includes(msg.mode) ? msg.mode : null
  if (!mode) return limsPublish({ error: 'bad-mode' })
  if (mode === 'send' && msg.confirm !== true) return limsPublish({ error: 'send-needs-confirm' })
  const cur = await limsLoad()
  if (cur && (cur.status === 'running' || cur.status === 'paused')) return limsPublish({ error: 'run-already-active' })
  const cfg = await limsGetCfg()
  const { items, rejected } = BLLimits.validateItems(msg.items, mode, cfg)
  if (!items.length) return limsPublish({ error: 'no-valid-items', rejected })
  // msg.type is the command ('BL_LIMS_START'); the campaign type comes as msg.campaignType (Task 50 item 26).
  const run = {
    runId: String(msg.runId || `lims_${Date.now().toString(36)}`),
    mode, type: BLLimits.campaignType(msg.campaignType), source: String(msg.source || ''), label: String(msg.label || ''),
    status: 'running', stopReason: '', pauseReason: '', waiting: '',
    items, idx: 0, errStreak: 0, startedAt: Date.now(), endedAt: null, nextAt: Date.now(), busyUntil: 0,
    rejected,
  }
  await limsSave(run)
  await dbg(`LIMS start mode=${mode} items=${items.length} rejected=${rejected.length}`)
  await limsPublish()
  limsTick()             // first profile now; the rest are paced by alarms
}

async function limsStop() {
  const run = await limsLoad()
  if (!run || run.status === 'done' || run.status === 'stopped') return limsPublish()
  run.status = 'stopped'; run.stopReason = 'stopped-by-user'; run.endedAt = Date.now()
  await limsSave(run)
  await chrome.alarms.clear(LIMS_ALARM)
  await limsPublish()
}

async function limsResume() {
  const run = await limsLoad()
  if (!run || run.status !== 'paused') return limsPublish()
  run.status = 'running'; run.pauseReason = ''; run.waiting = ''
  await limsSave(run)
  await limsPublish()
  limsTick()
}

async function limsDecide(msg) {
  const run = await limsLoad()
  if (!run) return limsPublish()
  const next = BLLimits.applyDecision(run, msg.itemId, msg.decision, Date.now())
  if (next === run) return limsPublish()
  await limsSave(next)
  await limsPublish()
  limsTick()
}

async function limsClear() {
  const run = await limsLoad()
  if (run && (run.status === 'running' || run.status === 'paused')) return limsPublish({ error: 'run-still-active' })
  await chrome.storage.local.remove(LIMS_RUN)
  await limsPublish()
}

// After a browser restart alarms are gone: put the tick back if a run was live.
async function limsResumeOnWake() {
  try {
    const run = await limsLoad()
    if (run && run.status === 'running') await limsSchedule(Math.max(run.nextAt || 0, Date.now()))
  } catch (_) { /* nothing to resume */ }
}

// ── The tick ────────────────────────────────────────────────────────────────
async function limsTick() {
  let run = await limsLoad()
  if (run && run.status === 'paused' && run.pauseReason === 'decision' && BLLimits.decisionExpired(run, Date.now())) {
    await limsSave(BLLimits.applyDecision(run, null, 'timeout', Date.now()))
    await limsPublish()
    run = await limsLoad()
  }
  if (!run || run.status !== 'running') return
  if (run.busyUntil && run.busyUntil > Date.now()) return
  run.busyUntil = Date.now() + LIMS_BUSY_MS
  await limsSave(run)
  try {
    await limsStep()
  } catch (e) {
    await dbg(`LIMS tick error: ${e.message}`)
  } finally {
    const r2 = await limsLoad()
    if (r2) { r2.busyUntil = 0; await limsSave(r2) }
  }
}

async function limsFinish(run, status, reason) {
  run.status = status
  if (status === 'stopped') run.stopReason = reason || ''
  run.endedAt = Date.now()
  await limsSave(run)
  await chrome.alarms.clear(LIMS_ALARM)
  await limsPublish()
}

async function limsStep() {
  let run = await limsLoad()
  if (!run || run.status !== 'running') return
  const cfg = await limsGetCfg()
  if (run.idx >= run.items.length) return limsFinish(run, 'done')

  const item = run.items[run.idx]

  // Crash recovery: an item left SENDING may or may not have gone out. Never retry.
  if (item.status === 'SENDING') {
    item.status = 'UNCONFIRMED'
    item.detail = 'The browser stopped while this was being sent. Check the thread by hand; it was not retried.'
    run.idx++
    await limsSave(run)
    return limsAfter(run, false)
  }

  const now = new Date()
  const counters = await limsCounters()
  const visitsToday = await getLiVisitsToday()
  let check = BLLimits.canOpenProfile(counters, visitsToday, cfg, run.mode)
  if (check.ok && run.mode === 'send' && !BLLimits.withinHours(now, cfg)) check = { ok: false, reason: 'outside-hours' }   // METRO
  if (!check.ok) {
    run.status = 'paused'; run.pauseReason = check.reason; run.waiting = ''
    await limsSave(run)
    await chrome.alarms.clear(LIMS_ALARM)
    await dbg(`LIMS paused: ${check.reason}`)
    return limsPublish()
  }

  run.waiting = ''
  item.status = 'OPENING'
  await limsSave(run)
  if (run.mode === 'replies' || run.mode === 'dry') {
    // Messages page, no profile: spends the conversation counter, not visits.
    const c = await limsCounters(); c.convos = (c.convos || 0) + 1
    await chrome.storage.local.set({ [LIMS_CNT]: c })
  }
  // Task 55: a send run counts its LinkedIn visits where a page is really opened (Experience page, profile page), inside limsProcessItem.
  // It used to count one profile visit here, before anything was opened, so every held or failed row spent a visit it never made.

  let outcome
  try {
    outcome = await limsProcessItem(run, item, cfg)
  } catch (e) {
    outcome = { status: 'FAILED', detail: `Error: ${e.message}` }
  }

  // Reload: the user may have pressed Stop while the tab was open.
  const fresh = (await limsLoad()) || run
  const slot = fresh.items[run.idx]
  Object.assign(slot, outcome.fields || {}, { status: outcome.status, detail: outcome.detail || '', doneAt: Date.now() })
  if (outcome.status === 'NEEDS_DECISION' && fresh.status === 'running') {
    slot.status = 'NEEDS_DECISION'; delete slot.doneAt
    fresh.status = 'paused'; fresh.pauseReason = 'decision'; fresh.decisionAt = Date.now(); fresh.waiting = ''
    await limsSave(fresh)
    await limsSchedule(fresh.decisionAt + BLLimits.DECISION_WAIT_MS)
    return limsPublish()
  }
  fresh.idx = run.idx + 1
  const technical = ['FAILED', 'UNREADABLE'].includes(outcome.status) || (outcome.status === 'REVIEW' && outcome.technical)
  fresh.errStreak = technical ? (fresh.errStreak || 0) + 1 : 0
  // two focus-lost failures in a row = something keeps taking the focus: stop instead of failing the rest of the list
  fresh.focusStreak = slot.focusLost === true ? (fresh.focusStreak || 0) + 1 : 0
  await limsSave(fresh)

  if (outcome.stop) return limsFinish(fresh, 'stopped', outcome.stop)
  if (fresh.status !== 'running') return limsPublish()
  if (fresh.focusStreak >= 2) return limsFinish(fresh, 'stopped', 'focus-lost')
  if (fresh.errStreak >= 3) return limsFinish(fresh, 'stopped', 'too-many-errors')
  return limsAfter(fresh, outcome.status === 'SENT')
}

async function limsAfter(run, sent) {
  const fresh = (await limsLoad()) || run
  if (fresh.status !== 'running') return limsPublish()
  if (fresh.idx >= fresh.items.length) return limsFinish(fresh, 'done')
  const cfg = await limsGetCfg()
  const gap = sent ? BLLimits.sendGapMs(cfg, limsRand) : run.mode === 'replies' || run.mode === 'dry' ? BLLimits.replyGapMs(limsRand) : BLLimits.pauseGapMs(cfg, limsRand)
  fresh.nextAt = Date.now() + gap
  await limsSave(fresh)
  await limsSchedule(fresh.nextAt)
  await limsPublish()
}

// ── One profile ─────────────────────────────────────────────────────────────
async function limsWaitComplete(tabId, ms) {
  const end = Date.now() + ms
  while (Date.now() < end) {
    const t = await chrome.tabs.get(tabId)
    if (t.status === 'complete') return t
    await sleep(500)
  }
  return chrome.tabs.get(tabId)
}

async function limsCall(tabId, name, args) {
  const r = await chrome.scripting.executeScript({
    target: { tabId },
    func: (n, a) => window.__blLi[n](...a),
    args: [name, args || []],
  })
  return r?.[0]?.result
}

// ── Current employer: the dedicated Experience page ─────────────────────────
// The profile page loads Experience lazily and Chrome may never load it in a
// background tab. /in/<slug>/details/experience/ renders the job list as the
// page itself, so it reads reliably without scrolling or showing the tab.
// Shared by the sender and the profile scraper (background.js).
function blExperienceUrl(profileUrl) {
  const m = String(profileUrl || '').match(/linkedin\.com\/in\/([^/?#]+)/i)
  return m ? `https://www.linkedin.com/in/${m[1]}/details/experience/` : ''
}

// Tell LinkedIn's page code the tab is visible (it holds back content otherwise).
// Same override the scraper has used for profile, jobs and people pages.
function blPretendVisible(tabId) {
  return chrome.scripting.executeScript({
    target: { tabId }, world: 'MAIN', injectImmediately: true,
    func: () => {
      try {
        Object.defineProperty(document, 'visibilityState', { get: () => 'visible', configurable: true })
        Object.defineProperty(document, 'hidden', { get: () => false, configurable: true })
        document.dispatchEvent(new Event('visibilitychange'))
      } catch (_) { /* already defined */ }
    },
  }).catch(() => {})
}

async function blReadExperiencePage(profileUrl) {
  const url = blExperienceUrl(profileUrl)
  if (!url) return { loaded: false, jobs: [], why: 'no-profile-url' }
  const tab = await chrome.tabs.create({ url, active: false })
  blPretendVisible(tab.id)
  try {
    await limsWaitComplete(tab.id, 30000)
    await sleep(2500 + Math.round(limsRand() * 2000))
    blPretendVisible(tab.id)
    const now = (await chrome.tabs.get(tab.id)).url || ''
    if (/linkedin\.com\/(login|checkpoint|authwall|uas\/)/i.test(now)) return { loaded: false, jobs: [], warning: 'auth-wall' }
    await chrome.scripting.executeScript({ target: { tabId: tab.id }, files: ['li-experience.js'] })
    const r = await chrome.scripting.executeScript({ target: { tabId: tab.id }, func: () => window.__blExp.read(12000) })
    return { ...(r?.[0]?.result || { loaded: false, jobs: [], why: 'no-result' }), source: 'details-page' }
  } catch (e) {
    return { loaded: false, jobs: [], why: e.message, source: 'details-page' }
  } finally {
    try { await chrome.tabs.remove(tab.id) } catch (_) { /* already closed */ }
  }
}

// Show a tab, remember which tab was in front, return a function that switches back.
async function limsBringToFront(tabId) {
  let back = null, backWin = null
  try {
    const t = await chrome.tabs.get(tabId)
    const [front] = await chrome.tabs.query({ active: true, windowId: t.windowId })
    back = front && front.id !== tabId ? front.id : null
    try { const w = await chrome.windows.getLastFocused(); if (w && w.id !== t.windowId) backWin = w.id } catch (_) { /* no window */ }
    await chrome.tabs.update(tabId, { active: true })
    await chrome.windows.update(t.windowId, { focused: true })   // visible is not enough: LinkedIn wants focus
  } catch (_) { /* tab gone */ }
  let done = false
  return async () => {
    if (done) return
    done = true
    if (back) { try { await chrome.tabs.update(back, { active: true }) } catch (_) { /* tab gone */ } }
    if (backWin) { try { await chrome.windows.update(backWin, { focused: true }) } catch (_) { /* window gone */ } }
  }
}

// After bringing a tab forward, make sure the page itself has focus. Try a few times.
async function limsEnsureFocus(tabId) {
  let st = null
  for (let i = 0; i < 4; i++) {
    st = await limsCall(tabId, 'focusState').catch(() => null)
    if (st && st.focused && !st.hidden) return st
    try { const t = await chrome.tabs.get(tabId); await chrome.tabs.update(tabId, { active: true }); await chrome.windows.update(t.windowId, { focused: true }) } catch (_) { /* gone */ }
    await sleep(700)
  }
  return st
}

const limsShort = (s, n) => String(s || '').length > n ? String(s).slice(0, n - 1) + '…' : String(s || '')

// Open the Messages page already filtered to the person's name (not a profile)
// and read the one matching conversation. Opens a conversation (which marks it
// read); writes nothing. Used by the reply check and by the pre-send history check.
// Task 55: the Experience page read, kept 24 h per profile (chrome.storage.local), so a second message to the same person does not spend another visit.
const LIMS_EXP_CACHE = 'bl_li_exp_cache_v1', LIMS_EXP_TTL = 24 * 3600 * 1000
const limsExpKey = url => String(url || '').split('?')[0].replace(/\/?$/, '/').toLowerCase()
async function limsExpCacheGet(url) {
  try {
    const all = (await chrome.storage.local.get(LIMS_EXP_CACHE))[LIMS_EXP_CACHE] || {}
    const c = all[limsExpKey(url)]
    return c && c.page && c.page.loaded && Date.now() - c.at < LIMS_EXP_TTL ? c : null
  } catch (_) { return null }
}
async function limsExpCachePut(url, page) {
  try {
    const all = (await chrome.storage.local.get(LIMS_EXP_CACHE))[LIMS_EXP_CACHE] || {}
    const now = Date.now()
    for (const k of Object.keys(all)) if (now - (all[k].at || 0) >= LIMS_EXP_TTL) delete all[k]
    all[limsExpKey(url)] = { at: now, page: { loaded: true, source: page.source || '', jobs: (page.jobs || []).slice(0, 6) } }
    const keys = Object.keys(all); if (keys.length > 300) for (const k of keys.slice(0, keys.length - 300)) delete all[k]
    await chrome.storage.local.set({ [LIMS_EXP_CACHE]: all })
  } catch (_) { /* a cache that cannot be written is only a missed saving */ }
}

async function limsInboxLookup(name) {
  const tab = await chrome.tabs.create({ url: 'https://www.linkedin.com/messaging/?searchTerm=' + encodeURIComponent(name), active: false })
  const tabId = tab.id
  try {
    await limsWaitComplete(tabId, 45000)
    await sleep(3000 + Math.round(limsRand() * 3000))
    const url = (await chrome.tabs.get(tabId)).url || ''
    if (/linkedin\.com\/(login|checkpoint|authwall|uas\/)/i.test(url)) return { warning: 'auth-wall' }
    await chrome.scripting.executeScript({ target: { tabId }, files: ['li-limits.js', 'li-page-actions.js'] })
    return await limsCall(tabId, 'readInbox', [name])
  } finally {
    try { await chrome.tabs.remove(tabId) } catch (_) { /* already closed */ }
  }
}

const limsTail = thread => (thread?.messages || []).slice(-3).map(m => ({ from: m.from, text: limsShort(m.text, 300), time: m.time || '' }))
const limsWarnOutcome = w => w === 'auth-wall'
  ? { status: 'FAILED', detail: 'LinkedIn showed a login or security page.', stop: 'auth-wall' }
  : w === 'unusual-activity' ? { status: 'FAILED', detail: 'LinkedIn showed an unusual-activity notice.', stop: 'unusual-activity' } : null

async function limsProcessReplyItem(run, item) {
  const r = await limsInboxLookup(item.name)
  const stop = limsWarnOutcome(r?.warning); if (stop) return stop
  if (!r) return { status: 'FAILED', detail: 'The Messages page could not be read.' }
  const thread = r.thread || { readable: false, messages: [] }
  const fields = {
    threadCount: thread.messages?.length ?? 0,
    threadTail: limsTail(thread),
    threadWhy: thread.why || r.why || '', matches: r.found,
  }
  const c = BLLimits.classifyInbox(r.found, thread)
  return { status: c.status, detail: c.detail, technical: c.status === 'UNREADABLE', fields: { ...fields, reply: limsShort(c.reply, 600), replyTime: c.replyTime || '', lastFromMe: limsShort(c.lastFromMe, 300), lastFromMeTime: c.lastFromMeTime || '' } }
}

const LIMS_ME_TTL = 10 * 60 * 1000
// Name of the signed-in account, or '' when it cannot be read. Never throws.
async function limsSignedIn() {
  const list = (await chrome.storage.local.get(LIMS_ACCOUNTS))[LIMS_ACCOUNTS] || []
  const fresh = list.filter(a => Date.now() - (a.seenAt || 0) < LIMS_ME_TTL).sort((a, b) => b.seenAt - a.seenAt)[0]
  if (fresh) return fresh.name
  const tab = await chrome.tabs.create({ url: 'https://www.linkedin.com/feed/', active: false })
  try {
    await incLiVisitsToday('account check', 'https://www.linkedin.com/feed/')
    await limsWaitComplete(tab.id, 45000)
    await sleep(3000)
    await chrome.scripting.executeScript({ target: { tabId: tab.id }, files: ['li-limits.js', 'li-page-actions.js'] })
    const me = await limsCall(tab.id, 'readMe')
    if (!me?.ok) return ''
    const id = (me.slug || me.name).toLowerCase()
    const next = [...list.filter(a => a.id !== id), { id, name: me.name, seenAt: Date.now() }]
    await chrome.storage.local.set({ [LIMS_ACCOUNTS]: next })
    return me.name
  } catch (_) { return '' } finally { try { await chrome.tabs.remove(tab.id) } catch (_) { /* closed */ } }
}

async function limsProcessItem(run, item, cfg) {
  if (run.mode === 'replies') return limsProcessReplyItem(run, item)

  // 0. Hard account check before every real message (Task 47). The signed-in
  //    account is read from the last detection when it is under 10 minutes old,
  //    otherwise detected again (one feed visit).
  if (run.mode === 'send') {
    const me = await limsSignedIn()
    if (!me || !BLLimits.accountMatches(me, item.account)) {
      return { status: 'WRONG_ACCOUNT', stop: 'wrong-account', detail: `This window is signed in as ${me || 'an unknown account'}; these messages are for ${item.account || 'an account that was not named'}. Nothing was sent.` }
    }
  }

  // 1. Earlier conversations, from the Messages search (the profile's Message
  //    link only opens a blank "New message" window and shows no history).
  const words = String(item.name || '').trim().split(/\s+/).filter(w => w.length > 1)
  if (words.length < 2) return { status: 'REVIEW', technical: false, detail: 'The name in the list is incomplete, so earlier conversations could not be checked. Nothing was sent.' }
  let inbox = await limsInboxLookup(item.name)
  // P11 Part B (DevScout item 55d, "Miroslav Pražma"): nothing found -> search again with the name in plain letters ("Prazma")
  const plainName = BLLimits.asciiName(item.name)
  if (inbox && inbox.found === 0 && !inbox.rowsSeen && plainName !== item.name) {
    const again = await limsInboxLookup(plainName)
    if (again && (again.found > 0 || again.rowsSeen > 0)) inbox = { ...again, plainSearch: plainName }
  }
  if (run.mode === 'send') { const c = await limsCounters(); c.convos = (c.convos || 0) + 1; await chrome.storage.local.set({ [LIMS_CNT]: c }) }
  const stopIn = limsWarnOutcome(inbox?.warning); if (stopIn) return stopIn
  if (!inbox) return { status: 'REVIEW', technical: true, detail: 'The Messages page could not be read, so earlier conversations were not checked. Nothing was sent.' }
  if (inbox.found > 1) return { status: 'HOLD_THREAD', detail: `${inbox.found} conversations in Messages match this name. Check by hand before sending.`, fields: { matches: inbox.found } }
  if (inbox.found === 0 && inbox.rowsSeen > 0) return { status: 'HOLD_THREAD', detail: `Messages search found ${inbox.rowsSeen} conversation(s) with a similar name but none exactly "${item.name}". Check by hand before sending.`, fields: { matches: 0 } }
  let thread = inbox.found === 0 ? { readable: true, messages: [] } : (inbox.thread || { readable: false, messages: [] })
  if (inbox.found === 0 && inbox.why) thread = { readable: false, messages: [], why: inbox.why }
  const histFields = { threadCount: thread.messages?.length ?? 0, threadTail: limsTail(thread), threadWhy: thread.why || inbox.why || '', matches: inbox.found }
  if (thread.readable !== false && thread.messages.length) {
    // Task 47: only an existing/mixed campaign AND a per-lead approval lets a thread through.
    const g = BLLimits.threadGate(run.type, item.approvedThread === true, thread.messages, Date.now(), { ours: item.ours, metro: item.metro === true })
    if (g) {
      if (g.needsDecision && run.mode === 'send') {
        // Mixed run, real send, a chat the dry run did not see: ask, never send.
        return { status: 'NEEDS_DECISION', detail: g.detail, fields: { ...histFields, needsDecision: true, decisionInfo: BLLimits.decisionInfo(thread.messages) } }
      }
      // P11 A 3: a REPLIED gate carries their message, so the backend stores it as a reply (every channel of the company stops)
      return { status: g.status, detail: g.detail, fields: { ...histFields, needsDecision: !!g.needsDecision, ...(g.replied ? { reply: limsShort(g.reply, 600), replyTime: g.replyTime || '', wroteFirst: !!g.wroteFirst } : {}) } }
    }
  }
  if (thread.readable === false) return { status: 'REVIEW', technical: true, detail: 'Could not read the conversation in Messages, so nothing was sent.', fields: histFields }
  // A dry run stops here: it never opens the profile, so repeated dry runs do not
  // show up as repeated profile views. Connection and employer are checked on the
  // one profile visit the real send makes.
  if (run.mode === 'dry') {
    // An approved earlier conversation (Existing campaign, or Mixed with Send chosen) passes the gate: say so, never "no earlier conversation".
    if (thread.messages.length) return { status: 'WOULD_SEND', detail: `${BLLimits.threadSummary(thread.messages)}. Approved to send into it (${run.type === 'existing' ? 'Existing campaign' : 'Send chosen in the Mixed review'}). Profile not opened in a dry run; connection and employer are checked when sending.`, fields: histFields }
    return { status: 'WOULD_SEND', detail: 'No earlier conversation in Messages. Profile not opened in a dry run; connection and employer are checked when sending.', fields: histFields }
  }
  await sleep(4000 + Math.round(limsRand() * 4000))

  // 2. Where they work now: the Experience page (a role dated "... - Present").
  // Task 55 (30 Nov 2026): visits per message. A row with a conversation (it is a 1st-degree connection) sent by the background (cdp) path
  // is written from the Messages pane, so it needs neither the profile page nor, when it was read in the last 24 h, the Experience page again.
  const cdpMode = (cfg.sendMode || 'cdp') === 'cdp'
  const hasConversation = (thread.messages || []).length > 0
  let expPage = null, expFromCache = false
  if (item.company) {
    if (run.mode === 'send' && cdpMode && hasConversation) { const c = await limsExpCacheGet(item.url); if (c) { expPage = c.page; expFromCache = true; expPage.cachedAgeH = Math.round((Date.now() - c.at) / 360000) / 10 } }
    if (!expPage) {
      expPage = await blReadExperiencePage(item.url)
      const visits = await incLiVisitsToday('experience page', item.url)
      notify({ type: 'BL_LI_VISITS_UPDATE', count: visits, cap: cfg.visitCapDay })
      const stopE = limsWarnOutcome(expPage?.warning); if (stopE) return stopE
      if (expPage && expPage.loaded) await limsExpCachePut(item.url, expPage)
      await sleep(3000 + Math.round(limsRand() * 3000))
    }
  }
  // The profile page is skipped only when: a real send, background path, a conversation exists (so 1st degree), and the employer check has what it needs.
  const skipProfile = run.mode === 'send' && cdpMode && hasConversation && (!item.company || !!(expPage && expPage.loaded))

  // 3. The profile: still connected, then send from it.
  let tabId = null
  const openProfileTab = async () => {
    const visits = await incLiVisitsToday('profile', item.url)
    notify({ type: 'BL_LI_VISITS_UPDATE', count: visits, cap: cfg.visitCapDay })
    const tab = await chrome.tabs.create({ url: item.url, active: false })
    tabId = tab.id
    blPretendVisible(tabId)
    const t = await limsWaitComplete(tabId, 45000)
    await sleep(4000 + Math.round(limsRand() * 4000))
    const url = (await chrome.tabs.get(tabId)).url || t.url || ''
    if (/linkedin\.com\/(login|checkpoint|authwall|uas\/)/i.test(url)) return { status: 'FAILED', detail: 'LinkedIn showed a login or security page.', stop: 'auth-wall' }
    await chrome.scripting.executeScript({ target: { tabId }, files: ['li-limits.js', 'li-experience.js', 'li-page-actions.js'] })
    blPretendVisible(tabId)
    return null
  }
  try {
    let profile
    if (skipProfile) {
      // 1st degree is known from the conversation; the Experience page (fresh) answers the employer question. The Message button is not needed: the thread is opened from Messages.
      profile = { name: item.name, currentCompany: '', headline: '', degree: '1st', hasMessageButton: true, topCardFound: true, experience: expPage, diag: { profileSkipped: true } }
    } else {
      const bad = await openProfileTab(); if (bad) return bad
      profile = await limsCall(tabId, 'readProfile', [{ experience: !(expPage && expPage.loaded) }])
      const stopP = limsWarnOutcome(profile?.warning); if (stopP) return stopP
      if (!profile) return { status: 'FAILED', detail: 'The profile page could not be read.' }
      if (expPage && expPage.loaded) profile.experience = expPage
    }

    const fields = { ...histFields, seenName: profile.name, seenCompany: profile.currentCompany, seenHeadline: limsShort(profile.headline, 160), seenDegree: profile.degree || '', diag: profile.diag || null, seenJobs: profile.experience?.jobs || [], profileSkipped: skipProfile, experienceFromCache: expFromCache, experienceLoaded: !!profile.experience?.loaded, experienceSource: profile.experience?.source || (profile.experience?.loaded ? 'profile-page' : ''), experienceWhy: profile.experience?.why || '' }

    const d = BLLimits.decideSend(profile, thread, item.company, { type: run.type, approvedThread: item.approvedThread === true, ours: item.ours, metro: item.metro === true })
    if (d.status !== 'OK') {
      const ex = profile.experience || {}
      const note = item.company && !ex.loaded ? ` [Experience page: ${ex.why || (ex.empty ? 'no dated roles' : 'did not load')}]` : ''
      return { status: d.status, detail: d.detail + note, technical: d.status === 'REVIEW' && d.technical === true, fields: d.replied ? { ...fields, reply: limsShort(d.reply, 600), replyTime: d.replyTime || '', wroteFirst: !!d.wroteFirst } : fields }
    }
    if (run.mode === 'dry') return { status: 'WOULD_SEND', detail: d.detail, fields }

    // Send. Re-check the message caps right before the keystrokes.
    const counters = await limsCounters()
    const ok = BLLimits.canOpenProfile(counters, await getLiVisitsToday(), cfg, 'send')
    if (!ok.ok) return { status: 'SKIPPED_CAP', detail: BLLimits.REASON_TEXT[ok.reason] || ok.reason, fields }

    const cur = await limsLoad()
    cur.items[run.idx].status = 'SENDING'
    await limsSave(cur)

    // Sending needs the tab in front: Chrome does not draw LinkedIn's message
    // window, and typing is unreliable, in a tab nobody is looking at. Bring the
    // profile tab forward for the send only, then switch back.
    // Background send (30 Nov 2026, Oleh): the tab stays in the background and the whole message is
    // pasted at once, so the run never takes over the screen and cannot lose focus to another app.
    // The line-for-line check in typeAndSend still guards the text. If LinkedIn does not open its
    // message window in a background tab, this one item falls back to the old way (tab in front, typed).
    // Task 54: sendMode 'cdp' (default) drives the tab through chrome.debugger, in the background.
    if ((cfg.sendMode || 'cdp') === 'cdp') {
      const cdp = BLCdp.create(chrome.debugger)
      // Existing / Mixed campaigns write into the earlier conversation, so they open it from Messages even when
      // the thread read came back empty (30 Nov 2026: rows with a visible history were read as "no conversation").
      // If Messages does not show exactly one matching conversation, fall back to the profile's Message button.
      const hasThread = (thread.messages || []).length > 0 || run.type === 'existing' || run.type === 'mixed'
      let how0 = hasThread ? 'thread' : 'profile-button'
      let r, msgTab = null, paneRead = null
      try {
        if (hasThread) {
          msgTab = (await chrome.tabs.create({ url: 'https://www.linkedin.com/messaging/?searchTerm=' + encodeURIComponent(item.name), active: false })).id
          await limsWaitComplete(msgTab, 45000); await sleep(4000)
          await chrome.scripting.executeScript({ target: { tabId: msgTab }, files: ['li-limits.js', 'li-page-actions.js'] })
          r = await BLCdp.sendViaCdp(cdp, msgTab, { path: 'thread', name: item.name, text: item.text, wait: sleep, call: (fn, a) => limsCall(msgTab, fn, a) })
          const c2 = await limsCounters(); c2.convos = (c2.convos || 0) + 1; await chrome.storage.local.set({ [LIMS_CNT]: c2 })
          if (!r.ok && r.stage === 'no-thread-row') { await dbg('LIMS cdp: no single thread row for', item.name, JSON.stringify(r.seen || {}), '-> profile button'); how0 = 'profile-button (no thread row)'; r = null }
        }
        if (!r && tabId == null) { const bad = await openProfileTab(); if (bad) return bad }
        if (!r) r = await BLCdp.sendViaCdp(cdp, tabId, { path: 'profile-button', name: item.name, text: item.text, wait: sleep, call: (fn, a) => limsCall(tabId, fn, a) })
        if (!r.ok && r.stage === 'no-message-button' && msgTab == null) {
          // Stray item 5 (30 Nov 2026): the profile showed no Message button to the tab (buttons seen are saved on the row). The person is 1st degree (checked above),
          // so try their conversation from the Messages search, the page the reply check already uses. If there is no conversation, nothing is sent.
          await dbg('LIMS cdp: no Message button for', item.name, JSON.stringify(r.seen || {}), '-> Messages search')
          const seenBefore = r.seen
          msgTab = (await chrome.tabs.create({ url: 'https://www.linkedin.com/messaging/?searchTerm=' + encodeURIComponent(item.name), active: false })).id
          await limsWaitComplete(msgTab, 45000); await sleep(4000)
          await chrome.scripting.executeScript({ target: { tabId: msgTab }, files: ['li-limits.js', 'li-page-actions.js'] })
          const r2 = await BLCdp.sendViaCdp(cdp, msgTab, { path: 'thread', name: item.name, text: item.text, wait: sleep, call: (fn, a) => limsCall(msgTab, fn, a) })
          const c3 = await limsCounters(); c3.convos = (c3.convos || 0) + 1; await chrome.storage.local.set({ [LIMS_CNT]: c3 })
          if (r2.ok || r2.stage !== 'no-thread-row') { r = { ...r2, seen: { ...(r2.seen || {}), profileButtons: seenBefore && seenBefore.buttons } }; how0 = 'thread (profile had no Message button)' }
          else r = { ...r, seen: { ...seenBefore, messagesSearch: 'no conversation row' } }
        }
        await dbg('LIMS cdp send', item.name, how0, r.ok ? 'ok' : r.stage, JSON.stringify(r.seen || {}))
        // Task 55: the Messages pane that sent the message is still open: confirm from it, no second Messages page.
        if (r.ok && msgTab != null && how0.startsWith('thread')) {
          await sleep(4000)
          try { paneRead = await limsCall(msgTab, 'readOpenPane', [item.name]) } catch (_) { paneRead = null }
        }
      } finally { if (msgTab) { try { await chrome.tabs.remove(msgTab) } catch (_) { /* closed */ } } }
      const sf = { ...fields, sendMode: 'cdp', openPath: how0, stage: r.stage, seen: r.seen }
      if (!r.ok) return { status: 'FAILED', detail: 'Not sent: ' + (BLCdp.STAGE_TEXT[r.stage] || r.stage) + (r.why ? ' (' + r.why + ')' : '') + '. Nothing was sent.', fields: sf }
      {
        const pm = paneRead && paneRead.readable !== false ? (paneRead.messages || []) : [], pl = pm[pm.length - 1]
        if (pl && pl.from === 'me' && BLLimits.sameStart(item.text, pl.text)) {
          counters.msgs++; counters.msgsWeek++
          await chrome.storage.local.set({ [LIMS_CNT]: counters })
          return { status: 'SENT', detail: 'Sent (cdp, ' + how0 + '). Confirmed in the open Messages pane.', fields: { ...sf, sentAt: Date.now(), sentHow: 'cdp', confirmedFrom: 'pane' } }
        }
      }
      await sleep(5000)
      const chk = await limsInboxLookup(item.name)
      const msgs = chk?.thread?.messages || [], last = msgs[msgs.length - 1]
      if (chk && chk.found === 1 && last && last.from === 'me' && BLLimits.sameStart(item.text, last.text)) {
        counters.msgs++; counters.msgsWeek++
        await chrome.storage.local.set({ [LIMS_CNT]: counters })
        return { status: 'SENT', detail: 'Sent (cdp, ' + how0 + '). Confirmed in Messages.', fields: { ...sf, sentAt: Date.now(), sentHow: 'cdp' } }
      }
      return { status: 'UNCONFIRMED', detail: 'Send was clicked (cdp, ' + how0 + ') but the message was not found in Messages. Check by hand; it was not retried.', fields: sf }
    }
    const bg = cfg.bgSend !== false
    let restore = async () => {}
    let opened, sent, focusAtStart = null, how = bg ? 'background' : 'front'
    try {
      if (bg) {
        blPretendVisible(tabId)
        await sleep(1500)
        try { if (await limsCall(tabId, 'closeBubbles')) await sleep(900) } catch (_) { /* nothing to close */ }
        opened = await limsCall(tabId, 'openComposer', [item.name])
        if (!opened?.opened) { how = 'front (background window did not open)'; await dbg('LIMS bg composer did not open, falling back to front', item.name) }
      }
      if (!opened?.opened) {
        restore = await limsBringToFront(tabId)
        await sleep(1500)
        focusAtStart = await limsEnsureFocus(tabId)
        try { if (await limsCall(tabId, 'closeBubbles')) await sleep(900) } catch (_) { /* nothing to close */ }
        opened = await limsCall(tabId, 'openComposer', [item.name])
      }
      if (opened?.opened) {
        await sleep(800 + Math.round(limsRand() * 1200))
        const plan = how === 'background' ? null : BLLimits.typingPlan(item.text, cfg.typeWpm)
        sent = await limsCall(tabId, 'typeAndSend', [item.text, item.name, plan])
        await dbg('LIMS send', item.name, how, sent && (sent.ok ? 'ok' : sent.stage + ' ' + (sent.why || '')))
      }
    } finally {
      if (!(opened?.opened)) await restore()
    }
    if (!opened?.opened) {
      const why = [opened?.reason || 'unknown', opened?.seen?.length ? 'windows: ' + opened.seen.join('; ') : 'no message windows', opened?.hidden ? 'tab hidden' : 'tab visible', opened?.focused === false ? 'not focused' : '', opened?.path ? 'page ' + opened.path : '', opened?.control ? 'clicked ' + opened.control : '', focusAtStart && focusAtStart.focused === false ? 'no focus even after raising the window' : ''].filter(Boolean).join(', ')
      return { status: 'FAILED', detail: `The message window did not open (${why}). Nothing was sent.`, fields: { ...fields, sendMode: 'legacy', openPath: how, stage: 'open', seen: { reason: opened?.reason || 'unknown', buttons: opened?.buttons || opened?.labels || null, windows: opened?.seen || [], control: opened?.control || '', hidden: !!opened?.hidden, focused: opened?.focused !== false, path: opened?.path || '' } } }
    }
    await sleep(1200)
    try { await limsCall(tabId, 'closeComposer') } catch (_) { /* closed below */ }
    await restore()
    if (sent?.ok) {
      counters.msgs++; counters.msgsWeek++
      await chrome.storage.local.set({ [LIMS_CNT]: counters })
      return { status: 'SENT', detail: `Sent and confirmed in the thread (${how}).`, fields: { ...fields, sentAt: Date.now(), sentHow: how } }
    }
    if (sent?.stage === 'unconfirmed') {
      // The chat window did not show the message. Look in Messages before calling it unconfirmed:
      // the message may well have gone out. Reads only, and the message is never re-sent.
      const dg = sent.diag ? ` [window: ${sent.diag.window ? 'open' : 'gone'}, messages ${sent.diag.before} -> ${sent.diag.after}${sent.diag.why ? ', ' + sent.diag.why : ''}, text left in box ${sent.diag.composerLeft}, ${sent.diag.focused ? 'focused' : 'not focused'}${sent.diag.tail?.length ? ', last: ' + sent.diag.tail.join(' | ') : ''}]` : ''
      try {
        await sleep(4000)
        const chk = await limsInboxLookup(item.name)
        const c2 = await limsCounters(); c2.convos = (c2.convos || 0) + 1; await chrome.storage.local.set({ [LIMS_CNT]: c2 })
        const msgs = chk?.thread?.messages || []
        const last = msgs[msgs.length - 1]
        if (chk && chk.found === 1 && last && last.from === 'me' && BLLimits.sameStart(item.text, last.text)) {
          const cnt = await limsCounters(); cnt.msgs++; cnt.msgsWeek++
          await chrome.storage.local.set({ [LIMS_CNT]: cnt })
          return { status: 'SENT', detail: 'Sent. The chat window did not show it, but it is the last message in this conversation in Messages.', fields: { ...fields, sentAt: Date.now() } }
        }
        return { status: 'UNCONFIRMED', detail: `The send button was pressed but the message could not be found in the thread, in the chat window or in Messages (${chk ? (chk.found === 1 ? 'conversation found, last message ' + (last ? 'from ' + last.from : 'none') : chk.found + ' conversations match the name') : 'Messages not readable'}). Check by hand; it was not retried.${dg}`, fields }
      } catch (e) {
        return { status: 'UNCONFIRMED', detail: `The send button was pressed but the message did not appear in the chat window, and Messages could not be checked (${e.message}). Check by hand; it was not retried.${dg}`, fields }
      }
    }
    // Task 50 item 29: Chrome lost the typing focus (another window or app took it). Counted on the run: two in a row stop it with a plain message.
    const focusLost = sent?.why === 'focus-lost'
    return { status: 'FAILED', detail: focusLost ? 'Not sent: Chrome lost the typing focus (another window or app took it). Nothing was sent.' : `Not sent (${sent?.stage || 'unknown'}${sent?.why ? ': ' + sent.why : ''}${sent?.recipients?.length ? ', saw ' + sent.recipients.join(', ') : ''}).`, fields: focusLost ? { ...fields, focusLost: true } : fields }
  } finally {
    if (tabId != null) {
      try { await limsCall(tabId, 'closeComposer') } catch (_) { /* tab may be gone */ }
      try { await chrome.tabs.remove(tabId) } catch (_) { /* already closed */ }
    }
  }
}

// ── Message entry point (called from background.js handleMsg) ───────────────
async function limsHandle(msg) {
  switch (msg.type) {
    case 'BL_LIMS_START':   return limsStart(msg)
    case 'BL_LIMS_STOP':    return limsStop()
    case 'BL_LIMS_RESUME':  return limsResume()
    case 'BL_LIMS_DECIDE':  return limsDecide(msg)
    case 'BL_LIMS_CLEAR':   return limsClear()
    case 'BL_LIMS_GET':     return limsPublish()
    case 'BL_LIMS_DETECT_ACCOUNT': return limsDetectAccount()
    case 'BL_LIMS_SET_CFG': await limsSetCfg(msg.cfg || {}); return limsPublish()
  }
}
