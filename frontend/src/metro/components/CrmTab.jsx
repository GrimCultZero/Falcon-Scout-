// P6 Part E: the CRM tab (METRO_PLAN "CRM and reminders"; DevScout's CrmTab / CrmFullCard, re-skinned). Three views: Replied,
// Prospects (top 15% of fit with 2+ hooks), Archived. A row opens the full card on the right: person, company, line, the
// conversation (what we sent, what they wrote), the temperature Oleh sets, the next step with its day, notes. Nothing here sends.
// The Reminders box: desktop alerts (one click to allow) and the daily reminder email to Oleh's own address (off by default).
import { useCallback, useEffect, useState } from 'react'
import { api } from '../api.js'
import { METRO } from '../theme.js'
import { Btn, Err, LinePill, card, input } from './ui.jsx'
import LeadPanel from './LeadPanel.jsx'
import { TEMPS, convoLabel, lineLabel, nextLine, reminderLine, tempChip, viewTabs } from '../lib/crm.js'
import { enableDesktopAlerts, notifyPermission } from '../lib/desktopNotify.js'
import { stepOrigin } from '../lib/p7.js'
import { AuditButton } from './AuditDraft.jsx'

// P11 Part B: the reply triage's tags (api/metro/mail/triage.py TAG_LABEL, DevScout's words)
const TAG_LABEL = { interested: 'Interested', question: 'Question', follow_up_later: 'Not interested at the time - follow up', not_interested: 'Not interested', wrong_person: 'Wrong person', unclear: 'Unclear' }

const muted = { fontSize: 12, color: 'rgba(0,12,14,0.6)' }
const kyivToday = () => new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Kyiv' }).format(new Date())

export default function CrmTab({ active, onSeen, openCardId, onOpenedCard }) {
  const [view, setView] = useState('replied')
  const [d, setD] = useState(null)
  const [error, setError] = useState('')
  const [openId, setOpenId] = useState(null)
  const [leadId, setLeadId] = useState(null)
  const [synced, setSynced] = useState(null)
  const load = useCallback(() => api(`/crm/cards?view=${view}`).then(setD).catch((e) => setError(String(e.message || e))), [view])
  // on open: the missing Prospect cards and the 12-month archive (idempotent), then the list
  useEffect(() => {
    if (!active) return
    api('/crm/sync', { method: 'POST' }).then(setSynced).catch(() => {}).finally(load)
  }, [active, load])
  // a card asked for from elsewhere (the due pop-up) opens on the right, whatever the list shows
  useEffect(() => { if (openCardId) { setOpenId(openCardId); onOpenedCard?.() } }, [openCardId, onOpenedCard])
  const seen = useCallback(() => { onSeen?.(); load() }, [onSeen, load])   // stable: the card's effect runs once per card
  const today = kyivToday()
  const tabs = viewTabs(d?.counts)
  return (
    <div style={{ display: 'flex', gap: 16, alignItems: 'flex-start', flexWrap: 'wrap' }} data-testid="crm-tab">
      <div style={{ ...card, flex: '1 1 560px', minWidth: 0, maxWidth: 980 }} data-testid="crm-list">
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
          <h2 style={{ margin: 0, fontSize: 19, fontWeight: 800, color: METRO.teal }}>CRM</h2>
          <div role="tablist" aria-label="CRM views" style={{ display: 'flex', gap: 6 }}>
            {tabs.map((t) => (
              <button key={t.key} type="button" role="tab" aria-selected={view === t.key} title={t.hint} data-testid={`crm-view-${t.key}`}
                onClick={() => setView(t.key)}
                style={{ border: `1px solid ${view === t.key ? METRO.teal : 'rgba(0,86,105,0.25)'}`, borderRadius: 8, padding: '4px 11px', cursor: 'pointer',
                  fontFamily: METRO.font, fontSize: 12, fontWeight: 700, background: view === t.key ? 'rgba(0,86,105,0.08)' : '#fff', color: METRO.teal }}>{t.text}</button>
            ))}
          </div>
        </div>
        <p style={{ ...muted, margin: '6px 0 8px' }}>{tabs.find((t) => t.key === view)?.hint}
          {synced?.prospects_added ? ` · ${synced.prospects_added} new Prospect ${synced.prospects_added === 1 ? 'card' : 'cards'}` : ''}
          {synced?.archived ? ` · ${synced.archived} archived` : ''}</p>
        <Err error={error} />
        {d && d.cards.length === 0 && <div style={{ fontSize: 13 }} data-testid="crm-empty">{view === 'replied' ? 'No reply yet.' : view === 'prospects' ? 'No Prospect card yet: they come from scored leads with 2 or more hooks.' : 'Nothing archived.'}</div>}
        {(d?.cards || []).map((c) => {
          const chip = tempChip(c)
          const nl = nextLine(c, today)
          return (
            <button key={c.id} type="button" onClick={() => setOpenId(c.id)} data-testid="crm-row" aria-pressed={openId === c.id}
              style={{ display: 'block', width: '100%', textAlign: 'left', border: 'none', borderTop: '1px solid rgba(0,86,105,0.1)', padding: '8px 4px',
                background: openId === c.id ? 'rgba(55,187,213,0.10)' : 'transparent', cursor: 'pointer', fontFamily: METRO.font, fontSize: 13, color: METRO.ink }}>
              <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
                {c.unseen && <span data-testid="crm-unseen" title="A reply you have not opened yet" style={{ width: 8, height: 8, borderRadius: '50%', background: METRO.error }} />}
                <b>{c.person || '(no name)'}</b><span style={muted}>{c.title ? `${c.title} · ` : ''}{c.company || 'no company'}</span>
                {c.line && <LinePill type={c.line === 'agency' ? 'agency' : 'niche'}>{lineLabel(c.line)}</LinePill>}
                {chip && <span data-testid="crm-temp" style={{ fontSize: 11, fontWeight: 800, color: chip.text, border: `1px ${chip.suggested ? 'dashed' : 'solid'} ${chip.color}`, borderRadius: 999, padding: '1px 8px' }}>{chip.text}</span>}
                <span style={{ ...muted, marginLeft: 'auto' }}>{c.stage === 'prospect' ? `fit ${Math.round(c.fit || 0)}` : c.at ? `${c.at.slice(0, 10)} by ${c.channel}` : ''}</span>
              </div>
              {nl && <div style={{ fontSize: 12, marginTop: 2, fontWeight: c.due ? 800 : 500, color: c.due ? METRO.errorText : METRO.teal }} data-testid="crm-next">{nl}</div>}
              {c.archived && <div style={muted}>Archived: {c.archived_reason}</div>}
              {c.snippet && <div style={{ ...muted, whiteSpace: 'pre-wrap', marginTop: 2, maxHeight: 36, overflow: 'hidden' }}>{c.snippet}</div>}
            </button>
          )
        })}
      </div>
      <div style={{ flex: '0 1 460px', minWidth: 320, display: 'flex', flexDirection: 'column', gap: 16 }}>
        {openId && <CrmCard key={openId} id={openId} onClose={() => setOpenId(null)} onChanged={load} onSeen={seen} onOpenLead={setLeadId} />}
        <Reminders />
      </div>
      {leadId && <LeadPanel leadId={leadId} onClose={() => setLeadId(null)} onChanged={load} onOpenLead={setLeadId} />}
    </div>
  )
}

