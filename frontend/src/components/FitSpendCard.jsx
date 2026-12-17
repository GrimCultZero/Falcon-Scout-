import { useEffect, useState } from 'react'

// Dashboard "Fit and spend" card (Task 22, record-only). Three plain lines from GET /fit-spend/dashboard
// (api/fit_spend.py): the audit price test ($150 vs $300 letters, replies), Connects per week for the last 4 weeks,
// and hires and revenue by month (the owner's manual "Hired" control in Outcomes; nothing is scraped).
const money = (v) => `$${Math.round(v).toLocaleString('en-US')}`

export default function FitSpendCard({ active = true }) {
  const [d, setD] = useState(null)
  const [error, setError] = useState(null)
  useEffect(() => {
    if (!active) return
    fetch('/fit-spend/dashboard').then(r => { if (!r.ok) throw new Error('API error ' + r.status); return r.json() })
      .then(setD).catch(e => setError(e.message))
  }, [active])
  if (error) return <div style={{ color: 'var(--text3)', fontSize: 12 }}>Fit and spend unavailable: {error}</div>
  if (!d) return <div style={{ color: 'var(--text3)', fontSize: 12 }}>Loading…</div>
  const th = { textAlign: 'right', fontWeight: 600, fontSize: 11, color: 'var(--text3)', padding: '2px 8px' }
  const td = { textAlign: 'right', padding: '2px 8px' }
  const months = d.hires?.months || []
  return (
    <div data-testid="fit-spend-card" style={{ display: 'flex', flexDirection: 'column', gap: 14, fontSize: 12 }}>
      <div data-testid="audit-test-line">
        <b>Audit ${d.audit_test.new.price} test since {d.audit_test.new.since}:</b> {d.audit_test.new.letters} letters, {d.audit_test.new.replies} replies
        <span style={{ color: 'var(--text3)' }}> · ${d.audit_test.old.price} letters since {d.audit_test.old.since}: {d.audit_test.old.letters} letters, {d.audit_test.old.replies} replies</span>
      </div>
      <div data-testid="connects-weekly">
        <div style={{ fontWeight: 600, marginBottom: 4 }}>Connects by week (last 4, Kyiv weeks from Monday)</div>
        <table style={{ borderCollapse: 'collapse' }}>
          <thead><tr><th style={{ ...th, textAlign: 'left' }}>Week of</th><th style={th}>Connects spent</th><th style={th}>Proposals</th><th style={th}>Replies</th><th style={th}>Connects per reply</th></tr></thead>
          <tbody>
            {d.connects_weekly.weeks.map(w => (
              <tr key={w.week_start} data-testid="connects-week">
                <td style={{ ...td, textAlign: 'left' }}>{w.week_start}</td><td style={td}>{w.connects}</td><td style={td}>{w.proposals}</td>
                <td style={td}>{w.replies}</td><td style={td}>{w.connects_per_reply ?? '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div data-testid="hires-by-month">
        <div style={{ fontWeight: 600, marginBottom: 4 }}>Hires and revenue by month</div>
        {months.length === 0
          ? <div style={{ color: 'var(--text3)' }}>No hires recorded yet. Mark a proposal "Hired" in Outcomes and enter its contract value and type.</div>
          : (
            <table style={{ borderCollapse: 'collapse' }}>
              <thead><tr><th style={{ ...th, textAlign: 'left' }}>Month</th><th style={th}>Hires</th><th style={th}>Contract value</th><th style={th}>By type</th><th style={th}>No value yet</th></tr></thead>
              <tbody>
                {months.map(m => (
                  <tr key={m.month} data-testid="hires-month">
                    <td style={{ ...td, textAlign: 'left' }}>{m.month}</td><td style={td}>{m.hires}</td><td style={td}>{money(m.revenue)}</td>
                    <td style={td}>{Object.entries(m.by_type).map(([k, v]) => `${k} ${money(v)}`).join(' · ') || '—'}</td><td style={td}>{m.no_value || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
      </div>
    </div>
  )
}
