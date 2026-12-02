// P6 Part D (item 1): "LinkedIn wave done (Linked Helper)" in the lead panel and the Review chains header. The LinkedIn wave of
// an approved chain went out through Linked Helper: mark its messages sent today (POST /metro/mail/leads/{id}/linkedin-done), so
// the email wave after it gets its dates. Asks first.
import { useState } from 'react'
import { api } from '../api.js'
import { METRO } from '../theme.js'
import { Btn } from './ui.jsx'
import { liDone } from '../lib/p6.js'

export default function LinkedInDoneButton({ leadId, chain, onDone }) {
  const [ask, setAsk] = useState(false)
  const [msg, setMsg] = useState('')
  const d = liDone(chain)
  if (!d.show) return msg ? <span style={{ fontSize: 12, color: METRO.teal }} data-testid="li-done-msg">{msg}</span> : null
  const go = async () => {
    try {
      const r = await api(`/mail/leads/${leadId}/linkedin-done`, { method: 'POST' })
      setMsg(`${r.marked} LinkedIn ${r.marked === 1 ? 'message' : 'messages'} marked sent`)
    } catch (e) { setMsg(String(e.message || e)) }
    setAsk(false); onDone?.()
  }
  if (ask) {
    return (
      <span role="dialog" aria-label="LinkedIn wave done" data-testid="li-done-confirm"
        style={{ display: 'inline-flex', gap: 6, alignItems: 'center', flexWrap: 'wrap', fontSize: 12, border: `1px solid ${METRO.error}`, borderRadius: 8,
          padding: '4px 8px', whiteSpace: 'normal', maxWidth: 340, lineHeight: 1.35 }}>
        {d.confirm}
        <Btn small onClick={go} data-testid="li-done-yes">Mark sent</Btn><Btn small kind="ghost" onClick={() => setAsk(false)}>Cancel</Btn>
      </span>
    )
  }
  return (
    <Btn small kind="secondary" onClick={() => setAsk(true)} data-testid="li-done"
      title="The LinkedIn messages of this approved chain went out through Linked Helper: mark them sent today, so the email wave after them gets its dates">{d.label}</Btn>
  )
}
