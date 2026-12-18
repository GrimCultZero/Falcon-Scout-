// P11 Part B (DevScout items 42a, 42d): the page's errors go to the backend (POST /metro/client-log), which keeps the last 500 in
// metro-client-errors.local.json. Addresses are replaced before sending; at most 20 entries a minute and the same message once per
// 10 s, so a loop of errors cannot flood it. A main-thread freeze over 5 s is logged too (what ran is not known, only how long).
const API = '/metro'
const RATE_MAX = 20
let sentTimes = []
const lastByMsg = new Map()

export function scrub(text) {
  return String(text ?? '')
    .replace(/[A-Za-z0-9._%+'-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/g, '<email>')
    .replace(/https?:\/\/(?!localhost|127\.0\.0\.1)[^\s)"']+/g, '<url>')
    .slice(0, 4000)
}

// may this entry go now? (pure: tests pass `now`)
export function allowed(message, now = Date.now()) {
  sentTimes = sentTimes.filter((t) => now - t < 60000)
  if (sentTimes.length >= RATE_MAX) return false
  const last = lastByMsg.get(message)
  if (last && now - last < 10000) return false
  sentTimes.push(now)
  lastByMsg.set(message, now)
  return true
}

export function sendClientLog(entry, { fetchFn = typeof fetch !== 'undefined' ? fetch : null, now = Date.now() } = {}) {
  const e = { ...entry, message: scrub(entry.message), stack: scrub(entry.stack), componentStack: scrub(entry.componentStack),
    at: new Date(now).toISOString(), hash: typeof location !== 'undefined' ? location.hash : '' }
  if (!fetchFn || !allowed(e.message, now)) return false
  try {
    fetchFn(`${API}/client-log`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(e) }).catch(() => {})
  } catch (_) { /* never throws from here */ }
  return true
}

// window errors, rejected promises and freezes over 5 s; called once from main.jsx
export function installClientLog(win = typeof window !== 'undefined' ? window : null) {
  if (!win || win.__metroClientLog) return false
  win.__metroClientLog = true
  win.addEventListener('error', (ev) => sendClientLog({ kind: 'error', message: ev.message || String(ev.error || ''), stack: String(ev.error?.stack || '') }))
  win.addEventListener('unhandledrejection', (ev) => sendClientLog({ kind: 'promise', message: String(ev.reason?.message || ev.reason || ''), stack: String(ev.reason?.stack || '') }))
  let last = Date.now()
  win.setInterval(() => {
    const now = Date.now()
    if (now - last > 6000 && !win.document?.hidden) sendClientLog({ kind: 'freeze', message: `the page did not respond for ${Math.round((now - last - 1000) / 1000)} s` })
    last = now
  }, 1000)
  return true
}
