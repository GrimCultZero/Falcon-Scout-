// The lead panel (METRO_PLAN.md Phase 3, step 5; Oleh's table layout of 25 Nov): a click on a row of the Leads table opens it.
// Top: a short summary of everything known (company facts, why it scored, the angle, channels, colleagues at the same company).
// Then the hooks with their evidence. Then the chain in send order (channel, day, text), editable, with the checks' flags and
// Approve / Send anyway (stored with its date). Nothing here sends anything.
// P3b (27 Nov): the chain is a WAVE (DevScout's shape): its ONE angle and the 2-3 facts it uses are shown above the messages, each
// message says its job, a failing wave says "Do not send as is", and "Change case" picks the case under the approach email (the
// cases matching the agency's client niche and the service first, then all).
// P4a (Minor fixes 12 and 13, Oleh 28 Nov): this is the ONE place for a lead's details. The Leads table, a shortlist row and every
// hooks count open it; it slides in from the right, fixed to the viewport (the page behind stays where it was), scrolls on its own,
// has Summary · Hooks · Chain tabs (it opens at the one that was clicked), Prev / Next (and the arrow keys) through the list it was
// opened from, and Esc / Close. The summary shows the email with its status (catch-all amber), its source and "I verified it".
import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../api.js'
import { METRO } from '../theme.js'
import { Btn, Err, Logo, Pill, input } from './ui.jsx'
import { Empty } from './Marks.jsx'
import { case2FarText, chainNotesText, chainPill, channelsText, sizeNote, touchHead, trackText, waveGroups } from '../lib/chainView.js'
import { canMarkVerified, emailChip, neighbours, panelKey } from '../lib/p4a.js'
import LinkedInDoneButton from './LinkedInDoneButton.jsx'
import { LINE_TONE, lineNote } from '../lib/p6.js'
import { CATCH_ALL_PANEL, agencyPick, verifiedLine } from '../lib/p7.js'
import { AuditButton } from './AuditDraft.jsx'
import HandMark from './HandMark.jsx'

const muted = { fontSize: 11.5, color: 'rgba(0,12,14,0.6)' }
// P4b: where each fact of the wave goes (one fact per message, nothing reused across the LinkedIn and the email wave)
const FACT_WHERE = { li_hook: 'LinkedIn L2', li_close: 'LinkedIn L3', hook: 'hook email', approach: 'approach email', close: 'email close',
  value: 'Email 3, a short follow-up' }
const h4 = { margin: '16px 0 6px', fontSize: 12, fontWeight: 800, color: METRO.teal, letterSpacing: '0.05em', textTransform: 'uppercase' }

const SECTIONS = [['summary', 'Summary'], ['hooks', 'Hooks'], ['chain', 'Chain']]

