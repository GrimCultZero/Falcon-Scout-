// Metro P8: the Cases list (Settings) and "Rewrite flagged" (Chains station). Pure helpers + wiring. Run: node tests/metro/p8-ui.test.js
const assert = require('node:assert')
const fs = require('node:fs')
const path = require('node:path')
const { pathToFileURL } = require('node:url')

const ROOT = path.resolve(__dirname, '..', '..')
const src = (p) => fs.readFileSync(path.join(ROOT, 'frontend/src/metro', p), 'utf8')

;(async () => {
  const p8 = await import(pathToFileURL(path.join(ROOT, 'frontend/src/metro/lib/p8.js')).href)

  // the button: only when there is something to rewrite, with the number, and it says what it leaves alone
  assert.strictEqual(p8.rewriteButton(null), null)
  assert.strictEqual(p8.rewriteButton({ flagged_rewrite: 0, chips: { flagged: 2 } }), null)
  const b = p8.rewriteButton({ flagged_rewrite: 17, chips: { flagged: 18 } })
  assert.strictEqual(b.label, 'Rewrite flagged (17)')
  assert.match(b.title, /Never an approved, sending or hand-edited chain/)
  assert.match(b.title, /1 flagged chain is left out/)

  const rows = [
    { id: 1, title: 'SEO for a dental clinic', description: 'a dental clinic', sectors: ['dental'], services: ['seo'], country: 'USA', fact: 'traffic +92%', same_as: [], description_source: 'seed' },
    { id: 2, title: 'SEO for masters search', description: 'a marketplace for hiring tradespeople', sectors: ['home services'], services: ['seo'], excluded: true, excluded_at: '2026-12-15', excluded_reason: 'weak visuals', translated_title: true, same_as: [] },
    { id: 3, title: 'Google Ads for fridges', description: 'a fridge repair service', sectors: ['home services'], services: ['ppc'], translated_title: true, english_url: false, same_as: [4], same_why: 'one client' },
    { id: 4, title: 'Google Ads, fridges', description: 'a fridge repair service', description_source: 'edited', translated_title: true, sectors: ['home services'], services: ['ppc'], same_as: [3] },
    { id: 5, title: 'New one', description: 'a flower shop', description_source: 'from the title', same_as: [] },
    { id: 6, title: 'Bare', description: null, same_as: [] },
  ]
  // "Check the wording": no description, a first wording made by code, a translated title; never an excluded or an edited one
  assert.deepStrictEqual(p8.filterCases(rows, 'check').map((c) => c.id), [3, 5, 6])
  assert.deepStrictEqual(p8.filterCounts(rows), { all: 6, check: 3, same: 2, excluded: 1 })
  assert.deepStrictEqual(p8.filterCases(rows, 'all', 'FRIDGE repair').map((c) => c.id), [3, 4])
  assert.deepStrictEqual(p8.filterCases(null, 'all'), [])
  assert.strictEqual(p8.caseMeta(rows[0]), 'dental · SEO · USA · traffic +92%')
  assert.deepStrictEqual(p8.caseMarks(rows[2]).map((m) => m.key), ['translated', 'url', 'same'])
  assert.match(p8.caseMarks(rows[1])[0].text, /^Excluded 2026-12-15: weak visuals$/)
  assert.match(p8.patchNotice('Excluded', { chains: 2, flagged: 1 }), /2 chains link it, 1 now flagged: use Rewrite flagged/)
  assert.match(p8.patchNotice('Saved', { chains: 0 }), /No unapproved chain links this case/)

  // wiring
  const leads = src('components/LeadsTab.jsx'), list = src('components/CasesList.jsx'), settings = src('components/SettingsTab.jsx')
  assert.match(leads, /chains\/rewrite-flagged`, \{ method: 'POST' \}/)
  assert.match(leads, /data-testid="rewrite-flagged"/)
  assert.match(settings, /<CasesList \/>/)
  assert.match(list, /method: 'PATCH'/)
  assert.match(src('components/LeadPanel.jsx'), /c\.used/)
  for (const f of ['components/CasesList.jsx', 'lib/p8.js']) assert.ok(!src(f).includes('\u2014'), `${f}: no em dash in the UI`)
  console.log('ALL PASS')
})().catch((e) => { console.error(e); process.exit(1) })
