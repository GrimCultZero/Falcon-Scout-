// The owner's own Analyse / Generate goes first (Task 25.3): the catch-up scan waits before starting its NEXT job while
// one of his calls is running. Nothing is cancelled: a scan job already in flight finishes. No React.
//
// Two tabs can be open at once, so running work is also written to localStorage (one key per piece of work). A tab closed
// mid-call leaves its key behind: a key older than STALE_MS is ignored and removed.
export const KEY_PREFIX = 'falconOwnerWork:'
export const STALE_MS = 5 * 60000

export function createOwnerWork({ storage = null, now = () => Date.now() } = {}) {
  let seq = 0
  const mine = new Map()                                     // id -> what ('Generate', 'Analyse')
  const others = () => {
    const out = []
    if (!storage) return out
    try {
      for (let i = storage.length - 1; i >= 0; i--) {
        const k = storage.key(i)
        if (!k || !k.startsWith(KEY_PREFIX) || mine.has(k)) continue
        const v = JSON.parse(storage.getItem(k) || 'null')
        if (!v || now() - Number(v.at) > STALE_MS) storage.removeItem(k)
        else out.push(v.what)
      }
    } catch { /* storage off: this tab's own work still counts */ }
    return out
  }
  return {
    /** Mark one piece of work as running; returns the function that ends it (safe to call twice). */
    begin(what = 'work') {
      const id = `${KEY_PREFIX}${now()}-${++seq}-${Math.random().toString(36).slice(2, 7)}`
      mine.set(id, what)
      try { if (storage) storage.setItem(id, JSON.stringify({ what, at: now() })) } catch { /* quota */ }
      return () => { mine.delete(id); try { if (storage) storage.removeItem(id) } catch { /* same */ } }
    },
    /** Run `fn` as the owner's work. */
    async run(what, fn) { const end = this.begin(what); try { return await fn() } finally { end() } },
    active: () => [...mine.values(), ...others()],
    /** Resolves once none of the owner's work runs, or shouldStop() says the wait is pointless. onWait(what) is told once. */
    async waitIdle({ shouldStop = () => false, onWait = () => {}, pollMs = 400, sleep = (ms) => new Promise(r => setTimeout(r, ms)) } = {}) {
      let told = false
      for (let a = this.active(); a.length && !shouldStop(); a = this.active()) {
        if (!told) { told = true; onWait(a[0]) }
        await sleep(pollMs)
      }
      return told
    },
  }
}

export const ownerWork = createOwnerWork({ storage: typeof localStorage !== 'undefined' ? localStorage : null })
