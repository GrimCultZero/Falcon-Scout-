// P5 Part A: the Email Wizard (Metro tab), like DevScout's: a front page of email campaigns (cards), one campaign's workspace (rows =
// email touches with lead, step, subject, due date, status and the reason for every skip), Preview, the pre-flight, Send due now,
// Schedule, Stop (never disabled while a send runs), Check the inbox. A campaign is made on the Leads page ("Create email campaign
// (N approved)"). Every send asks first; the backend re-checks test mode, the cap and every rule for each message anyway.
import { useCallback, useEffect, useState } from 'react'
import { api } from '../api.js'
import { METRO } from '../theme.js'
import { notify } from '../lib/notices.js'
import { capLine, cardLine, confirmText, defaultScheduleAt, rowStatus, segmentsToParts, sendLabel, sendingNow } from '../lib/p5mail.js'
import { authLine, landedChoices, spamBadge, spamConfirmText } from '../lib/p7.js'
import { Btn, Err, LinePill, Pill, card, input } from './ui.jsx'

const muted = { fontSize: 12, color: 'rgba(0,12,14,0.6)' }

export default function EmailWizard({ openId = null, onOpened, active }) {
  const [list, setList] = useState(null)
  const [error, setError] = useState('')
  const [cur, setCur] = useState(null)
  useEffect(() => { if (openId) { setCur(openId); onOpened?.() } }, [openId])   // eslint-disable-line react-hooks/exhaustive-deps
  const load = useCallback(() => api('/mail/campaigns').then((j) => { setList(j); setError('') }).catch((e) => setError(e.message)), [])
  useEffect(() => { if (!active) return undefined; load(); const t = setInterval(load, 5000); return () => clearInterval(t) }, [load, active])

  if (cur) return <Workspace id={cur} onBack={() => { setCur(null); load() }} active={active} />
  return (
    <div style={{ display: 'grid', gap: 16, maxWidth: 1100 }} data-testid="email-wizard">
      <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
        <h2 style={{ margin: 0, fontSize: 20, fontWeight: 800, color: METRO.teal }}>Email campaigns</h2>
        {list && <Pill color={list.test_mode ? '#b36b00' : '#F2711C'} solid>{list.test_mode ? 'TEST MODE ON' : 'TEST MODE OFF'}</Pill>}
        <span style={{ marginLeft: 'auto' }}><Btn small kind="ghost" onClick={() => api('/mail/sweep', { method: 'POST' }).then(sweepLine)}
          title="Read the mailbox now for replies, bounces, auto-replies and opt-outs (it also runs every 15 minutes while the app runs)">Check the inbox</Btn></span>
      </div>
      <Err error={error} />
      {list && list.campaigns.length === 0 && (
        <div style={{ ...card, fontSize: 14 }} data-testid="no-email-campaigns">No email campaign yet. Approve chains in Leads &gt; Chains, then
          "Create email campaign (N approved)" on the Send step.</div>
      )}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(300px, 1fr))', gap: 14 }}>
        {(list?.campaigns || []).map((c) => {
          const sn = sendingNow(c)
          return (
            <button type="button" key={c.id} onClick={() => setCur(c.id)} className="mt-card-btn" data-testid="email-campaign-card"
              style={{ ...card, textAlign: 'left', cursor: 'pointer', fontFamily: METRO.font, opacity: c.status === 'archived' ? 0.55 : 1 }}>
              <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
                <LinePill type={c.line}>{c.line || 'campaign'}</LinePill>
                <b style={{ fontSize: 15 }}>{c.name}</b>
              </div>
              <div style={{ ...muted, marginTop: 6 }}>{c.mailbox || 'no mailbox chosen'} · {c.leads} leads</div>
              <div style={{ fontSize: 13, marginTop: 8 }}>{cardLine(c)}</div>
              {c.next_schedule && <div style={{ ...muted, marginTop: 4 }}>Scheduled {c.next_schedule.run_at_kyiv} (Kyiv)</div>}
              {sn && <div style={{ marginTop: 8 }} data-testid="sending-now"><div style={{ fontSize: 12, fontWeight: 700 }}>{sn.text}</div>
                <div style={{ height: 6, borderRadius: 3, background: 'rgba(0,86,105,0.12)', marginTop: 4 }}>
                  <div style={{ width: `${Math.round(sn.frac * 100)}%`, height: 6, borderRadius: 3, background: METRO.cyan }} /></div></div>}
            </button>
          )
        })}
      </div>
    </div>
  )
}

