// Review chains (P4c Part A, Oleh 30 Nov: "no one-click way to see the chains that are written and go through them one by one; a
// chain reads top to bottom although I would rather read it left to right").
// Chips with counts (exactly one active), the lead list for the chip on the left, the selected lead's chain on the right as CARDS LEFT
// TO RIGHT in send order (L1, L2, L3, then the email wave, dashed: "only if no reply on LinkedIn"). Click a card's text to edit it (the
// lead panel's save path: an edit clears the approval and the checks run again). Approve and next / Send anyway and next (confirm,
// the date is stored). Keys: Down / Up, A, E, R, Esc (never while typing). Nothing here sends anything.
// P9 Part A (Oleh, 16 Dec): "Rewrite chain" on the card (and R): the panel's Rewrite (one call through /claude, a hand-picked case
// kept) without leaving the card; the run's progress shows here and the new chain replaces the old one in place.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../api.js'
import { useProgress } from '../lib/progressStore.js'
import { canRewrite, rewriteLosesEdits, rewriteState, rewritingHere } from '../lib/p9.js'
import { noticeFromResult, notices } from '../lib/notices.js'
import { METRO } from '../theme.js'
import { Btn, Err, Logo, Pill } from './ui.jsx'
import { Empty } from './Marks.jsx'
import { CasePicker } from './LeadPanel.jsx'
import { case2FarText, chainNotesText, channelsText, shortDate } from '../lib/chainView.js'
import { EmailText } from './EmailWizard.jsx'
import { emailChip } from '../lib/p4a.js'
import LinkedInDoneButton from './LinkedInDoneButton.jsx'
import HandMark from './HandMark.jsx'
import { CHIPS, DEFAULT_CHIP, cardsOf, chipLabel, listFor, nextAfter, reviewKey } from '../lib/p4c.js'

const muted = { fontSize: 11.5, color: 'rgba(0,12,14,0.6)' }

