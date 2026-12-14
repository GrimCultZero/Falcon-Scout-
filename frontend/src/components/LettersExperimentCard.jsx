import { useEffect, useState } from 'react'

// Dashboard "Letters v2 experiment" card (Task 14 G, record-only). Per variant (Short reply / Standard): n sent,
// opened %, qualified reply %, polite reply %, hires, median minutes from posting to sending, boosted share.
// n always shown; under n = 30 a variant shows "not enough data" instead of its rates. Second row: only letters
// sent within 6 h of posting and not boosted. Data: GET /letters/experiment (api/letters_experiment.py).
const LABEL = { short_reply: 'Short reply', standard: 'Standard' }
const pct = (v) => (v == null ? '—' : `${v}%`)
const mins = (v) => (v == null ? '—' : v >= 120 ? `${Math.round(v / 6) / 10} h` : `${Math.round(v)} min`)

function Row({ c, label }) {
  const thin = c.n < 30
  return (
    <tr data-testid="experiment-row" data-variant={c.variant} data-n={c.n}>
      <td style={td}>{label}</td>
      <td style={{ ...td, textAlign: 'right' }}>{c.n}</td>
      {thin ? (
        <td style={{ ...td, color: '#f59e0b', fontSize: 11 }} colSpan={6} data-testid="not-enough-data">not enough data (n &lt; 30)</td>
      ) : (
        <>
          <td style={{ ...td, textAlign: 'right' }}>{pct(c.opened_pct)}</td>
          <td style={{ ...td, textAlign: 'right', fontWeight: 700 }}>{pct(c.qualified_pct)}</td>
          <td style={{ ...td, textAlign: 'right' }}>{pct(c.polite_pct)}</td>
          <td style={{ ...td, textAlign: 'right' }}>{c.hires}</td>
          <td style={{ ...td, textAlign: 'right' }}>{mins(c.median_minutes_post_to_send)}</td>
          <td style={{ ...td, textAlign: 'right' }}>{pct(c.boosted_share_pct)}</td>
        </>
      )}
    </tr>
  )
}

export default function LettersExperimentCard({ active = true }) {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  useEffect(() => {
    if (!active) return
    fetch('/letters/experiment').then(r => { if (!r.ok) throw new Error('API error ' + r.status); return r.json() })
      .then(setData).catch(e => setError(e.message))
  }, [active])

  if (error) return <div style={{ color: 'var(--text3)', fontSize: 12 }}>Experiment stats unavailable: {error}</div>
  if (!data) return <div style={{ color: 'var(--text3)', fontSize: 12 }}>Loading…</div>
  const s = data.suggested_vs_used || {}
  return (
    <div data-testid="letters-experiment-card">
      <div style={{ fontSize: 11, color: 'var(--text3)', marginBottom: 8 }}>{data.note}</div>
      <table style={{ borderCollapse: 'collapse', width: '100%', fontSize: 12 }}>
        <thead><tr>
          <th style={th}></th><th style={{ ...th, textAlign: 'right' }}>n sent</th>
          <th style={{ ...th, textAlign: 'right' }}>Opened</th><th style={{ ...th, textAlign: 'right' }}>Qualified reply</th>
          <th style={{ ...th, textAlign: 'right' }}>Polite reply</th><th style={{ ...th, textAlign: 'right' }}>Hires</th>
          <th style={{ ...th, textAlign: 'right' }}>Median post → send</th><th style={{ ...th, textAlign: 'right' }}>Boosted</th>
        </tr></thead>
        <tbody>
          {data.variants.map(c => <Row key={c.variant} c={c} label={LABEL[c.variant] || c.variant} />)}
          <tr><td colSpan={8} style={{ ...td, color: 'var(--text3)', fontSize: 11, paddingTop: 8 }}>Sent within 6 h of posting, not boosted</td></tr>
          {data.fair.map(c => <Row key={`f-${c.variant}`} c={c} label={LABEL[c.variant] || c.variant} />)}
        </tbody>
      </table>
      <div style={{ fontSize: 11, color: 'var(--text3)', marginTop: 6 }} data-testid="suggested-vs-used">
        Suggestion followed {s.followed || 0} · overridden {s.overridden || 0} · no suggestion {s.no_suggestion || 0}
      </div>
      {/* Task 19.2: postings with 3+ pieces of work get Standard by rule; they are not in the comparison above */}
      <div style={{ fontSize: 11, color: 'var(--text3)', marginTop: 2 }} data-testid="multi-part-count">
        Multi-part, standard by rule: {(data.multi_part || {}).n || 0}
        {(data.multi_part || {}).short_reply ? ` (Short reply used anyway on ${data.multi_part.short_reply})` : ''}
        {' · '}no suggestion, not compared: {data.not_compared_no_suggestion || 0}
      </div>
    </div>
  )
}

const th = { textAlign: 'left', padding: '4px 8px', color: 'var(--text3)', fontWeight: 600, borderBottom: '1px solid var(--border)' }
const td = { padding: '4px 8px', borderBottom: '1px solid var(--border)' }
