// "⟳ Restart" in the header, next to the health chips (Task 13.3). Logic: lib/restart.js.
// Restarts the backend and the page server (never the CLI bridge) through POST /admin/restart, then shows a full-page
// overlay and reloads the page once a NEW backend answers and the page server serves again.
// P12 Part C (Oleh, 19 Dec): the dialog and the overlay are drawn in document.body (a portal), so they never inherit the header's
// `white-space: nowrap` (Metro's header has it: "Could not restart: ..." ran far outside the white box); every line in the box wraps,
// a long one (a path, a JSON error) breaks anywhere, and a very long error scrolls inside the box. On the Metro side (tone="metro")
// the error is deep orange, never red (METRO_PLAN minor fix 7).
import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import {
  busyLines, pollVerdict, readHealth, pageServes, requestRestart,
  CONFIRM_TEXT, TIMEOUT_TEXT, RESTART_LOG_PATH, RESTART_POLL_MS,
} from '../lib/restart'
import { catchUpScanState } from './CatchUpScan'

const f = (...a) => window.fetch(...a)

export const ERROR_COLOR = { falcon: '#ef4444', metro: '#F2711C' }

export default function RestartButton({ tone = 'falcon' }) {
  // null | 'confirm' | 'waiting' (for the busy work to end) | 'sending' | 'restarting' | 'timeout' | 'error'
  const [phase, setPhase] = useState(null)
  const [busy, setBusy] = useState([])
  const [error, setError] = useState(null)
  const [elapsed, setElapsed] = useState(0)
  const restart = useRef({ startedAt: 0, prevBoot: null })

  const look = async () => {
    const h = await readHealth(f)
    const lines = busyLines({ scan: catchUpScanState().scan, health: h.health })
    setBusy(lines)
    return { h, lines }
  }

  const open = async () => { setError(null); setPhase('confirm'); await look() }

  const go = async () => {
    setPhase('sending')
    const { h } = await look()
    const admin = h.health && h.health.admin
    const res = await requestRestart(f, admin && admin.token)
    if (!res.ok) { setError(res.error); setPhase('error'); return }
    restart.current = { startedAt: Date.now(), prevBoot: admin.boot_id }
    setElapsed(0)
    setPhase('restarting')
  }

  // "Wait": check every 3 s, restart by itself once nothing is running any more.
  useEffect(() => {
    if (phase !== 'waiting') return undefined
    const id = setInterval(async () => { const { lines } = await look(); if (!lines.length) go() }, RESTART_POLL_MS)
    return () => clearInterval(id)
  }, [phase])

  // The overlay's poll.
  useEffect(() => {
    if (phase !== 'restarting') return undefined
    let stopped = false
    const tick = async () => {
      const { startedAt, prevBoot } = restart.current
      setElapsed(Math.round((Date.now() - startedAt) / 1000))
      const h = await readHealth(f)
      const pageOk = h.ok ? await pageServes(f) : false
      if (stopped) return
      const v = pollVerdict({ startedAt, now: Date.now(), prevBoot, health: h.health, pageOk })
      if (v === 'reload') { stopped = true; window.location.reload() }
      else if (v === 'timeout') { stopped = true; setPhase('timeout') }
    }
    const id = setInterval(tick, RESTART_POLL_MS)
    return () => { stopped = true; clearInterval(id) }
  }, [phase])

  const box = { background: 'var(--bg, #fff)', color: 'var(--text, #0b1f3b)', border: '1px solid var(--border, #d6e2ea)', borderRadius: 10,
    padding: '18px 20px', width: 'min(520px, 90vw)', boxSizing: 'border-box', maxWidth: '90vw', maxHeight: '85vh', overflowY: 'auto',
    display: 'flex', flexDirection: 'column', gap: 10, fontFamily: 'Inter, sans-serif', whiteSpace: 'normal', overflowWrap: 'anywhere',
    wordBreak: 'break-word', textAlign: 'left' }
  const inBody = (node) => (typeof document !== 'undefined' && document.body ? createPortal(node, document.body) : node)
  const veil = { position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.5)', zIndex: 3000, display: 'flex', alignItems: 'center', justifyContent: 'center' }

  return (
    <>
      <button data-testid="restart-button" onClick={open} disabled={!!phase && phase !== 'error'}
        title="Restart the backend and the page server (like closing the windows and pressing the Stream Deck button). The CLI bridge is not restarted."
        style={{ fontSize: 10.5, padding: '2px 8px', borderRadius: 4, cursor: 'pointer', background: 'transparent',
          border: '1px solid rgba(255,255,255,0.18)', color: 'rgba(255,255,255,0.62)', fontFamily: 'Inter, sans-serif', whiteSpace: 'nowrap' }}>
        ⟳ Restart
      </button>

      {(phase === 'confirm' || phase === 'waiting' || phase === 'sending' || phase === 'error') && inBody(
        <div data-testid="restart-confirm" style={veil}>
          <div style={box}>
            <div style={{ fontSize: 14, fontWeight: 700 }}>Restart Falcon Scout</div>
            {busy.length > 0 && (
              <div data-testid="restart-busy" style={{ fontSize: 12, lineHeight: 1.5, color: '#f59e0b', background: 'rgba(245,158,11,0.08)',
                border: '1px solid rgba(245,158,11,0.3)', borderRadius: 6, padding: '8px 10px' }}>
                {busy.map((l, i) => <div key={i}>{l}</div>)}
              </div>
            )}
            <div data-testid="restart-confirm-text" style={{ fontSize: 13, lineHeight: 1.5 }}>{CONFIRM_TEXT}</div>
            {phase === 'waiting' && <div style={{ fontSize: 11.5, color: 'var(--text3)' }}>Waiting: the restart starts by itself once nothing is running (checked every 3 s).</div>}
            {error && <div data-testid="restart-error" style={{ fontSize: 12, lineHeight: 1.45, color: ERROR_COLOR[tone] || ERROR_COLOR.falcon,
              whiteSpace: 'pre-wrap', overflowWrap: 'anywhere', wordBreak: 'break-word', maxHeight: '30vh', overflowY: 'auto', minWidth: 0 }}>Could not restart: {error}</div>}
            <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
              <button className="btn-ghost" onClick={() => { setPhase(null); setError(null) }} style={{ padding: '4px 14px', fontSize: 12 }}>Cancel</button>
              {busy.length > 0 && phase !== 'waiting' && (
                <button data-testid="restart-wait" className="btn-ghost" onClick={() => setPhase('waiting')} style={{ padding: '4px 14px', fontSize: 12 }}>Wait, then restart</button>
              )}
              <button data-testid="restart-go" className="btn-primary" onClick={go} disabled={phase === 'sending'} style={{ padding: '4px 18px', fontSize: 12 }}>
                {busy.length > 0 ? 'Restart anyway' : 'Restart'}
              </button>
            </div>
          </div>
        </div>
      )}

      {(phase === 'restarting' || phase === 'timeout') && inBody(
        <div data-testid="restart-overlay" style={{ ...veil, background: 'rgba(6,14,22,0.92)', flexDirection: 'column', gap: 12, color: '#e6f6f8', fontFamily: 'Inter, sans-serif' }}>
          {phase === 'restarting' ? (
            <>
              <div style={{ fontSize: 22, fontWeight: 700 }}>Restarting Falcon Scout...</div>
              <div style={{ fontSize: 12.5, opacity: 0.7 }}>{elapsed} s · the page reloads by itself when the backend and the page server are back</div>
            </>
          ) : (
            <>
              <div data-testid="restart-timeout" style={{ fontSize: 20, fontWeight: 700, color: '#f59e0b' }}>{TIMEOUT_TEXT}</div>
              <div style={{ fontSize: 12.5, opacity: 0.85, fontFamily: 'monospace', maxWidth: '90vw', overflowWrap: 'anywhere', textAlign: 'center' }}>{RESTART_LOG_PATH}</div>
              <button className="btn-primary" onClick={() => window.location.reload()} style={{ padding: '5px 18px', fontSize: 12 }}>Reload the page</button>
            </>
          )}
        </div>
      )}
    </>
  )
}
