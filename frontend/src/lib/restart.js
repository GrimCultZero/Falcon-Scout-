// Restart button (Task 13.3, owner 2026-12-09): the logic behind components/RestartButton.jsx, without React.
// The backend side is api/admin_restart.py + tools/launcher/restart_falcon.py; tests/restart-button.test.js.
//
// Flow: GET /health (same origin: it carries the admin token and the backend's boot id) -> confirm dialog (says
// first if a catch-up scan or a Claude call is running) -> POST /admin/restart with the token -> full-page overlay,
// /health polled every 3 s -> reload once /health answers with a NEW boot id and the page server serves again ->
// after 120 s: "Restart did not finish - check restart.log".

export const RESTART_POLL_MS = 3000
export const RESTART_TIMEOUT_MS = 120000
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

/** GET /health without the cache. Never throws: {ok:false} while the backend or the page server is down. */
export async function readHealth(fetch) {
  try {
    const r = await fetch(`/health?t=${Date.now()}`, { cache: 'no-store' })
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
export async function requestRestart(fetch, token) {
  if (!token) {
    return { ok: false, status: 0, error: 'The backend did not hand over a restart token: it runs code from before the '
      + 'Restart button, or this page is not the app on :5180. Close the Falcon Scout windows and press the Stream Deck button instead.' }
  }
  try {
    const r = await fetch('/admin/restart', { method: 'POST', headers: { [TOKEN_HEADER]: token } })
    let body = null
    try { body = await r.json() } catch { /* empty */ }
    if (r.status === 202) return { ok: true, status: 202, body }
    return { ok: false, status: r.status, body, error: (body && body.detail) || `the backend answered HTTP ${r.status}` }
  } catch (e) {
    return { ok: false, status: 0, error: `the backend did not answer: ${String((e && e.message) || e)}` }
  }
}
