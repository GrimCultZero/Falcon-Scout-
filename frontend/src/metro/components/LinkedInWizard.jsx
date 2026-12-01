// P5 Part B: the LinkedIn Wizard (Metro tab), like DevScout's: a campaign menu on the left that keeps campaigns after launch, a
// budget strip per account, a table of leads with L1-L3, their dates and status, launch buttons (one step, one confirmation; the
// FIRST real launch of a campaign sends ONE message to watch), a dry run, Check for replies, Stop. Messages go out through Metro's
// extension (DevScout's engine) in the messenger's Chrome profile; Linked Helper's CSV stays as the alternative (Leads > Send).
import { useCallback, useEffect, useState } from 'react'
import { api } from '../api.js'
import { METRO } from '../theme.js'
import { budgetLine, launchConfirm, liStatus } from '../lib/p5li.js'
import { Btn, Err, LinePill, Pill, card, input } from './ui.jsx'

const muted = { fontSize: 12, color: 'rgba(0,12,14,0.6)' }

export default function LinkedInWizard({ openId = null, onOpened, active }) {
  const [list, setList] = useState(null)
  const [cur, setCur] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => { if (openId) { setCur(openId); onOpened?.() } }, [openId])   // eslint-disable-line react-hooks/exhaustive-deps
  const load = useCallback(() => api('/li/campaigns').then((j) => { setList(j); setError(''); if (!cur && j.campaigns[0]) setCur(j.campaigns[0].id) })
    .catch((e) => setError(e.message)), [cur])
  useEffect(() => { if (!active) return undefined; load(); const t = setInterval(load, 5000); return () => clearInterval(t) }, [load, active])
  return (
    <div style={{ display: 'grid', gap: 14, maxWidth: 1280 }} data-testid="linkedin-wizard">
      <Budget accounts={list?.accounts || []} />
      <Err error={error} />
      <div style={{ display: 'grid', gridTemplateColumns: '240px 1fr', gap: 14, alignItems: 'start' }}>
        <nav style={{ ...card, padding: 10, display: 'grid', gap: 4 }} data-testid="li-campaign-menu">
          <b style={{ fontSize: 12, color: METRO.teal, padding: '2px 6px' }}>LinkedIn campaigns</b>
          {(list?.campaigns || []).length === 0 && <div style={{ ...muted, padding: 6 }}>None yet: Leads &gt; Send &gt; "Create LinkedIn campaign".</div>}
          {(list?.campaigns || []).map((c) => (
            <button key={c.id} type="button" onClick={() => setCur(c.id)} className="mt-linkish"
              style={{ textAlign: 'left', padding: '6px 8px', borderRadius: 8, background: cur === c.id ? 'rgba(55,187,213,0.15)' : 'transparent', opacity: c.status === 'archived' ? 0.55 : 1 }}>
              <div style={{ fontWeight: 700, fontSize: 13 }}>{c.name}</div>
              <div style={muted}>{c.leads} leads · {c.sent} sent{c.open_batch ? ' · running' : ''}</div>
            </button>
          ))}
        </nav>
        {cur ? <Campaign id={cur} accounts={list?.accounts || []} active={active} onChanged={load} /> : <div style={card}>Pick a campaign on the left.</div>}
      </div>
    </div>
  )
}

function Budget({ accounts }) {
  if (!accounts.length) return <div style={{ ...card, ...muted }}>No LinkedIn account yet: open linkedin.com/feed once in each account's Chrome profile with the Metro LinkedIn extension.</div>
  return (
    <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }} data-testid="li-budget">
      {accounts.filter((a) => a.active).map((a) => (
        <div key={a.id} style={{ ...card, padding: '8px 12px', fontSize: 12 }}>
          <b>{a.label}</b> <Pill color={a.role === 'messenger' ? METRO.teal : 'rgba(0,12,14,0.5)'}>{a.role}</Pill>{' '}
          <Pill color={a.week_mode === 'metro' ? '#1a9d5c' : '#b36b00'}>{a.week_mode === 'metro' ? 'Metro week' : 'Linked Helper week'}</Pill>
          <div style={{ ...muted, marginTop: 3 }}>{budgetLine(a)}</div>
        </div>
      ))}
    </div>
  )
}