export default function LeadPanel({ leadId, section = 'summary', list = null, onClose, onChanged, onOpenLead, onOpenReview }) {
  const [d, setD] = useState(null)
  const [error, setError] = useState('')
  const [tab, setTab] = useState(section)
  const [evidence, setEvidence] = useState(null)
  const bodyRef = useRef(null)
  const refs = { summary: useRef(null), hooks: useRef(null), chain: useRef(null) }
  const nav = neighbours(list, leadId)
  const go = useCallback((id) => { if (id != null) onOpenLead?.(id) }, [onOpenLead])
  const load = useCallback(async () => {
    try { setD(await api(`/leads/${leadId}/panel`)); setError('') } catch (e) { setError(e.message) }
  }, [leadId])
  useEffect(() => { setD(null); setEvidence(null); load() }, [load])
  // open at the section that was clicked (a hooks count opens at Hooks); Prev / Next keep the section shown
  const jump = useCallback((key) => {
    setTab(key)
    const el = refs[key]?.current, box = bodyRef.current
    if (el && box) box.scrollTop = key === 'summary' ? 0 : el.offsetTop - box.offsetTop - 6
  }, [])     // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (d && d.lead?.id === leadId) jump(tab) }, [d, leadId])     // eslint-disable-line react-hooks/exhaustive-deps
  const onScroll = () => {
    const box = bodyRef.current
    if (!box) return
    let cur = 'summary'
    for (const [k] of SECTIONS) { const el = refs[k].current; if (el && el.offsetTop - box.offsetTop - 40 <= box.scrollTop) cur = k }
    if (cur !== tab) setTab(cur)
  }
  // a chain run finishing (the header strip) reloads the panel, so a rewrite shows up by itself
  useEffect(() => {
    const h = () => setTimeout(load, 1200)
    window.addEventListener('metro-progress', h)
    return () => window.removeEventListener('metro-progress', h)
  }, [load])
  useEffect(() => {
    const key = (e) => {
      if (e.key === 'Escape') { onClose(); return }
      const k = panelKey(e)
      if (!k) return
      const to = k === 'prev' ? nav.prev : nav.next
      if (to != null) { e.preventDefault(); go(to) }
    }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  }, [onClose, nav.prev, nav.next, go])
  const loadEvidence = async () => { if (!evidence) { try { setEvidence(await api(`/leads/${leadId}/evidence`)) } catch (e) { setError(e.message) } } }
  const markVerified = async () => {
    await api(`/leads/${leadId}/email-status`, { method: 'POST', json: { status: 'verified' } })
    await load(); onChanged?.()
    return `${d?.lead?.email} marked verified`
  }

  const changed = (chain) => { if (chain) setD((x) => (x ? { ...x, chain } : x)); onChanged?.() }
  const approve = async (sendAnyway) => {
    const r = await api(`/leads/${leadId}/chain/approve`, { method: 'POST', json: { send_anyway: !!sendAnyway } })
    changed(r.chain)
    return r.send_anyway ? 'Approved with Send anyway (the date is stored on the failing touches)' : 'Chain approved'
  }
  const unapprove = async () => { const r = await api(`/leads/${leadId}/chain/unapprove`, { method: 'POST' }); changed(r.chain); return 'Approval taken back' }
  const rewrite = async () => {
    const r = await api(`/leads/${leadId}/chain`, { method: 'POST' })
    window.dispatchEvent(new Event('metro-progress'))
    return r.started ? undefined : { kind: 'warn', text: r.reason || 'The chain was not started' }
  }
  const makePrimary = async () => { await api(`/leads/${leadId}/primary`, { method: 'POST' }); await load(); onChanged?.(); return 'This person is now the company\'s primary contact' }
  const pickAgency = async (value) => {
    await api(`/leads/${leadId}/agency-pick`, { method: 'POST', json: { value } })
    await load(); onChanged?.()
    return value === 'agency' ? 'Marked an agency: never the direct line' : value === 'not_agency' ? 'Marked not an agency: checked for the direct line' : 'Pick cleared'
  }
  const decide = async (decision) => { await api(`/leads/${leadId}`, { method: 'PATCH', json: { decision } }); await load(); onChanged?.() }

  const lead = d?.lead
  const chain = d?.chain
  const pill = chainPill(chain?.status)
  const failing = chain?.touches?.some((t) => !t.checks_passed) || (chain?.notes?.chain_flags || []).length > 0
  const ch = channelsText(lead?.channels)
  return (
    <aside className="mt-panel" role="dialog" aria-label="Lead" data-testid="lead-panel">
      <div className="mt-panel-head">
        {lead && <Logo src={d?.company?.logo} name={lead.company_name} size={38} />}
        <div style={{ minWidth: 0, flex: 1 }}>
          <div style={{ fontSize: 17, fontWeight: 800 }}>{lead ? (lead.full_name || '(no name)') : 'Loading ...'}</div>
          {lead && <div style={muted}>{lead.title}{lead.company_name ? ` · ${lead.company_name}` : ''}{lead.location ? ` · ${lead.location}` : ''}</div>}
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 4, flex: 'none' }}>
          {nav.total > 1 && nav.pos && <span style={{ ...muted, marginRight: 2 }} data-testid="panel-pos">{nav.pos} of {nav.total}</span>}
          <button type="button" className="mt-panel-nav" onClick={() => go(nav.prev)} disabled={nav.prev == null} aria-label="Previous lead (up arrow)" title="Previous lead (up arrow)" data-testid="panel-prev">‹</button>
          <button type="button" className="mt-panel-nav" onClick={() => go(nav.next)} disabled={nav.next == null} aria-label="Next lead (down arrow)" title="Next lead (down arrow)" data-testid="panel-next">›</button>
          <button type="button" className="mt-panel-x" onClick={onClose} aria-label="Close the panel (Esc)" title="Close (Esc)" data-testid="panel-close">×</button>
        </div>
      </div>
      <div className="mt-panel-tabs" role="tablist" aria-label="Lead sections">
        {SECTIONS.map(([k, label]) => (
          <button key={k} type="button" role="tab" aria-selected={tab === k} className={`mt-panel-tab${tab === k ? ' is-on' : ''}`} onClick={() => jump(k)} data-testid={`panel-tab-${k}`}>
            {label}{k === 'hooks' && d ? ` (${d.hooks.length})` : ''}{k === 'chain' && d?.chain?.touches?.length ? ` (${d.chain.touches.length})` : ''}
          </button>
        ))}
      </div>
      <div className="mt-panel-body" ref={bodyRef} onScroll={onScroll}>
        <Err error={error} />
        {!d ? <Empty moving>Loading ...</Empty> : (
          <>
            {/* summary */}
            <div ref={refs.summary} />
            <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', alignItems: 'center' }} data-testid="panel-summary">
              <Pill color={METRO.teal}>fit {lead.fit_score ?? '-'}</Pill>
              <Pill color={METRO.teal}>persona {lead.persona_score ?? '-'} {lead.persona_verdict || ''}</Pill>
              <Pill color={lead.channels.email_sendable ? '#1a9d5c' : '#7a8a8e'}>{ch.email}</Pill>
              <Pill color={lead.channels.linkedin === 'connected' ? '#1a9d5c' : '#7a8a8e'}>{ch.linkedin}</Pill>
              {ch.extra && <Pill color={METRO.teal}>{ch.extra}</Pill>}
              {lead.account_role === 'held' && <Pill color="#8a6d00">held: same company</Pill>}
              {lead.account_role === 'primary' && d.colleagues.length > 0 && <Pill color={METRO.teal}>primary contact</Pill>}
            </div>
            <EmailLine lead={lead} onMark={markVerified} />
            <AgencyLine lead={lead} onPick={pickAgency} />
            {/* P11 Part A: They replied / I answered by hand (Undo) and Exclude from sending (Include again) */}
            {d.hand && <HandMark leadId={lead.id} hand={d.hand} onChanged={async () => { await load(); onChanged?.() }} />}
            {lead.audit && <div style={{ marginTop: 8 }} data-testid="panel-audit"><AuditButton leadId={lead.id} info={lead.audit} /></div>}
            {lead.waiting && <div className="mt-warn-line" data-testid="panel-waiting">Chain: {lead.waiting}</div>}
            {(chain?.notes?.angle || d.angle) && <p style={{ fontSize: 13, margin: '10px 0 0' }} data-testid="panel-angle"><b>Angle:</b> {chain?.notes?.angle || d.angle}</p>}
            <CompanyFacts c={d.company} />
            {d.why_scored.length > 0 && <div style={{ ...muted, marginTop: 6 }}><b>Why it scored:</b> {d.why_scored.slice(0, 5).join('; ')}</div>}
            {d.colleagues.length > 0 && (
              <div style={{ marginTop: 8, fontSize: 12 }} data-testid="panel-colleagues">
                <b>Same company:</b>{' '}
                {d.colleagues.map((c, i) => (
                  <span key={c.id}>{i > 0 ? ', ' : ''}<button type="button" className="mt-linkish" onClick={() => onOpenLead?.(c.id)}>{c.full_name || c.id}</button>
                    <span style={muted}> ({c.account_role === 'primary' ? 'primary' : 'held'})</span></span>
                ))}
                {lead.account_role === 'held' && <div style={{ marginTop: 4 }}><Btn small kind="ghost" onClick={makePrimary} data-testid="make-primary"
                  title="This person gets the chain instead; the current primary is held and its draft chain is cleared">Make this the primary contact</Btn></div>}
              </div>
            )}
            {lead.status === 'junk' && <div style={{ marginTop: 6 }}><Btn small kind="ghost" onClick={() => decide('keep')}>Keep anyway</Btn></div>}
            {lead.status === 'new' && <div style={{ marginTop: 6 }}><Btn small kind="ghost" onClick={() => decide('junk')}>Mark junk</Btn></div>}

            {/* hooks */}
            <div style={h4} ref={refs.hooks} data-testid="panel-hooks">Hooks ({d.hooks.length})</div>
            {d.hooks.length === 0 && <div style={muted}>No hooks yet. "Write hooks" on the Enrichment card writes them for the shortlisted leads.</div>}
            {d.hooks.map((h) => (
              <details key={h.id} className="mt-hook" data-testid="panel-hook">
                <summary>
                  <span className="mt-hook-kind">{(h.kind || 'fact').replace(/_/g, ' ')}</span>
                  <span className="mt-hook-scope">{h.scope === 'company' ? 'company' : 'person'}</span>
                  {h.used && <span className="mt-hook-scope">in the chain</span>}
                  {h.not_usable && <span className="mt-hook-scope" data-testid="hook-not-usable" title={h.not_usable}>not used: {h.not_usable.replace(/^not about their clients or work: /, '')}</span>}
                  <div style={{ fontSize: 13, marginTop: 3, ...(h.not_usable ? { opacity: 0.55, textDecoration: 'line-through' } : {}) }}>{h.fact}</div>
                </summary>
                <div style={{ ...muted, padding: '4px 0 2px 4px' }}>
                  {(h.evidence && h.evidence.length ? h.evidence : [{ path: h.source_field, value: '', at: h.seen_at }]).map((e, i) => (
                    <div key={i}><code>{e.path}</code>{e.value ? ` = ${String(e.value).slice(0, 220)}` : ''} · read {e.at}</div>
                  ))}
                </div>
              </details>
            ))}
            {(d.hooks_dropped || []).length > 0 && (
              <details style={{ marginTop: 8 }} data-testid="panel-hooks-dropped">
                <summary style={{ cursor: 'pointer', fontSize: 12, fontWeight: 700 }}>Thrown away by the checks ({d.hooks_dropped.length}): never written from</summary>
                {d.hooks_dropped.map((x, i) => (
                  <div key={i} style={{ ...muted, padding: '3px 0 3px 4px' }}><span style={{ textDecoration: 'line-through' }}>{x.fact}</span> <i>({x.why})</i></div>
                ))}
              </details>
            )}
            <details style={{ marginTop: 8 }} onToggle={(e) => { if (e.currentTarget.open) loadEvidence() }} data-testid="panel-evidence">
              <summary style={{ cursor: 'pointer', fontSize: 12, fontWeight: 700 }}>All stored evidence{evidence ? ` (${evidence.evidence.length})` : ''}</summary>
              {!evidence ? <div style={muted}>Loading ...</div> : (
                <table style={{ fontSize: 11, marginTop: 6 }}><tbody>{evidence.evidence.map((e) => (
                  <tr key={e.id}><td style={{ paddingRight: 8, verticalAlign: 'top' }}>{e.id}</td><td style={{ paddingRight: 8, verticalAlign: 'top' }}><code>{e.path}</code></td>
                    <td style={{ paddingRight: 8 }}>{String(e.value).slice(0, 160)}</td><td style={{ whiteSpace: 'nowrap' }}>{e.at}</td></tr>))}</tbody></table>
              )}
            </details>

            {/* chain */}
            <div style={{ ...h4, display: 'flex', alignItems: 'center', gap: 8 }} ref={refs.chain} data-testid="panel-chain">
              <span>Chain</span>
              <Pill color={pill.color}>{pill.label}</Pill>
              {chain?.track && <span style={{ ...muted, textTransform: 'none', letterSpacing: 0, fontWeight: 600 }} data-testid="chain-track">{trackText(chain.track, chain.notes)}</span>}
              {onOpenReview && chain?.touches?.length > 0 && <button type="button" className="mt-linkish" onClick={() => onOpenReview(leadId)} data-testid="open-in-review"
                style={{ marginLeft: 'auto', textTransform: 'none', letterSpacing: 0, fontSize: 12 }} title="The chain as cards left to right, with Approve and next">Open in Review chains</button>}
            </div>
            {chain?.notes?.facts?.length > 0 && (
              <div style={{ fontSize: 12, margin: '2px 0 6px' }} data-testid="chain-facts">
                <b>The facts this wave uses</b> <span style={muted}>(only these; the other hooks stay for the next wave)</span>
                <ol style={{ margin: '3px 0 0', paddingLeft: 18 }}>{chain.notes.facts.map((f) => <li key={f.id}>{f.fact} <span style={muted}>({String(f.kind || 'fact').replace(/_/g, ' ')}{f.job ? ` · ${FACT_WHERE[f.job] || f.job}` : ''})</span></li>)}</ol>
              </div>
            )}
            {chain?.touches?.length > 0 && lead.account_role !== 'held' && <CasePicker leadId={leadId} chain={chain} onChanged={changed} />}
            {chain?.notes?.plan?.waiting && <div className="mt-warn-line" data-testid="chain-waiting">{chain.notes.plan.waiting}</div>}
            {chain?.notes?.summary && <div style={{ fontSize: 12.5, margin: '4px 0 8px' }}>{chain.notes.summary}</div>}
            {failing && chain?.touches?.length > 0 && <div className="mt-donot" data-testid="do-not-send">Do not send as is: {(chain.notes?.chain_flags || []).map((f) => f.text).join('; ') || 'some messages fail their checks (marked below)'}</div>}
            {chainNotesText(chain?.notes) && <div className="mt-note" data-testid="chain-notes">Note (does not block Approve): {chainNotesText(chain.notes)}</div>}
            {(chain?.notes?.issues || []).length > 0 && <div className="mt-warn-line">{chain.notes.issues.join('; ')}</div>}
            {lead.account_role === 'held' && <div style={muted}>Held: the company's primary contact gets the chain. This person is not written to until that chain ends.</div>}
            {chain?.touches?.length === 0 && lead.account_role !== 'held' && !['replied', 'excluded'].includes(chain?.status?.state) && <div style={muted}>No chain yet. "Write chains" on the Write card writes it (or use Rewrite below).</div>}
            {chain?.notes?.shape_note && <div className="mt-warn-line" data-testid="chain-shape-note">{chain.notes.shape_note}</div>}
            {waveGroups(chain?.touches || []).map((g, gi) => (
              <div key={`${g.wave || 'w'}-${gi}`} data-testid={g.wave ? `wave-${g.wave}` : undefined}>
                {g.heading && <div style={{ ...h4, fontSize: 12.5, marginTop: gi ? 14 : 6, display: 'flex', gap: 8, alignItems: 'baseline' }} data-testid="wave-heading">
                  <span>{g.heading}</span>{g.range && <span style={{ ...muted, textTransform: 'none', letterSpacing: 0 }}>{g.range}{chain?.notes?.dates_from ? ' (if L1 goes today)' : ''}</span>}
                </div>}
                {g.touches.map((t) => <Touch key={t.id} t={t} onSaved={changed} locked={!!t.approved_at} />)}
              </div>
            ))}
            {lead.account_role !== 'held' && lead.status === 'new' && (
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginTop: 12, paddingTop: 10, borderTop: '1px solid rgba(0,86,105,0.15)' }}>
                {chain?.touches?.some((t) => t.status === 'draft') && !chain.status.state.startsWith('approved') && chain.status.state !== 'approved' && (failing
                  ? <Btn kind="secondary" onClick={() => approve(true)} data-testid="send-anyway" title="The checks failed. Approve anyway: the date is stored on every failing touch.">Send anyway</Btn>
                  : <Btn onClick={() => approve(false)} data-testid="approve">Approve</Btn>)}
                {chain?.status?.state === 'approved' && <Btn kind="ghost" onClick={unapprove} data-testid="unapprove">Take approval back</Btn>}
                <LinkedInDoneButton leadId={leadId} chain={chain} onDone={() => load()} />
                {!['approved', 'replied', 'excluded', 'stopped'].includes(chain?.status?.state) && <Btn kind="ghost" onClick={rewrite} data-testid="rewrite" title="Write this lead's wave again (one call through /claude): one angle, 2-3 facts; a hand-picked case is kept">{chain?.touches?.length ? 'Rewrite chain' : 'Write chain'}</Btn>}
              </div>
            )}
          </>
        )}
      </div>
    </aside>
  )
}

