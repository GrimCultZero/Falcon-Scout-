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
  busyLines, pollVerdict, readHealth, pageServes, pressRestart, lateReason,
  CONFIRM_TEXT, TIMEOUT_TEXT, RESTART_LOG_PATH, RESTART_POLL_MS,
} from '../lib/restart'
import { catchUpScanState, allowUnload } from './CatchUpScan'

const f = (...a) => window.fetch(...a)

export const ERROR_COLOR = { falcon: '#ef4444', metro: '#F2711C' }

export default function RestartButton({ tone = 'falcon' }) {
  // null | 'confirm' | 'waiting' (for the busy work to end) | 'sending' | 'restarting' | 'timeout' | 'error'
  const [phase, setPhase] = useState(null)
  const [busy, setBusy] = useState([])
  const [error, setError] = useState(null)
  const [elapsed, setElapsed] = useState(0)
  const [late, setLate] = useState('')
  const restart = useRef({ startedAt: 0, prevBoot: null })

  const look = async (step) => {
    const h = await readHealth(f, step)
    const lines = busyLines({ scan: catchUpScanState().scan, health: h.health })
    setBusy(lines)
    return { h, lines }
  }

  const open = async () => { setError(null); setPhase('confirm'); await look('open') }

  // Task 25.6: one press is enough. It always ends in the overlay or in a visible reason, never in a dialog that just sits there.
  const going = useRef(false)
  const go = async () => {
    if (going.current) return
    going.current = true
    setError(null)
    setPhase('sending')
    const res = await pressRestart(f)
    going.current = false
    if (!res.ok) { setError(res.error); setPhase('error'); return }
    restart.current = { startedAt: Date.now(), prevBoot: res.prevBoot }
    setElapsed(0)
    setLate('')
    setPhase('restarting')
  }

  // "Wait": check every 3 s, restart by itself once nothing is running any more.
  useEffect(() => {
    if (phase !== 'waiting') return undefined
    const id = setInterval(async () => { const { h, lines } = await look('wait'); if (h.ok && !lines.length) go() }, RESTART_POLL_MS)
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
      setLate(lateReason({ startedAt, now: Date.now(), prevBoot, health: h.health, pageOk }))
      if (v === 'reload') { stopped = true; allowUnload(); window.location.reload() }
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

  const BUTTONS = (
    <div data-testid="restart-buttons" style={{ display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
      {busy.length > 0 && phase !== 'waiting' && (
        <button data-testid="restart-wait" className="btn-ghost" onClick={() => setPhase('waiting')} style={{ padding: '4px 14px', fontSize: 12 }}>Wait, then restart</button>
      )}
      <button className="btn-ghost" onClick={() => { setPhase(null); setError(null) }} style={{ padding: '4px 14px', fontSize: 12 }}>Cancel</button>
      <button data-testid="restart-go" className="btn-primary" onClick={go} disabled={phase === 'sending'} style={{ padding: '4px 0', fontSize: 12, width: 130 }}>
        {phase === 'sending' ? 'Restarting...' : busy.length > 0 ? 'Restart anyway' : phase === 'error' ? 'Try again' : 'Restart'}
      </button>
    </div>
  )

  return (
    <>
      <button data-testid="restart-button" onClick={open} disabled={!!phase && phase !== 'error'}
        title="Restart the backend and the page server (like closing the windows and pressing the Stream Deck button). The CLI bridge is not restarted."
        style={{ fontSize: 10.5, padding: '2px 8px', borderRadius: 4, cursor: 'pointer', background: 'transparent',
          border: '1px solid rgba(255,255,255,0.18)', color: 'rgba(255,255,255,0.62)', fontFamily: 'Inter, sans-serif', whiteSpace: 'nowrap' }}>
        ⟳ Restart
      </button>

      {(phase === 'confirm' || phase === 'waiting' || phase === 'sending' || phase === 'error') && inBody(
        <div data-testid="restart-confirm" style={{ ...veil, alignItems: 'flex-start', paddingTop: '16vh' }}>
          <div style={box}>
            <div style={{ fontSize: 14, fontWeight: 700 }}>Restart Falcon Scout</div>
            <div data-testid="restart-confirm-text" style={{ fontSize: 13, lineHeight: 1.5 }}>{CONFIRM_TEXT}</div>
            {/* The buttons stay where they are: what the check finds a moment later is drawn BELOW them, and the restart button keeps
                its place and width, so a press can never land on a button that has just moved (Task 25.6). */}
            {BUTTONS}
            {busy.length > 0 && (
              <div data-testid="restart-busy" style={{ fontSize: 12, lineHeight: 1.5, color: '#f59e0b', background: 'rgba(245,158,11,0.08)',
                border: '1px solid rgba(245,158,11,0.3)', borderRadius: 6, padding: '8px 10px' }}>
                {busy.map((l, i) => <div key={i}>{l}</div>)}
              </div>
            )}
            {phase === 'waiting' && <div data-testid="restart-waiting" style={{ fontSize: 13, fontWeight: 700, lineHeight: 1.5 }}>Not restarted yet. Waiting for the work above to end, then the restart starts by itself (checked every 3 s). Press "Restart anyway" to restart now.</div>}
            {phase === 'sending' && <div data-testid="restart-sending" style={{ fontSize: 13, fontWeight: 700 }}>Asking the backend to restart...</div>}
            {error && <div data-testid="restart-error" style={{ fontSize: 12, lineHeight: 1.45, color: ERROR_COLOR[tone] || ERROR_COLOR.falcon,
              whiteSpace: 'pre-wrap', overflowWrap: 'anywhere', wordBreak: 'break-word', maxHeight: '30vh', overflowY: 'auto', minWidth: 0 }}>Could not restart: {error}</div>}
          </div>
        </div>
      )}

      {(phase === 'restarting' || phase === 'timeout') && inBody(
        <div data-testid="restart-overlay" style={{ ...veil, background: 'rgba(6,14,22,0.92)', flexDirection: 'column', gap: 12, color: '#e6f6f8', fontFamily: 'Inter, sans-serif' }}>
          {phase === 'restarting' ? (
            <>
              <div style={{ fontSize: 22, fontWeight: 700 }}>Restarting Falcon Scout...</div>
              {late && <div data-testid="restart-late" style={{ fontSize: 14, fontWeight: 700, color: '#f59e0b', maxWidth: '80vw', textAlign: 'center', overflowWrap: 'anywhere' }}>The restart has not happened after 60 s. {late}</div>}
              <div style={{ fontSize: 12.5, opacity: 0.7 }}>{elapsed} s · the page reloads by itself when the backend and the page server are back</div>
            </>
          ) : (
            <>
              <div data-testid="restart-timeout" style={{ fontSize: 20, fontWeight: 700, color: '#f59e0b' }}>{TIMEOUT_TEXT}</div>
              {late && <div data-testid="restart-reason" style={{ fontSize: 13, maxWidth: '80vw', textAlign: 'center', overflowWrap: 'anywhere' }}>{late}</div>}
              <div style={{ fontSize: 12.5, opacity: 0.85, fontFamily: 'monospace', maxWidth: '90vw', overflowWrap: 'anywhere', textAlign: 'center' }}>{RESTART_LOG_PATH}</div>
              <button className="btn-primary" onClick={() => { allowUnload(); window.location.reload() }} style={{ padding: '5px 18px', fontSize: 12 }}>Reload the page</button>
              <button data-testid="restart-again" className="btn-ghost" onClick={go} style={{ padding: '5px 18px', fontSize: 12, color: '#e6f6f8' }}>Try the restart again</button>
              <button className="btn-ghost" onClick={() => setPhase(null)} style={{ padding: '5px 18px', fontSize: 12, color: '#e6f6f8' }}>Close</button>
            </>
          )}
        </div>
      )}
    </>
  )
}
