// P6 Part E: the reminders while Metro is open (DevScout dueModal.js, desktopNotify.js, replyWatcher.js, re-skinned).
//   * useCrmWatch: reads GET /metro/crm/due (on open, every 30 minutes, and when asked) and polls GET /metro/crm/replies/new every
//     2 minutes (the backend's inbox sweep runs every 15); a new real reply makes ONE desktop alert and lights the CRM tab's dot.
//   * DueModal: the "due today" pop-up: what needs Oleh today, each line opening its tab; "Remind me later" (2 hours) and
//     "Dismiss for today" (until tomorrow), kept in this browser only.
import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../api.js'
import { METRO } from '../theme.js'
import { Btn } from './ui.jsx'
import { CHECK_EVERY_MS, afterDismissToday, afterRemindLater, dueLines, replyAlert, shouldShowDue } from '../lib/crm.js'
import { desktopNotify } from '../lib/desktopNotify.js'

const DUE_KEY = 'falconscout.metro.dueState'
const REPLY_KEY = 'falconscout.metro.lastReplyId'
const REPLY_EVERY_MS = 2 * 60_000
const store = typeof window !== 'undefined' ? window.localStorage : null
const readJson = (k, d) => { try { return JSON.parse(store?.getItem(k) || '') || d } catch { return d } }
const writeJson = (k, v) => { try { store?.setItem(k, JSON.stringify(v)) } catch { /* not remembered */ } }

export function useCrmWatch() {
  const [due, setDue] = useState(null)
  const refresh = useCallback(() => api('/crm/due', { quiet: true }).then(setDue).catch(() => {}), [])
  useEffect(() => {
    refresh()
    const t = setInterval(refresh, CHECK_EVERY_MS)
    let alive = true
    const poll = async () => {
      try {
        const last = Number(store?.getItem(REPLY_KEY)) || 0
        const r = await api(`/crm/replies/new?after=${last}`, { quiet: true })
        if (!alive) return
        // the first look only remembers where the replies are (no alert for old ones)
        if (last && r.replies?.length) {
          const a = replyAlert(r.replies)
          desktopNotify(a.title, a.body, { tag: 'metro-reply' })
          refresh()
        }
        if (r.last_id) store?.setItem(REPLY_KEY, String(r.last_id))
      } catch { /* the backend is down: try again later */ }
    }
    poll()
    const p = setInterval(poll, REPLY_EVERY_MS)
    return () => { alive = false; clearInterval(t); clearInterval(p) }
  }, [refresh])
  return { due, refresh }
}

export default function DueModal({ due, onOpenTab, onOpenCard }) {
  const [state, setState] = useState(() => readJson(DUE_KEY, {}))
  const [now, setNow] = useState(() => Date.now())
  const ref = useRef(null)
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 60_000); return () => clearInterval(t) }, [])
  const show = shouldShowDue({ due, today: due?.today, now, state })
  useEffect(() => { if (show) ref.current?.focus() }, [show])
  if (!show) return null
  const keep = (s) => { setState(s); writeJson(DUE_KEY, s) }
  const lines = dueLines(due)
  return (
    <div role="dialog" aria-modal="true" aria-label="Due today" data-testid="due-modal"
      style={{ position: 'fixed', right: 24, bottom: 24, zIndex: 60, width: 400, maxWidth: 'calc(100vw - 32px)', background: '#fff', borderRadius: 12,
        border: `2px solid ${METRO.cyan}`, boxShadow: '0 10px 30px rgba(0,12,14,0.25)', padding: '14px 16px', fontFamily: METRO.font, color: METRO.ink }}>
      <div tabIndex={-1} ref={ref} style={{ fontSize: 15, fontWeight: 800, color: METRO.teal, outline: 'none' }}>Due today</div>
      <ul style={{ margin: '8px 0', paddingLeft: 18, fontSize: 13 }}>
        {lines.map((l) => (
          <li key={l.key} style={{ margin: '3px 0' }}>
            <button type="button" className="mt-linkish" style={{ fontSize: 13, textAlign: 'left' }} data-testid={`due-${l.key}`} onClick={() => onOpenTab?.(l.tab)}>{l.text}</button>
          </li>
        ))}
      </ul>
      {(due.next_steps || []).slice(0, 5).map((x) => (
        <button key={x.card_id} type="button" className="mt-linkish" data-testid="due-card" onClick={() => onOpenCard?.(x.card_id)}
          style={{ display: 'block', textAlign: 'left', fontSize: 12, color: x.overdue ? METRO.errorText : 'rgba(0,12,14,0.75)' }}>
          {x.person || '(no name)'}, {x.company || 'no company'}: {x.next_step || 'next step'} ({x.overdue ? `overdue since ${x.next_due}` : 'today'})
        </button>
      ))}
      <div style={{ display: 'flex', gap: 6, marginTop: 10, justifyContent: 'flex-end' }}>
        <Btn small kind="ghost" data-testid="due-later" onClick={() => keep(afterRemindLater(state, Date.now()))}>Remind me later</Btn>
        <Btn small kind="secondary" data-testid="due-dismiss" onClick={() => keep(afterDismissToday(state, due.today))}>Dismiss for today</Btn>
      </div>
    </div>
  )
}