// P4a: the email address, its status in words (catch-all is amber, with its plain tooltip), where it came from, a personal address
// kept as a second one, and "I verified it" when Oleh checked it another way.
function EmailLine({ lead, onMark }) {
  if (!lead) return null
  const chip = emailChip(lead)
  return (
    <div style={{ fontSize: 12.5, marginTop: 8 }} data-testid="panel-email">
      <b>Email:</b> {lead.email || <span style={muted}>none yet</span>}
      {lead.email && <span title={chip.title} style={{ marginLeft: 6 }}><Pill color={chip.color}>{chip.label}</Pill></span>}
      {lead.email_source && <span style={muted}> · from {lead.email_source === 'linkedhelper' ? 'Linked Helper' : lead.email_source === 'hunter' ? 'Hunter' : lead.email_source}</span>}
      {lead.hunter?.score != null && lead.email_source === 'hunter' && <span style={muted}> · Hunter score {lead.hunter.score}</span>}
      {canMarkVerified(lead) && <span style={{ marginLeft: 8 }}><Btn small kind="ghost" onClick={onMark} data-testid="panel-mark-verified"
        title="You checked this address another way (a reply, a call, their site): mark it verified so it can be sent to">I verified it</Btn></span>}
      {lead.email && lead.email_status === 'catch_all' && <div className="mt-warn-line" data-testid="panel-catch-all"
        title="The company's server accepts any address, so this one could not be confirmed. The lead counts as having no email until you verify it.">{CATCH_ALL_PANEL}</div>}
      {verifiedLine(lead) && <div style={muted} data-testid="panel-verified-by">{verifiedLine(lead)}</div>}
      {lead.other_emails?.length > 0 && <div style={muted}>Also known: {lead.other_emails.join(', ')} (kept as a second address)</div>}
      {lead.hunter && lead.hunter.result !== 'found' && <div style={muted}>Hunter: {lead.hunter.note || lead.hunter.result} ({String(lead.hunter.at || '').slice(0, 10)})</div>}
    </div>
  )
}

