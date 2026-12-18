// Metro P9 Part A (Oleh, 16 Dec): "Rewrite chain" on the Review chains card, so the lead he is looking at can be written again
// without Lead details > Chain tab > the bottom of the panel. The same action as the panel's button (POST /leads/{id}/chain: one
// call through /claude, a hand-picked case kept); its progress shows on the card and the new chain replaces the old one in place.
// Pure helpers, tested in Node (tests/metro/p9-ui.test.js).

// The button (and the R key) shows only where the panel's Rewrite would write: the lead gets chains (not held, not stopped),
// and its chain is not approved and not going out.
export function canRewrite(lead, chain) {
  if (!lead || lead.account_role === 'held' || lead.status !== 'new') return false
  const st = chain?.status?.state
  return st !== 'approved' && st !== 'sending' && st !== 'stopped' && st !== 'replied' && st !== 'excluded'   // P11: stopped by hand
}

// A chain Oleh edited by hand is replaced by a rewrite: the card asks first (the panel's Rewrite says the same in its title).
export function rewriteLosesEdits(chain) {
  return !!(chain?.touches || []).some((t) => t.edited && t.status === 'draft')
}

// The card shows the rewrite only on the lead it was started for (Oleh may move to the next lead while it runs).
export function rewritingHere(pending, sel) {
  return !!pending && pending.leadId === sel
}

// What the card says while the rewrite runs, read from GET /metro/progress (the run the click started, by its id).
//   { running: true, text } while it goes; { running: false, text, failed } once the run finished (or vanished).
export function rewriteState(runs, pending, nowS) {
  if (!pending) return null
  const run = (runs || []).find((r) => r.id === pending.rid)
  if (!run) {
    // the backend has not listed it yet (a moment after the click), or it is gone after a restart
    const waited = nowS != null && pending.at != null ? nowS - pending.at : 0
    return waited > 600 ? { running: false, text: 'The rewrite did not report back (the backend restarted?)', failed: true }
      : { running: true, text: 'Rewriting this chain: one call through /claude ...' }
  }
  if (run.status === 'running') {
    const secs = Math.max(0, Math.round(run.elapsed_s ?? (nowS != null ? nowS - run.started_at : 0)))
    return { running: true, text: `Rewriting this chain: one call through /claude (${secs}s)${run.step ? `, ${run.step}` : ''} ...` }
  }
  return { running: false, text: run.result || (run.status === 'done' ? 'Chain rewritten' : `Rewrite ${run.status}`),
    failed: run.status === 'failed' || Number(run.failed) > 0 }
}
