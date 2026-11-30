// P4a, Minor fix 11 (Oleh, 28 Nov): when no campaign is open, Metro shows its campaigns as CARDS, like DevScout's projects screen
// (baba-leada ProjectsScreen.jsx): name, line colour, segment and region, lead count, a stage summary, the last activity, the
// status, and a "+ New campaign" card. One click opens that campaign's Leads. The Leads tab's "All campaigns" link comes back here.
import { METRO } from '../theme.js'
import { Pill, card, lineColor } from './ui.jsx'
import { cardStage, lastActivity } from '../lib/p4a.js'

export default function CampaignCards({ campaigns, line = null, onOpen, onNew, loading = false, error = '' }) {
  const list = (campaigns || []).filter((c) => !line || c.type === line)
  return (
    <div data-testid="campaign-cards">
      <div style={{ display: 'flex', alignItems: 'baseline', gap: 10, margin: '0 0 12px' }}>
        <h2 style={{ margin: 0, fontSize: 19, fontWeight: 800, color: METRO.teal }}>Campaigns</h2>
        <span style={{ fontSize: 12, color: 'rgba(0,12,14,0.6)' }}>{loading ? 'Loading ...' : 'Click a card to open its leads.'}</span>
      </div>
      {error && <div role="alert" style={{ fontSize: 12, color: METRO.errorText, marginBottom: 8 }} data-testid="cards-error">{error}</div>}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(260px, 1fr))', gap: 14 }}>
        {list.map((c) => (
          <button key={c.id} type="button" className="mt-ccard" onClick={() => onOpen(c.id)} data-testid="campaign-card" data-campaign={c.id}
            title="Open this campaign's leads"
            style={{ ...card, textAlign: 'left', cursor: 'pointer', fontFamily: METRO.font, padding: '14px 16px 12px', position: 'relative',
              borderTop: `5px solid ${lineColor(c.type)}`, display: 'flex', flexDirection: 'column', gap: 6, minHeight: 132 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8, alignItems: 'flex-start' }}>
              <strong style={{ fontSize: 15.5, color: METRO.ink, lineHeight: 1.25 }}>{c.name}</strong>
              <Pill color={c.status === 'active' || c.status === 'running' ? '#1a9d5c' : METRO.teal} solid={c.status === 'active' || c.status === 'running'}>{c.status}</Pill>
            </div>
            <div style={{ fontSize: 12, color: 'rgba(0,12,14,0.62)' }}>
              <span style={{ display: 'inline-block', width: 14, height: 4, borderRadius: 2, background: lineColor(c.type), marginRight: 6, verticalAlign: 2 }} />
              {c.type === 'agency' ? 'Agency line' : 'Niche line'}{c.region ? ` · ${c.region}` : ''}{c.month ? ` · ${c.month}` : ''}
            </div>
            <div style={{ fontSize: 22, fontWeight: 800, color: METRO.ink, lineHeight: 1 }}>{c.leads ?? 0}<span style={{ fontSize: 12, fontWeight: 600, color: 'rgba(0,12,14,0.55)' }}> lead{c.leads === 1 ? '' : 's'}</span></div>
            <div style={{ fontSize: 12, fontWeight: 700, color: METRO.teal }} data-testid="card-stage">{cardStage(c)}</div>
            <div style={{ fontSize: 11, color: 'rgba(0,12,14,0.5)', marginTop: 'auto' }}>{lastActivity(c.last_activity)}</div>
          </button>
        ))}
        <button type="button" onClick={onNew} data-testid="campaign-card-new" className="mt-ccard"
          style={{ ...card, cursor: 'pointer', fontFamily: METRO.font, minHeight: 132, border: '2px dashed rgba(0,86,105,0.35)', background: 'rgba(255,255,255,0.6)',
            display: 'grid', placeItems: 'center', color: METRO.teal, fontWeight: 800, fontSize: 15 }}>
          + New campaign
        </button>
      </div>
      {!loading && campaigns && campaigns.length > 0 && list.length === 0 && (
        <div style={{ fontSize: 12, color: 'rgba(0,12,14,0.6)', marginTop: 10 }}>No {line} campaigns. Click the {line} line in the header to show both.</div>
      )}
    </div>
  )
}