function sweepLine(r) {
  const parts = (r?.mailboxes || []).map((m) => m.error ? `${m.mailbox}: ${m.error}` : m.skipped ? `${m.mailbox}: ${m.skipped}`
    : `${m.mailbox}: ${m.messages} new, ${m.reply} replies, ${m.bounce} bounces, ${m.auto_reply} auto-replies, ${m.opt_out} opt-outs`)
  return parts.length ? { text: `Inbox checked. ${parts.join('; ')}`, kind: parts.some((p) => /error|password/i.test(p)) ? 'warn' : 'ok' }
    : { text: 'No mailbox to check (Settings > Mailboxes)', kind: 'warn' }
}

function Workspace({ id, onBack, active }) {
  const [d, setD] = useState(null)
  const [error, setError] = useState('')
  const [preview, setPreview] = useState(null)
  const [when, setWhen] = useState(defaultScheduleAt())
  const [boxes, setBoxes] = useState([])
  const [testTo, setTestTo] = useState('')
  const [wasRunning, setWasRunning] = useState(false)
  const load = useCallback(() => api(`/mail/campaigns/${id}`).then((j) => { setD(j); setError('') }).catch((e) => setError(e.message)), [id])
  useEffect(() => { if (!active) return undefined; load(); const t = setInterval(load, 3000); return () => clearInterval(t) }, [load, active])
  useEffect(() => { api('/mail/mailboxes').then((j) => setBoxes(j.mailboxes)).catch(() => {}) }, [])
  useEffect(() => {                               // every run ends with a notice
    const running = !!d?.job?.running
    if (wasRunning && !running && d?.job?.last) {
      const l = d.job.last
      if (l.refused) notify.warn(`The send did not start: ${l.refused}`)
      else if (l.error) notify.error(`The send stopped: ${l.error} (${l.sent ?? 0} sent before it)`)
      else notify.ok(`The send finished: ${l.sent ?? 0} sent${l.stopped ? ' (stopped by you)' : ''}.`)
    }
    setWasRunning(running)
  }, [d])                                         // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (d && !testTo && d.test_addresses?.length) setTestTo(d.test_addresses[0]) }, [d, testTo])
  if (!d) return <div style={card}><Err error={error} />Loading ...</div>
  const c = d.campaign
  const pf = d.preflight
  const sl = sendLabel(pf)
  const running = !!d.job?.running
  const send = async () => {
    if (!window.confirm(confirmText(pf, c.name))) return null
    const r = await api(`/mail/campaigns/${id}/send`, { method: 'POST', json: { confirm: true } })
    load()
    return r.started ? 'Sending started: the header strip shows it' : { kind: 'warn', text: `Not started: ${r.reason}` }
  }
  const testSend = async (leadId, name) => {
    if (!testTo) return { kind: 'warn', text: 'The mailbox has no test address (Settings > Mailboxes)' }
    if (!window.confirm(`Send ${name}'s emails, in order and threaded, to ${testTo} (a test address)? The real lead gets nothing.`)) return null
    const r = await api(`/mail/campaigns/${id}/test-send`, { method: 'POST', json: { lead_id: leadId, to: testTo, confirm: true } })
    load()
    return r.started ? `Test send started to ${testTo}` : { kind: 'warn', text: `Not started: ${r.reason}` }
  }
  const schedule = async () => {
    const r = await api(`/mail/campaigns/${id}/schedule`, { method: 'POST', json: { run_at: when, keep_going: true } })
    load()
    return `Scheduled ${r.run_at_kyiv} (Kyiv): ${r.planned} emails planned. It runs only while the app runs.`
  }
  const leadsSeen = new Set()
  return (
    <div style={{ display: 'grid', gap: 14, maxWidth: 1240 }} data-testid="email-workspace">
      <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
        <button type="button" className="mt-linkish" onClick={onBack}>All email campaigns</button>
        <h2 style={{ margin: 0, fontSize: 19, fontWeight: 800, color: METRO.teal }}>{c.name}</h2>
        <span style={muted}>{c.campaign} · {cardLine(c)}</span>
      </div>
      <Err error={error} />
      <div style={{ ...card, display: 'grid', gap: 8 }} data-testid="preflight">
        <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
          <b style={{ fontSize: 13 }}>Mailbox</b>
          <select style={{ ...input, width: 'auto' }} value={c.sender_id || ''} aria-label="Mailbox"
            onChange={(e) => api(`/mail/campaigns/${id}`, { method: 'PATCH', json: { sender_id: Number(e.target.value) } }).then(load)}>
            <option value="" disabled>choose a mailbox</option>
            {boxes.map((b) => <option key={b.id} value={b.id}>{b.address}{b.has_password ? '' : ' (no password yet)'}</option>)}
          </select>
          <span style={muted}>Max per run</span>
          <input style={{ ...input, width: 60 }} type="number" min="1" max="50" defaultValue={c.max_per_run} aria-label="Max per run"
            onBlur={(e) => api(`/mail/campaigns/${id}`, { method: 'PATCH', json: { max_per_run: Number(e.target.value) } }).then(load)} />
        </div>
        <div style={{ display: 'grid', gap: 3 }}>
          {pf.lines.map((l, i) => <div key={i} style={{ fontSize: 12.5, color: l.level === 'bad' ? METRO.errorText : l.level === 'warn' ? '#b36b00' : 'rgba(0,12,14,0.75)' }}>
            {l.level === 'bad' ? '✕ ' : l.level === 'warn' ? '! ' : '✓ '}{l.text}</div>)}
        </div>
        <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
          <Btn onClick={send} disabled={sl.disabled || running} data-testid="send-due">{sl.label}</Btn>
          {pf.bounce_rate?.blocks && <Btn kind="ghost" data-testid="bounce-override" title="Only after you removed the bad addresses; it is logged, and a new bounce stops sending again"
            onClick={async () => {
              if (!window.confirm(`${pf.bounce_rate.text}\n\nSend anyway? Do this only after cleaning the list. It is logged; a new bounce stops sending again.`)) return null
              await api(`/mail/campaigns/${id}/bounce-override`, { method: 'POST' })
              load()
              return 'Sending allowed again (logged)'
            }}>Send anyway (I cleaned the list)</Btn>}
          {running && <Btn kind="ghost" onClick={() => api('/mail/stop', { method: 'POST' }).then(() => 'Stopping after the current email')} data-testid="stop-send">
            Stop ({d.job.sent || 0}/{d.job.total || 0} sent{d.job.current ? ` · ${d.job.current}` : ''})</Btn>}
          <span style={{ width: 12 }} />
          <input type="datetime-local" style={{ ...input, width: 'auto' }} value={when} onChange={(e) => setWhen(e.target.value)} aria-label="Schedule at (Kyiv time)" />
          <Btn kind="secondary" small onClick={schedule} data-testid="schedule" title="The backend sends what is due at that time, exactly like the button, only while the app runs. Skipped if a chain changes.">
            Schedule at this Kyiv time</Btn>
          <Btn kind="ghost" small onClick={() => api('/mail/sweep', { method: 'POST' }).then((r) => { load(); return sweepLine(r) })}>Check the inbox</Btn>
          <Btn kind="ghost" small onClick={() => api(`/mail/campaigns/${id}`, { method: 'PATCH', json: { status: c.status === 'archived' ? 'active' : 'archived' } }).then(load)}>
            {c.status === 'archived' ? 'Bring back' : 'Archive'}</Btn>
        </div>
        {d.schedules.length > 0 && <div style={{ display: 'grid', gap: 2 }} data-testid="schedules">
          {d.schedules.map((e) => <div key={e.id} style={{ fontSize: 12 }}>{e.run_at_kyiv} (Kyiv) · <b>{e.status_text}</b> · {e.sent} of {e.planned} sent
            {e.reason ? ` · ${e.reason}` : ''}{['pending', 'partial'].includes(e.status) && <> · <button type="button" className="mt-linkish"
              onClick={() => api(`/mail/schedules/${e.id}`, { method: 'DELETE' }).then(load)}>Cancel</button></>}</div>)}
        </div>}
      </div>

      <SpamTest id={id} active={active} onChanged={load} />

      <div style={{ ...card, padding: 0, overflow: 'auto' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12.5 }} data-testid="email-rows">
          <thead><tr style={{ textAlign: 'left', background: 'rgba(0,86,105,0.06)' }}>
            {['Lead', 'Step', 'Subject', 'Due', 'Status', 'Why', ''].map((h) => <th key={h} style={{ padding: '8px 10px' }}>{h}</th>)}</tr></thead>
          <tbody>{d.rows.map((r) => {
            const st = rowStatus(r.status)
            const first = !leadsSeen.has(r.lead_id)
            leadsSeen.add(r.lead_id)
            return (
              <tr key={r.touch_id} style={{ borderTop: '1px solid rgba(0,86,105,0.08)' }} data-testid="email-row">
                <td style={{ padding: '6px 10px', whiteSpace: 'nowrap' }}>{first ? <><b>{r.lead}</b><div style={muted}>{r.company} · {r.to || 'no address'}</div></> : ''}</td>
                <td style={{ padding: '6px 10px' }}>{r.step}{r.reply ? ' (reply)' : ''}</td>
                <td style={{ padding: '6px 10px', maxWidth: 260 }}>{r.subject}</td>
                <td style={{ padding: '6px 10px', whiteSpace: 'nowrap' }}>{r.due || (r.sent_at ? r.sent_at.slice(0, 10) : '')}</td>
                <td style={{ padding: '6px 10px' }}><Pill color={st.color}>{st.label}</Pill></td>
                <td style={{ padding: '6px 10px', ...muted }}>{r.reason}</td>
                <td style={{ padding: '6px 10px', whiteSpace: 'nowrap' }}>
                  <button type="button" className="mt-linkish" onClick={() => api(`/mail/preview/${r.touch_id}`).then(setPreview)}>Preview</button>
                  {first && <> · <button type="button" className="mt-linkish" disabled={!testTo || running} onClick={() => testSend(r.lead_id, r.lead).then((v) => v && notify[v.kind === 'warn' ? 'warn' : 'ok'](v.text || v))}
                    title={testTo ? `Send this lead's emails to ${testTo}` : 'No test address on the mailbox'}>Test send</button></>}
                </td>
              </tr>
            )
          })}</tbody>
        </table>
      </div>
      {d.test_addresses?.length > 1 && <div style={muted}>Test sends go to <select value={testTo} onChange={(e) => setTestTo(e.target.value)} aria-label="Test address">
        {d.test_addresses.map((a) => <option key={a}>{a}</option>)}</select></div>}
      {preview && <PreviewBox p={preview} onClose={() => setPreview(null)} />}
    </div>
  )
}

