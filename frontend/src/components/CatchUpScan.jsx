// Catch-up scan UI (Task 12). All logic lives in lib/catchUpScan.js; this file only draws it.
//   <CatchUpButtons />  the two manual buttons + the status chip, under the feed filters
//   <CatchUpPanel />    the confirmation dialog and the "Catch-up results" drawer
// The store is a module singleton, so the scan keeps running through the 10 s feed refresh, job switches and
// view switches; a page reload stops it (scores already saved are kept, and the last results are restored).
import { useEffect, useState, useSyncExternalStore } from 'react'
import { createCatchUpStore, rankResults, skippedSummary, telemetryPoster, waitingText, nextLabel, SCAN_KINDS, SCAN_CAP } from '../lib/catchUpScan'
import { agoText } from '../lib/bidSignals'
import { FEED_LIMIT } from '../lib/feedLimit'
import { rulesForAnalyser, _friendlyApiError } from './JobDetail'

const store = createCatchUpStore({ storage: typeof localStorage !== 'undefined' ? localStorage : null })
const OPEN_EVENT = 'falcon:catchup-open'

/** The scan's current state, for the Restart dialog ("a catch-up scan is running"). */
export const catchUpScanState = () => store.getState()

function useScan() {
  return useSyncExternalStore(store.subscribe, store.getState)
}

// Each run scores at most SCAN_CAP (60) jobs, newest first (Task 13.2). Dev knob, not in the UI: set
// localStorage.falconCatchUpMax = '10' in the browser console for a cheaper run; it overrides the 60. Remove the key
// to go back to 60.
function _maxJobs() {
  try { const n = parseInt(localStorage.getItem('falconCatchUpMax') || '', 10); return Number.isFinite(n) && n >= 0 ? n : null } catch { return null }
}

export function CatchUpButtons() {
  const { scan, busy, plan } = useScan()
  const running = scan && (scan.phase === 'running' || scan.phase === 'stopping')
  const prep = (kind) => store.prepare(kind, { fetch: window.fetch.bind(window), max: _maxJobs(), feedLimit: FEED_LIMIT })
  const openPanel = () => window.dispatchEvent(new CustomEvent(OPEN_EVENT))
  const chip = scan && (running
    ? `${scan.phase === 'stopping' ? 'Stopping' : 'Scanning'} ${Math.min(scan.done + (scan.phase === 'running' ? 1 : 0), scan.total)} of ${scan.total}`
    : `Catch-up results (${rankResults(scan.rows).top.length})`)
  return (
    <div data-testid="catchup-buttons" style={{ display: 'flex', gap: 5, flexWrap: 'wrap', alignItems: 'center' }}>
      {Object.entries(SCAN_KINDS).map(([kind, def]) => (
        <button key={kind} className="btn-filter" disabled={busy || running || !!plan} onClick={() => prep(kind)}
          title={`Score the visible jobs captured in the last ${def.hours} hours that nobody has analysed or opened yet. Asks first, shows the count and the time.`}>
          {kind === 'overnight' ? '🌙' : '⚡'} {def.label}
        </button>
      ))}
      {busy && <span style={{ fontSize: 10, color: 'var(--text3)' }}>counting…</span>}
      {chip && (
        <button data-testid="catchup-chip" className="btn-filter active" onClick={openPanel}
          title="Open the catch-up results">{chip}</button>
      )}
    </div>
  )
}

const VERDICT_COLOR = { APPLY: '#00c8d4', MAYBE: '#f59e0b', SKIP: '#ef4444' }

function Row({ r, onOpen }) {
  const color = VERDICT_COLOR[r.verdict] || 'var(--text2)'
  const bits = [
    r.budget,
    r.spend,
    r.paymentVerified === true ? 'payment verified' : r.paymentVerified === false ? 'payment NOT verified' : 'payment unknown',
    r.country,
    r.applicants ? `${r.applicants} applicants` : 'applicants unknown',
    r.postedAt ? `posted ${agoText(r.postedAt)}` : null,
  ].filter(Boolean)
  return (
    <button data-testid="catchup-row" onClick={() => onOpen(r.id)}
      style={{ display: 'flex', gap: 10, width: '100%', textAlign: 'left', background: 'var(--bg2)', border: '1px solid var(--border)',
        borderRadius: 6, padding: '8px 10px', cursor: 'pointer', color: 'var(--text)', fontFamily: 'inherit' }}>
      <div style={{ minWidth: 54, textAlign: 'center' }}>
        <div style={{ fontSize: 18, fontWeight: 800, color }}>{r.score}</div>
        <div style={{ fontSize: 9.5, fontWeight: 700, color }}>{r.verdict}</div>
      </div>
      <div style={{ flex: 1, minWidth: 0 }}>
        <div style={{ fontSize: 12.5, fontWeight: 600, display: 'flex', gap: 6, alignItems: 'center', flexWrap: 'wrap' }}>
          <span>{r.title}</span>
          {r.crowded && <span data-testid="catchup-crowded" style={{ fontSize: 10, fontWeight: 700, color: '#ef4444', border: '1px solid #ef444466', borderRadius: 3, padding: '0 5px' }}>50+ applicants, check bids</span>}
          {r.origin === 'earlier' && <span style={{ fontSize: 10, color: 'var(--text3)' }}>(earlier score)</span>}
        </div>
        {r.reason && <div style={{ fontSize: 11.5, color: 'var(--text2)', marginTop: 3, lineHeight: 1.45 }}>{r.reason}</div>}
        <div style={{ fontSize: 10.5, color: 'var(--text3)', marginTop: 4 }}>{bits.join(' · ')}</div>
      </div>
    </button>
  )
}

