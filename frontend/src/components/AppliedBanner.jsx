// "Applied" on the open job (Task 25.7). Logic and wording: lib/appliedState.js.
//   useAppliedProposal(job)  the sent proposal of the open job, or null; it appears by itself when the send is recorded
//   <AppliedBanner />        "APPLIED 29 Dec, 21:14 - 16 Connects - status: sent", linked to its row in Outcomes
//   <MarkApplied />          the small hand control when no send was recorded
import { useCallback, useEffect, useRef, useState } from 'react'
import { appliedLine, markAppliedBody, sentProposal } from '../lib/appliedState'
import { connectsToday } from '../lib/connectsToday'

export const RECORDED_EVENT = 'falcon:proposal-recorded'      // detail {jobId}: a send was recorded, re-read it now
export const APPLY_EVENT = 'falcon:apply-clicked'             // detail {jobId}: the owner went to Upwork, watch closely
export const OPEN_OUTCOME_EVENT = 'falcon:open-outcome'       // detail {proposalId}
const WATCH_MS = 3000
const WATCH_FOR_MS = 10 * 60000

export function useAppliedProposal(job) {
  const id = job?.id ?? null
  const [state, setState] = useState({ jobId: null, proposal: null })
  const known = useRef({ jobId: null, key: null })
  const load = useCallback(async () => {
    if (id == null) return
    try {
      const r = await fetch(`/proposals?job_id=${id}`)
      if (!r.ok) return
      const p = sentProposal(await r.json())
      const key = p ? `${p.id}|${p.submitted_at || p.sent_at}|${p.status}|${p.connects_bid}` : ''
      const before = known.current
      if (before.jobId === id && before.key === key) return
      known.current = { jobId: id, key }
      setState({ jobId: id, proposal: p })
      // recorded while the job was open: every Connects figure on the page is read again, together
      if (before.jobId === id && p) connectsToday.load()
      if (p) window.dispatchEvent(new CustomEvent('falcon:applied', { detail: { jobId: id } }))
    } catch { /* the next trigger reads it */ }
  }, [id])
  useEffect(() => { load() }, [load, job?.proposal_status])
  useEffect(() => {
    let timer = null
    let until = 0
    const watch = (e) => {
      if (!e.detail || e.detail.jobId !== id) return
      until = Date.now() + WATCH_FOR_MS
      if (!timer) timer = setInterval(() => { if (Date.now() > until) { clearInterval(timer); timer = null } else load() }, WATCH_MS)
    }
    const onRecorded = (e) => { if (!e.detail || e.detail.jobId === id) load() }
    const onShow = () => { if (document.visibilityState !== 'hidden') load() }
    window.addEventListener(APPLY_EVENT, watch)
    window.addEventListener(RECORDED_EVENT, onRecorded)
    window.addEventListener('focus', onShow)
    document.addEventListener('visibilitychange', onShow)
    return () => {
      if (timer) clearInterval(timer)
      window.removeEventListener(APPLY_EVENT, watch)
      window.removeEventListener(RECORDED_EVENT, onRecorded)
      window.removeEventListener('focus', onShow)
      document.removeEventListener('visibilitychange', onShow)
    }
  }, [id, load])
  return state.jobId === id ? state.proposal : null
}

export function AppliedBanner({ proposal, place = 'title' }) {
  if (!proposal) return null
  return (
    <button data-testid={`applied-banner-${place}`} title="Open this proposal in Outcomes"
      onClick={() => window.dispatchEvent(new CustomEvent(OPEN_OUTCOME_EVENT, { detail: { proposalId: proposal.id } }))}
      style={{ display: 'block', width: '100%', textAlign: 'left', cursor: 'pointer', fontFamily: 'inherit', fontSize: 13, fontWeight: 800, lineHeight: 1.4,
        color: '#04794a', background: 'rgba(0,208,112,0.16)', border: '2px solid #00b060', borderRadius: 6, padding: '8px 12px', marginBottom: place === 'title' ? 12 : 0 }}>
      ✓ {appliedLine(proposal)} <span style={{ fontWeight: 500, textDecoration: 'underline', whiteSpace: 'nowrap' }}>open in Outcomes</span>
    </button>
  )
}

/** Small and quiet: only for a send the extension did not record. Connects are asked for, never guessed. */
export function MarkApplied({ job, connects = null, letter = '' }) {
  const [open, setOpen] = useState(false)
  const [value, setValue] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => { setOpen(false); setError('') }, [job?.id])
  const save = async () => {
    setBusy(true); setError('')
    try {
      const body = { ...markAppliedBody(job.id, value), ...(letter ? { sent_text: letter } : {}) }
      const r = await fetch('/proposal-submitted', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || `HTTP ${r.status}`)
      window.dispatchEvent(new CustomEvent(RECORDED_EVENT, { detail: { jobId: job.id } }))
    } catch (e) { setError(e.message) } finally { setBusy(false) }
  }
  if (!open) {
    return (
      <button data-testid="mark-applied" className="btn-ghost" title="You already sent this proposal on Upwork and Falcon Scout did not record it"
        onClick={() => { setValue(connects == null ? '' : String(connects)); setOpen(true) }}
        style={{ alignSelf: 'flex-end', padding: '1px 8px', fontSize: 10.5, color: 'var(--text3)' }}>Mark as applied</button>
    )
  }
  const ok = /^\d{1,3}$/.test(value.trim())
  return (
    <div data-testid="mark-applied-form" style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap', fontSize: 11, color: 'var(--text2)', border: '1px solid var(--border)', borderRadius: 6, padding: '6px 10px' }}>
      <span>Sent now, with</span>
      <input data-testid="mark-applied-connects" type="number" min="0" max="999" value={value} onChange={(e) => setValue(e.target.value)} style={{ width: 58, fontSize: 11, padding: '2px 4px', border: '1px solid var(--text3)', borderRadius: 4 }} />
      <span>Connects{letter ? '; the letter below is saved as the sent one' : ''}.</span>
      <button data-testid="mark-applied-save" className="btn-secondary" disabled={!ok || busy} onClick={save} style={{ padding: '2px 10px', fontSize: 11 }}>{busy ? 'Saving...' : 'Mark as applied'}</button>
      <button className="btn-ghost" onClick={() => setOpen(false)} style={{ padding: '2px 8px', fontSize: 11 }}>Cancel</button>
      {error && <span style={{ color: '#ef4444' }}>Not saved: {error}</span>}
    </div>
  )
}