// P7 Part B: the spam test before the campaign's first send. Sending (button and schedule) stays locked until it has a pass.
const TONE = { ok: '#1a9d5c', warn: '#b36b00', bad: METRO.errorText }
function SpamTest({ id, active, onChanged }) {
  const [d, setD] = useState(null)
  const [pick, setPick] = useState('')
  const [error, setError] = useState('')
  const load = useCallback(() => api(`/mail/campaigns/${id}/spam-test`).then((j) => { setD(j); setError('') }).catch((e) => setError(e.message)), [id])
  useEffect(() => { if (!active) return undefined; load(); const t = setInterval(load, 4000); return () => clearInterval(t) }, [load, active])
  if (!d) return <div style={card}><Err error={error} />Loading the spam test ...</div>
  const t = d.test
  const b = spamBadge(t, d.gate)
  const e1 = d.e1s.find((x) => String(x.touch_id) === String(pick)) || d.e1s[0]
  const after = () => { load(); onChanged?.() }
  const start = async () => {
    if (!window.confirm(spamConfirmText(e1, d.check_addresses))) return null
    await api(`/mail/campaigns/${id}/spam-test`, { method: 'POST', json: { touch_id: e1?.touch_id, confirm: true } })
    after()
    return 'Test email on its way: open your check inboxes and tell Metro where it landed'
  }
  const landed = (to, folder) => api(`/mail/spam-tests/${t.id}/landed`, { method: 'POST', json: { address: to, folder } }).then(() => { after(); return 'Noted' })
  return (
    <div style={{ ...card, display: 'grid', gap: 8 }} data-testid="spam-test">
      <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
        <b style={{ fontSize: 14, color: METRO.teal }}>Spam test</b>
        <span data-testid="spam-badge"><Pill color={TONE[b.tone]} solid={b.tone !== 'ok'}>{b.label}</Pill></span>
        <span style={{ ...muted, color: d.gate.ok ? muted.color : TONE.bad }} data-testid="spam-gate">{d.gate.reason}</span>
      </div>
      {d.check_addresses.length === 0 ? <div style={{ fontSize: 12.5, color: TONE.bad }} data-testid="spam-no-check">No check address yet: add yours in
        Settings &gt; Mailboxes (one Gmail and one Outlook suggested).</div> : (
        <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
          <span style={muted}>Test with the E1 of</span>
          <select style={{ ...input, width: 'auto' }} value={e1?.touch_id || ''} onChange={(e) => setPick(e.target.value)} aria-label="E1 for the spam test" data-testid="spam-e1">
            {d.e1s.map((x) => <option key={x.touch_id} value={x.touch_id}>{x.lead} · {x.company} · {x.subject}</option>)}</select>
          <Btn small kind="secondary" disabled={!e1 || t?.verdict === 'sending'} onClick={start} data-testid="spam-start">
            {t ? 'Send a new test email' : 'Send the test email'}</Btn>
          <span style={muted}>to {d.check_addresses.join(', ')}</span>
        </div>)}
      {t && <div style={{ display: 'grid', gap: 6 }} data-testid="spam-result">
        <div style={muted}>Test {t.created_at?.slice(0, 16).replace('T', ' ')} UTC · "{t.subject}"{t.valid_until ? ` · valid until ${t.valid_until.slice(0, 16).replace('T', ' ')} UTC` : ''}</div>
        {t.addresses.map((r) => (
          <div key={r.to} style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap', fontSize: 12.5 }} data-testid="spam-address">
            <b>{r.to}</b>
            {r.error ? <span style={{ color: TONE.bad }}>not sent: {r.error}</span> : <>
              <span style={muted}>{r.folder_text ? `${r.folder_text}${r.how === 'imap' ? ' (read from the check mailbox)' : ''}` : 'where did it land?'}</span>
              {landedChoices(r, d.not_arrived_minutes).map((c) => <Btn key={c.folder} small kind={c.current ? 'primary' : 'ghost'} disabled={c.disabled} title={c.title}
                onClick={() => landed(r.to, c.folder)} data-testid={`spam-landed-${c.folder}`}>{c.label}</Btn>)}
              {r.auth && <span style={muted} data-testid="spam-auth">{authLine(r.auth)}</span>}
              {r.note && <span style={muted}>{r.note}</span>}</>}
          </div>))}
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          {d.readable.length > 0 && <Btn small kind="ghost" onClick={() => api(`/mail/spam-tests/${t.id}/read`, { method: 'POST' }).then(() => { after(); return 'Check mailbox read' })}
            data-testid="spam-read">Read the check mailbox ({d.readable.join(', ')})</Btn>}
          {t.verdict === 'warning' && !t.confirmed_at && <Btn small onClick={() => api(`/mail/spam-tests/${t.id}/confirm`, { method: 'POST' }).then(() => { after(); return 'Confirmed: sending is open for 7 days' })}
            data-testid="spam-confirm">Promotions is fine: confirm and allow sending</Btn>}
        </div>
        {t.reason && <div style={{ fontSize: 12.5, color: t.verdict === 'refuse' ? TONE.bad : 'rgba(0,12,14,0.75)' }} data-testid="spam-reason">{t.reason}</div>}
        <div style={{ display: 'grid', gap: 2 }} data-testid="spam-checks">
          {t.checks.map((c) => <div key={c.key} style={{ fontSize: 12, color: c.level === 'ok' ? 'rgba(0,12,14,0.7)' : TONE.warn }}>{c.level === 'ok' ? '✓ ' : '! '}{c.text}</div>)}
        </div>
      </div>}
    </div>
  )
}

