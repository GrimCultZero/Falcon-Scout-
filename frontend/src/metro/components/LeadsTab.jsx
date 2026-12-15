// Leads (METRO_PLAN.md Phase 1, step 5): the four pipeline cards (Import -> Enrich -> Write -> Send)
// over a table of the campaign's leads, with DevScout's rule "WHAT YOU SEE RUNS": there are no scope
// buttons. Every action applies to the rows the filters show, or to the ticked rows when any are
// ticked, and each button carries the number it will actually process. Phase 1 has one live action
// (Import); Enrich is live from Phase 2; Write and Send show their counts and the phase that turns them on.
// F1 (25 Nov): "what you see runs" is enforced in ONE place, `targetIds()`: ticked rows, else EVERY row the
// filters show (asked from the backend, not only the loaded page), never the whole campaign.
// Phase 3 (Oleh, 25 Nov): few columns (person + company, fit, Channels, hooks, Chain); a click on a row opens the lead panel
// (summary, hooks with evidence, the chain, editable, Approve / Send anyway). Write and Send are live: "Write chains" and the two
// exports. The filters, the sort and the open panel are remembered per campaign (lib/metroState.js): Metro opens where Oleh left it.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api, fetchOrExplain } from '../api.js'
import { METRO } from '../theme.js'
import ImportDialog from './ImportDialog.jsx'
import EnrichPanel from './EnrichPanel.jsx'
import LeadPanel from './LeadPanel.jsx'
import CampaignCards from './CampaignCards.jsx'
import LhPendingDialog from './LhPendingDialog.jsx'
import { Btn, Err, LinePill, Logo, MoreMenu, Pill, card, input } from './ui.jsx'
import { Empty } from './Marks.jsx'
import { useProgress } from '../lib/progressStore.js'
import { join, part, plural } from '../lib/resultLines.js'
import { campaignToShow, readLeadsView, writeLeadsView } from '../lib/metroState.js'
import { chainPill, channelsText } from '../lib/chainView.js'
import { companiesOf, scopeLabel } from '../lib/scopeLabels.js'
import { SHORTLIST_TIP, chainsButton, emailChip, enrichButtons, hooksButton, retryDelay } from '../lib/p4a.js'
import { retryLine } from '../lib/p4b.js'
import ReviewChains from './ReviewChains.jsx'
import MetroLine from './MetroLine.jsx'
import WavesBox from './WavesBox.jsx'
import LineCheckBox from './LineCheckBox.jsx'
import { LINE_TONE, lineNote, stateParts } from '../lib/p6.js'
import { rewriteButton } from '../lib/p8.js'
import { CHAIN_FILTER, readStep, runningSegments, stepCounts, stepNeeded, stepToOpen, writeStep } from '../lib/p4c.js'

const store = typeof window !== 'undefined' ? window.localStorage : null

const PAGE = 100
const STATUS_COLOR = { new: METRO.teal, junk: '#b36b00', suppressed: METRO.errorText, previously_contacted: '#7a5af8', excluded: '#8a3c08' }

