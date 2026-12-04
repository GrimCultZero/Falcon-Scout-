// P7 Part C: the mini-audit draft (METRO_PLAN Phase 6 item 3). Opened from a Direct-line lead (lead panel) and its CRM card.
// Metro drafts it by rule from what it already stored (no model call, no new scraping); the team edits every line (kept by line on
// "Draft again"), adds lines, picks an IT Force case, and moves it Draft -> Finished -> Sent. Copy as text; Print / PDF view.
import { useCallback, useEffect, useState } from 'react'
import { api } from '../api.js'
import { METRO } from '../theme.js'
import { AUDIT_STATUS, auditAsked, auditCounts, auditLabel, lineSource } from '../lib/p7.js'
import { Btn, Err, Pill, card, input } from './ui.jsx'

const muted = { fontSize: 12, color: 'rgba(0,12,14,0.6)' }

export function AuditButton({ leadId, info, small = true }) {
  const [open, setOpen] = useState(false)
  if (!info) return null
  const asked = auditAsked(info)
  return (
    <>
      <span style={{ display: 'inline-flex', gap: 6, alignItems: 'center', flexWrap: 'wrap' }}>
        <Btn small={small} kind={asked && info.status !== 'sent' ? 'primary' : 'secondary'} onClick={() => setOpen(true)} data-testid="audit-open">
          {auditLabel(info)}</Btn>
        {asked && <span style={{ fontSize: 12, fontWeight: 700, color: METRO.teal }} data-testid="audit-asked">{asked}</span>}
      </span>
      {open && <AuditDraft leadId={leadId} onClose={() => setOpen(false)} />}
    </>
  )
}

export default function AuditDraft({ leadId, onClose }) {
  const [v, setV] = useState(null)
  const [error, setError] = useState('')
  const [cases, setCases] = useState([])
  const [sentOn, setSentOn] = useState(new Date().toISOString().slice(0, 10))
  useEffect(() => {
    api(`/leads/${leadId}/audit`, { method: 'POST' }).then(setV).catch((e) => setError(e.message))
    api(`/leads/${leadId}/audit/cases`).then((j) => setCases(j.cases)).catch(() => {})
  }, [leadId])
  const patch = useCallback((json) => api(`/audits/${v.id}`, { method: 'PATCH', json }).then(setV), [v])
  useEffect(() => {
    const esc = (e) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', esc)
    return () => window.removeEventListener('keydown', esc)
  }, [onClose])
  const shell = (body) => (
    <div style={{ position: 'fixed', inset: 0, background: 'rgba(0,12,14,0.45)', zIndex: 60, overflow: 'auto', padding: '30px 16px' }}
      onClick={(e) => { if (e.target === e.currentTarget) onClose() }}>
      <div style={{ ...card, maxWidth: 860, margin: '0 auto', display: 'grid', gap: 12 }} data-testid="audit-draft" role="dialog" aria-label="Mini-audit draft">{body}</div>
    </div>)
  if (!v) return shell(<><Err error={error} />{!error && 'Drafting from the stored data ...'}<Btn small kind="ghost" onClick={onClose}>Close</Btn></>)
  const counts = auditCounts(v)
  const extra = (sec) => (v.lines[sec] || []).filter((l) => l.kind === 'added').map((l) => l.text)
  const setExtra = (sec, list) => patch({ extra: { [sec]: list } })
  const copy = async () => {
    const r = await api(`/audits/${v.id}/text`)
    await navigator.clipboard.writeText(r.text)
    return 'Copied as text'
  }
  return shell(<>
    <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
      <h2 style={{ margin: 0, fontSize: 19, fontWeight: 800, color: METRO.teal }}>Mini-audit: {v.company}</h2>
      <Pill color={v.status === 'sent' ? '#1a9d5c' : v.status === 'finished' ? METRO.teal : '#b36b00'} solid>{AUDIT_STATUS[v.status]}{v.sent_on ? ` ${v.sent_on}` : ''}</Pill>
      <span style={muted}>for {v.lead} · {counts.found} found · {counts.missing} not checked yet · {counts.edited} edited</span>
      <span style={{ marginLeft: 'auto' }}><Btn small kind="ghost" onClick={onClose}>Close</Btn></span>
    </div>
    {v.asked && <div style={{ fontSize: 13, fontWeight: 700, color: METRO.teal }} data-testid="audit-asked-banner">Their reply asks for the audit.</div>}
    <div style={muted}>Drafted by rule from what Metro stored ({v.drafted_at?.slice(0, 10)}): no model, no new scan. Every found line carries its source
      and date. Edit any line; "Draft again" rebuilds Metro's lines and keeps your edits.</div>
    <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
      <Btn small kind="secondary" onClick={() => api(`/audits/${v.id}/redraw`, { method: 'POST' }).then((x) => { setV(x); return 'Drafted again; your edits are kept' })}
        data-testid="audit-redraw">Draft again from the stored data</Btn>
      <Btn small kind="secondary" onClick={copy} data-testid="audit-copy">Copy as text</Btn>
      <Btn small kind="secondary" onClick={() => { window.open(`/metro/audits/${v.id}/print`, '_blank', 'noopener'); return null }} data-testid="audit-print">Print / PDF</Btn>
      <Btn small kind="ghost" disabled title={v.polish.reason} data-testid="audit-polish">Polish with Claude</Btn>
      <span style={muted}>{v.polish.reason}</span>
    </div>
    <label style={{ ...muted, display: 'grid', gap: 3 }}>Opening note (yours; optional)
      <textarea style={{ ...input, minHeight: 50 }} defaultValue={v.note || ''} onBlur={(e) => { if (e.target.value !== (v.note || '')) patch({ note: e.target.value }) }}
        aria-label="Opening note" data-testid="audit-note" /></label>
    {v.sections.map((sec) => (
      <div key={sec} data-testid={`audit-section-${sec}`}>
        <h3 style={{ margin: '4px 0 6px', fontSize: 14, color: METRO.teal, borderLeft: `4px solid ${METRO.lime}`, paddingLeft: 8 }}>{v.titles[sec]}</h3>
        <div style={{ display: 'grid', gap: 6 }}>
          {v.lines[sec].filter((l) => l.kind !== 'added').map((l) => <Line key={l.id} l={l} patch={patch} />)}
          {extra(sec).map((t, i) => (
            <div key={`x${i}`} style={{ display: 'flex', gap: 6, alignItems: 'start' }} data-testid="audit-added">
              <textarea style={{ ...input, flex: 1, minHeight: 36 }} defaultValue={t} aria-label="Added line"
                onBlur={(e) => { if (e.target.value !== t) { const list = extra(sec); list[i] = e.target.value; setExtra(sec, list) } }} />
              <Btn small kind="ghost" onClick={() => setExtra(sec, extra(sec).filter((_, j) => j !== i))}>Remove</Btn>
            </div>))}
          <div><button type="button" className="mt-linkish" onClick={() => setExtra(sec, [...extra(sec), 'New line: write it here'])} data-testid={`audit-add-${sec}`}>+ Add a line</button></div>
        </div>
      </div>))}
    <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
      <b style={{ fontSize: 13 }}>A similar IT Force case</b>
      <select style={{ ...input, width: 'auto', maxWidth: 520 }} value={v.case?.id || ''} aria-label="IT Force case" data-testid="audit-case"
        onChange={(e) => patch({ case_link_id: e.target.value ? Number(e.target.value) : null })}>
        <option value="">none</option>
        {cases.map((c) => <option key={c.id} value={c.id}>{c.match ? '★ ' : ''}{c.title}</option>)}</select>
      {v.case && <a href={v.case.url} target="_blank" rel="noreferrer" style={{ fontSize: 12 }}>open</a>}
    </div>
    <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap', borderTop: '1px solid rgba(0,86,105,0.12)', paddingTop: 10 }}>
      <b style={{ fontSize: 13 }}>Status</b>
      <Btn small kind={v.status === 'draft' ? 'primary' : 'ghost'} onClick={() => patch({ status: 'draft' })} data-testid="audit-status-draft">Draft</Btn>
      <Btn small kind={v.status === 'finished' ? 'primary' : 'ghost'} onClick={() => patch({ status: 'finished' })} data-testid="audit-status-finished">Finished</Btn>
      <input type="date" style={{ ...input, width: 150 }} value={sentOn} onChange={(e) => setSentOn(e.target.value)} aria-label="Sent on" />
      <Btn small kind={v.status === 'sent' ? 'primary' : 'ghost'} onClick={() => patch({ status: 'sent', sent_on: sentOn })} data-testid="audit-status-sent">Sent</Btn>
    </div>
  </>)
}

