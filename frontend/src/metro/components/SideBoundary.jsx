// P11 Part B (DevScout items 42a, 42b, 14 Dec 2026): a crash inside one side never blanks the whole page. The side shows a panel
// "<Side> hit an error" with the message, the first stack lines, Reload and Copy details; the other side keeps working (both stay
// mounted). Every page error, rejected promise and React error is sent to POST /metro/client-log (metro-client-errors.local.json,
// last 500, addresses replaced), so the cause can be read afterwards. Pure helpers in lib/clientLog.js.
import { Component } from 'react'
import { sendClientLog } from '../lib/clientLog.js'

export default class SideBoundary extends Component {
  constructor(props) {
    super(props)
    this.state = { error: null, stack: '' }
  }

  static getDerivedStateFromError(error) {
    return { error }
  }

  componentDidCatch(error, info) {
    const stack = String(info?.componentStack || '').trim().split('\n').slice(0, 8).join('\n')
    this.setState({ stack })
    sendClientLog({ kind: 'react', side: this.props.name, message: String(error?.message || error), stack: String(error?.stack || ''), componentStack: stack })
  }

  render() {
    const { error, stack } = this.state
    if (!error) return this.props.children
    const details = `${this.props.name} hit an error: ${error?.message || error}\n\n${String(error?.stack || '').split('\n').slice(0, 6).join('\n')}\n\n${stack}`
    return (
      <div role="alert" data-testid="side-boundary" style={{ padding: 24, fontFamily: 'system-ui, sans-serif', color: '#102a30', maxWidth: 900 }}>
        <h2 style={{ margin: '0 0 8px', fontSize: 20 }}>{this.props.name} hit an error</h2>
        <p style={{ margin: '0 0 12px', fontSize: 14 }}>
          Nothing is lost: your data is on the server, and a send or a LinkedIn run keeps going there and in the extension. The details are saved
          for a later look (metro-client-errors.local.json).
        </p>
        <pre style={{ whiteSpace: 'pre-wrap', fontSize: 12, background: '#eef6f8', padding: 12, borderRadius: 8, maxHeight: 260, overflow: 'auto' }}>{details}</pre>
        <div style={{ display: 'flex', gap: 8, marginTop: 12 }}>
          <button type="button" onClick={() => window.location.reload()}>Reload</button>
          <button type="button" onClick={() => this.setState({ error: null, stack: '' })}>Try again without reloading</button>
          <button type="button" onClick={() => navigator.clipboard?.writeText(details)}>Copy details</button>
        </div>
      </div>
    )
  }
}