export function CatchUpPanel({ onOpenJob }) {
  const { scan, plan } = useScan()
  const [open, setOpen] = useState(false)
  const [showUnder, setShowUnder] = useState(false)
  const [showSkipped, setShowSkipped] = useState(false)
  const [showWaiting, setShowWaiting] = useState(false)
  useEffect(() => {
    const onOpen = () => setOpen(true)
    window.addEventListener(OPEN_EVENT, onOpen)
    return () => window.removeEventListener(OPEN_EVENT, onOpen)
  }, [])

  const start = () => {
    setOpen(true)
    const f = window.fetch.bind(window)
    store.start({ fetch: f, rulesForAnalyser, friendlyApiError: _friendlyApiError, recordViolations: telemetryPoster(f) })
  }

  const confirm = plan && (
    <div data-testid="catchup-confirm" style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.45)', zIndex: 1000, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
      <div style={{ background: 'var(--bg)', border: '1px solid var(--border)', borderRadius: 10, padding: '18px 20px', width: 'min(520px, 90vw)', display: 'flex', flexDirection: 'column', gap: 10 }}>
        <div style={{ fontSize: 14, fontWeight: 700 }}>{plan.label}: {plan.next ? nextLabel(plan.cap) : `the last ${plan.hours} hours`}</div>
        {plan.error
          ? <div style={{ fontSize: 12, color: '#ef4444' }}>Could not count the jobs: {plan.error}</div>
          : <div data-testid="catchup-confirm-text" style={{ fontSize: 13, lineHeight: 1.5 }}>{plan.text}</div>}
        {!plan.error && (
          <div style={{ fontSize: 11.5, color: 'var(--text3)', lineHeight: 1.5 }}>
            {plan.skipped.length > 0 && <div>Not scored: {skippedSummary(plan.skipped)}.</div>}
            {plan.reused.length > 0 && <div>{plan.reused.length} already analysed: their existing scores go into the results as they are.</div>}
            {plan.knob != null && <div>Capped at {plan.knob} jobs per run by localStorage falconCatchUpMax (instead of {SCAN_CAP}).</div>}
            <div>Scores come from the data already stored for each job. No Upwork page is opened. One job at a time; you can keep working and press Stop at any point.</div>
          </div>
        )}
        <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
          <button className="btn-ghost" onClick={() => store.cancel()} style={{ padding: '4px 14px', fontSize: 12 }}>Cancel</button>
          {!plan.error && plan.queue.length > 0 && (
            <button data-testid="catchup-start" className="btn-primary" onClick={start} style={{ padding: '4px 18px', fontSize: 12 }}>Start</button>
          )}
        </div>
      </div>
    </div>
  )

  if (!scan || !open) return confirm || null
  const { top, under } = rankResults(scan.rows)
  const running = scan.phase === 'running' || scan.phase === 'stopping'
  const waiting = scan.waiting || []
  const scoreNext = () => store.prepareNext({ fetch: window.fetch.bind(window), max: _maxJobs(), feedLimit: FEED_LIMIT })
  const status = {
    running: `Scoring ${Math.min(scan.done + 1, scan.total)} of ${scan.total}${scan.current ? `: ${scan.current.title}` : ''}`,
    stopping: `Stopping after the job in progress (${scan.done} of ${scan.total} done)`,
    done: `Finished: ${scan.done} of ${scan.total} processed`,
    stopped: `Stopped: ${scan.done} of ${scan.total} processed`,
    failed: `Stopped on an error: ${scan.done} of ${scan.total} processed`,
  }[scan.phase] || ''
  return (
    <>
      {confirm}
      <div data-testid="catchup-panel" style={{ position: 'fixed', top: 56, right: 12, bottom: 12, width: 'min(760px, 72vw)', zIndex: 900,
        background: 'var(--bg)', border: '1px solid var(--border)', borderRadius: 10, boxShadow: '0 12px 40px rgba(0,0,0,0.35)',
        display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
        <div style={{ padding: '12px 16px', borderBottom: '1px solid var(--border)', display: 'flex', alignItems: 'center', gap: 10 }}>
          <div style={{ flex: 1 }}>
            <div style={{ fontSize: 14, fontWeight: 700 }}>Catch-up results <span style={{ fontWeight: 400, color: 'var(--text3)', fontSize: 12 }}>· {scan.label}, last {scan.hours} h · started {agoText(scan.startedAt)}</span></div>
            <div data-testid="catchup-status" style={{ fontSize: 11.5, color: 'var(--text2)', marginTop: 2 }}>{status}</div>
          </div>
          {scan.phase === 'running' && <button data-testid="catchup-stop" className="btn-ghost" onClick={() => store.stop()} style={{ padding: '3px 12px', fontSize: 11.5, color: '#ef4444' }}>■ Stop</button>}
          <button className="btn-ghost" onClick={() => setOpen(false)} title="Close (the scan keeps running)" style={{ padding: '3px 10px', fontSize: 12 }}>✕</button>
        </div>
        <div style={{ flex: 1, overflowY: 'auto', padding: '12px 16px', display: 'flex', flexDirection: 'column', gap: 8 }}>
          {scan.error && <div data-testid="catchup-error" style={{ fontSize: 12, color: '#ef4444', background: 'rgba(239,68,68,0.08)', border: '1px solid rgba(239,68,68,0.3)', borderRadius: 6, padding: '8px 10px' }}>{scan.error}</div>}
          <div style={{ fontSize: 10.5, color: 'var(--text3)' }}>Scores from feed data only (no Upwork page was opened). Score 5+ shown, best first.</div>
          {top.length === 0 && <div style={{ fontSize: 12, color: 'var(--text3)', padding: '10px 0' }}>{running ? 'No job at 5 or higher yet.' : 'No job scored 5 or higher.'}</div>}
          {top.map(r => <Row key={r.id} r={r} onOpen={(id) => { setOpen(false); onOpenJob(id) }} />)}
          {under.length > 0 && (
            <div>
              <button data-testid="catchup-under" className="btn-ghost" onClick={() => setShowUnder(v => !v)} style={{ fontSize: 11.5, padding: '3px 8px' }}>
                {showUnder ? '▾' : '▸'} {under.length} scored under 5
              </button>
              {showUnder && <div style={{ display: 'flex', flexDirection: 'column', gap: 6, marginTop: 6 }}>{under.map(r => <Row key={r.id} r={r} onOpen={(id) => { setOpen(false); onOpenJob(id) }} />)}</div>}
            </div>
          )}
          {waiting.length > 0 && (
            <div data-testid="catchup-waiting" style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
              <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
                <button data-testid="catchup-waiting-toggle" className="btn-ghost" onClick={() => setShowWaiting(v => !v)} style={{ fontSize: 11.5, padding: '3px 8px' }}>
                  {showWaiting ? '▾' : '▸'} {waitingText(waiting, scan.cap ?? SCAN_CAP)}
                </button>
                <button data-testid="catchup-next" className="btn-filter" disabled={running || !!plan} onClick={scoreNext}
                  title="Runs the same scan on these jobs: same skip rules, earlier scores reused. Asks first, with the count and the time.">
                  {nextLabel(_maxJobs() ?? SCAN_CAP)}
                </button>
              </div>
              {showWaiting && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 2, marginTop: 2, fontSize: 11, color: 'var(--text2)' }}>
                  {waiting.map(w => <div key={w.id}>{w.title}{w.postedAt ? <span style={{ color: 'var(--text3)' }}> · posted {agoText(w.postedAt)}</span> : null}</div>)}
                </div>
              )}
            </div>
          )}
          {scan.skipped.length > 0 && (
            <div>
              <button data-testid="catchup-skipped" className="btn-ghost" onClick={() => setShowSkipped(v => !v)} style={{ fontSize: 11.5, padding: '3px 8px' }}>
                {showSkipped ? '▾' : '▸'} {scan.skipped.length} skipped ({skippedSummary(scan.skipped)})
              </button>
              {showSkipped && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 2, marginTop: 6, fontSize: 11, color: 'var(--text2)' }}>
                  {scan.skipped.map((s, i) => <div key={`${s.id}-${i}`}><span style={{ color: 'var(--text3)' }}>{s.reason}:</span> {s.title}</div>)}
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </>
  )
}

