// P4a, Metro Settings: where email addresses come from without moving files by hand.
//   * "Linked Helper connection" (Part B, METRO_PLAN 20): the webhook URL to paste into Linked Helper's "Send person to webhook"
//     action (the secret in it is made by the app and kept in .env), Copy, the last call, calls today, and Test (posts a fake person
//     to Metro's own URL the way Linked Helper would; nothing is stored but the call count).
//   * "Hunter" (Part A): whether the key is there and the credits left this month. The key itself is never shown.
import { useEffect, useState } from 'react'
import { api } from '../api.js'
import { METRO } from '../theme.js'
import { Btn, Err, card, input } from './ui.jsx'

const when = (iso) => (iso ? new Date(/Z$/.test(iso) ? iso : `${iso}Z`).toLocaleString() : 'never')
const masked = (url) => String(url || '').replace(/(lh-webhook\/)(.{4}).+$/, (_m, a, b) => `${a}${b}${'•'.repeat(12)}`)

export function LinkedHelperConnection() {
  const [info, setInfo] = useState(null)
  const [show, setShow] = useState(false)
  const [error, setError] = useState('')
  const load = () => api('/lh-connection').then((j) => { setInfo(j); setError('') }).catch((e) => setError(e.message))
  useEffect(() => { load() }, [])
  const copy = async () => {
    try { await navigator.clipboard.writeText(info.url) } catch {
      const t = document.createElement('textarea'); t.value = info.url; document.body.appendChild(t); t.select(); document.execCommand('copy'); t.remove()
    }
    return 'The webhook URL is copied. Paste it into "Send person to webhook" in Linked Helper.'
  }
  const test = async () => {
    const r = await api('/lh-connection/test', { method: 'POST' })
    if (r.info) setInfo(r.info)
    return r.ok ? 'Test call received: the webhook answers (nothing was stored).' : { kind: 'warn', text: `The test call failed: ${r.error || 'no answer'}` }
  }
  return (
    <div style={card} data-testid="lh-connection">
      <h3 style={{ margin: '0 0 4px', fontSize: 15, color: METRO.teal }}>Linked Helper connection</h3>
      <p style={{ margin: '0 0 10px', fontSize: 12, color: 'rgba(0,12,14,0.62)' }}>
        Linked Helper sends each person to Metro by itself with its "Send person to webhook" action: emails (with their type), and
        acceptances (1st-degree connections). Paste this URL into that action. A person already in a campaign is updated; anyone else waits
        under Import ("people from Linked Helper not in any campaign"). The CSV import still works as before.
      </p>
      <Err error={error} />
      {info && (
        <>
          <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
            <input readOnly style={{ ...input, fontFamily: 'Consolas, monospace', fontSize: 12 }} value={show ? info.url : masked(info.url)} aria-label="Webhook URL" data-testid="lh-url" />
            <Btn small kind="ghost" onClick={() => setShow((x) => !x)} data-testid="lh-url-show" title="The URL carries a secret: anyone who has it can post people into Metro">{show ? 'Hide' : 'Show'}</Btn>
            <Btn small onClick={copy} data-testid="lh-url-copy">Copy</Btn>
            <Btn small kind="secondary" onClick={test} data-testid="lh-test" title="Posts a fake person to this URL over HTTP, the way Linked Helper would. Nothing is stored but the call count.">Test</Btn>
          </div>
          <div style={{ fontSize: 12.5, display: 'flex', gap: 18, flexWrap: 'wrap', marginTop: 10 }} data-testid="lh-stats">
            <span>Last call: <b>{when(info.last_at)}</b></span>
            <span>Calls today: <b>{info.calls_today}</b></span>
            <span>All calls: <b>{info.calls_total}</b></span>
            {info.test_at && <span>Last test: <b>{when(info.test_at)}</b></span>}
            {info.pending > 0 && <span>Waiting under Import: <b>{info.pending}</b></span>}
          </div>
          {info.last && <div style={{ fontSize: 11.5, color: 'rgba(0,12,14,0.6)', marginTop: 4 }}>Last: {info.last}</div>}
          <div style={{ fontSize: 11.5, color: 'rgba(0,12,14,0.55)', marginTop: 6 }}>
            The first {25} bodies Linked Helper sends are kept in <code>{info.samples_file}</code> ({info.samples_kept} so far; lead data, never committed) so the
            field names can be checked. The secret lives in <code>.env</code> as <code>{info.env_key}</code>.
          </div>
        </>
      )}
    </div>
  )
}

export function HunterStatus() {
  const [h, setH] = useState(null)
  useEffect(() => { api('/hunter/account').then(setH).catch(() => setH(null)) }, [])
  if (!h) return null
  const acc = h.account || {}
  return (
    <div style={card} data-testid="hunter-status">
      <h3 style={{ margin: '0 0 4px', fontSize: 15, color: METRO.teal }}>Hunter (work emails)</h3>
      <div style={{ fontSize: 13 }}>
        {!h.key ? <>No API key. Add <code>HUNTER_API_KEY=...</code> to <code>.env</code> and restart Falcon Scout; until then "Find work emails (Hunter)" stays off and nothing breaks.</>
          : acc.ok ? <><b>{acc.credits_left}</b> credits left this month{acc.credits_available != null ? ` (of ${acc.credits_available})` : ''}{acc.reset_date ? `; they reset on ${acc.reset_date}` : ''}{acc.plan ? ` · plan: ${acc.plan}` : ''}.</>
            : <>The key is there, but Hunter's account could not be read: {acc.error}</>}
      </div>
      <div style={{ fontSize: 11.5, color: 'rgba(0,12,14,0.55)', marginTop: 4 }}>
        Used only by the "Find work emails (Hunter)" button on the Leads page: shortlisted companies with no work email, one person per company, one credit per email found.
      </div>
    </div>
  )
}