export default function ReviewChains({ campaignId, startLead = null, startChip = null, refreshKey = 0, paused = false, onChanged, onOpenPanel }) {
  const [data, setData] = useState(null)
  const [chip, setChip] = useState(DEFAULT_CHIP)
  const [sel, setSel] = useState(startLead?.id ?? null)
  const [lead, setLead] = useState(null)          // the lead panel's read of the selected lead (its chain, email, case)
  const [error, setError] = useState('')
  const [editing, setEditing] = useState(null)    // touch id being edited
  const [confirm, setConfirm] = useState(false)   // Send anyway asks first
  const [rewriting, setRewriting] = useState(null)  // P9: { leadId, rid, at } of the rewrite this card started
  const [askRewrite, setAskRewrite] = useState(false)   // a hand-edited chain: Rewrite asks first
  const progress = useProgress()
  const listRef = useRef(null)

  const load = useCallback(async () => {
    try { const d = await api(`/campaigns/${campaignId}/chains/review`); setData(d); setError(''); return d } catch (e) { setError(e.message); return null }
  }, [campaignId])
  useEffect(() => { load() }, [load, refreshKey])
  // a lead opened from elsewhere (a Chain pill, the lead panel): once the list is read, its chip becomes the active one
  const pending = useRef(startLead?.id ?? null)       // startLead = { id, n }: n changes on every open, so the same lead can be opened again
  useEffect(() => { if (startLead?.id) pending.current = startLead.id }, [startLead])
  const rows = useMemo(() => listFor(data?.leads, chip), [data, chip])
  const ids = rows.map((r) => r.id)
  useEffect(() => {
    if (!data) return
    const want = pending.current
    if (want) {
      pending.current = null
      const row = data.leads.find((r) => r.id === want)
      if (row) { if (row.chip) setChip(row.chip); setSel(row.id); return }
    }
    if (!sel) setSel(listFor(data.leads, chip)[0]?.id ?? null)
  }, [data, startLead])     // eslint-disable-line react-hooks/exhaustive-deps
  const pickChip = (k) => { setChip(k); setSel(listFor(data?.leads, k)[0]?.id ?? null) }
  // P6 Part D: a count on the Write card opens its chip (startChip = { k, n }: n changes on every click)
  useEffect(() => { if (startChip?.k) pickChip(startChip.k) }, [startChip])     // eslint-disable-line react-hooks/exhaustive-deps

  const loadLead = useCallback(async (id) => {
    if (!id) { setLead(null); return }
    try { setLead(await api(`/leads/${id}/panel`)) } catch (e) { setError(e.message) }
  }, [])
  useEffect(() => { setEditing(null); setConfirm(false); setAskRewrite(false); setLead(null); loadLead(sel) }, [sel, loadLead])
  // a chain run finishing reloads the list and the open lead
  useEffect(() => {
    const h = () => setTimeout(() => { load(); loadLead(sel) }, 1200)
    window.addEventListener('metro-progress', h)
    return () => window.removeEventListener('metro-progress', h)
  }, [load, loadLead, sel])
  useEffect(() => { listRef.current?.querySelector('.is-sel')?.scrollIntoView?.({ block: 'nearest' }) }, [sel])

  const chain = lead?.chain
  const failing = !!chain && (chain.touches?.some((t) => !t.checks_passed) || (chain.notes?.chain_flags || []).length > 0)
  const approved = chain?.status?.state === 'approved'
  // P6: a wave whose messages are all out (resting, stopped) has nothing left to approve
  // P9 Part A: the rewrite this card started, read from the shared progress poll; once it finishes the list and the chain reload
  const rw = rewritingHere(rewriting, sel) ? rewriteState(progress.runs, rewriting, Date.now() / 1000 + (progress.offset || 0)) : null
  const busyRewrite = !!rw?.running
  useEffect(() => {
    if (!rewriting) return
    const st = rewriteState(progress.runs, rewriting, Date.now() / 1000 + (progress.offset || 0))
    if (st && !st.running) {
      const id = rewriting.leadId
      setRewriting(null)
      notices.push(st.failed ? 'warn' : 'ok', st.text)          // the run's own result line ("Chains for 1 lead - 1 ready to review")
      load()
      if (id === sel) loadLead(id)
      onChanged?.()
    }
  }, [progress, rewriting])     // eslint-disable-line react-hooks/exhaustive-deps
  const canApprove = !!chain?.touches?.some((t) => t.status === 'draft') && lead?.lead?.account_role !== 'held' && lead?.lead?.status === 'new' && !approved
    && !['sending', 'stopped', 'replied', 'excluded'].includes(chain?.status?.state) && !busyRewrite
  // P11: a lead stopped by hand (a reply, a contact, an exclusion) has no chain to judge: its cancelled messages are not "missing"
  const stoppedByHand = ['replied', 'excluded'].includes(chain?.status?.state)
  const showRewrite = canRewrite(lead?.lead, chain)
  const startRewrite = async () => {
    const id = sel
    setAskRewrite(false)
    const r = await api(`/leads/${id}/chain`, { method: 'POST' })
    if (!r.started) return { kind: 'warn', text: r.reason || 'The rewrite was not started' }
    setRewriting({ leadId: id, rid: r.progress_id, at: Date.now() / 1000 + (progress.offset || 0) })
    window.dispatchEvent(new Event('metro-progress'))
    return undefined                 // the card says it is rewriting; the header strip shows the run too
  }
  const rewrite = () => {
    if (rewriteLosesEdits(chain)) { setAskRewrite(true); return undefined }
    return startRewrite()
  }

  const move = (dir) => {
    const i = ids.indexOf(sel)
    const to = dir === 'next' ? ids[i + 1] : ids[i - 1]
    if (to != null) setSel(to)
  }
  // Approve and next: approve (Send anyway when flagged, after the confirm), then the next lead of the list as it was
  const approveNext = async (sendAnyway) => {
    const id = sel
    const before = ids
    const r = await api(`/leads/${id}/chain/approve`, { method: 'POST', json: { send_anyway: !!sendAnyway } })
    setConfirm(false)
    const d = await load()
    onChanged?.()
    const after = listFor(d?.leads, chip).map((x) => x.id)
    setSel(nextAfter(before, after, id))
    return r.send_anyway ? 'Approved with Send anyway (the date is stored on the failing messages)' : 'Chain approved'
  }
  const unapprove = async () => {
    await api(`/leads/${sel}/chain/unapprove`, { method: 'POST' })
    await load(); await loadLead(sel); onChanged?.()
    return 'Approval taken back'
  }
  const saved = async (ch) => {
    if (ch) setLead((x) => (x ? { ...x, chain: ch } : x))
    setEditing(null)
    await load(); onChanged?.()
  }

  // keys: never while typing (reviewKey); A on a flagged chain opens the Send anyway confirm, it never sends by itself
  useEffect(() => {
    const key = (e) => {
      if (paused) return                     // the lead panel is open on top: its own keys
      const k = reviewKey(e)
      if (!k) return
      if (k === 'next' || k === 'prev') { e.preventDefault(); move(k); return }
      if (k === 'edit') { const first = cardsOf(chain?.touches).find((c) => !c.locked); if (first) { e.preventDefault(); setEditing(first.t.id) } return }
      if (k === 'rewrite') {                 // P9 Part A: the same as the card's button (a hand-edited chain asks first)
        if (showRewrite && !busyRewrite && !rewriting) {
          e.preventDefault()
          window.dispatchEvent(new Event('metro-click'))
          Promise.resolve(rewrite()).then((v) => { const n = noticeFromResult(v); if (n) notices.push(n.kind, n.text, n.detail) }, (err) => setError(err.message))
        }
        return
      }
      if (k === 'approve' && canApprove) {
        e.preventDefault()
        if (failing) setConfirm(true)
        else approveNext(false).then(() => {}, (err) => setError(err.message))
      }
    }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  })

  const counts = data?.counts || {}
  const ch = channelsText(lead?.lead?.channels)
  const chipE = lead?.lead ? emailChip(lead.lead) : null
  const cards = cardsOf(chain?.touches)
  return (
    <div className="mt-review" data-testid="review-chains">
      <div className="mt-fchips" role="tablist" aria-label="Chains by state">
        {CHIPS.map(([k, label]) => (
          <button key={k} type="button" role="tab" aria-selected={chip === k} className={`mt-fchip${chip === k ? ' is-on' : ''}${k === 'flagged' ? ' mt-fchip--flag' : ''}`}
            onClick={() => pickChip(k)} data-testid={`chip-${k}`}>{label} <b>{counts[k] ?? 0}</b></button>
        ))}
        <span style={{ ...muted, marginLeft: 'auto' }} title="Down / Up: next / previous lead · A: approve and next · E: edit the first message · R: rewrite this chain (one call through /claude) · Esc: cancel an edit">
          Keys: ↓ ↑ · A approve · E edit · R rewrite · Esc</span>
      </div>
      <Err error={error} />
      <div className="mt-review-grid">
        <div className="mt-review-list" ref={listRef} data-testid="review-list">
          {!data ? <Empty moving>Loading ...</Empty> : rows.length === 0 ? <div style={{ ...muted, padding: 12 }}>No lead under “{chipLabel(chip)}”.</div> : rows.map((r) => (
            <button key={r.id} type="button" className={`mt-review-row${r.id === sel ? ' is-sel' : ''}`} onClick={() => setSel(r.id)} data-testid="review-row" data-lead={r.id}>
              <span className={`mt-dot mt-dot--${r.channel || 'none'}`} title={r.channel === 'connected' ? 'connected on LinkedIn' : r.channel === 'email' ? 'a sendable email' : 'no channel yet'} />
              <span style={{ minWidth: 0, flex: 1 }}>
                <span style={{ display: 'block', fontWeight: 700, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{r.full_name || '(no name)'}</span>
                <span style={{ ...muted, display: 'block', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{r.company_name}</span>
              </span>
              <span className="mt-review-fit" title="Fit score">{r.fit_score ?? '-'}</span>
            </button>
          ))}
        </div>

        <div className="mt-review-main" data-testid="review-main">
          {!sel ? <div style={{ ...muted, padding: 16 }}>Pick a lead on the left.</div> : !lead ? <Empty moving>Loading the chain ...</Empty> : (
            <>
              <div className="mt-review-head" data-testid="review-head">
                <Logo src={lead.company?.logo} name={lead.lead.company_name} size={40} />
                <div style={{ minWidth: 0, flex: 1 }}>
                  <div style={{ fontSize: 17, fontWeight: 800 }}>{lead.lead.full_name}
                    <button type="button" className="mt-linkish" style={{ fontSize: 12, marginLeft: 10 }} onClick={() => onOpenPanel?.(sel)} data-testid="review-open-panel"
                      title="Summary, hooks with their evidence">Lead details</button></div>
                  <div style={muted}>{lead.lead.title}{lead.lead.company_name ? ` · ${lead.lead.company_name}` : ''}{lead.company?.domain ? ` · ${lead.company.domain}` : ''}</div>
                  <div style={{ fontSize: 12, marginTop: 4, display: 'flex', gap: 6, flexWrap: 'wrap', alignItems: 'center' }} data-testid="review-channels">
                    <span>{ch.linkedin}</span><span style={muted}>·</span>
                    {lead.lead.email ? <span title={chipE.title}>{lead.lead.email} <Pill color={chipE.color}>{chipE.label}</Pill></span> : <span>{ch.email}</span>}
                    <Pill color={chain?.status?.state === 'issues' ? METRO.error : METRO.teal}>{chain?.status?.label || 'not written'}</Pill>
                  </div>
                </div>
                <div className="mt-review-actions">
                  {canApprove && !confirm && (failing
                    ? <Btn kind="secondary" onClick={() => setConfirm(true)} data-testid="review-send-anyway" title="The checks failed. Approve anyway: the date is stored on every failing message (A)">Send anyway and next</Btn>
                    : <Btn onClick={() => approveNext(false)} data-testid="review-approve" title="Approve this chain and open the next lead (A)">Approve and next</Btn>)}
                  {approved && <Btn kind="ghost" small onClick={unapprove} data-testid="review-unapprove">Take approval back</Btn>}
                  {showRewrite && !askRewrite && <Btn kind="ghost" onClick={rewrite} busy={busyRewrite} disabled={!!rewriting && !busyRewrite} data-testid="review-rewrite"
                    title="Write this lead's wave again with today's rules (one call through /claude); a hand-picked case is kept. The new chain replaces this one here (R)">
                    {busyRewrite ? 'Rewriting ...' : 'Rewrite chain'}</Btn>}
                  <LinkedInDoneButton leadId={sel} chain={chain} onDone={async () => { await load(); await loadLead(sel); onChanged?.() }} />
                </div>
              </div>
              {/* P11 Part A: a reply or a contact done by hand; Exclude from sending */}
              {lead.hand && <HandMark compact leadId={sel} hand={lead.hand} onChanged={async () => { await load(); await loadLead(sel); onChanged?.() }} />}
              {confirm && (
                <div role="dialog" aria-label="Send anyway" className="mt-confirm" data-testid="review-confirm">
                  This chain fails its checks (marked on the cards). Approve it anyway? The date is stored on each failing message.
                  <span style={{ display: 'inline-flex', gap: 6, marginLeft: 8 }}>
                    <Btn small kind="secondary" onClick={() => approveNext(true)} data-testid="review-confirm-yes">Send anyway and next</Btn>
                    <Btn small kind="ghost" onClick={() => setConfirm(false)}>Cancel</Btn></span>
                </div>
              )}
              {askRewrite && (
                <div role="dialog" aria-label="Rewrite" className="mt-confirm" data-testid="review-rewrite-confirm">
                  You edited this chain by hand. Rewrite it anyway? The new chain replaces your edits.
                  <span style={{ display: 'inline-flex', gap: 6, marginLeft: 8 }}>
                    <Btn small kind="secondary" onClick={startRewrite} data-testid="review-rewrite-yes">Rewrite chain</Btn>
                    <Btn small kind="ghost" onClick={() => setAskRewrite(false)}>Cancel</Btn></span>
                </div>
              )}
              {rw && (
                <div className={rw.running ? 'mt-rewriting' : 'mt-warn-line'} role="status" data-testid="review-rewriting">
                  {rw.running && <span className="mt-spinner" aria-hidden="true" />}{rw.text}</div>
              )}
              {chain?.touches?.length > 0 && lead.lead.account_role !== 'held' && <CasePicker leadId={sel} chain={chain} onChanged={(c) => saved(c)} />}
              {(chain?.notes?.chain_flags || []).length > 0 && !stoppedByHand && (
                <div className="mt-donot" data-testid="review-chain-flags">Whole chain: {chain.notes.chain_flags.map((f) => f.text).join('; ')}</div>)}
              {chainNotesText(chain?.notes) && (
                <div className="mt-note" data-testid="review-chain-notes">Whole chain, note (does not block Approve): {chainNotesText(chain.notes)}</div>)}
              {chain?.notes?.plan?.waiting && <div className="mt-warn-line">{chain.notes.plan.waiting}</div>}
              {lead.lead.account_role === 'held' && <div style={muted}>Held: the company's primary contact gets the chain. This person is not written to until that chain ends.</div>}
              {!chain?.touches?.length && lead.lead.account_role !== 'held' && !stoppedByHand && <div style={{ ...muted, marginTop: 8 }}>No chain yet. “Write chains” on the Write card writes it.</div>}
              {cards.length > 0 && chain?.notes?.dates_from && <div style={{ ...muted, margin: '6px 0 0' }}>Dates: if L1 goes today ({shortDate(chain.notes.dates_from)}).</div>}
              <div className={`mt-cards${busyRewrite ? ' is-rewriting' : ''}`} data-testid="review-cards" aria-busy={busyRewrite || undefined}>
                {cards.map((c, i) => (
                  <Card key={c.t.id} c={c} first={i === 0 || (c.ifNoReply && !cards[i - 1].ifNoReply)} editing={editing === c.t.id}
                    onEdit={() => setEditing(c.t.id)} onCancel={() => setEditing(null)} onSaved={saved} />
                ))}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  )
}

function Card({ c, first, editing, onEdit, onCancel, onSaved }) {
  const { t } = c
  const [body, setBody] = useState(t.text)
  const [subject, setSubject] = useState(t.subject || '')
  useEffect(() => { setBody(t.text); setSubject(t.subject || '') }, [t.id, t.text, t.subject, editing])
  const save = async () => {
    const r = await api(`/touches/${t.id}`, { method: 'PUT', json: { body, subject: t.channel === 'email' ? subject : undefined } })
    await onSaved?.(r.chain)
    return r.ok ? 'Saved; the chain passes its checks' : { kind: 'warn', text: 'Saved; the chain still has flags (on the cards)' }
  }
  const key = (e) => { if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); onCancel() } }
  return (
    <>
      {c.ifNoReply && first && <div className="mt-wave-sep" data-testid="review-if-no-reply"><span>only if no reply on LinkedIn</span></div>}
      <article className={`mt-card${c.flagged ? ' is-flag' : ''}${c.ifNoReply ? ' is-ifnoreply' : ''}`} data-testid="review-card" data-step={t.step}>
        <header className="mt-card-head">
          <span className={`mt-ch mt-ch--${t.channel}`} aria-label={t.channel === 'linkedin' ? 'LinkedIn' : 'Email'}>{t.channel === 'linkedin' ? 'in' : '✉'}</span>
          <b>{c.label}</b>
          <span style={muted}>{c.day}{c.date ? ` · ${shortDate(c.date)}` : ''}</span>
          {c.locked && <span style={{ ...muted, marginLeft: 'auto' }}>approved</span>}
        </header>
        {t.channel === 'email' && (t.reply
          ? <div style={muted}>Reply in the thread</div>
          : editing ? <input className="mt-card-subject" value={subject} onChange={(e) => setSubject(e.target.value)} onKeyDown={key} aria-label={`Subject of ${c.label}`} />
            : <div className="mt-card-subj">{t.subject || <i style={muted}>no subject</i>}</div>)}
        {editing ? (
          <>
            <textarea className="mt-card-edit" value={body} autoFocus onChange={(e) => setBody(e.target.value)} onKeyDown={key} aria-label={`Text of ${c.label}`} data-testid="review-card-editor" />
            <div style={{ display: 'flex', gap: 6, marginTop: 6 }}>
              <Btn small onClick={save} data-testid="review-card-save">Save</Btn>
              <Btn small kind="ghost" onClick={onCancel} data-testid="review-card-cancel">Cancel</Btn>
            </div>
          </>
        ) : (
          <div className={`mt-card-text${c.locked ? '' : ' is-editable'}`} onClick={c.locked ? undefined : onEdit} data-testid="review-card-text"
            title={c.locked ? 'Approved: take the approval back to edit' : 'Click to edit'}>{t.preview ? <EmailText segments={t.preview} /> : t.text}</div>
        )}
        {t.case && (t.preview ? <div className="mt-card-case" data-testid="card-case-link">The case goes out as a link on these words (email: plain text + a minimal HTML copy)</div>
          : <div className="mt-card-case">Case: <a href={t.case.url} target="_blank" rel="noreferrer">{t.case.title}</a></div>)}
        {t.case2_far && <div className="mt-card-case" data-testid="card-case2-far">{case2FarText(t)}</div>}
        {c.flagged && t.checks?.length > 0 && <ul className="mt-card-flags" data-testid="review-card-flags">{t.checks.map((f, i) => <li key={i}>{f.text}</li>)}</ul>}
        {t.send_anyway_at && <div style={{ ...muted, color: METRO.errorText, marginTop: 4 }}>Send anyway on {t.send_anyway_at.slice(0, 16).replace('T', ' ')}</div>}
      </article>
    </>
  )
}