export function EmailText({ segments }) {
  return (
    <div style={{ whiteSpace: 'pre-wrap', fontSize: 13.5, lineHeight: 1.5 }} data-testid="email-as-sent">
      {segmentsToParts(segments).map((p) => (p.link ? <a key={p.key} href={p.href} target="_blank" rel="noreferrer" style={{ textDecoration: 'underline', color: '#1a5fb4' }}>{p.link}</a>
        : <span key={p.key}>{p.text}</span>))}
    </div>
  )
}

function PreviewBox({ p, onClose }) {
  return (
    <div style={{ ...card, display: 'grid', gap: 6 }} data-testid="email-preview">
      <div style={{ display: 'flex', alignItems: 'baseline', gap: 10 }}>
        <b>Preview</b><span style={muted}>To {p.to} · {p.status}{p.reason ? ` (${p.reason})` : ''}</span>
        <button type="button" className="mt-linkish" style={{ marginLeft: 'auto' }} onClick={onClose}>Close</button>
      </div>
      <div style={{ fontSize: 13 }}><b>Subject:</b> {p.subject}</div>
      {p.in_reply_to && <div style={muted}>A reply in the thread (In-Reply-To {p.in_reply_to})</div>}
      <EmailText segments={p.segments} />
      <div style={muted}>Sent as plain text plus a minimal HTML copy (no images, no tracking). In the plain text the link shows as the address in brackets.</div>
    </div>
  )
}

