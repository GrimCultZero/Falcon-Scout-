import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Falcon Scout pins port 5180 to avoid clashing with other local Vite
// projects (which default to 5173 and roll forward to 5174 etc. when busy).
// strictPort means Vite exits if 5180 is in use rather than silently
// hopping to a different port — so the URL in falconscout.bat / the
// extension / the backend CORS list stays in sync with reality.
//
// Shared between `server` (dev, `vite`/`npm run dev`) and `preview` (the
// production build served by `vite preview`, used by the daily launcher) so
// the two never drift apart — a route missing from preview.proxy would 404
// in production but work fine in dev, silently.
// FALCON_BACKEND_URL is set ONLY by tools/scratch_check.py, so a browser check's page talks to its scratch backend and
// can never reach the live one on :8000 (F5, after the F4 check wrote test leads into the live database).
const B = process.env.FALCON_BACKEND_URL || 'http://localhost:8000'
const PROXY_LIVE = {
  '/jobs': 'http://localhost:8000',
  '/enrich': 'http://localhost:8000',
  '/claude': 'http://localhost:8000',
  '/ai-provider': 'http://localhost:8000',
  '/kb': 'http://localhost:8000',
  '/proposals': 'http://localhost:8000',
  '/chat': 'http://localhost:8000',
  '/share-with-claude': 'http://localhost:8000',
  '/usage-stats': 'http://localhost:8000',
  '/rule-violations': 'http://localhost:8000',
  '/capture-conversation': 'http://localhost:8000',
  '/capture-proposal-update': 'http://localhost:8000',
  '/capture-standalone-proposal': 'http://localhost:8000',
  '/dashboard-stats': 'http://localhost:8000',
  '/calibration': 'http://localhost:8000',
  '/generations': 'http://localhost:8000',
  '/bid-signals': 'http://localhost:8000',
  '/style-variants': 'http://localhost:8000',
  '/proposal-submitted': 'http://localhost:8000',
  '/proposal-status-sync': 'http://localhost:8000',
  '/messages-status-sync': 'http://localhost:8000',
  '/api-fetch': 'http://localhost:8000',
  '/api-feed': 'http://localhost:8000',
  '/feed-config': 'http://localhost:8000',
  '/upwork': 'http://localhost:8000',
  '/outcomes-activity': 'http://localhost:8000',
  '/backup-status': 'http://localhost:8000',
  '/health': 'http://localhost:8000',
  '/feed-drops': 'http://localhost:8000',
  '/sync-runs': 'http://localhost:8000',
  '/focus-test': 'http://localhost:8000',
  '/analysis-timing': 'http://localhost:8000',   // Task 12: the catch-up scan's time estimate
  '/admin': 'http://localhost:8000',             // Task 13.3: the header's Restart button (token + same-origin only)
  '/fit': 'http://localhost:8000',                // Task 22.2: GET /fit/stats
  '/fit-spend': 'http://localhost:8000',          // Task 22: the Dashboard card
  '/connects': 'http://localhost:8000',           // Task 22.3: the header chip
  '/letters': 'http://localhost:8000',           // Task 14 F: the openings of the owner's last 20 sent letters
  // Metro (api/metro/router.py). Trailing slash on purpose: a bare '/metro' prefix also catches
  // the static /metro-wagon.svg and sends it to the backend (404).
  '/metro/': 'http://localhost:8000',
}
const PROXY = Object.fromEntries(Object.keys(PROXY_LIVE).map((k) => [k, B]))

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5180,
    strictPort: true,
    proxy: PROXY,
  },
  preview: {
    port: 5180,
    strictPort: true,
    proxy: PROXY,
  },
})
