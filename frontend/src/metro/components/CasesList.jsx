// P8 (Oleh, 8 Dec): the IT Force cases list in Settings. The English description is the wording every message uses for the case (the
// link goes on those words); an excluded case is never offered to the writer and never linked, and a page read does not bring it back.
// Two pages of one client (or the same work for a near-identical client) are the SAME case: a lead never gets both.
import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../api.js'
import { METRO } from '../theme.js'
import { Btn, Err, Pill, card, input } from './ui.jsx'
import { CASE_FILTERS, caseMarks, caseMeta, filterCases, filterCounts, patchNotice } from '../lib/p8.js'

const TONE = { brown: '#8a3c08', amber: '#b36b00', grey: 'rgba(0,12,14,0.55)', teal: METRO.teal }
const muted = { fontSize: 11.5, color: 'rgba(0,12,14,0.6)' }

export default function CasesList() {
  const [data, setData] = useState(null)
  const [filter, setFilter] = useState('all')
  const [q, setQ] = useState('')
  const [error, setError] = useState('')
  const load = useCallback(() => api('/cases').then((d) => { setData(d); setError('') }).catch((e) => setError(e.message)), [])
  useEffect(() => { load() }, [load])
  const readAgain = async () => {
    const r = await api('/cases/import', { method: 'POST' })
    window.dispatchEvent(new Event('metro-progress'))
    return r.started ? 'Reading the case pages (about 3 minutes): the progress shows below' : { kind: 'warn', text: r.reason || 'Nothing was started' }
  }
  const patched = (r) => setData((d) => ({ ...d, cases: d.cases.map((c) => (c.id === r.case.id ? r.case : c)) }))
  const rows = filterCases(data?.cases, filter, q)
  const counts = filterCounts(data?.cases)
  return (
    <div style={card} data-testid="cases-list">
      <h3 style={{ margin: '0 0 4px', fontSize: 15, color: METRO.teal }}>IT Force cases</h3>
      <p style={{ margin: '0 0 10px', fontSize: 12, color: 'rgba(0,12,14,0.6)' }}>
        The description is the exact wording a message uses for the case; the link goes on those words. It follows "We ran SEO for ...", so write
        it like "an online cosmetics store". An excluded case is never offered to the writer and never linked.
      </p>
      <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap', marginBottom: 8 }}>
        <span className="mt-fchips" role="tablist" aria-label="Cases" style={{ margin: 0 }}>
          {CASE_FILTERS.map(([k, label]) => (
            <button key={k} type="button" role="tab" aria-selected={filter === k} className={`mt-fchip${filter === k ? ' is-on' : ''}`} onClick={() => setFilter(k)}
              data-testid={`cases-${k}`}>{label} <b>{counts[k] ?? 0}</b></button>))}
        </span>
        <input style={{ ...input, width: 200 }} placeholder="Search title, client, industry" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search cases" />
        <span style={{ marginLeft: 'auto' }}><Btn small kind="ghost" onClick={readAgain} data-testid="cases-read"
          title="The listing pages, then every case's own page: new cases, tags, the client and the results. Exclusions and descriptions stay.">Read the case pages again</Btn></span>
      </div>
      <Err error={error} />
      <div style={{ maxHeight: 520, overflow: 'auto' }}>
        {data && rows.length === 0 && <div style={{ ...muted, padding: '8px 0' }}>{data.total ? 'No case here.' : 'No case pages stored yet: read them first.'}</div>}
        {rows.map((c) => <Row key={c.id} c={c} onPatched={patched} />)}
      </div>
    </div>
  )
}

