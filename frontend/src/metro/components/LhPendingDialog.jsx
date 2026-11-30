// P4a Part B (METRO_PLAN 20): people Linked Helper's "Send person to webhook" sent to Metro who match no lead of any campaign.
// They are NEVER added to a campaign by themselves: Oleh adds the ones he wants to this campaign (through the CSV import itself:
// the same dedup, suppression and persona rules) or dismisses them. Someone dismissed comes back only if Linked Helper later
// sends something new for them (an email, or a later invite state).
import { useEffect, useState } from 'react'
import { api } from '../api.js'
import { METRO } from '../theme.js'
import { Btn, Err, card } from './ui.jsx'

export default function LhPendingDialog({ campaign, onClose, onDone }) {
  const [list, setList] = useState(null)
  const [picked, setPicked] = useState(new Set())
  const [error, setError] = useState('')
  const [result, setResult] = useState(null)
  const load = () => api('/lh-pending').then((j) => { setList(j.pending); setError('') }).catch((e) => setError(e.message))
  useEffect(() => { load() }, [])
  useEffect(() => {
    const esc = (e) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', esc)
    return () => window.removeEventListener('keydown', esc)
  }, [onClose])
  const ids = [...picked]
  const toggle = (id) => { const n = new Set(picked); n.has(id) ? n.delete(id) : n.add(id); setPicked(n) }
  const add = async () => {
    const r = await api('/lh-pending/add', { method: 'POST', json: { ids, campaign_id: campaign.id } })
    setResult(r.summary); setPicked(new Set()); await load(); onDone?.()
    return undefined
  }
  const dismiss = async () => {
    const r = await api('/lh-pending/dismiss', { method: 'POST', json: { ids } })
    setPicked(new Set()); await load(); onDone?.()
    return `${r.dismissed} dismissed`
  }
  return (
    <div role="dialog" aria-modal="true" aria-label="People from Linked Helper" data-testid="lh-pending-dialog"
      style={{ position: 'fixed', inset: 0, background: 'rgba(0,12,14,0.55)', zIndex: 50, display: 'grid', placeItems: 'center', padding: 20 }}>
      <div style={{ ...card, width: 'min(760px, 100%)', maxHeight: '88vh', overflow: 'auto' }}>
        <h2 style={{ margin: '0 0 4px', fontSize: 18, color: METRO.teal }}>People from Linked Helper not in any campaign</h2>
        <p style={{ margin: '0 0 12px', fontSize: 12, color: 'rgba(0,12,14,0.62)' }}>
          Linked Helper sent them to Metro's webhook, but they match no lead of any campaign. Nothing is added by itself. Tick the ones that
          belong in <b>{campaign.name}</b> and add them (the same rules as a CSV import: duplicates, the suppression list, the persona score),
          or dismiss them.
        </p>
        <Err error={error} />
        {result && <div data-testid="lh-pending-result" style={{ fontSize: 12.5, margin: '0 0 10px', borderLeft: '4px solid #1a9d5c', padding: '4px 10px' }}>
          <b>{result.headline}</b>{result.lines?.length ? <ul style={{ margin: '4px 0 0', paddingLeft: 18 }}>{result.lines.map((l, i) => <li key={i}>{l}</li>)}</ul> : null}</div>}
        {list == null ? <div style={{ fontSize: 13 }}>Loading ...</div> : list.length === 0 ? <div style={{ fontSize: 13 }}>Nobody is waiting.</div> : (
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12.5 }}>
            <thead><tr style={{ textAlign: 'left', color: METRO.teal, fontSize: 12 }}>
              <th style={{ width: 26 }}><input type="checkbox" aria-label="Tick all" checked={picked.size === list.length} onChange={() => setPicked(picked.size === list.length ? new Set() : new Set(list.map((p) => p.id)))} /></th>
              <th>Person</th><th>Company</th><th>Email</th><th>LinkedIn</th><th>Last sent</th></tr></thead>
            <tbody>{list.map((p) => (
              <tr key={p.id} style={{ borderTop: '1px solid rgba(0,86,105,0.1)' }} data-testid="lh-pending-row">
                <td><input type="checkbox" aria-label={`Tick ${p.full_name || p.id}`} checked={picked.has(p.id)} onChange={() => toggle(p.id)} /></td>
                <td><b>{p.profile_url ? <a href={p.profile_url} target="_blank" rel="noreferrer" style={{ color: METRO.ink }}>{p.full_name || '(no name)'}</a> : (p.full_name || '(no name)')}</b>
                  <div style={{ fontSize: 11, color: 'rgba(0,12,14,0.6)' }}>{p.title}</div></td>
                <td>{p.company_name || '-'}</td>
                <td style={{ fontSize: 11.5 }}>{p.email || '-'}</td>
                <td>{p.invite_status || 'not invited'}</td>
                <td style={{ fontSize: 11 }}>{(p.last_at || '').slice(0, 16).replace('T', ' ')}{p.calls > 1 ? ` (${p.calls} calls)` : ''}</td>
              </tr>))}</tbody>
          </table>
        )}
        <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end', marginTop: 14 }}>
          <Btn kind="ghost" onClick={onClose} data-testid="lh-pending-close">Close</Btn>
          <Btn kind="ghost" onClick={dismiss} disabled={!ids.length} data-testid="lh-pending-dismiss">{`Dismiss ${ids.length || ''}`.trim()}</Btn>
          <Btn onClick={add} disabled={!ids.length} data-testid="lh-pending-add">{ids.length ? `Add ${ids.length} to ${campaign.name}` : 'Add to this campaign'}</Btn>
        </div>
      </div>
    </div>
  )
}