function CrmCard({ id, onClose, onChanged, onSeen, onOpenLead }) {
  const [c, setC] = useState(null)
  const [error, setError] = useState('')
  const [step, setStep] = useState('')
  const [dueDay, setDueDay] = useState('')
  const [note, setNote] = useState('')
  const [msg, setMsg] = useState('')
  useEffect(() => {
    api(`/crm/cards/${id}`).then((x) => { setC(x); setStep(x.next_step || ''); setDueDay(x.next_due || '') }).catch((e) => setError(String(e.message || e)))
    api(`/crm/cards/${id}/seen`, { method: 'POST' }).then(() => onSeen?.()).catch(() => {})
  }, [id, onSeen])
  const save = async (json, done) => {
    try { const x = await api(`/crm/cards/${id}`, { method: 'PATCH', json }); setC(x); setMsg(done); onChanged?.() } catch (e) { setError(String(e.message || e)) }
  }
  if (!c) return <div style={card}><Err error={error} />{!error && <span style={muted}>Loading the card...</span>}</div>
  const chip = tempChip(c)
  return (
    <div style={{ ...card, padding: '14px 16px' }} data-testid="crm-card" role="region" aria-label="CRM card">
      <div style={{ display: 'flex', alignItems: 'flex-start', gap: 8 }}>
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ fontSize: 16, fontWeight: 800 }}>{c.person || '(no name)'}</div>
          <div style={muted}>{[c.title, c.company, c.location].filter(Boolean).join(' · ')}</div>
          <div style={{ ...muted, marginTop: 2 }}>{c.stage === 'prospect' ? 'Prospect' : 'Replied'}{c.line ? ` · ${lineLabel(c.line)}` : ''}{c.campaign ? ` · ${c.campaign}` : ''}{c.fit != null ? ` · fit ${Math.round(c.fit)}` : ''}</div>
        </div>
        <Btn small kind="ghost" onClick={onClose}>Close</Btn>
      </div>
      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginTop: 8 }}>
        <Btn small kind="secondary" onClick={() => onOpenLead?.(c.lead_id)} data-testid="crm-open-lead">Open lead</Btn>
        {c.profile_url && <a href={c.profile_url} target="_blank" rel="noreferrer noopener" className="mt-linkish" style={{ fontSize: 12, alignSelf: 'center' }}>LinkedIn</a>}
        {c.email && <span style={{ ...muted, alignSelf: 'center' }}>{c.email}</span>}
        <AuditButton leadId={c.lead_id} info={c.audit} />
      </div>
      {c.tag && TAG_LABEL[c.tag] && <div style={{ ...muted, marginTop: 6 }} data-testid="crm-tag">Their reply reads as: <b>{TAG_LABEL[c.tag]}</b></div>}
      {c.ask_archive && (
        <div data-testid="crm-ask-archive" style={{ marginTop: 8, padding: '8px 10px', border: '1px solid #b7791f', borderRadius: 8, background: '#fff8e6', display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
          <span style={{ fontSize: 13 }}>Their answer was a no: archive?</span>
          <Btn small kind="secondary" data-testid="crm-no-archive" onClick={() => save({ after_no: 'archive' }, 'Archived: their answer was a no')}>Archive</Btn>
          <Btn small kind="ghost" data-testid="crm-no-keep" onClick={() => save({ after_no: 'keep' }, 'Kept')}>Keep</Btn>
        </div>
      )}
      {c.suggested_contact && (
        <div data-testid="crm-suggested" style={{ ...muted, marginTop: 6 }}>
          Suggested contact: <b>{c.suggested_contact.name}</b>{c.suggested_contact.email ? ` (${c.suggested_contact.email})` : ''}, {c.suggested_contact.why}
        </div>
      )}

      <Section title="Temperature">
        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', alignItems: 'center' }}>
          {TEMPS.map((t) => (
            <button key={t.key} type="button" aria-pressed={c.temperature === t.key} data-testid={`crm-temp-${t.key}`}
              onClick={() => save({ temperature: c.temperature === t.key ? null : t.key }, c.temperature === t.key ? 'Temperature cleared' : `Set to ${t.label.toLowerCase()}`)}
              style={{ border: `1px solid ${t.color}`, borderRadius: 999, padding: '2px 10px', cursor: 'pointer', fontFamily: METRO.font, fontSize: 12, fontWeight: 800,
                background: c.temperature === t.key ? t.color : '#fff', color: c.temperature === t.key ? '#fff' : t.text }}>{t.symbol} {t.label}</button>
          ))}
          {chip?.suggested && <Btn small kind="ghost" data-testid="crm-accept" onClick={() => save({ accept_suggested: true }, 'Suggestion accepted')}
            title="Metro read the reply and suggests this; it is never set by itself">Accept {chip.text.replace(/^. /, '')}</Btn>}
        </div>
      </Section>

      <Section title="Next step">
        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
          <input style={{ ...input, flex: '1 1 200px', width: 'auto' }} value={step} onChange={(e) => setStep(e.target.value)} placeholder="Send the mini-audit, call on Tuesday ..." aria-label="Next step" data-testid="crm-step" />
          <input type="date" style={{ ...input, width: 150 }} value={dueDay} onChange={(e) => setDueDay(e.target.value)} aria-label="Due day" data-testid="crm-due" />
          <Btn small onClick={() => save({ next_step: step, next_due: dueDay }, 'Next step saved')} data-testid="crm-step-save">Save</Btn>
        </div>
        {stepOrigin(c) && <div style={{ ...muted, marginTop: 3, color: METRO.teal }} data-testid="crm-step-origin">{stepOrigin(c)}</div>}
        <div style={{ ...muted, marginTop: 3 }}>On its day the "due today" pop-up and the daily reminder list it.</div>
      </Section>

      <Section title={`Conversation (${c.conversation.length})`}>
        {!c.conversation.length && <div style={muted}>Nothing sent or received yet.</div>}
        <div style={{ maxHeight: 340, overflow: 'auto' }} data-testid="crm-convo">
          {c.conversation.map((m, i) => (
            <div key={i} style={{ borderLeft: `3px solid ${m.who === 'us' ? METRO.cyan : METRO.teal}`, padding: '3px 8px', margin: '6px 0',
              opacity: m.kind === 'auto_reply' ? 0.6 : 1, background: m.who === 'them' ? 'rgba(0,86,105,0.04)' : 'transparent' }}>
              <div style={{ fontSize: 11, fontWeight: 800, color: METRO.teal }}>{convoLabel(m)}</div>
              {m.subject && <div style={{ fontSize: 12, fontWeight: 700 }}>{m.subject}</div>}
              <div style={{ fontSize: 12, whiteSpace: 'pre-wrap' }}>{m.text}</div>
            </div>
          ))}
        </div>
      </Section>

      <Section title={`Notes (${c.notes_list.length})`}>
        {c.notes_list.map((n, i) => <div key={i} style={{ fontSize: 12, margin: '3px 0' }}><span style={muted}>{String(n.at).slice(0, 10)}</span> {n.text}</div>)}
        <textarea style={{ ...input, minHeight: 54, marginTop: 4 }} value={note} onChange={(e) => setNote(e.target.value)} aria-label="New note" data-testid="crm-note" />
        <Btn small kind="secondary" disabled={!note.trim()} onClick={() => save({ note }, 'Note added').then(() => setNote(''))} data-testid="crm-note-add">Add note</Btn>
      </Section>
      {msg && <div style={{ fontSize: 12, color: METRO.teal, marginTop: 6 }} data-testid="crm-msg">{msg}</div>}
      <Err error={error} />
    </div>
  )
}