// P10 Part F 4 (18 Dec): Oleh's descriptions for #50, #61 and #23 never reached the database: the row saved ONLY on its Save button,
// so text typed and left (Enter, Tab, a click elsewhere, a filter change or the list reloading) was dropped. Now a description is
// saved when the field loses focus and on Enter; Esc puts the stored one back; a failed save says so and keeps the text.
function Row({ c, onPatched }) {
  const [text, setText] = useState(c.description || '')
  const [asking, setAsking] = useState(false)
  const [reason, setReason] = useState('')
  const [saveMsg, setSaveMsg] = useState('')
  const typing = useRef(false)
  useEffect(() => { if (!typing.current) setText(c.description || '') }, [c.description])
  const patch = async (json, what) => {
    const r = await api(`/cases/${c.id}`, { method: 'PATCH', json })
    setAsking(false); setReason('')
    onPatched(r)
    return patchNotice(what, r)
  }
  const dirty = text.trim() !== (c.description || '')
  const saveText = async () => {
    if (!dirty || !text.trim()) return
    setSaveMsg('Saving...')
    try { await patch({ description: text.trim() }, 'Description saved'); typing.current = false; setSaveMsg('Saved') }
    catch (e) { setSaveMsg(`Not saved: ${e.message}`) }
  }
  return (
    <div data-testid="case-row" data-case={c.id} style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) minmax(0, 1fr) auto', gap: 12, padding: '8px 0',
      borderTop: '1px solid rgba(0,86,105,0.1)', opacity: c.excluded ? 0.7 : 1 }}>
      <div style={{ minWidth: 0 }}>
        <a href={c.url} target="_blank" rel="noreferrer" style={{ fontSize: 13, fontWeight: 700, color: METRO.teal }}>#{c.id} {c.title}</a>
        <div style={muted}>{caseMeta(c)}{c.chains ? ` · in ${c.chains} ${c.chains === 1 ? 'chain' : 'chains'}` : ''}</div>
        <div style={{ display: 'flex', gap: 5, flexWrap: 'wrap', marginTop: 3 }}>
          {caseMarks(c).map((m) => <span key={m.key} title={m.title || ''} data-testid={`case-mark-${m.key}`}><Pill color={TONE[m.tone]}>{m.text}</Pill></span>)}
        </div>
      </div>
      <div>
        <input style={input} value={text} onChange={(e) => { typing.current = true; setSaveMsg(''); setText(e.target.value) }}
          onBlur={saveText}
          onKeyDown={(e) => {
            if (e.key === 'Enter') { e.preventDefault(); saveText() }
            if (e.key === 'Escape') { typing.current = false; setText(c.description || ''); setSaveMsg('') }
          }}
          aria-label={`English description of case ${c.id}`} data-testid="case-description" placeholder="a short English description" />
        <div style={{ ...muted, marginTop: 3, display: 'flex', gap: 6, alignItems: 'center' }}>
          {dirty ? <><Btn small onMouseDown={(e) => e.preventDefault()} onClick={saveText} disabled={!text.trim()} data-testid="case-save">Save</Btn>
            <Btn small kind="ghost" onMouseDown={(e) => e.preventDefault()} onClick={() => { typing.current = false; setText(c.description || ''); setSaveMsg('') }}>Undo</Btn>
            <span>saved when you leave the field or press Enter (Esc undoes)</span></>
            : c.description ? (c.description_source === 'edited' ? 'edited by you' : c.description_source === 'from the title' ? 'made from the title: check it' : 'written from the case page: check it') : 'no description yet'}
          {saveMsg && <span data-testid="case-save-msg">{saveMsg}</span>}
        </div>
      </div>
      <div style={{ minWidth: 96, textAlign: 'right' }}>
        {c.excluded ? <Btn small kind="ghost" onClick={() => patch({ excluded: false }, 'Included again')} data-testid="case-include">Include again</Btn>
          : !asking && <Btn small kind="ghost" onClick={() => setAsking(true)} data-testid="case-exclude">Exclude</Btn>}
      </div>
      {asking && (
        <div role="dialog" aria-label="Exclude this case" style={{ gridColumn: '1 / -1', display: 'flex', gap: 6, alignItems: 'center' }}>
          <input style={{ ...input, maxWidth: 360 }} autoFocus value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Why? (for example: weak visuals)"
            aria-label="Reason" data-testid="case-reason" />
          <Btn small kind="secondary" disabled={!reason.trim()} onClick={() => patch({ excluded: true, reason }, 'Excluded')} data-testid="case-exclude-yes">Exclude</Btn>
          <Btn small kind="ghost" onClick={() => setAsking(false)}>Cancel</Btn>
        </div>)}
    </div>
  )
}