function Campaign({ id, accounts, active, onChanged }) {
  const [d, setD] = useState(null)
  const [error, setError] = useState('')
  const load = useCallback(() => api(`/li/campaigns/${id}`).then((j) => { setD(j); setError('') }).catch((e) => setError(e.message)), [id])
  useEffect(() => { if (!active) return undefined; load(); const t = setInterval(load, 4000); return () => clearInterval(t) }, [load, active])
  if (!d) return <div style={card}><Err error={error} />Loading ...</div>
  const c = d.campaign
  const ob = c.open_batch
  const go = async (step, mode) => {
    if (!window.confirm(launchConfirm(c, step, mode))) return null
    const r = await api(`/li/campaigns/${id}/launch`, { method: 'POST', json: { step, mode, confirm: mode === 'send' } })
    load(); onChanged?.()
    return r.started ? `${mode === 'send' ? 'Launched' : 'Dry run queued'}: ${step}, ${r.batch.items.length} lead(s). The extension in ${c.account}'s Chrome profile takes it.`
      : { kind: 'warn', text: `Not started: ${r.reason}` }
  }
  const replies = async () => {
    const r = await api(`/li/campaigns/${id}/reply-check`, { method: 'POST' })
    load()
    return r.started ? `Reply check queued (${r.batch.items.length} people, through Messages: no profile visit)` : { kind: 'warn', text: `Not started: ${r.reason}` }
  }
  const messengers = accounts.filter((a) => a.role === 'messenger')
  const byLead = []
  for (const r of d.rows) {
    let g = byLead.find((x) => x.lead_id === r.lead_id)
    if (!g) { g = { lead_id: r.lead_id, lead: r.lead, company: r.company, steps: {} }; byLead.push(g) }
    g.steps[r.label] = r
  }
  return (
    <div style={{ display: 'grid', gap: 12 }} data-testid="li-campaign">
      <div style={{ ...card, display: 'grid', gap: 8 }}>
        <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
          <LinePill type={c.line}>{c.line || 'campaign'}</LinePill><b style={{ fontSize: 16 }}>{c.name}</b>
          <span style={muted}>{c.campaign} · {c.leads} connected leads · {c.sent} messages sent</span>
          <select style={{ ...input, width: 'auto', marginLeft: 'auto' }} value={c.sender_id || ''} aria-label="Messenger account"
            onChange={(e) => api(`/li/campaigns/${id}`, { method: 'PATCH', json: { sender_id: Number(e.target.value) } }).then(load)}>
            <option value="" disabled>choose the messenger</option>
            {messengers.map((a) => <option key={a.id} value={a.id}>{a.label}</option>)}
          </select>
        </div>
        {c.first_launch && <div style={{ fontSize: 12.5, color: '#b36b00' }} data-testid="first-launch-note">The first real launch sends ONE message, so it can be watched.</div>}
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
          {['L1', 'L2', 'L3'].map((st) => (
            <span key={st} style={{ display: 'inline-flex', gap: 4 }}>
              <Btn small kind="primary" disabled={!!ob || !c.due[st]} onClick={() => go(st, 'send')} data-testid={`launch-${st}`}>Send {st} ({c.due[st]} due)</Btn>
              <Btn small kind="ghost" disabled={!!ob || !c.due[st]} onClick={() => go(st, 'dry')} title="Reads Messages and says what it would send; sends nothing">Dry run</Btn>
            </span>
          ))}
          <Btn small kind="secondary" disabled={!!ob} onClick={replies} data-testid="li-reply-check">Check for replies</Btn>
          {ob && <Btn small kind="ghost" onClick={() => api(`/li/batches/${ob.id}/stop`, { method: 'POST' }).then(() => { load(); return 'Stop sent: the extension stops after the current person' })}
            data-testid="li-stop">Stop ({ob.mode} {ob.step || ''}: {ob.status}{ob.pause ? `, paused: ${ob.pause}` : ''})</Btn>}
        </div>
        <div style={muted}>Messages go only to 1st-degree connections with no earlier message in the thread, still at the company; anything unreadable is skipped, never guessed. 20 a day, 60 a week, 3 an hour, 9-18 on weekdays (the account's time). Linked Helper's CSV stays the alternative (Leads &gt; Send).</div>
      </div>
      <div style={{ ...card, padding: 0, overflow: 'auto' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12.5 }} data-testid="li-rows">
          <thead><tr style={{ textAlign: 'left', background: 'rgba(0,86,105,0.06)' }}>
            {['Lead', 'L1', 'L2', 'L3'].map((h) => <th key={h} style={{ padding: '8px 10px' }}>{h}</th>)}</tr></thead>
          <tbody>{byLead.map((g) => (
            <tr key={g.lead_id} style={{ borderTop: '1px solid rgba(0,86,105,0.08)', verticalAlign: 'top' }}>
              <td style={{ padding: '6px 10px' }}><b>{g.lead}</b><div style={muted}>{g.company}</div></td>
              {['L1', 'L2', 'L3'].map((st) => {
                const r = g.steps[st]
                if (!r) return <td key={st} style={{ padding: '6px 10px', ...muted }}>-</td>
                const s = liStatus(r.status)
                return <td key={st} style={{ padding: '6px 10px', maxWidth: 260 }} title={r.text}>
                  <Pill color={s.color}>{s.label}</Pill> <span style={muted}>{r.due || (r.sent_at || '').slice(0, 10)}</span>
                  <div style={muted}>{r.reason}{r.last_check ? ` · last check: ${r.last_check}` : ''}</div></td>
              })}
            </tr>))}</tbody>
        </table>
      </div>
      {d.batches.length > 0 && <div style={{ ...card, fontSize: 12 }} data-testid="li-batches"><b>Launches</b>
        {d.batches.map((b) => <div key={b.id} style={{ marginTop: 4 }}>#{b.id} {b.mode} {b.step || ''} · {b.status}{b.note ? ` · ${b.note}` : ''}{b.stop_reason ? ` · stopped: ${b.stop_reason}` : ''}
          <span style={muted}> · {b.items.map((i) => `${i.name}: ${i.status}`).join('; ')}</span></div>)}</div>}
    </div>
  )
}

// Senders: the week mode and the safe limits per LinkedIn account (P5 Part B 3)
export function AccountWeekAndCaps({ a, onChanged }) {
  const set = (body) => api(`/li/accounts/${a.id}`, { method: 'PATCH', json: body }).then(onChanged)
  const flip = () => {
    const next = a.week_mode === 'metro' ? 'linked_helper' : 'metro'
    if (!window.confirm(next === 'linked_helper' ? `Put ${a.label} in a Linked Helper week? Metro will open no LinkedIn page and send no message from it (queued launches are cancelled).`
      : `Put ${a.label} in a Metro week? Make sure Linked Helper does not run on this account this week.`)) return null
    return set({ week_mode: next }).then(() => `${a.label}: ${next === 'metro' ? 'Metro' : 'Linked Helper'} week`)
  }
  return (
    <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap', fontSize: 12 }} data-testid="account-week">
      <Btn small kind="ghost" onClick={flip}>{a.week_mode === 'metro' ? 'Metro week' : 'Linked Helper week'} (switch)</Btn>
      <span style={muted}>One tool per account per week: in a Linked Helper week Metro neither visits LinkedIn nor sends a message from this account.</span>
      {a.role === 'messenger' && <>
        {[['msg_day', 'a day'], ['msg_week', 'a week'], ['msg_hour', 'an hour']].map(([k, lbl]) => (
          <label key={k} style={muted}><input style={{ ...input, width: 52, padding: '2px 5px' }} type="number" min="1" defaultValue={a.caps?.[k]} aria-label={`Messages ${lbl}`}
            onBlur={(e) => { const v = Number(e.target.value); if (v && v !== a.caps?.[k]) set({ caps: { [k]: v } }) }} /> {lbl}</label>))}
        <span style={muted}>(at most 25 / 80 / 15)</span>
      </>}
    </div>
  )
}