function Section({ title, children }) {
  return (
    <div style={{ borderTop: '1px solid rgba(0,86,105,0.12)', marginTop: 10, paddingTop: 8 }}>
      <div style={{ fontSize: 11, fontWeight: 800, letterSpacing: 0.4, color: METRO.teal, textTransform: 'uppercase', marginBottom: 4 }}>{title}</div>
      {children}
    </div>
  )
}

function Reminders() {
  const [r, setR] = useState(null)
  const [to, setTo] = useState('')
  const [hour, setHour] = useState(9)
  const [msg, setMsg] = useState('')
  const [perm, setPerm] = useState(notifyPermission())
  useEffect(() => { api('/crm/reminder').then((x) => { setR(x); setTo(x.to || ''); setHour(x.hour ?? 9) }).catch(() => {}) }, [])
  const put = async (json, done) => {
    try { const x = await api('/crm/reminder', { method: 'PUT', json }); setR(x); setMsg(done) } catch (e) { setMsg(String(e.message || e)) }
  }
  const test = async () => {
    try { const x = await api('/crm/reminder/send-now', { method: 'POST' }); setMsg(x.sent ? `Sent to ${x.to}` : `Not sent: ${x.reason}`) } catch (e) { setMsg(String(e.message || e)) }
  }
  return (
    <div style={{ ...card, padding: '14px 16px' }} data-testid="crm-reminders">
      <div style={{ fontSize: 11, fontWeight: 800, letterSpacing: 0.4, color: METRO.teal, textTransform: 'uppercase' }}>Reminders</div>
      <div style={{ fontSize: 12, marginTop: 6 }}>
        <b>Desktop alert on a new reply</b>: {perm === 'granted' ? 'on (while Metro is open in a tab)' : perm === 'denied' ? 'blocked in this browser (allow notifications for this site to turn it on)' : perm === 'unsupported' ? 'this browser has no desktop notifications' : 'off'}
        {perm === 'default' && <> <Btn small kind="secondary" data-testid="crm-alerts-on" onClick={async () => setPerm(await enableDesktopAlerts())}>Turn on desktop alerts</Btn></>}
      </div>
      <div style={{ fontSize: 12, marginTop: 10 }}><b>Daily reminder email</b> to your own address: {reminderLine(r)}</div>
      {r?.mailbox && (
        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', alignItems: 'center', marginTop: 6 }}>
          <input style={{ ...input, flex: '1 1 180px', width: 'auto' }} value={to} placeholder={r.default_to || 'you@itforce...'} onChange={(e) => setTo(e.target.value)} aria-label="Reminder address" data-testid="crm-rem-to" />
          <select value={hour} onChange={(e) => setHour(Number(e.target.value))} aria-label="Hour (Kyiv)" data-testid="crm-rem-hour" style={{ ...input, width: 90 }}>
            {Array.from({ length: 24 }, (_, h) => <option key={h} value={h}>{String(h).padStart(2, '0')}:00</option>)}
          </select>
          <Btn small onClick={() => put({ to, hour }, 'Saved')}>Save</Btn>
          <Btn small kind="secondary" data-testid="crm-rem-toggle" onClick={() => put({ on: !r.on, to, hour }, r.on ? 'Daily reminder off' : 'Daily reminder on')}>{r.on ? 'Switch off' : 'Switch on'}</Btn>
          <Btn small kind="ghost" onClick={test} data-testid="crm-rem-test" title="Sends today's reminder to your own address now (the mailbox and TEST MODE still apply)">Send a test reminder now</Btn>
        </div>
      )}
      {r?.last_error && <div style={{ fontSize: 12, color: METRO.errorText, marginTop: 4 }}>Last try failed: {r.last_error}</div>}
      {msg && <div style={{ fontSize: 12, color: METRO.teal, marginTop: 4 }} data-testid="crm-rem-msg">{msg}</div>}
    </div>
  )
}
