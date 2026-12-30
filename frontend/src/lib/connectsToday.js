// "Connects today: X / 200" (Task 22.3) as ONE value for every place that shows it (Task 25.7: the header chip and the letter
// panel each read /connects/today on their own clock, so after a send they disagreed for up to a minute). No React.
export function createConnectsToday({ fetch = (...a) => globalThis.fetch(...a) } = {}) {
  const subs = new Set()
  let value = null
  let flight = null
  let again = false
  const load = () => {
    // a load asked for while one is running may be the one that must see the new proposal: run once more after it
    if (flight) { again = true; return flight }
    flight = (async () => {
      do {
        again = false
        try {
          const r = await fetch('/connects/today')
          if (r.ok) { value = await r.json(); subs.forEach((f) => f()) }
        } catch { /* keep the last value */ }
      } while (again)
    })().finally(() => { flight = null })
    return flight
  }
  return { get: () => value, load, subscribe(f) { subs.add(f); return () => subs.delete(f) } }
}
export const connectsToday = createConnectsToday()
