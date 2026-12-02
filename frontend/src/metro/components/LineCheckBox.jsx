// P6 Part C (METRO_PLAN 15): "Check for the direct line" on the Shortlist station. A lead the agency line rejects is scored with
// the direct line's rules (rule-based, no model) before any drop: Direct candidates move to a Direct campaign (or the pool) keeping
// their LinkedIn state and email; under 50 on both lines is offered for a hard exclusion (a click, with a confirm).
import { useEffect, useState } from 'react'
import { api } from '../api.js'
import { METRO } from '../theme.js'
import { Btn } from './ui.jsx'
import { lineCheckLines, moveTargets } from '../lib/p6.js'

export default function LineCheckBox({ campaign, refreshKey, onChanged, onOpenLead }) {
  const [c, setC] = useState(null)
  const [open, setOpen] = useState(null)
  const [target, setTarget] = useState('')
  const [confirm, setConfirm] = useState(false)
  const [msg, setMsg] = useState('')
  const [tick, setTick] = useState(0)
  const cid = campaign?.id
  const isAgency = campaign?.type === 'agency'
  useEffect(() => {
    if (!cid || !isAgency) return undefined
    let live = true
    api(`/campaigns/${cid}/line-check`).then((r) => { if (live) setC(r) }).catch(() => { if (live) setC(null) })
    return () => { live = false }
  }, [cid, isAgency, refreshKey, tick])
  if (!c || !isAgency) return null
  const lines = lineCheckLines(c)
  const targets = moveTargets(c)
  const to = target || targets[0]?.value || 'pool'
  const n = c.counts || {}
  const move = async () => {
    try {
      const r = await api(`/campaigns/${cid}/line-check/move`, { method: 'POST', json: { target: to } })
      setMsg(`Moved ${r.moved} to ${r.target?.name}${r.already ? ` (${r.already} already there)` : ''}`)
    } catch (e) { setMsg(String(e.message || e)) }
    setTick((x) => x + 1); onChanged?.()
  }
  const runCheck = async () => {
    try {
      const r = await api(`/campaigns/${cid}/line-check/run`, { method: 'POST' })
      setMsg(`Checked ${r.checked} ${r.checked === 1 ? 'lead' : 'leads'}`)
    } catch (e) { setMsg(String(e.message || e)) }
    setTick((x) => x + 1); onChanged?.()
  }
  const exclude = async () => {
    try {
      const r = await api(`/campaigns/${cid}/line-check/exclude`, { method: 'POST', json: {} })
      setMsg(`Excluded ${r.excluded} for good`)
    } catch (e) { setMsg(String(e.message || e)) }
    setConfirm(false); setTick((x) => x + 1); onChanged?.()
  }
  return (
    <div style={{ background: '#fff', borderRadius: 12, padding: '10px 14px', fontSize: 12, maxWidth: 640, border: '1px solid rgba(0,86,105,0.12)' }} data-testid="line-check">
      <div style={{ fontSize: 11, fontWeight: 800, letterSpacing: 0.4, color: METRO.teal, textTransform: 'uppercase' }}>Check for the direct line</div>
      {!lines.length && <div style={{ color: 'rgba(0,12,14,0.6)', marginTop: 4 }} data-testid="line-check-empty">
        No lead is rejected by the agency line yet. A rejected lead is scored with the direct line&apos;s rules (no model) before anything is dropped.
        {' '}<button type="button" className="mt-linkish" style={{ fontSize: 12 }} data-testid="line-check-run" onClick={runCheck}
          title="Run the two-line check now over every scored lead (rule-based, no model). It also runs by itself after every fit score.">Check now</button></div>}
      <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'center', marginTop: 4 }}>
        {lines.map((l) => (
          <button key={l.key} type="button" className="mt-linkish" title={l.hint} data-testid={`line-${l.key}`}
            onClick={() => setOpen(open === l.key ? null : l.key)} style={{ fontSize: 12, fontWeight: l.key === 'direct_candidate' ? 800 : 600 }}>{l.text}</button>
        ))}
      </div>
      {n.direct_candidate > 0 && (
        <div style={{ display: 'flex', gap: 6, alignItems: 'center', flexWrap: 'wrap', marginTop: 6 }}>
          <select value={to} onChange={(e) => setTarget(e.target.value)} aria-label="Move to" data-testid="line-target"
            style={{ fontSize: 12, padding: '3px 6px', borderRadius: 6, border: '1px solid rgba(0,86,105,0.3)' }}>
            {targets.map((t) => <option key={t.value} value={t.value}>{t.label}</option>)}
          </select>
          <Btn small kind="secondary" onClick={move} data-testid="line-move"
            title="The same lead changes campaign: its LinkedIn state, email and history stay. It is scored again with the direct line's rules there. Nothing is written or sent.">
            {`Move ${n.direct_candidate} to the direct line`}</Btn>
        </div>
      )}
      {n.excluded_pending > 0 && !confirm && (
        <div style={{ marginTop: 6 }}><Btn small kind="ghost" onClick={() => setConfirm(true)} data-testid="line-exclude">{`Exclude ${n.excluded_pending} for good`}</Btn></div>
      )}
      {confirm && (
        <div role="dialog" aria-label="Exclude for good" data-testid="line-exclude-confirm" style={{ marginTop: 6, border: `1px solid ${METRO.error}`, borderRadius: 8, padding: '5px 8px' }}>
          Exclude {n.excluded_pending} {n.excluded_pending === 1 ? 'lead' : 'leads'} for good? They go to the hard suppression list: never contacted, never re-imported.
          <span style={{ display: 'inline-flex', gap: 6, marginLeft: 8 }}><Btn small onClick={exclude} data-testid="line-exclude-yes">Exclude</Btn><Btn small kind="ghost" onClick={() => setConfirm(false)}>Keep</Btn></span>
        </div>
      )}
      {msg && <div style={{ marginTop: 6, color: METRO.teal }} data-testid="line-msg">{msg}</div>}
      {open && (c[open] || []).length > 0 && (
        <ul style={{ margin: '6px 0 0', paddingLeft: 18 }} data-testid="line-list">
          {c[open].slice(0, 50).map((x) => (
            <li key={x.id}><button type="button" className="mt-linkish" onClick={() => onOpenLead?.(x.id)} style={{ fontSize: 12 }}>{x.name || '(no name)'}</button>
              <span style={{ color: 'rgba(0,12,14,0.6)' }}> · {x.company || 'no company'} · {x.why}</span></li>
          ))}
        </ul>
      )}
    </div>
  )
}