// P7 Part A item 1: which line rejected the lead and why; "Agency? Check by hand" asks Oleh to pick (stored with its date).
function AgencyLine({ lead, onPick }) {
  const note = lineNote(lead?.line)
  const a = agencyPick(lead)
  if (!note && !a.show) return null
  return (
    <div style={{ fontSize: 12.5, marginTop: 8 }} data-testid="panel-line">
      {note && <div style={{ color: LINE_TONE[note.tone] }} data-testid="panel-line-note">{note.text}</div>}
      {a.show && (
        <div style={{ display: 'flex', gap: 6, alignItems: 'center', flexWrap: 'wrap', marginTop: 4 }} data-testid="panel-agency-pick">
          <span style={muted}>{a.ask ? 'Is this a marketing agency?' : 'Agency or not:'}</span>
          <Btn small kind={a.current === 'agency' ? 'secondary' : 'ghost'} onClick={() => onPick('agency')} data-testid="pick-agency"
            title="It sells marketing itself: the agency line only, never the direct line">Agency</Btn>
          <Btn small kind={a.current === 'not_agency' ? 'secondary' : 'ghost'} onClick={() => onPick('not_agency')} data-testid="pick-not-agency"
            title="A business, not a marketing agency: it is checked for the direct line (rule-based)">Not an agency</Btn>
          {a.current && <Btn small kind="ghost" onClick={() => onPick(null)} data-testid="pick-clear" title="Let the rules decide again">Clear</Btn>}
          {a.picked && <span style={muted} data-testid="pick-current">{a.picked}</span>}
        </div>
      )}
    </div>
  )
}

