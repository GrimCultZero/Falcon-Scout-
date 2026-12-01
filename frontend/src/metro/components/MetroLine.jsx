// P4c Parts C + D (Oleh, 30 Nov): the five steps of a campaign as stations on a METRO LINE in the campaign's line colour (agency lime,
// niche cyan): passed stations filled, the current one a large ring with the wagon above it, later ones hollow; each station's count
// under its name like a platform sign ("Shortlist · 79"). While a run is going, the segment it travels animates lightly (transform /
// opacity only; still under prefers-reduced-motion). A click opens that step's screen. No red anywhere.
import { lineColor } from './ui.jsx'
import { Wagon } from './Marks.jsx'
import { STEPS, stationState } from '../lib/p4c.js'

export default function MetroLine({ type = 'agency', current, counts = {}, running = new Set(), onPick }) {
  const color = lineColor(type)
  const ci = STEPS.findIndex(([k]) => k === current)
  // the line between station centres: 10% .. 90% of the width (5 equal columns); segment k joins station k-1 and k
  const x = (i) => 10 + i * 20
  return (
    <nav className="mt-line" style={{ '--line': color }} aria-label="Campaign steps" data-testid="metro-line">
      <div className="mt-line-track" />
      {ci > 0 && <div className="mt-line-seg" style={{ left: `${x(0)}%`, width: `${x(ci) - x(0)}%`, background: color }} data-testid="line-passed" />}
      {[1, 2, 3, 4].map((k) => running.has(k) && (
        <div key={k} className="mt-line-seg is-run" style={{ left: `${x(k - 1)}%`, width: '20%', background: color }} data-testid="line-running" data-seg={k} />
      ))}
      {STEPS.map(([k, name], i) => {
        const st = stationState(k, current)
        const n = counts[k]
        return (
          <button key={k} type="button" className={`mt-station is-${st}`} onClick={() => onPick?.(k)} aria-current={st === 'current' ? 'step' : undefined}
            data-testid={`station-${k}`} data-state={st} title={`${i + 1}. ${name}`}>
            {st === 'current' && <span className="mt-station-wagon" aria-hidden="true"><Wagon width={46} /></span>}
            <span className="mt-station-dot" />
            <span className="mt-station-name">Step {i + 1}</span>
            <span className="mt-station-sign" data-testid={`station-count-${k}`}>{name}{n != null ? ` · ${n}` : ''}</span>
          </button>
        )
      })}
    </nav>
  )
}
