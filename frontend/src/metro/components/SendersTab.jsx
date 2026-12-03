// Senders (Phase 2: the LinkedIn account registry). Accounts register themselves from the Metro LinkedIn Scraper
// extension (it reads who is signed in from linkedin.com/feed; no extra visit). Here Oleh sets the role (only
// ONE account is the messenger), the daily visit cap (1-80) and whether an account is active. Mailboxes arrive
// in Phase 4.
import { useCallback, useEffect, useState } from 'react'
import { api } from '../api.js'
import { METRO } from '../theme.js'
import { Btn, Err, Pill, card, input } from './ui.jsx'
import { AccountWeekAndCaps } from './LinkedInWizard.jsx'

// P6 Part F: who reads LinkedIn pages (scrapers always; a messenger only when switched on), DevScout's monthly tally (Pacific
// month: LinkedIn's limit resets on the 1st, Pacific time) and the pause after a wall or a limit.
export function ScrapeLine({ a, patch }) {
  const p = a.paused
  return (
    <div data-testid="scrape-line" style={{ gridColumn: '1 / -1', display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'center', fontSize: 12, color: 'rgba(0,12,14,0.7)' }}>
      {a.role === 'scraper'
        ? <span>Reads LinkedIn pages (company About and Jobs, profiles)</span>
        : <label style={{ display: 'inline-flex', gap: 6, alignItems: 'center' }} title="A messenger reads no LinkedIn pages unless this is on">
            <input type="checkbox" checked={!!a.scrapes} onChange={(e) => patch(a.id, { scrapes: e.target.checked })} aria-label="Also reads LinkedIn pages" />
            Also reads LinkedIn pages</label>}
      <span>This month (Pacific, {a.month || '...'}): <b>{a.month_visits ?? 0}</b> LinkedIn pages</span>
      {p && <>
        <Pill color={METRO.error}>paused</Pill>
        <span>{p.reason}{p.until ? ` · until ${String(p.until).slice(0, 10)}` : ' · until you resume it'}</span>
        <Btn kind="ghost" small onClick={() => patch(a.id, { resume: true })}>Resume</Btn>
      </>}
    </div>
  )
}

export default function SendersTab() {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [li, setLi] = useState({})
  const load = useCallback(() => { api('/li/accounts').then((j) => setLi(Object.fromEntries(j.accounts.map((a) => [a.id, a])))).catch(() => {}); return api('/accounts').then((j) => { setData(j); setError('') }).catch((e) => setError(e.message)) }, [])
  useEffect(() => { load(); const t = setInterval(load, 15000); return () => clearInterval(t) }, [load])

  const patch = async (id, body) => {
    try { await api(`/accounts/${id}`, { method: 'PATCH', json: body }); load() } catch (e) { setError(e.message) }
  }
  return (
    <div style={{ display: 'grid', gap: 16, maxWidth: 980 }}>
      <div style={card} data-testid="accounts">
        <h3 style={{ margin: '0 0 4px', fontSize: 15, color: METRO.teal }}>LinkedIn accounts</h3>
        <p style={{ margin: '0 0 10px', fontSize: 12, color: 'rgba(0,12,14,0.6)' }}>
          One Chrome profile per account, each with the Metro LinkedIn extension (folder <code>metro-linkedin</code>, load it at chrome://extensions).
          Open linkedin.com/feed once in a profile and it appears here. Today: {data ? `${data.visits} visits of ${data.cap}` : '...'}.
          Up to 3 accounts are messengers (each with its own message caps); the others only scrape (a messenger reads LinkedIn pages only with "Also reads LinkedIn pages" on). A sign-in wall pauses that account until you resume it; LinkedIn's monthly limit pauses it until the 1st (Pacific). Visits are counted before they happen and can never pass the cap.
        </p>
        <Err error={error} />
        {data && data.accounts.length === 0 && <div style={{ fontSize: 13 }}>No account has registered yet.</div>}
        {(data?.accounts || []).map((a) => (
          <div key={a.id} style={{ display: 'grid', gridTemplateColumns: '1.4fr 1fr 150px 90px auto', gap: 10, alignItems: 'center', padding: '8px 0', borderTop: '1px solid rgba(0,86,105,0.1)', fontSize: 13 }}>
            <div><b>{a.label}</b><div style={{ fontSize: 11, color: 'rgba(0,12,14,0.55)' }}>{a.account_ref}{a.chrome_profile ? ` · ${a.chrome_profile}` : ''}</div></div>
            <div><select style={{ ...input, width: 'auto' }} value={a.role} onChange={(e) => patch(a.id, { role: e.target.value })} aria-label="Role">
              <option value="scraper">scraper</option><option value="messenger">messenger</option></select></div>
            <div>Visits <b>{a.visits_today}</b> of <b>{a.cap_today}</b>
              <div><input style={{ ...input, width: 70, padding: '3px 6px' }} type="number" min="1" max="80" defaultValue={a.daily_cap ?? ''} placeholder="default"
                aria-label="Daily cap" onBlur={(e) => { const v = e.target.value === '' ? null : Number(e.target.value); if (v !== a.daily_cap) patch(a.id, { daily_cap: v }) }} /></div></div>
            <div><Pill color={a.active ? '#1a9d5c' : 'rgba(0,12,14,0.5)'}>{a.active ? 'active' : 'off'}</Pill></div>
            <Btn kind="ghost" small onClick={() => patch(a.id, { active: !a.active })}>{a.active ? 'Switch off' : 'Switch on'}</Btn>
            <ScrapeLine a={a} patch={patch} />
            {li[a.id] && <div style={{ gridColumn: '1 / -1' }}><AccountWeekAndCaps a={li[a.id]} onChanged={load} /></div>}
          </div>
        ))}
      </div>
    </div>
  )
}