function Line({ l, patch }) {
  const src = lineSource(l)
  if (l.removed) {
    return <div style={{ ...muted, textDecoration: 'line-through', display: 'flex', gap: 8 }} data-testid="audit-line-removed">{l.auto_text}
      <button type="button" className="mt-linkish" style={{ textDecoration: 'none' }} onClick={() => patch({ reset: [l.id] })}>Bring back</button></div>
  }
  return (
    <div style={{ display: 'flex', gap: 6, alignItems: 'start' }} data-testid="audit-line">
      <div style={{ flex: 1, display: 'grid', gap: 2 }}>
        <textarea style={{ ...input, minHeight: 34, background: l.kind === 'missing' ? 'rgba(242,113,28,0.06)' : '#fff' }} defaultValue={l.text} key={l.text}
          aria-label={`Line ${l.id}`} onBlur={(e) => { if (e.target.value !== l.text) patch({ edits: { [l.id]: e.target.value } }) }} />
        {(src || l.edited) && <span style={{ fontSize: 11, color: l.kind === 'orphan' ? METRO.errorText : 'rgba(0,12,14,0.55)' }} data-testid="audit-source">
          {src}{l.edited && l.kind !== 'orphan' && l.kind !== 'added' ? `${src ? ' · ' : ''}edited by you` : ''}</span>}
      </div>
      {l.edited && l.kind !== 'orphan' && <Btn small kind="ghost" onClick={() => patch({ reset: [l.id] })} title={`Metro's text: ${l.auto_text}`}>Metro's text</Btn>}
      <Btn small kind="ghost" onClick={() => patch({ edits: { [l.id]: null } })} title="Leave this line out">Remove</Btn>
    </div>
  )
}
