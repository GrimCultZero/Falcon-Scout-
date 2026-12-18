// P11 Part A (Oleh, 18 Dec 2026): a reply or a contact done BY HAND, and "Exclude from sending", on the lead panel and the Review
// chains card. "They replied" / "I answered by hand" stop every channel of the company at once, make the CRM card with the text and
// show "Replied (by hand)" in Leads; Undo until something new is sent. "Exclude from sending" (a reason is required) keeps this
// person out of every channel in every campaign until "Include again". The backend does it all (api/metro/handmark.py).
import { useState } from 'react'
import { api } from '../api.js'
import { Btn, input } from './ui.jsx'
import { CHANNELS, EXCLUDE_REASONS, excludeBody, excludeNotice, excludedLine, handLine, markBody, markNotice, todayIso } from '../lib/p11.js'

const muted = { fontSize: 11.5, color: 'rgba(0,12,14,0.6)' }
const box = { marginTop: 8, padding: '8px 10px', border: '1px solid rgba(0,86,105,0.18)', borderRadius: 10, background: 'rgba(234,246,249,0.6)', fontSize: 12.5 }
const label = { display: 'inline-flex', alignItems: 'center', gap: 4, marginRight: 10 }
// keys typed into the form never reach the Review chains card's own keys (A approve, E edit, R rewrite)
const stopKeys = (e) => e.stopPropagation()

export default function HandMark({ leadId, hand, onChanged, compact = false }) {
  const [form, setForm] = useState(null)        // { kind, channel, at, text } | { exclude: true, reason, note }
  const h = hand?.hand
  const ex = hand?.excluded
  const done = async (r, text) => { setForm(null); await onChanged?.(r); return text }

  const save = async () => {
    const body = markBody(form)
    if (!body) return { kind: 'warn', text: 'Pick the channel and a date that is not in the future' }
    const r = await api(`/leads/${leadId}/hand`, { method: 'POST', json: body })
    return done(r, markNotice(r))
  }
  const undo = async () => { const r = await api(`/leads/${leadId}/hand/undo`, { method: 'POST' }); return done(r, 'Undone: everything is back as it was') }
  const exclude = async () => {
    const body = excludeBody(form)
    if (!body) return { kind: 'warn', text: 'Pick a reason first' }
    const r = await api(`/leads/${leadId}/exclude`, { method: 'POST', json: body })
    return done(r, excludeNotice(r))
  }
  const include = async () => { const r = await api(`/leads/${leadId}/include`, { method: 'POST' }); return done(r, 'Included again: this person can be written to') }

  return (
    <div style={box} data-testid="hand-mark" onKeyDown={stopKeys}>
      {h && (
        <div data-testid="hand-line">
          <b>{handLine(h)}</b>{h.text ? <span style={muted}> · {String(h.text).slice(0, compact ? 90 : 300)}</span> : null}
          <div style={{ marginTop: 4, display: 'flex', gap: 6, alignItems: 'center' }}>
            {h.can_undo ? <Btn small kind="ghost" onClick={undo} data-testid="hand-undo" title="Put back every message it stopped and the CRM card as it was">Undo</Btn>
              : <span style={muted}>Undo is gone: {h.why_not}</span>}
          </div>
        </div>
      )}
      {ex && (
        <div data-testid="excluded-line" style={{ marginTop: h ? 6 : 0 }}>
          <b>{excludedLine(ex)}</b>
          <span style={{ marginLeft: 8 }}><Btn small kind="ghost" onClick={include} data-testid="include-again">Include again</Btn></span>
        </div>
      )}
      {!form && (
        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginTop: h || ex ? 6 : 0, alignItems: 'center' }}>
          {!h && <>
            <Btn small kind="secondary" onClick={() => setForm({ kind: 'replied', channel: 'linkedin', at: todayIso(), text: '' })} data-testid="hand-replied"
              title="They wrote to us (on LinkedIn or by email) and Metro did not see it: stop every channel for the company and make the CRM card">They replied</Btn>
            <Btn small kind="ghost" onClick={() => setForm({ kind: 'answered', channel: 'linkedin', at: todayIso(), text: '' })} data-testid="hand-answered"
              title="You wrote to them yourself: stop every channel for the company and make the CRM card">I answered by hand</Btn>
          </>}
          {!ex && <Btn small kind="ghost" onClick={() => setForm({ exclude: true, reason: '', note: '' })} data-testid="exclude"
            title="Never write to this person, on any channel, in any campaign, until Include again">Exclude from sending</Btn>}
        </div>
      )}
      {form && !form.exclude && (
        <div data-testid="hand-form" style={{ marginTop: 6 }}>
          <div style={{ fontWeight: 700, marginBottom: 4 }}>{form.kind === 'answered' ? 'I answered by hand' : 'They replied'}</div>
          {CHANNELS.map(([k, l]) => (
            <label key={k} style={label}><input type="radio" name={`hand-ch-${leadId}`} checked={form.channel === k} onChange={() => setForm({ ...form, channel: k })} /> {l}</label>
          ))}
          <label style={label}>date <input type="date" value={form.at} max={todayIso()} onChange={(e) => setForm({ ...form, at: e.target.value })} style={{ ...input, width: 150 }} data-testid="hand-date" /></label>
          <textarea value={form.text} onChange={(e) => setForm({ ...form, text: e.target.value })} rows={compact ? 2 : 3} data-testid="hand-text"
            placeholder={form.kind === 'answered' ? 'What you wrote (optional)' : 'Paste what they wrote (optional)'} style={{ ...input, width: '100%', marginTop: 6, resize: 'vertical' }} />
          <div style={{ marginTop: 6, display: 'flex', gap: 6, alignItems: 'center' }}>
            <Btn small onClick={save} data-testid="hand-save">Save: stop every channel</Btn>
            <Btn small kind="ghost" onClick={() => setForm(null)}>Cancel</Btn>
            <span style={muted}>Stops the whole company at once; Undo until something new is sent.</span>
          </div>
        </div>
      )}
      {form?.exclude && (
        <div data-testid="exclude-form" style={{ marginTop: 6 }}>
          <div style={{ fontWeight: 700, marginBottom: 4 }}>Exclude from sending</div>
          <label style={label}>reason <select value={form.reason} onChange={(e) => setForm({ ...form, reason: e.target.value })} style={{ ...input, width: 150 }} data-testid="exclude-reason">
            <option value="">choose ...</option>
            {EXCLUDE_REASONS.map((r) => <option key={r} value={r}>{r}</option>)}
          </select></label>
          <input value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} placeholder="a note (optional)" style={{ ...input, width: 260 }} data-testid="exclude-note" />
          <div style={{ marginTop: 6, display: 'flex', gap: 6, alignItems: 'center' }}>
            <Btn small onClick={exclude} disabled={!form.reason} data-testid="exclude-save">Exclude</Btn>
            <Btn small kind="ghost" onClick={() => setForm(null)}>Cancel</Btn>
            <span style={muted}>Never written to on any channel, in any campaign, until Include again.</span>
          </div>
        </div>
      )}
    </div>
  )
}
