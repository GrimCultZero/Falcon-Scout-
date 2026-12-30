// Restart button (Task 13.3, owner 2026-12-09): the logic behind components/RestartButton.jsx, without React.
// The backend side is api/admin_restart.py + tools/launcher/restart_falcon.py; tests/restart-button.test.js.
//
// Flow: GET /health (same origin: it carries the admin token and the backend's boot id) -> confirm dialog (says
// first if a catch-up scan or a Claude call is running) -> POST /admin/restart with the token -> full-page overlay,
// /health polled every 3 s -> reload once /health answers with a NEW boot id and the page server serves again ->
// after 120 s: "Restart did not finish - check restart.log".

export const RESTART_POLL_MS = 3000
export const RESTART_TIMEOUT_MS = 120000
// Task 25.6: not back after this long = the page says so, with the reason, and keeps checking until RESTART_TIMEOUT_MS
export const RESTART_LATE_MS = 60000
export const HEALTH_TIMEOUT_MS = 6000
export const POST_TIMEOUT_MS = 10000
export const RESTART_LOG_PATH = 'C:\\Users\\syzov\\Scripts\\falconscout-logs\\restart.log'
export const TOKEN_HEADER = 'X-Falcon-Admin-Token'
export const CONFIRM_TEXT = "Restart Falcon Scout's backend and page server? About 30 seconds. The CLI bridge is not restarted."
export const TIMEOUT_TEXT = 'Restart did not finish - check restart.log'

/** What is running that a restart would cut off. scan = the catch-up store's scan; health = GET /health's JSON. */
export function busyLines({ scan = null, health = null } = {}) {
  const out = []
  if (scan && (scan.phase === 'running' || scan.phase === 'stopping')) {
    out.push(`A catch-up scan is running (${scan.done} of ${scan.total} done). A restart stops it; every score already saved is kept.`)
  }
  const n = Number(health && health.busy && health.busy.claude_calls) || 0
  if (n > 0) {
    out.push(`${n} Claude call${n === 1 ? ' is' : 's are'} in progress (a letter, an analysis or a scan step). `
      + `The backend lets ${n === 1 ? 'it' : 'them'} finish for up to 20 s, then stops anyway.`)
  }
  return out
}

/** One poll of the overlay: 'reload' when a NEW backend answers and the page server serves; 'timeout' after 120 s. */
export function pollVerdict({ startedAt, now, prevBoot, health, pageOk }) {
  const boot = health && health.admin && health.admin.boot_id
  if (boot && boot !== prevBoot && pageOk) return 'reload'
  if (now - startedAt >= RESTART_TIMEOUT_MS) return 'timeout'
  return 'wait'
}

// A request that never answers used to leave the dialog on "Restart" with nothing happening: every call here has a limit.
async function _limited(fetch, url, opts, ms) {
  const ctl = typeof AbortController !== 'undefined' ? new AbortController() : null
  let timer
  const late = new Promise((_, no) => { timer = setTimeout(() => { if (ctl) ctl.abort(); no(new Error(`no answer in ${Math.round(ms / 1000)} s`)) }, ms) })
  try { return await Promise.race([fetch(url, ctl ? { ...opts, signal: ctl.signal } : opts), late]) } finally { clearTimeout(timer) }
}

/** GET /health without the cache. Never throws: {ok:false} while the backend or the page server is down. `step` (open, wait,
 *  go) is in the address only so the backend's own log shows which press reached it. */
export async function readHealth(fetch, step = '', ms = HEALTH_TIMEOUT_MS) {
  try {
    const r = await _limited(fetch, `/health?t=${Date.now()}${step ? `&restart=${step}` : ''}`, { cache: 'no-store' }, ms)
    if (!r.ok) return { ok: false, status: r.status, health: null }
    return { ok: true, status: r.status, health: await r.json() }
  } catch (e) {
    return { ok: false, status: 0, health: null, error: String((e && e.message) || e) }
  }
}

/** The page server (vite preview on :5180) serves the app again. */
export async function pageServes(fetch) {
  try {
    const r = await fetch(`/?restart-check=${Date.now()}`, { cache: 'no-store' })
    if (!r.ok) return false
    const t = await r.text()
    return /id=["']root["']/.test(t)
  } catch {
    return false
  }
}

/** POST /admin/restart with the token from /health. Returns {ok, status, body, error}. */
export async function requestRestart(fetch, token, ms = POST_TIMEOUT_MS) {
  if (!token) {
    return { ok: false, status: 0, error: 'The backend did not hand over a restart token: it runs code from before the '
      + 'Restart button, or this page is not the app on :5180. Close the Falcon Scout windows and press the Stream Deck button instead.' }
  }
  try {
    const r = await _limited(fetch, '/admin/restart', { method: 'POST', headers: { [TOKEN_HEADER]: token } }, ms)
    let body = null
    try { body = await r.json() } catch { /* empty */ }
    if (r.status === 202) return { ok: true, status: 202, body }
    return { ok: false, status: r.status, body, error: (body && body.detail) || `the backend answered HTTP ${r.status}` }
  } catch (e) {
    return { ok: false, status: 0, error: `the backend did not answer: ${String((e && e.message) || e)}` }
  }
}

/**
 * One press of "Restart" (Task 25.6), start to finish: read /health, send the request, and once more when it got lost on the way
 * (the backend joins a second request within a minute to the restart already running, so nothing restarts twice). Never throws and
 * always ends: {ok:true, prevBoot} or {ok:false, error}.
 */
export async function pressRestart(fetch, { healthMs = HEALTH_TIMEOUT_MS, postMs = POST_TIMEOUT_MS } = {}) {
  try {
    let h = await readHealth(fetch, 'go', healthMs)
    if (!h.ok) h = await readHealth(fetch, 'go2', healthMs)
    if (!h.ok) return { ok: false, error: `the backend did not answer (${h.error || `HTTP ${h.status}`}). If its window is closed, use the Stream Deck button.` }
    let admin = h.health && h.health.admin
    let res = await requestRestart(fetch, admin && admin.token, postMs)
    if (!res.ok && admin && admin.token && (res.status === 0 || res.status === 403 || res.status >= 500)) {
      const again = await readHealth(fetch, 'retry', healthMs)
      const a2 = again.health && again.health.admin
      if (a2 && a2.boot_id && a2.boot_id !== admin.boot_id) {
        // another backend answers already: either the first request did restart it, or it restarted by itself meanwhile
        if (res.status === 0) return { ok: true, prevBoot: admin.boot_id, health: again.health }
        admin = a2
      }
      if (a2 && a2.token) res = await requestRestart(fetch, a2.token, postMs)
    }
    if (!res.ok) return { ok: false, error: res.error }
    return { ok: true, prevBoot: admin.boot_id, health: h.health }
  } catch (e) {
    return { ok: false, error: String((e && e.message) || e) }
  }
}

/** After RESTART_LATE_MS: why the app is not back yet, from what the last poll saw. '' before that. */
export function lateReason({ startedAt, now, prevBoot, health, pageOk }) {
  if (now - startedAt < RESTART_LATE_MS) return ''
  const admin = health && health.admin
  const last = admin && admin.restart_last ? ` Last line in restart.log: "${admin.restart_last}"` : ''
  if (!health) return 'The backend was stopped but has not come back yet. Look at the backend window, or in restart.log.'
  if (admin && admin.boot_id === prevBoot) return `The old backend is still running: it was not stopped.${last}`
  if (!pageOk) return `The new backend is up, but the page server on :5180 does not serve the page yet.${last}`
  return `The restart is taking longer than usual.${last}`
}