// Settings > Mailboxes (several allowed). The password field writes to .env; it is never shown again.
export function MailboxSettings() {
  const [d, setD] = useState(null)
  const [error, setError] = useState('')
  const [form, setForm] = useState({ address: '', smtp_host: '', imap_host: '', role: 'messenger' })
  const [checks, setChecks] = useState(null)
  useEffect(() => { api('/mail/spam-check-addresses').then((j) => setChecks(j.addresses.join(', '))).catch(() => {}) }, [])
  const load = useCallback(() => api('/mail/state').then((j) => { setD(j); setError('') }).catch((e) => setError(e.message)), [])
  useEffect(() => { load() }, [load])
  const testMode = async (on) => {
    if (!on && !window.confirm('Turn TEST MODE OFF? Emails will then go to the real people (still only with Send and a confirm, or a schedule you set).')) return null
    await api('/mail/test-mode', { method: 'POST', json: { on, confirm: !on } })
    load()
    return on ? 'TEST MODE is ON' : { kind: 'warn', text: 'TEST MODE is OFF: emails go to real people' }
  }
  const add = async () => {
    await api('/mail/mailboxes', { method: 'POST', json: { ...form, smtp_port: 465, imap_port: 993 } })
    setForm({ address: '', smtp_host: '', imap_host: '', role: 'messenger' })
    load()
    return 'Mailbox added: now its password, test addresses and Test connection'
  }
  return (
    <div style={card} data-testid="mailbox-settings">
      <h3 style={{ margin: '0 0 4px', fontSize: 15, color: METRO.teal }}>Mailboxes (Email Wizard)</h3>
      <Err error={error} />
      {d && <div style={{ display: 'flex', gap: 10, alignItems: 'center', margin: '6px 0 10px' }}>
        <Pill color={d.test_mode ? '#b36b00' : '#F2711C'} solid>{d.test_mode ? 'TEST MODE ON' : 'TEST MODE OFF'}</Pill>
        <span style={muted}>{d.test_mode ? 'Only the test addresses below can receive email.' : 'Email goes to the real people (after Send and a confirm, or a schedule).'}</span>
        <Btn small kind="ghost" onClick={() => testMode(!d.test_mode)} data-testid="test-mode-toggle">{d.test_mode ? 'Turn test mode off' : 'Turn test mode on'}</Btn>
      </div>}
      {d && !d.journal.ok && <div style={{ color: METRO.errorText, fontSize: 12.5, marginBottom: 8 }} data-testid="journal-bad">{d.journal.reason}</div>}
      <div style={{ display: 'flex', gap: 8, alignItems: 'end', flexWrap: 'wrap', margin: '0 0 10px' }} data-testid="spam-check-settings">
        <label style={{ fontSize: 11, color: 'rgba(0,12,14,0.6)', display: 'grid', gap: 2 }}>Spam test: your check addresses (one Gmail and one Outlook suggested)
          <input style={{ ...input, width: 420 }} value={checks ?? ''} onChange={(e) => setChecks(e.target.value)} aria-label="Spam test check addresses"
            placeholder="you@gmail.com, you@outlook.com" /></label>
        <Btn small kind="secondary" disabled={checks === null} onClick={() => api('/mail/spam-check-addresses', { method: 'PUT', json: { addresses: checks } })
          .then((j) => { setChecks(j.addresses.join(', ')); return 'Check addresses saved' })}>Save</Btn>
        <span style={muted}>To let Metro read where it landed, add the inbox below as a mailbox with role "Check".</span>
      </div>
      {(d?.mailboxes || []).map((m) => <MailboxRow key={m.id} m={m} onChanged={load} />)}
      <div style={{ display: 'flex', gap: 6, marginTop: 10, flexWrap: 'wrap' }}>
        <input style={{ ...input, width: 220 }} placeholder="address (artem@itforce.ua)" value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} aria-label="New mailbox address" />
        <input style={{ ...input, width: 180 }} placeholder="SMTP host" value={form.smtp_host} onChange={(e) => setForm({ ...form, smtp_host: e.target.value })} aria-label="SMTP host" />
        <input style={{ ...input, width: 180 }} placeholder="IMAP host" value={form.imap_host} onChange={(e) => setForm({ ...form, imap_host: e.target.value })} aria-label="IMAP host" />
        <select style={{ ...input, width: 'auto' }} value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })} aria-label="New mailbox role">
          <option value="messenger">Sending mailbox</option><option value="check">Check mailbox (spam test, read only)</option></select>
        <Btn small kind="secondary" onClick={add} disabled={!form.address}>Add mailbox</Btn>
      </div>
    </div>
  )
}