export default function LeadsTab({ campaignId: pickedId, onCampaign, line = null, active = true, rev = 0, onCreateCampaign, onOpenBrief, onOpenEmail, onOpenLi }) {
  const [campaigns, setCampaigns] = useState(null)       // null while loading: the remembered campaign is kept, the picker never flashes
  const [data, setData] = useState({ total: 0, counts: {}, leads: [] })
  const [pipe, setPipe] = useState(null)
  const [f, setF] = useState(() => readLeadsView(store, pickedId).filters)
  const [panel, setPanel] = useState(() => readLeadsView(store, pickedId).panel)
  // P4a fix 13: ONE lead panel; it opens at a section (summary / hooks / chain) and Prev / Next walk the list it was opened from
  const [panelAt, setPanelAt] = useState({ section: 'summary', list: null, n: 0 })
  const [lhPending, setLhPending] = useState(0)        // P4a Part B: people Linked Helper sent who are in no campaign
  const [showPending, setShowPending] = useState(false)
  const [campaignsError, setCampaignsError] = useState('')
  const [chainSum, setChainSum] = useState(null)
  const [cases, setCases] = useState(null)
  const [ticked, setTicked] = useState(new Set())
  const [limit, setLimit] = useState(PAGE)
  const [showImport, setShowImport] = useState(false)
  const [error, setError] = useState('')
  const [tick, setTick] = useState(0)
  const [usable, setUsable] = useState(0)          // usable (status new) leads among the rows the filters show
  const [remaining, setRemaining] = useState(0)    // of those, the ones whose company is not enriched yet
  const [noDomain, setNoDomain] = useState(0)      // of the usable rows shown, the ones whose company has no domain
  const [scanFailed, setScanFailed] = useState(null)   // P4b: the campaign's sites that did not answer (Retry website scan)
  const [lastRun, setLastRun] = useState(null)     // when the last enrich run started (the "just enriched" mark)
  const [plans, setPlans] = useState(null)           // what "Enrich next N" would take: companies with a domain first
  const [confirmAll, setConfirmAll] = useState(false)
  const [confirmRemove, setConfirmRemove] = useState(false)
  const [sc, setSc] = useState(null)               // P3b #5: what the buttons will really process among the rows shown
  // P4c Part C: one step's screen at a time (remembered per campaign; a campaign with none remembered opens on the step that needs Oleh)
  const [step, setStep] = useState(() => readStep(store, pickedId))
  const [reviewChip, setReviewChip] = useState(null)   // P6 Part D: a Write-card count opens its Review chains chip ({ k, n })
  const [reviewAt, setReviewAt] = useState(null)   // { id, n }: Review chains opened at a lead (a Chain pill, the lead panel)

  // The campaign list is read again every time this tab is shown and after any campaign change (create, delete, edit).
  // P4a fix 11 (the restore bug of 28 Nov): a failed read is asked again (the launcher opens the page while the backend still starts),
  // and until the list arrives the remembered campaign stays open; the cards never replace it because of a failed read.
  const retryRef = useRef({ attempt: 0, timer: null })
  const loadCampaigns = useCallback(() => {
    clearTimeout(retryRef.current.timer)
    return api('/campaigns').then((j) => { retryRef.current.attempt = 0; setCampaignsError(''); setCampaigns(j.campaigns) })
      .catch((e) => {
        const a = retryRef.current.attempt++
        setCampaignsError(`${e.message} Trying again ...`)
        retryRef.current.timer = setTimeout(() => loadCampaigns(), retryDelay(a))
      })
  }, [])
  useEffect(() => { if (active) loadCampaigns() }, [active, rev, loadCampaigns])
  useEffect(() => () => clearTimeout(retryRef.current.timer), [])
  // A remembered campaign that no longer exists falls back to the picker (only then).
  useEffect(() => { if (campaigns && pickedId && campaignToShow(pickedId, campaigns) === null) onCampaign(null) }, [campaigns, pickedId, onCampaign])
  // Another campaign: its own remembered filters and panel.
  const shownFor = useRef(pickedId)
  useEffect(() => {
    if (shownFor.current === pickedId) return
    shownFor.current = pickedId
    const v = readLeadsView(store, pickedId)
    setF(v.filters); setPanel(v.panel)
    setStep(readStep(store, pickedId)); setReviewAt(null); setPipe(null); setChainSum(null)
  }, [pickedId])
  useEffect(() => { if (pickedId && step) writeStep(store, pickedId, step) }, [pickedId, step])
  useEffect(() => { if (pickedId && shownFor.current === pickedId) writeLeadsView(store, pickedId, { filters: f, panel }) }, [pickedId, f, panel])
  // The header line filter: a picked campaign of the other line is not shown (it stays picked for when the filter is cleared).
  const all = campaigns || []
  const picked = all.find((c) => c.id === pickedId) || null
  const campaignId = picked && line && picked.type !== line ? null : pickedId
  const campaign = all.find((c) => c.id === campaignId) || null

  // The filters as query parameters: the same for the table, the ids and the batch buttons.
  const filterParams = useCallback(() => {
    const p = new URLSearchParams({ campaign_id: campaignId })
    for (const k of ['status', 'verdict', 'invite', 'has_email', 'q', 'enriched', 'chain']) if (f[k]) p.set(k, f[k])
    return p
  }, [campaignId, f])

  // What "Enrich next N" takes: the same filters (not status / enriched, the backend forces those) and the chosen sort.
  const nextParams = useCallback(() => {
    const p = new URLSearchParams()
    for (const k of ['verdict', 'invite', 'has_email', 'q']) if (f[k] !== '') p.set(k, f[k])
    p.set('sort', f.sort)
    return p
  }, [f])

  const load = useCallback(async () => {
    if (!campaignId) return
    const p = filterParams()
    p.set('limit', limit); p.set('sort', f.sort)
    // usable rows among the shown ones, and how many of those are not enriched yet (status is forced to new)
    const u = filterParams(); u.set('limit', 1)
    const noStatus = f.status !== '' && f.status !== 'new'
    u.set('status', 'new')
    const r = new URLSearchParams(u); r.set('enriched', 'no')
    const nd = new URLSearchParams(u); nd.set('domain', 'no'); nd.set('enriched', 'yes')
    try {
      const [d, pl, uu, rr, nn, pn, cs, ca, scp] = await Promise.all([api(`/leads?${p}`), api(`/campaigns/${campaignId}/pipeline`),
        noStatus ? { total: 0 } : api(`/leads?${u}`), noStatus ? { total: 0 } : api(`/leads?${r}`), noStatus ? { total: 0 } : api(`/leads?${nd}`),
        api(`/campaigns/${campaignId}/enrich-next?${nextParams()}&ns=20,50`), api(`/campaigns/${campaignId}/chains/summary`), api('/cases'),
        api(`/leads/scope?${filterParams()}`).catch(() => null)])    // optional: a backend from before P3b has no such route
      setData(d); setPipe(pl); setUsable(uu.total); setRemaining(rr.total); setNoDomain(nn.total); setLastRun(d.last_run); setPlans(pn)
      setChainSum(cs); setCases(ca.total); setSc(scp); setError('')
      api('/lh-pending').then((x) => setLhPending(x.total || 0)).catch(() => setLhPending(0))      // optional: a backend from before P4a
      api(`/campaigns/${campaignId}/scan-failed`).then(setScanFailed).catch(() => setScanFailed(null))  // optional: a backend from before P4b
    } catch (e) { setError(e.message) }
  }, [campaignId, f, limit, filterParams, nextParams])
  useEffect(() => { const t = setTimeout(load, f.q ? 250 : 0); return () => clearTimeout(t) }, [load])
  useEffect(() => { setTicked(new Set()) }, [campaignId, f.status, f.verdict, f.invite, f.has_email, f.q, f.enriched, f.chain])
  // P4c Part D: nothing remembered for this campaign = open on the step that needs Oleh next (Chains when chains wait for review ...)
  useEffect(() => { if (!step && pipe && chainSum) setStep(stepToOpen(null, stepNeeded(pipe, chainSum, sc))) }, [step, pipe, chainSum, sc])
  // The progress dock shows the run; when it ends the table is read again so the new domains and marks appear.
  useEffect(() => {
    const h = () => { setTimeout(load, 1500) }
    window.addEventListener('metro-progress', h)
    return () => window.removeEventListener('metro-progress', h)
  }, [load])
  // P4a: when a run of this campaign ENDS (Hunter, chains, hooks, enrich), the table, the cards' counts and the shortlist are read
  // again, so found emails and new chains show without a reload.
  const runningHere = useProgress().runs.filter((r) => r.status === 'running' && (!r.campaign_id || r.campaign_id === campaignId)).length
  const wasRunningHere = useRef(0)
  useEffect(() => {
    if (wasRunningHere.current > runningHere) { load(); setTick((x) => x + 1) }
    wasRunningHere.current = runningHere
  }, [runningHere, load])

  const shown = data.leads
  const scope = ticked.size > 0 ? { n: ticked.size, what: 'ticked' } : { n: data.total, what: 'shown' }
  // How many a card button will really process: ticked rows that are usable, else the usable rows the filters show.
  const eligible = useMemo(() => (ticked.size ? shown.filter((l) => ticked.has(l.id) && l.status === 'new').length : usable),
    [shown, ticked, usable])

  // WHAT YOU SEE RUNS: the ticked ids, else every id the filters show. Never the whole campaign.
  const targetIds = useCallback(async () => {
    if (ticked.size) return [...ticked]
    const r = await api(`/leads/ids?${filterParams()}`)
    return r.ids
  }, [ticked, filterParams])

  // F4 (item 2): every handler below RETURNS what it did (a line, or { kind: 'warn', text }) or throws; the Btn shows it in a notice that stays,
  // and a refused request shows its reason by itself (api.js). Nothing is said in a small line a page may scroll away.
  const rescore = async () => {
    const ids = await targetIds()
    if (!ids.length) return { kind: 'warn', text: 'No leads shown, so there is nothing to rescore.' }
    await api(`/campaigns/${campaignId}/rescore`, { method: 'POST', json: { lead_ids: ids } })     // its result line is the header strip's
    load()
    return undefined
  }
  const runEnrich = async (ids, plan) => {
    if (!ids.length) return { kind: 'warn', text: 'Nothing to enrich in this view: every company here was tried already, or the filters hide them.' }
    const r = await api(`/campaigns/${campaignId}/enrich`, { method: 'POST', json: { lead_ids: ids } })
    setTick((x) => x + 1); load()
    window.dispatchEvent(new Event('metro-progress'))
    if (!r.started) return { kind: 'warn', text: `Enrich did not start: ${r.reason || 'the backend refused'}${r.current ? ` (it is on ${r.current})` : ''}` }
    return undefined          // a run that started is told by the header strip (item 5: one place per message)
  }
  // "Enrich all shown" above 50 companies asks first and shows the count.
  const enrich = async () => {
    const ids = await targetIds()
    if (eligible > 50 && !confirmAll) { setConfirmAll(eligible); return undefined }
    setConfirmAll(false)
    return runEnrich(ids)
  }
  const retryDomains = async (ids) => {
    const r = await api(`/campaigns/${campaignId}/retry-domain`, { method: 'POST', json: { lead_ids: ids } })
    setTick((x) => x + 1); load(); window.dispatchEvent(new Event('metro-progress'))
    return r.started ? undefined : { kind: 'warn', text: r.reason || 'Nothing was started' }
  }
  // P4b (METRO_PLAN 23): read the sites that did not answer again (browser-like, longer timeout; still blocked = the browser reading)
  const retryScans = async () => {
    const r = await api(`/campaigns/${campaignId}/retry-scan`, { method: 'POST', json: ticked.size ? { lead_ids: [...ticked] } : {} })
    setTick((x) => x + 1); load(); window.dispatchEvent(new Event('metro-progress'))
    return r.started ? undefined : { kind: 'warn', text: r.reason || 'Nothing was started' }
  }
  const retryShown = async () => {
    const p = filterParams(); p.set('status', 'new'); p.set('domain', 'no'); p.set('enriched', 'yes')
    const r = await api(`/leads/ids?${p}`)
    return retryDomains(ticked.size ? [...ticked] : r.ids)
  }
  // "Enrich next N": the next N COMPANIES of the current filter and sort that are not enriched yet. Companies with a domain come first,
  // the ones with no domain only after them (the backend decides, so the count on the button is what really runs).
  const enrichNext = async (n) => {
    const p = nextParams(); p.set('take', n); p.set('ns', '')
    const r = await api(`/campaigns/${campaignId}/enrich-next?${p}`)
    return runEnrich(r.lead_ids || [], r.plan)
  }
  const removeTicked = async () => {
    const r = await api(`/campaigns/${campaignId}/leads/remove`, { method: 'POST', json: { lead_ids: [...ticked] } })
    setConfirmRemove(false); setTicked(new Set()); load(); loadCampaigns()
    return join([part(r.removed, 'lead', 'leads', 'removed') || 'No lead removed', part(r.kept_with_history, 'lead', 'leads', 'kept (a message was sent or a reply came)')])
  }
  // Phase 3: "Write chains" for the shortlisted leads (ticked rows when any are ticked). One primary contact per company is written.
  const writeChains = async () => {
    const r = await api(`/campaigns/${campaignId}/chains`, { method: 'POST', json: ticked.size ? { lead_ids: [...ticked] } : {} })
    window.dispatchEvent(new Event('metro-progress'))
    return r.started ? undefined : { kind: 'warn', text: `Chains were not started: ${r.reason || 'the backend refused'}` }
  }
  // P8: the flagged chains written again (never an approved, sending or hand-edited one; the backend picks them)
  const rewriteFlagged = async () => {
    const r = await api(`/campaigns/${campaignId}/chains/rewrite-flagged`, { method: 'POST' })
    window.dispatchEvent(new Event('metro-progress'))
    return r.started ? undefined : { kind: 'warn', text: `Nothing was rewritten: ${r.reason || 'the backend refused'}` }
  }
  const rewriteBtn = rewriteButton(chainSum)
  const importCases = async () => {
    const r = await api('/cases/import', { method: 'POST' })
    window.dispatchEvent(new Event('metro-progress')); load()
    return r.started ? undefined : { kind: 'warn', text: r.reason || 'Nothing was started' }
  }
  const readLogos = async () => {
    const r = await api(`/campaigns/${campaignId}/logos`, { method: 'POST' })
    window.dispatchEvent(new Event('metro-progress'))
    return r.started ? undefined : { kind: 'warn', text: r.reason || 'Nothing to read' }
  }
  // P3b #5: a label says what the button will really process: "Write hooks (13 shortlisted · 8 companies)", never the rows merely shown
  const tickedRows = shown.filter((l) => ticked.has(l.id))
  const tickedCompanies = companiesOf(tickedRows)
  const hooksBtn = hooksButton(sc, ticked.size, tickedCompanies)       // P4a fix 19: shortlisted WITHOUT hooks; greys out at 0
  const deepLabel = ticked.size ? scopeLabel('Queue deep readings', { n: ticked.size, what: 'ticked', companies: tickedCompanies })
    : scopeLabel('Queue deep readings', { n: sc?.shortlisted ?? 0, what: 'shortlisted', companies: sc?.shortlisted_companies ?? 0 })
  const chainsBtn = chainsButton(chainSum, ticked.size, tickedCompanies)   // P4a fix 14: only leads with a channel are written
  const download = async (what) => {
    let r
    r = await fetchOrExplain(`/metro/campaigns/${campaignId}/export/${what}`)
    if (!r.ok) { let d = ''; try { d = (await r.json()).detail } catch { /* no body */ } throw new Error(d || `${r.status} ${r.statusText}`) }
    const name = r.headers.get('X-Metro-Filename') || /filename="?([^";]+)"?/i.exec(r.headers.get('Content-Disposition') || '')?.[1] || `metro_${what}.csv`
    let info = {}
    try { info = JSON.parse(r.headers.get('X-Metro-Info') || '{}') } catch { /* no info */ }
    const url = URL.createObjectURL(await r.blob())
    const a = document.createElement('a'); a.href = url; a.download = name; a.click()
    setTimeout(() => URL.revokeObjectURL(url), 2000)
    return what === 'linkedhelper'
      ? join([`Saved ${name}`, part(info.leads, 'lead'), part(info.no_linkedin_touch, 'approved lead', 'approved leads', 'without a LinkedIn message left out')])
      : join([`Saved ${name}`, part(info.emails, 'email'), part(info.no_sendable_address, 'approved lead', 'approved leads', 'without a sendable address left out')])
  }

  // The label of an "Enrich next N" button is plain (F5, Oleh 25 Nov): how many it will take. P4a fix 16: fewer left than a batch =
  // ONE button "Enrich the 7 left", never two identical ones.
  const enrichBtns = enrichButtons(plans?.pool?.companies ?? remaining)
  // P4a fix 13: open the one lead panel at a section, remembering the list it came from (Prev / Next walk it)
  const openPanel = (id, section = 'summary', list = null) => { setPanelAt((x) => ({ section, list, n: x.n + 1 })); setPanel(id) }
  // P4c: a Chain pill (Leads table, shortlist) and the lead panel's "Open in Review chains" open the Chains step at that lead
  const openReview = (id) => { setPanel(null); setStep('chains'); setReviewAt((x) => ({ id, n: (x?.n || 0) + 1 })) }
  const runs = useProgress().runs
  const cur = step || 'import'
  const tableIds = shown.map((l) => l.id)
  const toggleAll = () => setTicked(ticked.size === shown.length ? new Set() : new Set(shown.map((l) => l.id)))

  const setFilter = (k) => (e) => { setF({ ...f, [k]: e.target.value }); setLimit(PAGE) }
  const sel = { ...input, width: 'auto', padding: '5px 8px' }

  return (
    <div style={{ display: 'grid', gap: 16 }}>
      <div style={{ display: 'flex', gap: 12, alignItems: 'center', flexWrap: 'wrap' }}>
        {campaignId && <button type="button" className="mt-linkish" onClick={() => { setPanel(null); onCampaign(null) }} data-testid="all-campaigns"
          title="Back to the campaign cards" style={{ fontSize: 12.5 }}>← All campaigns</button>}
        {campaignId && <h2 style={{ margin: 0, fontSize: 19, fontWeight: 800 }} data-testid="leads-campaign">{campaign ? campaign.name : (campaigns ? '' : 'Loading the campaign ...')}</h2>}
        {campaign && <LinePill type={campaign.type}>{campaign.type} · {campaign.status}</LinePill>}
        {campaign && <Btn kind="ghost" small onClick={() => onOpenBrief?.(campaign.id)} data-testid="open-brief"
          title="The campaign page: brief, offer, launch checklist, import records">Brief and settings</Btn>}
        <Err error={error} />
      </div>

      {!campaignId && (
        <CampaignCards campaigns={campaigns} line={line} loading={campaigns == null} error={campaignsError}
          onOpen={(id) => onCampaign(id)} onNew={() => onCreateCampaign?.()} />
      )}
      {campaignId && campaignsError && <div style={{ fontSize: 12, color: METRO.errorText }} data-testid="campaigns-retry">{campaignsError}</div>}

      {campaignId && pipe && campaign && (
        <MetroLine type={campaign.type} current={cur} counts={stepCounts(pipe, chainSum)} running={runningSegments(runs, campaignId)}
          onPick={(k) => { setStep(k); setPanel(null) }} />
      )}

      {campaignId && pipe && (
        <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 640px)', gap: 12 }} data-testid="pipeline" data-step={cur}>
          {cur === 'import' && <Stage n="1" title="Import" line={`${pipe.import.leads} lead${pipe.import.leads === 1 ? '' : 's'} in this campaign`}
            sub={join([part(pipe.import.new, 'ready', 'ready'), part(pipe.import.junk, 'junk', 'junk'), part(pipe.import.suppressed, 'suppressed', 'suppressed'),
              part(pipe.import.previously_contacted, 'previously contacted', 'previously contacted')]).replace(/, /g, ' · ')}>
            <Btn small onClick={() => setShowImport(true)} data-testid="open-import">Import CSV</Btn>
            {lhPending > 0 && <div style={{ marginTop: 6 }}><button type="button" className="mt-linkish" onClick={() => setShowPending(true)} data-testid="lh-pending-link"
              title="Linked Helper sent these people to Metro's webhook, but they match no lead of any campaign. Nothing is added by itself: add them here or dismiss them."
              style={{ fontSize: 11.5 }}>{lhPending} {lhPending === 1 ? 'person' : 'people'} from Linked Helper not in any campaign</button></div>}
          </Stage>}
          {cur === 'enrich' && <Stage n="2" title="Enrich" line={`${pipe.enrich.ready} ready`}
            sub={campaign?.type === 'agency' ? 'Domain and website scan, then the browser readings' : 'Domain, website scan and PageSpeed, then the browser readings'}>
            <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', alignItems: 'center' }}>
              {enrichBtns.map((b, i) => (
                <Btn key={`${i}-${b.take}`} small kind={b.kind} onClick={() => enrichNext(b.take)} disabled={!!b.disabled} data-testid={i === 0 ? 'enrich-next-20' : 'enrich-next-50'}
                  title={`The next ${b.take} companies of the current filter and sort that are not enriched yet. Companies with a website come first; the ones without a website only after them.`}>{b.label}</Btn>
              ))}
              <MoreMenu testid="enrich-more">
                <Btn small kind="ghost" onClick={enrich} disabled={eligible === 0} title="Runs on the ticked rows, or on every row the filters show; above 50 it asks first." data-testid="enrich-btn">{ticked.size ? scopeLabel('Enrich', { n: eligible, what: 'ticked', companies: tickedCompanies }) : scopeLabel('Enrich all', { n: eligible, what: 'shown', companies: sc?.usable_companies ?? 0 })}</Btn>
                {noDomain > 0 && <Btn small kind="ghost" onClick={retryShown} data-testid="retry-domains" title="Run the website finder again (name patterns, then an AI lookup with web search) for the companies in this view that were tried and still have no website">{`Retry domain (${ticked.size ? 'ticked' : `${noDomain} tried, not found`})`}</Btn>}
              </MoreMenu>
            </div>
            {confirmAll && (
              <div role="dialog" aria-label="Enrich all shown" data-testid="enrich-all-confirm" style={{ marginTop: 6, fontSize: 12, border: `1px solid ${METRO.error}`, borderRadius: 8, padding: '5px 8px' }}>
                Enrich all {confirmAll} companies in this view? It runs paced, about a minute per company at worst.
                <span style={{ display: 'inline-flex', gap: 6, marginLeft: 8 }}><Btn small onClick={enrich} data-testid="enrich-all-yes">Enrich {confirmAll}</Btn><Btn small kind="ghost" onClick={() => setConfirmAll(false)}>Cancel</Btn></span>
              </div>
            )}
            <div style={{ fontSize: 11, color: 'rgba(0,12,14,0.6)', marginTop: 4 }} data-testid="enrich-remaining">
              {remaining === 0 ? 'Everything in this view is enriched' : `${remaining} not enriched yet in this view`}
              {plans?.pool && (plans.pool.with_domain > 0 || plans.pool.without_domain > 0) ? `: ${join([part(plans.pool.with_domain, 'company', 'companies', 'with a website'), part(plans.pool.without_domain, 'company', 'companies', 'not tried yet')])}` : ''}
            </div>
            {scanFailed?.companies > 0 && (
              <div style={{ fontSize: 11.5, marginTop: 6, display: 'flex', gap: 6, alignItems: 'center', flexWrap: 'wrap' }} data-testid="scan-failed">
                <span style={{ color: METRO.errorText }}>{retryLine(scanFailed)}</span>
                <Btn small kind="secondary" onClick={retryScans} disabled={!!scanFailed.running} data-testid="retry-scan"
                  title="Read these sites again: a browser-like user agent and a longer timeout first; a site still blocked gets the browser reading (the Metro extension opens its home page in your Chrome). The fit score is worked out after.">
                  {`Retry website scan (${scanFailed.companies})`}</Btn>
              </div>
            )}
          </Stage>}
          {cur === 'chains' && <Stage n="4" title="Write chains" line={chainSum ? `${chainSum.shortlisted} shortlisted · ${plural(chainSum.companies, 'company', 'companies')}` : `${pipe.write.ready} shortlisted`}
            sub={(chainSum && stateParts(chainSum.states).length) ? <span data-testid="write-counts">{stateParts(chainSum.states).map((x, i) => (
              <span key={x.key}>{i ? ', ' : ''}{x.chip
                ? <button type="button" className="mt-linkish" style={{ fontSize: 11 }} data-testid={`write-count-${x.key}`} title="Show these leads in Review chains below"
                  onClick={() => setReviewChip((c) => ({ k: x.chip, n: (c?.n || 0) + 1 }))}>{x.text}</button> : x.text}</span>))}</span>
              : 'One chain per company: its best contact; colleagues are held'}>
            <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', alignItems: 'center' }}>
              <Btn small onClick={writeChains} disabled={!ticked.size && chainsBtn.disabled} data-testid="write-chains"
                title="Only for a lead with a channel now: a sendable email (verified or domain ok) or a LinkedIn connection; the others wait. One wave per company (its best contact), one call through /claude. Every wave is 3 messages (working days 0 / 4 / 9) and needs 2 new facts. A lead connected on LinkedIn gets LinkedIn first (the LinkedIn wave of 3), and the email wave of 3 only if there is no reply, on different facts. After that the lead rests. Never rewrites an approved wave or emails you edited. Nothing is sent.">
                {chainsBtn.label}</Btn>
              {rewriteBtn && <Btn small kind="secondary" onClick={rewriteFlagged} data-testid="rewrite-flagged" title={rewriteBtn.title}>{rewriteBtn.label}</Btn>}
              <MoreMenu testid="write-more">
                <Btn small kind="ghost" onClick={importCases} data-testid="import-cases" title="Read itforce.ua/en/cases and every case's own page (about 3 minutes). Excluded cases and edited descriptions stay as they are: Settings > IT Force cases.">
                  {cases ? `Read the case pages again (${cases} stored)` : 'Import IT Force case pages'}</Btn>
              </MoreMenu>
            </div>
            {cases === 0 && <div style={{ fontSize: 11, color: METRO.errorText, marginTop: 4 }} data-testid="no-cases">No case pages yet: import them first (More), or chains go out without a case link.</div>}
            <WavesBox campaignId={campaignId} refreshKey={`${tick}-${JSON.stringify(chainSum?.states || {})}`} onOpenLead={(id) => openPanel(id, 'chain', null)} />
          </Stage>}
          {cur === 'send' && <Stage n="5" title="Send" line={`${pipe.send.ready} approved`} sub="Email: an email campaign in the Email Wizard (test mode on until you turn it off). LinkedIn: Linked Helper CSV.">
            <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
              <CreateEmailCampaign campaignId={campaignId} onOpenEmail={onOpenEmail} rev={tick} />
              <CreateLiCampaign campaignId={campaignId} onOpenLi={onOpenLi} rev={tick} />
              <Btn small kind="secondary" onClick={() => download('linkedhelper')} disabled={!pipe.send.ready} data-testid="export-lh"
                title="One row per approved lead with LinkedIn messages; one custom variable per message (metro_message_1 ...)">Linked Helper CSV</Btn>
              <Btn small kind="secondary" onClick={() => download('email')} disabled={!pipe.send.ready} data-testid="export-email"
                title="One row per approved email, in send order, for leads with a sendable address">Email CSV</Btn>
            </div>
          </Stage>}
        </div>
      )}

      {campaignId && campaign && cur === 'shortlist' && campaign.type === 'agency' && <LineCheckBox campaign={campaign} refreshKey={tick} onChanged={load}
        onOpenLead={(id) => openPanel(id, 'summary', null)} />}

      {campaignId && campaign && cur === 'shortlist' && <EnrichPanel campaign={campaign} refreshKey={tick} onChanged={load} targetIds={targetIds}
        scope={scope} ticked={ticked.size > 0} hooksBtn={hooksBtn} deepLabel={deepLabel} logosMissing={chainSum?.logos_missing || 0} onReadLogos={readLogos}
        onOpenLead={openPanel} onOpenChain={openReview} />}

      {campaignId && campaign && cur === 'chains' && <ReviewChains campaignId={campaignId} startLead={reviewAt} startChip={reviewChip} refreshKey={tick} paused={!!panel}
        onChanged={load} onOpenPanel={(id) => openPanel(id, 'summary', null)} />}

      {campaignId && ['import', 'enrich', 'send'].includes(cur) && (
        <div style={card}>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center', marginBottom: 12 }}>
            <input style={{ ...sel, minWidth: 200 }} placeholder="Search name, title, company, place" value={f.q} onChange={setFilter('q')} />
            <select style={sel} value={f.status} onChange={setFilter('status')} aria-label="Status">
              <option value="">All statuses</option>
              {['new', 'junk', 'suppressed', 'previously_contacted', 'excluded'].map((s) => <option key={s} value={s}>{s} ({data.counts[s] || 0})</option>)}
            </select>
            <select style={sel} value={f.verdict} onChange={setFilter('verdict')} aria-label="Persona">
              <option value="">Any persona</option><option value="keep">keep</option><option value="review">review</option><option value="junk">junk</option>
            </select>
            <select style={sel} value={f.invite} onChange={setFilter('invite')} aria-label="Linked Helper">
              <option value="">Any Linked Helper state</option><option value="connected">connected</option><option value="invited">invited</option><option value="none">not invited</option>
            </select>
            <select style={sel} value={f.has_email} onChange={setFilter('has_email')} aria-label="Email">
              <option value="">Email or not</option><option value="true">has email</option><option value="false">no email</option>
            </select>
            <select style={sel} value={f.enriched} onChange={setFilter('enriched')} aria-label="Enriched" data-testid="filter-enriched">
              <option value="">Enriched or not</option><option value="recent">just enriched (last run)</option><option value="yes">enriched</option><option value="no">not enriched yet</option><option value="failed">site did not answer</option>
            </select>
            <select style={sel} value={f.chain || ''} onChange={setFilter('chain')} aria-label="Chain" data-testid="filter-chain"
              title="The chain's state, as on the Review chains chips (shortlisted leads)">
              {CHAIN_FILTER.map(([v, label]) => <option key={v} value={v}>{label}</option>)}
            </select>
            <select style={sel} value={f.sort} onChange={setFilter('sort')} aria-label="Sort" data-testid="sort">
              <option value="persona">best persona first</option><option value="just_enriched">just enriched first</option><option value="name">name</option><option value="company">company</option><option value="newest">newest</option>
            </select>
            <span style={{ marginLeft: 'auto', fontSize: 12, fontWeight: 700 }} data-testid="scope">
              {scope.n} {scope.what}{ticked.size ? ' (ticked)' : ''}
            </span>
            <MoreMenu testid="toolbar-more" align="right">
              <Btn kind="secondary" small onClick={rescore} data-testid="rescore-btn" title="Persona score (layer 0, from the CSV): run it again with the current persona rules, on the ticked rows or the rows shown. The fit score is worked out by itself after every enrich run and every browser reading.">{`Rescore persona (${scope.n} ${scope.what})`}</Btn>
            </MoreMenu>
            {lastRun && f.enriched !== 'recent' && <Btn kind="ghost" small onClick={() => setF({ ...f, enriched: 'recent', sort: 'just_enriched' })} data-testid="show-just-enriched" title="Only the companies the last enrich run touched">Show just enriched</Btn>}
            {ticked.size > 0 && !confirmRemove && <Btn kind="ghost" small onClick={() => setConfirmRemove(true)} data-testid="remove-ticked">{`Remove ${ticked.size} ticked`}</Btn>}
            {confirmRemove && (
              <span role="dialog" aria-label="Remove leads" data-testid="remove-dialog" style={{ display: 'inline-flex', gap: 6, alignItems: 'center', fontSize: 12, border: `1px solid ${METRO.error}`, borderRadius: 8, padding: '3px 8px' }}>
                Remove {ticked.size} lead{ticked.size === 1 ? '' : 's'} from this campaign? Not undoable.
                <Btn small onClick={removeTicked} data-testid="confirm-remove">Remove</Btn><Btn small kind="ghost" onClick={() => setConfirmRemove(false)}>Keep</Btn>
              </span>
            )}
          </div>

          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }} data-testid="leads-table">
              <thead>
                <tr style={{ textAlign: 'left', color: METRO.teal, fontSize: 12 }}>
                  <th style={{ width: 28 }}><input type="checkbox" aria-label="Tick all shown" checked={shown.length > 0 && ticked.size === shown.length} onChange={toggleAll} /></th>
                  <th>Person and company</th><th title={`Fit score (0-100) from the website scan and the browser readings. ${SHORTLIST_TIP}`} style={{ cursor: 'help' }}>Fit</th><th>Channels</th><th>Hooks</th><th>Chain</th>
                </tr>
              </thead>
              <tbody>
                {shown.map((l) => {
                  const ch = channelsText(l.channels)
                  const pill = chainPill(l.chain)
                  const openRow = (e) => { if (e.target.closest('input,a,button,select,details,summary')) return; openPanel(l.id, 'summary', tableIds) }
                  const chip = emailChip(l)
                  return (
                    <tr key={l.id} className={`mt-row${panel === l.id ? ' is-open' : ''}`} onClick={openRow} data-testid="lead-row" data-lead={l.id}
                      title="Click to open the lead: summary, hooks with their evidence, the chain">
                      <td><input type="checkbox" aria-label={`Tick ${l.full_name}`} checked={ticked.has(l.id)}
                        onChange={() => { const n = new Set(ticked); n.has(l.id) ? n.delete(l.id) : n.add(l.id); setTicked(n) }} /></td>
                      <td style={{ maxWidth: 380 }}><div style={{ display: 'flex', gap: 9, alignItems: 'flex-start' }}>
                        <Logo src={l.logo} name={l.company_name} size={30} /><div style={{ minWidth: 0 }}>
                        <div style={{ fontWeight: 700 }}>{l.profile_url
                          ? <a href={l.profile_url} target="_blank" rel="noreferrer" style={{ color: METRO.ink }}>{l.full_name || '(no name)'}</a> : (l.full_name || '(no name)')}
                          {l.account_role === 'held' && <span className="mt-tag" title="Same company as the primary contact: held until that chain ends">held</span>}
                          {l.status !== 'new' && <span style={{ marginLeft: 6 }}><Pill color={STATUS_COLOR[l.status] || METRO.teal}>{l.status.replace('_', ' ')}</Pill></span>}
                          {l.just_enriched && <span className="mt-tag mt-tag--green">just enriched</span>}
                          {l.site_failed && <span className="mt-tag" data-testid="site-failed" title="The website scan failed: the site did not answer. Retry website scan (Enrich card) reads it again.">site did not answer</span>}
                        </div>
                        <div style={{ fontSize: 11.5, color: 'rgba(0,12,14,0.65)' }}>{l.title}</div>
                        <div style={{ fontSize: 11.5 }}>{l.company_name}{l.domain ? <span style={{ color: 'rgba(0,12,14,0.5)' }}> · {l.domain}</span> : null}
                          {!l.domain && l.company_id && <details className="mt-trail" data-testid="domain-trail" style={{ display: 'inline-block', marginLeft: 6 }}>
                            <summary>{l.domain_why && l.domain_why !== 'not tried yet' ? 'no website · details' : 'no website · not tried yet'}</summary>
                            <div className="mt-trail-body" data-testid="domain-why">{l.domain_why}</div>
                            {l.status === 'new' && l.domain_why && l.domain_why !== 'not tried yet' && <Btn kind="ghost" small onClick={() => retryDomains([l.id])} data-testid="retry-domain-row">Retry domain</Btn>}
                          </details>}
                        </div>
                        {(l.suppressed_reason || l.prior_contact_reason) && <div style={{ fontSize: 10, color: 'rgba(0,12,14,0.55)' }}>
                          {l.suppressed_reason || `previously contacted, kept: ${l.prior_contact_reason}`}</div>}
                      </div></div></td>
                      <td title={`persona ${l.persona_score ?? '-'} ${l.persona_verdict || ''}${l.deep_score != null ? ` · deep ${l.deep_score}` : ''}`}>
                        {l.fit_score != null ? <b>{l.fit_score}</b> : l.fit_note
                          ? <div style={{ fontSize: 10.5, color: METRO.errorText, maxWidth: 110 }} data-testid="fit-note">{l.fit_note}</div> : <b>-</b>}
                        <div style={{ fontSize: 10.5, color: l.persona_verdict === 'keep' ? '#1a9d5c' : l.persona_verdict === 'junk' ? '#b36b00' : 'rgba(0,12,14,0.55)' }}>
                          persona {l.persona_score ?? '-'}</div>
                        {lineNote(l.line) && <div style={{ fontSize: 10, color: LINE_TONE[lineNote(l.line).tone], maxWidth: 150 }} data-testid="line-note"
                          title="P6: a lead the agency line rejects is checked for the direct line before any drop">{lineNote(l.line).text}</div>}
                      </td>
                      <td style={{ fontSize: 11.5, whiteSpace: 'nowrap' }} data-testid="channels-cell">
                        <div style={{ color: l.channels?.email_sendable ? '#1a9d5c' : l.channels?.email_status === 'catch_all' ? chip.color : 'rgba(0,12,14,0.6)' }}
                          title={l.email ? chip.title : undefined}>{ch.email}</div>
                        <div style={{ color: l.channels?.linkedin === 'connected' ? '#1a9d5c' : 'rgba(0,12,14,0.6)' }}>{ch.linkedin}</div>
                        {ch.extra && <div data-testid="open-profile-badge" className="mt-tag" style={{ marginLeft: 0 }}>Open Profile</div>}
                      </td>
                      <td data-testid="hooks-cell"><button type="button" className="mt-count" onClick={() => openPanel(l.id, 'hooks', tableIds)}
                        title="Open this lead's hooks and the evidence behind them" style={{ color: l.hooks ? METRO.teal : 'rgba(0,12,14,0.4)' }}>{l.hooks ?? 0}</button></td>
                      <td data-testid="chain-cell">{l.chain && l.chain.state !== 'none'
                        ? <button type="button" className="mt-pillbtn" onClick={(e) => { e.stopPropagation(); openReview(l.id) }} data-testid="chain-pill"
                          title="Open this lead in Review chains"><Pill color={pill.color}>{pill.label}</Pill></button>
                        : <Pill color={pill.color}>{pill.label}</Pill>}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
            {shown.length === 0 && <div style={{ padding: 16, fontSize: 13, color: 'rgba(0,12,14,0.6)' }}><Empty>No leads match. Import a CSV, or relax the filters.</Empty></div>}
          </div>
          {data.total > shown.length && (
            <div style={{ marginTop: 10, textAlign: 'center' }}><Btn kind="ghost" small onClick={() => setLimit(limit + PAGE)}>Show more ({shown.length} of {data.total})</Btn></div>
          )}
        </div>
      )}

      {panel && campaignId && <LeadPanel key={`p${panelAt.n}`} leadId={panel} section={panelAt.section} list={panelAt.list || tableIds}
        onClose={() => setPanel(null)} onChanged={() => { load(); setTick((x) => x + 1) }} onOpenLead={(id) => setPanel(id)} onOpenReview={openReview} />}
      {showPending && campaign && <LhPendingDialog campaign={campaign} onClose={() => setShowPending(false)} onDone={() => { load(); loadCampaigns() }} />}

      {showImport && campaign && <ImportDialog campaign={campaign} onClose={() => setShowImport(false)}
        onDone={() => { load(); loadCampaigns() }} />}
    </div>
  )
}