function CompanyFacts({ c }) {
  if (!c) return null
  const rows = [
    ['Sells', c.sells?.join(', ')],
    ['Gap', c.service_gap],
    ['Industries', [...(c.industries || []), ...(c.industries?.length ? [] : c.niches || [])].join(', ')],
    ['Badges', c.partners?.join(', ')],
    ['Their work', c.case_studies?.join('; ')],
    ['Careers', c.careers?.found ? (c.careers.ppc_seo_roles?.length ? `hiring: ${c.careers.ppc_seo_roles.join(', ')}` : 'careers page, no PPC / SEO role named') : ''],
    ['Founded', c.founded],
  ].filter(([, v]) => v)
  if (!rows.length && !c.domain) return null
  return (
    <table style={{ fontSize: 12, marginTop: 8, borderCollapse: 'collapse' }} data-testid="panel-company"><tbody>
      {c.domain && <tr><td style={{ ...muted, paddingRight: 8, verticalAlign: 'top' }}>Site</td><td>{c.domain}{c.industry ? ` · ${c.industry}` : ''}</td></tr>}
      {rows.map(([k, v]) => <tr key={k}><td style={{ ...muted, paddingRight: 8, verticalAlign: 'top' }}>{k}</td><td>{String(v)}</td></tr>)}
    </tbody></table>
  )
}