function MailboxRow({ m, onChanged }) {
  const [pw, setPw] = useState('')
  const [tc, setTc] = useState(null)
  const patch = (body) => api(`/mail/mailboxes/${m.id}`, { method: 'PATCH', json: body }).then(onChanged)
  const field = (k, label, w = 160, type = 'text') => (
    <label style={{ fontSize: 11, color: 'rgba(0,12,14,0.6)', display: 'grid', gap: 2 }}>{label}
      <input style={{ ...input, width: w, padding: '4px 7px' }} type={type} defaultValue={Array.isArray(m[k]) ? m[k].join(', ') : (m[k] ?? '')} aria-label={label}
        onBlur={(e) => { const v = e.target.value; const old = Array.isArray(m[k]) ? m[k].join(', ') : String(m[k] ?? ''); if (v !== old) patch({ [k]: type === 'number' ? (v === '' ? null : Number(v)) : v }) }} />
    </label>)
  return (
    <div style={{ borderTop: '1px solid rgba(0,86,105,0.1)', padding: '10px 0', display: 'grid', gap: 8 }} data-testid="mailbox-row">
      <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}><b>{m.address}</b>
        <Pill color={m.has_password ? '#1a9d5c' : '#F2711C'}>{m.has_password ? 'password saved' : 'no password'}</Pill>
        {m.role === 'check' ? <span data-testid="mailbox-check-role"><Pill color={METRO.teal}>check mailbox: read by the spam test, never sends</Pill></span>
          : <span style={muted}>{capLine(m.cap_today)}</span>}
        {m.last_sweep && <span style={muted}>· inbox checked {m.last_sweep.slice(0, 16).replace('T', ' ')} UTC</span>}</div>
      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
        {field('from_name', 'From name', 140)}{field('username', 'User (if not the address)', 180)}
        {field('smtp_host', 'SMTP host')}{field('smtp_port', 'SMTP port', 70, 'number')}
        <label style={{ fontSize: 11, color: 'rgba(0,12,14,0.6)', display: 'grid', gap: 2 }}>SMTP security
          <select style={{ ...input, width: 100, padding: '4px 7px' }} value={m.smtp_security || 'ssl'} onChange={(e) => patch({ smtp_security: e.target.value })}>
            <option value="ssl">SSL</option><option value="starttls">STARTTLS</option></select></label>
        {field('imap_host', 'IMAP host')}{field('imap_port', 'IMAP port', 70, 'number')}
        <label style={{ fontSize: 11, color: 'rgba(0,12,14,0.6)', display: 'grid', gap: 2 }}>IMAP security
          <select style={{ ...input, width: 100, padding: '4px 7px' }} value={m.imap_security || 'ssl'} onChange={(e) => patch({ imap_security: e.target.value })}>
            <option value="ssl">SSL</option><option value="starttls">STARTTLS</option></select></label>
        {field('daily_cap', 'Daily cap (empty = warm-up)', 90, 'number')}
        {field('test_addresses', 'Test addresses (comma separated)', 300)}
      </div>
      <label style={{ fontSize: 11, color: 'rgba(0,12,14,0.6)', display: 'grid', gap: 2 }}>Signature (replaces the one-line sign-off)
        <textarea style={{ ...input, minHeight: 54 }} defaultValue={m.signature || ''} onBlur={(e) => { if (e.target.value !== (m.signature || '')) patch({ signature: e.target.value }) }} aria-label="Signature" /></label>
      <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
        <input style={{ ...input, width: 200 }} type="password" autoComplete="new-password" placeholder={m.has_password ? 'new password (saved one kept)' : 'password'}
          value={pw} onChange={(e) => setPw(e.target.value)} aria-label="Mailbox password" />
        <Btn small kind="secondary" disabled={!pw} onClick={() => api(`/mail/mailboxes/${m.id}/password`, { method: 'POST', json: { password: pw } })
          .then(() => { setPw(''); onChanged(); return 'Password saved to .env (it is not shown again)' })}>Save password</Btn>
        <Btn small kind="ghost" onClick={() => api(`/mail/mailboxes/${m.id}/test`, { method: 'POST' }).then((r) => { setTc(r); return r.smtp === 'ok' && r.imap === 'ok' ? 'SMTP and IMAP login work (nothing was sent)' : { kind: 'warn', text: `SMTP: ${r.smtp} · IMAP: ${r.imap}` } })}
          data-testid="test-connection">Test connection</Btn>
        {tc && <span style={muted}>SMTP {tc.smtp} · IMAP {tc.imap}{tc.sent_folder ? ` · Sent folder: ${tc.sent_folder}` : ''}</span>}
        <Btn small kind="ghost" onClick={() => patch({ active: !m.active })}>{m.active ? 'Switch off' : 'Switch on'}</Btn>
      </div>
    </div>
  )
}