function Stage({ n, title, line, sub, children }) {
  return (
    <div style={{ ...card, padding: '12px 14px', borderTop: `3px solid ${METRO.teal}` }}>
      <div style={{ fontSize: 11, fontWeight: 800, color: METRO.teal, letterSpacing: '0.06em' }}>{n}. {title.toUpperCase()}</div>
      <div style={{ fontSize: 14, fontWeight: 800, margin: '4px 0 2px' }}>{line}</div>
      <div style={{ fontSize: 11, color: 'rgba(0,12,14,0.6)', minHeight: 28 }}>{sub}</div>
      {children && <div style={{ marginTop: 8 }}>{children}</div>}
    </div>
  )
}

// P5 Part A: "Create email campaign (N approved)": the approved chains with emails that are in no email campaign yet
function CreateEmailCampaign({ campaignId, onOpenEmail, rev = 0 }) {
  const [n, setN] = useState(null)
  useEffect(() => { api(`/mail/approved/${campaignId}`).then((j) => setN(j.approved)).catch(() => setN(null)) }, [campaignId, rev])
  const make = async () => {
    const r = await api('/mail/campaigns', { method: 'POST', json: { campaign_id: campaignId } })
    setN(0)
    onOpenEmail?.(r.id)
    return `Email campaign "${r.name}" made with ${r.leads} leads: it opens in the Email Wizard`
  }
  return <Btn small kind="primary" onClick={make} disabled={!n} data-testid="create-email-campaign"
    title="The approved chains with emails become one email campaign (rows = their emails). Nothing is sent until you press Send there.">
    {n ? `Create email campaign (${n} approved)` : 'No approved chain waits for an email campaign'}</Btn>
}

// P5 Part B: "Create LinkedIn campaign (N connected)": approved chains of CONNECTED leads not in a LinkedIn campaign yet
function CreateLiCampaign({ campaignId, onOpenLi, rev = 0 }) {
  const [n, setN] = useState(null)
  useEffect(() => { api(`/li/approved/${campaignId}`).then((j) => setN(j.approved)).catch(() => setN(null)) }, [campaignId, rev])
  const make = async () => {
    const r = await api('/li/campaigns', { method: 'POST', json: { campaign_id: campaignId } })
    setN(0)
    onOpenLi?.(r.id)
    return `LinkedIn campaign "${r.name}" made with ${r.leads} connected leads: it opens in the LinkedIn Wizard`
  }
  return <Btn small kind="primary" onClick={make} disabled={!n} data-testid="create-li-campaign"
    title="The approved chains of connected leads become one LinkedIn campaign; Metro's extension sends L1-L3 after you launch each step.">
    {n ? `Create LinkedIn campaign (${n} connected)` : 'No approved connected lead waits'}</Btn>
}