function Touch({ t, onSaved, locked }) {
  const [body, setBody] = useState(t.text)
  const [subject, setSubject] = useState(t.subject || '')
  useEffect(() => { setBody(t.text); setSubject(t.subject || '') }, [t.id, t.text, t.subject])
  const dirty = body !== t.text || (t.channel === 'email' && subject !== (t.subject || ''))
  const size = sizeNote(t.channel, body, t.job)
  const save = async () => {
    const r = await api(`/touches/${t.id}`, { method: 'PUT', json: { body, subject: t.channel === 'email' ? subject : undefined } })
    onSaved?.(r.chain)
    return r.ok ? 'Saved; the chain passes its checks' : { kind: 'warn', text: 'Saved; the chain still has flags (see the touches)' }
  }
  return (
    <div className={`mt-touch${t.checks_passed ? '' : ' mt-touch--bad'}`} data-testid="panel-touch" data-step={t.step}>
      <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8, alignItems: 'baseline' }}>
        <b style={{ fontSize: 12.5 }}>{touchHead(t)}</b>
        <span style={{ fontSize: 11, color: size.over ? METRO.errorText : 'rgba(0,12,14,0.5)' }}>{size.n} / {size.max} {size.unit}</span>
      </div>
      {t.channel === 'email' && !t.reply && <input style={{ ...input, marginTop: 6, fontWeight: 700 }} value={subject} disabled={locked} aria-label={`Subject of step ${t.step}`}
        onChange={(e) => setSubject(e.target.value)} placeholder="Subject" />}
      {t.channel === 'email' && t.reply && <div style={{ ...muted, marginTop: 4 }}>A reply in the thread (Re: the subject above it)</div>}
      <textarea style={{ ...input, marginTop: 6, minHeight: t.channel === 'linkedin' ? 84 : 150, resize: 'vertical', lineHeight: 1.45 }} value={body} disabled={locked}
        aria-label={`Text of step ${t.step}`} onChange={(e) => setBody(e.target.value)} />
      {t.case && <div style={{ ...muted, marginTop: 3 }}>Case link added under the text by code: <a href={t.case.url} target="_blank" rel="noreferrer">{t.case.title}</a></div>}
      {t.case2_far && <div style={{ ...muted, marginTop: 3 }} data-testid="case2-far">{case2FarText(t)}</div>}
      {t.hooks.length > 0 && <div style={{ ...muted, marginTop: 3 }}>Uses: {t.hooks.join(' | ')}</div>}
      {t.checks.length > 0 && <ul className="mt-flags">{t.checks.map((f, i) => <li key={i}>{f.text}</li>)}</ul>}
      {t.send_anyway_at && <div style={{ ...muted, color: METRO.errorText }}>Send anyway on {t.send_anyway_at.slice(0, 16).replace('T', ' ')}</div>}
      {dirty && !locked && <div style={{ marginTop: 6 }}><Btn small onClick={save} data-testid="touch-save">Save edit</Btn>
        <Btn small kind="ghost" onClick={() => { setBody(t.text); setSubject(t.subject || '') }}>Undo</Btn></div>}
    </div>
  )
}

