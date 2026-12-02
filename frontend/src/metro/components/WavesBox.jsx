// P6 Part A (item 4): the Waves box on the Chains station. "Waves due: N" (a click lists them), the leads whose rest is over and
// "Prepare next wave (N leads)" (it only RE-READS: the website again + hooks; writing the new wave is the normal Write chains click),
// resting leads, "nothing new, skipped" and the yearly limit. Never automatic: every model call is a click.
import { useEffect, useState } from 'react'
import { api } from '../api.js'
import { METRO } from '../theme.js'
import { Btn } from './ui.jsx'
import { prepareLabel, wavesEmptyText, wavesLines } from '../lib/p6.js'

export default function WavesBox({ campaignId, refreshKey, onOpenLead }) {
  const [w, setW] = useState(null)
  const [open, setOpen] = useState(null)
  const [msg, setMsg] = useState('')
  useEffect(() => {
    let live = true
    api(`/campaigns/${campaignId}/waves`).then((r) => { if (live) setW(r) }).catch(() => { if (live) setW(null) })
    return () => { live = false }
  }, [campaignId, refreshKey])
  if (!w) return null
  const lines = wavesLines(w)
  const prep = prepareLabel(w)
  const prepare = async () => {
    const r = await api(`/campaigns/${campaignId}/waves/prepare`, { method: 'POST' })
    window.dispatchEvent(new Event('metro-progress'))
    setMsg(r.started ? '' : (r.reason || 'Not started'))
  }
  return (
    <div style={{ marginTop: 8, fontSize: 12, borderTop: '1px solid rgba(0,86,105,0.12)', paddingTop: 8 }} data-testid="waves-box">
      {!lines.length && <div style={{ color: 'rgba(0,12,14,0.6)' }} data-testid="waves-empty">{wavesEmptyText(w)}</div>}
      <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'center' }}>
        {lines.map((l) => (
          <button key={l.key} type="button" className="mt-linkish" title={l.hint} data-testid={`waves-${l.key}`}
            onClick={() => setOpen(open === l.key ? null : l.key)} style={{ fontSize: 12, fontWeight: l.key === 'due' ? 800 : 600 }}>{l.text}</button>
        ))}
        {(w.counts?.reread_needed || 0) > 0 && (
          <Btn small kind="secondary" onClick={prepare} disabled={prep.disabled} data-testid="prepare-next-wave"
            title="Reads the company of every lead whose rest is over again: the website, then the hooks (one model call per company). It only re-reads: the new wave is written by Write chains, for the leads with 2 or more new facts.">
            {prep.label}</Btn>
        )}
      </div>
      {msg && <div style={{ color: METRO.errorText, marginTop: 4 }}>{msg}</div>}
      {open && (w[open] || []).length > 0 && (
        <ul style={{ margin: '6px 0 0', paddingLeft: 18 }} data-testid="waves-list">
          {(w[open] || []).map((x) => (
            <li key={x.id}><button type="button" className="mt-linkish" onClick={() => onOpenLead?.(x.id)} style={{ fontSize: 12 }}>
              {[x.full_name, x.company_name].filter(Boolean).join(' · ')}</button> <span style={{ color: 'rgba(0,12,14,0.6)' }}>{x.label}</span></li>
          ))}
        </ul>
      )}
    </div>
  )
}
