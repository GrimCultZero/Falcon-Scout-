// Client-risk rules for the analyser (owner, 2026-11-24). See frontend/src/lib/clientRisk.js.
//   1. Unverified payment is NOT junk by itself; only a high-risk country (Pakistan, Nigeria) makes it a hard SKIP.
//   2. An 8/10 on a client already interviewing 3 people is too generous: ceilings on the score.
//   3. A crowded pool (50+ applicants) is penalised; below 50 is not.
//   4. "key_points": the few things that decide the verdict, cleaned to <= 4 with a tone.
// Then wiring checks against JobDetail.jsx so the rules cannot be silently bypassed.
const fs = require('fs')
const path = require('path')
const { pathToFileURL } = require('url')
const LIB = path.join(__dirname, '..', 'frontend', 'src', 'lib', 'clientRisk.js')
const SRC = path.join(__dirname, '..', 'frontend', 'src', 'components', 'JobDetail.jsx')
let bad = 0
const assert = (ok, msg) => { if (!ok) bad++; console.log(`${ok ? 'PASS' : 'FAIL'}  ${msg}`) }

;(async () => {
  const m = await import(pathToFileURL(LIB).href)
  const { HIGH_RISK_UNVERIFIED_COUNTRIES, highRiskCountriesLabel, paymentRisk, applicantsLowerBound, competitionSignal, competitionFlags, paymentFlag, applyClientRiskGuards, cleanKeyPoints } = m

  // ── payment ────────────────────────────────────────────────────────────────
  assert(!paymentRisk({ payment_verified: true, client_country: 'Pakistan' }).highRisk, 'verified payment from Pakistan is not high-risk')
  assert(!paymentRisk({ payment_verified: null, client_country: 'Pakistan' }).unverified, 'unknown payment (panel not read) is not "unverified"')
  assert(paymentRisk({ payment_verified: false, client_country: 'Pakistan' }).highRisk, 'unverified + Pakistan is high-risk')
  assert(paymentRisk({ payment_verified: false, client_country: 'Nigeria' }).highRisk, 'unverified + Nigeria is high-risk')
  assert(paymentRisk({ payment_verified: false, client_country: 'Bangladesh' }).highRisk, 'unverified + Bangladesh is high-risk (64% of its postings are unverified in our data)')
  assert(paymentRisk({ payment_verified: false, client_country: 'Ghana' }).highRisk, 'unverified + Ghana is high-risk')
  assert(!paymentRisk({ payment_verified: true, client_country: 'Bangladesh' }).highRisk, 'verified + Bangladesh is NOT high-risk')
  assert(highRiskCountriesLabel() === 'Pakistan, Nigeria, Bangladesh, Ghana', 'the prompt label is built from the list')
  assert(HIGH_RISK_UNVERIFIED_COUNTRIES.every(c => c === c.toLowerCase()), 'the list is stored lower-case')
  assert(paymentRisk({ payment_verified: false, client_country: 'PAK' }).highRisk, 'a legacy 3-letter code (PAK) is recognised')
  assert(paymentRisk({ payment_verified: false, client_country: ' pakistan ' }).highRisk, 'case and whitespace do not matter')
  for (const c of ['Germany', 'United States', 'United Kingdom', 'Australia', 'Canada', 'Turkey', 'Belgium', null, '']) {
    assert(!paymentRisk({ payment_verified: false, client_country: c }).highRisk, `unverified + ${JSON.stringify(c)} is NOT high-risk (owner: "if it is Germany he maybe just did not bother")`)
  }
  assert(paymentFlag({ payment_verified: true, client_country: 'Pakistan' }) === null, 'no payment flag when verified')
  assert(paymentFlag({ payment_verified: null }) === null, 'no payment flag when unknown')
  assert(/NOT a disqualifier and NO point deduction/.test(paymentFlag({ payment_verified: false, client_country: 'Germany' }).note), 'unverified Germany: neutral flag, no deduction')
  assert(/HARD DISQUALIFIER 3, score 0, verdict SKIP/.test(paymentFlag({ payment_verified: false, client_country: 'Pakistan' }).note), 'unverified Pakistan: hard disqualifier flag')

  // ── applicants band parsing (the real values Upwork stores) ────────────────
  assert(applicantsLowerBound('Less than 5') === 0, '"Less than 5" -> 0')
  assert(applicantsLowerBound('5 to 10') === 5 && applicantsLowerBound('20 to 50') === 20, 'bands use their lower bound')
  assert(applicantsLowerBound('50+') === 50, '"50+" -> 50')
  assert(applicantsLowerBound('16') === 16 && applicantsLowerBound(7) === 7, 'a bare number is itself')
  assert(applicantsLowerBound(null) === null && applicantsLowerBound('') === null && applicantsLowerBound('n/a') === null, 'unreadable -> null')

  // ── competition ceilings ───────────────────────────────────────────────────
  const sig = (j) => competitionSignal(j).ceiling
  assert(sig({ interviewing: 0, proposals: '5 to 10' }) === null, 'nothing interviewing, small pool: no ceiling')
  assert(sig({ interviewing: 1, proposals: '5 to 10' }) === 8, '1 interviewing: score at most 8 (a point off)')
  assert(sig({ interviewing: 2, proposals: '10 to 15' }) === 8, '2 interviewing: score at most 8')
  assert(sig({ interviewing: 3, proposals: '5 to 10' }) === 6, '3 interviewing: score at most 6 (25.1)')
  assert(sig({ interviewing: 4, proposals: '15 to 20' }) === 6, '4 interviewing: at most 6 (job 30568)')
  assert(sig({ interviewing: 5 }) === 5, '5 interviewing: at most 5')
  assert(sig({ interviewing: 9 }) === 5, '9 interviewing: at most 5')
  assert(sig({ interviewing: 10 }) === 4, '10 interviewing: at most 4')
  assert(sig({ interviewing: 0, proposals: '20 to 50' }) === null, '20-50 applicants: NOT penalised')
  assert(sig({ interviewing: 0, proposals: '50+' }) === 6, '50+ applicants: at most 6')
  assert(sig({ interviewing: 3, proposals: '50+' }) === 4, '50+ applicants AND 3 interviewing: at most 4')
  assert(sig({ interviewing: 2, proposals: '50+' }) === 6, 'the lowest ceiling wins')
  assert(competitionFlags({ interviewing: 3 }).some(f => /-2 points, score at most 6/.test(f.note) && !/points|score/.test(f.show)), '3 interviewing: the note states -2 and the ceiling, the shown line does not')
  assert(competitionFlags({ interviewing: 1 }).length === 1 && /-1 point, score at most 8/.test(competitionFlags({ interviewing: 1 })[0].note), '1 interviewing: a flag that states -1 and the ceiling')
  assert(competitionFlags({ interviewing: 0, proposals: '5 to 10' }).length === 0, 'no signal, no flags')

  // ── the guard: enforce in code ─────────────────────────────────────────────
  const base = { verdict: 'APPLY', score: 8, summary: 's', reasons: ['r'], flags: [] }
  let r = applyClientRiskGuards(base, { interviewing: 3, proposals: '5 to 10', payment_verified: true })
  assert(r.parsed.score === 6 && r.parsed.verdict === 'MAYBE', '8/10 with 3 interviewing -> 6/10 MAYBE, never APPLY')
  assert(r.parsed.flags.some(f => /Score capped at 6/.test(f)) && r.events.includes('competition-ceiling'), '...with a visible flag and a telemetry event')
  r = applyClientRiskGuards(base, { interviewing: 5, payment_verified: true })
  assert(r.parsed.score === 5 && r.parsed.verdict === 'MAYBE', '8/10 with 5 interviewing -> 5/10 and MAYBE, never APPLY')
  r = applyClientRiskGuards({ ...base, score: 9 }, { interviewing: 12, payment_verified: true })
  assert(r.parsed.score === 4 && r.parsed.verdict === 'SKIP', '9/10 with 12 interviewing -> 4/10 SKIP')
  r = applyClientRiskGuards({ ...base, score: 10 }, { interviewing: 1, payment_verified: true })
  assert(r.parsed.score === 8 && r.parsed.verdict === 'APPLY', '10/10 with someone already interviewing -> 8/10, still APPLY')
  r = applyClientRiskGuards({ ...base, score: 9 }, { interviewing: 2, payment_verified: true })
  assert(r.parsed.score === 8, '9/10 with 2 interviewing -> 8/10')
  r = applyClientRiskGuards({ ...base, score: 6, verdict: 'MAYBE' }, { interviewing: 3, payment_verified: true })
  assert(r.parsed.score === 6 && r.events.length === 0, 'a score already under the ceiling is left alone (the guard never raises)')
  r = applyClientRiskGuards({ ...base, score: 3, verdict: 'SKIP' }, { interviewing: 12, payment_verified: true })
  assert(r.parsed.score === 3 && r.parsed.verdict === 'SKIP', 'a SKIP is never lifted')
  r = applyClientRiskGuards(base, { interviewing: 3, payment_verified: true }, { skipCeiling: true })
  assert(r.parsed.score === 8, 'skipCeiling (PPC audit jobs keep their "always apply" policy)')
  r = applyClientRiskGuards(base, { interviewing: 0, proposals: '20 to 50', payment_verified: true })
  assert(r.parsed.score === 8 && r.events.length === 0, 'a normal 20-50 applicant job is untouched')

  r = applyClientRiskGuards({ ...base, score: 8 }, { payment_verified: false, client_country: 'Pakistan' })
  assert(r.parsed.verdict === 'SKIP' && r.parsed.score === 0 && r.events.includes('unverified-high-risk-country'), 'unverified Pakistan: forced to 0 SKIP')
  r = applyClientRiskGuards({ ...base, score: 8 }, { payment_verified: false, client_country: 'Germany' })
  assert(r.parsed.verdict === 'APPLY' && r.parsed.score === 8 && r.events.length === 0, 'unverified Germany, new client: NOT downgraded at all')
  r = applyClientRiskGuards({ ...base, score: 8 }, { payment_verified: true, client_country: 'Pakistan' })
  assert(r.parsed.score === 8, 'verified Pakistan: untouched')
  r = applyClientRiskGuards(null, {})
  assert(r.parsed === null, 'null answer passes through')

  // 25.1: the verdict follows the ceiling even when the score is already at or under it; the flags and the ceiling agree
  r = applyClientRiskGuards({ ...base, score: 6 }, { interviewing: 4, proposals: '15 to 20', payment_verified: true })
  assert(r.parsed.score === 6 && r.parsed.verdict === 'MAYBE' && r.events.includes('competition-verdict'), '25.1: APPLY 6 with 4 interviewing -> MAYBE 6')
  r = applyClientRiskGuards({ ...base, score: 4, verdict: 'MAYBE' }, { interviewing: 3, proposals: '50+', payment_verified: true })
  assert(r.parsed.score === 4 && r.parsed.verdict === 'SKIP', '25.1: a ceiling of 4 is a SKIP, not a MAYBE')
  r = applyClientRiskGuards({ ...base, score: 7 }, { interviewing: 0, proposals: '50+', payment_verified: true })
  assert(r.parsed.score === 6 && r.parsed.verdict === 'MAYBE', '25.1: APPLY 7 in a 50+ pool -> MAYBE 6')
  for (const [n, pool] of [[1, '5 to 10'], [2, '50+'], [3, '5 to 10'], [4, '50+'], [5, null], [9, '20 to 50'], [10, null], [0, '50+']]) {
    const j = { interviewing: n, proposals: pool }
    const nums = competitionFlags(j).map(f => Number((f.note.match(/score at most (\d+)/) || [])[1])).filter(Number.isFinite)
    assert(Math.min(...nums) === sig(j), `25.1: competitionFlags and competitionSignal agree for ${JSON.stringify(j)} (${sig(j)})`)
  }

  // ── 25.2: the current ceiling on a stored score, no AI call ────────────────
  const stored = { verdict: 'APPLY', score: 7, summary: 's', flags: ['f'], ran_at: 'then' }
  let c = m.recapScore(stored, { interviewing: 4, proposals: '15 to 20' })
  assert(c && c.score === 6 && c.verdict === 'MAYBE' && c.ran_at === 'then' && stored.score === 7, '25.2: 7 with 4 interviewing -> 6 MAYBE; the stored object is not mutated')
  assert(m.recapText(c.recap) === 'was 7, now 6: 4 candidates interviewing', `25.2: the owner's line: "${m.recapText(c.recap)}"`)
  assert(m.recapScore(c, { interviewing: 4, proposals: '15 to 20' }) === null, '25.2: applied once, then nothing more changes')
  const c2 = m.recapScore(c, { interviewing: 4, proposals: '50+' })
  assert(c2.score === 4 && c2.verdict === 'SKIP' && m.recapText(c2.recap) === 'was 7, now 4: 4 candidates interviewing, 50+ applicants', '25.2: a second refresh lowers it again and still says "was 7"')
  assert(m.recapScore({ ...stored, score: 5, verdict: 'MAYBE' }, { interviewing: 4 }) === null && m.recapScore(c2, { interviewing: 0, proposals: '5 to 10' }) === null, '25.2: never raises a score')
  assert(m.recapText(m.recapScore({ ...stored, score: 6 }, { interviewing: 3 }).recap) === 'was APPLY 6, now MAYBE 6: 3 candidates interviewing', '25.2: when only the verdict moves, the line says so')
  assert(m.recapScore(null, { interviewing: 4 }) === null && m.recapScore({ verdict: 'APPLY' }, { interviewing: 4 }) === null, '25.2: no stored score, nothing to do')

  // ── key points ─────────────────────────────────────────────────────────────
  const kp = cleanKeyPoints([{ text: 'Interviewing 3 already', tone: 'bad' }, 'plain string', { text: '' }, { text: 'x'.repeat(300), tone: 'nonsense' }, { text: 'd' }, { text: 'e' }])
  assert(kp.length === 4, 'at most 4 key points, blanks dropped')
  assert(kp[0].tone === 'bad' && kp[1].tone === 'warn' && kp[2].tone === 'warn', 'tone is kept when valid, else "warn"')
  assert(kp[2].text.length <= 140, 'long text is cut')
  assert(cleanKeyPoints(undefined).length === 0 && cleanKeyPoints('nope').length === 0, 'missing or malformed -> none (older cached analyses)')

  // ── wiring in JobDetail.jsx ────────────────────────────────────────────────
  // The analyser moved verbatim from JobDetail.jsx to lib/analyseJob.js on 2026-12-08 (Task 12, shared with the catch-up scan).
  const src = fs.readFileSync(SRC, 'utf8').replace(/\r\n/g, '\n') + '\n' + fs.readFileSync(path.join(__dirname, '..', 'frontend', 'src', 'lib', 'analyseJob.js'), 'utf8').replace(/\r\n/g, '\n')
  const has = (re, msg) => assert(re.test(src), msg)
  has(/from '\.\.\/lib\/clientRisk'/, 'JobDetail imports the client-risk library')
  has(/mandatoryFlags\.push\(\.\.\.competitionFlags\(job\)\)/, 'competition flags feed the analyser pre-check')
  has(/paymentFlag\(job\)/, 'the payment flag feeds the analyser pre-check')
  has(/applyClientRiskGuards\(parsed, job\)/, 'the guard runs on the parsed answer, audit jobs included (Task 24.1: no skipCeiling)')
  has(/paymentRisk\(job\)\.highRisk/, 'the audit-job override only yields to a HIGH-RISK unverified client')
  assert(!/payment_verified === false && \(Number\(job\.client_review_count\) \|\| 0\) < 5/.test(src), 'the old "unverified + under 5 reviews" disqualifier is gone from code')
  assert(!/Payment NOT verified AND client has under 5 reviews/.test(src), 'the old hard-disqualifier wording is gone from the prompt')
  has(/Payment NOT verified AND the client is in a HIGH-RISK country \(\$\{highRiskCountriesLabel\(\)\}\)/, 'the prompt states the country-based rule from the shared list')
  has(/If interviewing is 1 or 2: subtract 1 point, score AT MOST 8/, 'the prompt deducts a point for 1-2 interviewing')
  has(/If interviewing is 3 or 4: subtract 2 points, score AT MOST 6, verdict at most MAYBE/, '25.1: the prompt states the new ceiling for 3-4')
  has(/caps the score at 6, verdict at most MAYBE \(our own/, '25.1: the prompt states the new ceiling for 50+')
  assert(!/funnel is filling"\.|Flag: "Client already interviewing/.test(src), '25.1: the prompt no longer dictates flag lines the model copied points into')
  has(/"key_points":\[/, 'the output schema asks for key_points')
  has(/data-testid="key-points"/, 'the key points are rendered')

  console.log(bad ? `\n${bad} FAILED` : '\nall passed')
  process.exit(bad ? 1 : 0)
})()