// P3b (Oleh, 27 Nov): "Change case". The case under the approach email is matched by code on the agency's client NICHE and the
// SERVICE we pitch; here Oleh can pick another one (the matching cases first, then all of them) or go back to the automatic match.
// A hand pick is kept when the wave is rewritten.
export function CasePicker({ leadId, chain, onChanged }) {
  const [opts, setOpts] = useState(null)
  const [open, setOpen] = useState(false)
  const cur = chain?.notes?.case
  useEffect(() => { if (open && !opts) api(`/leads/${leadId}/cases`).then(setOpts).catch(() => setOpts({ matching: [], others: [] })) }, [open, opts, leadId])
  const pickCase = async (id) => {
    const r = await api(`/leads/${leadId}/chain/case`, { method: 'POST', json: { case_id: id } })
    onChanged?.(r.chain)
    setOpen(false)
    return r.case ? `Case attached: ${r.case.description || r.case.title}. The text still names the old one: Rewrite words it` : 'No case attached (nothing matches; pick one from the list)'
  }
  return (
    <div style={{ fontSize: 12, margin: '4px 0 8px' }} data-testid="case-picker">
      <b>Case:</b>{' '}
      {cur ? <a href={cur.url} target="_blank" rel="noreferrer">{cur.title}</a> : <span style={muted}>{chain?.notes?.case_note || 'none attached'}</span>}
      {chain?.notes?.case_by_hand && <span style={muted}> (picked by hand)</span>}
      {' '}<Btn small kind="ghost" onClick={() => setOpen((o) => !o)} data-testid="change-case">{open ? 'Close' : 'Change case'}</Btn>
      {open && (
        <div style={{ marginTop: 6, maxHeight: 240, overflow: 'auto', border: '1px solid rgba(0,86,105,0.2)', borderRadius: 8, padding: 6, background: '#fff' }}>
          {!opts ? <div style={muted}>Loading ...</div> : (
            <>
              <div style={{ ...muted, fontWeight: 700 }}>Matching their clients ({(opts.niches || []).join(', ') || 'not known'}) and the service ({opts.service || 'Google Ads and SEO'})</div>
              {opts.matching.length === 0 && <div style={muted}>No case matches both. Pick one below, or leave none.</div>}
              {opts.matching.map((c) => <CaseRow key={c.id} c={c} on={cur?.id === c.id} onPick={() => pickCase(c.id)} />)}
              <div style={{ ...muted, fontWeight: 700, marginTop: 6 }}>All other cases</div>
              {opts.others.map((c) => <CaseRow key={c.id} c={c} on={cur?.id === c.id} onPick={() => pickCase(c.id)} />)}
              {opts.by_hand && <div style={{ marginTop: 6 }}><Btn small kind="ghost" onClick={() => pickCase(null)}>Back to the automatic match</Btn></div>}
            </>
          )}
        </div>
      )}
    </div>
  )
}

function CaseRow({ c, on, onPick }) {
  return (
    <div style={{ display: 'flex', gap: 8, alignItems: 'center', padding: '3px 0', borderTop: '1px solid rgba(0,86,105,0.08)' }} data-testid="case-option">
      <div style={{ flex: 1, minWidth: 0 }}>{c.title}<div style={muted}>{c.description ? `“${c.description}” · ` : ''}{c.why}{c.country ? ` · ${c.country}` : ''}</div></div>
      {on ? <Pill color={METRO.teal}>attached</Pill> : c.used ? <span style={muted} title="The same case (or another page of the same client) is never linked twice">{c.used}</span>
        : <Btn small kind="ghost" onClick={onPick}>Use</Btn>}
    </div>
  )
}
