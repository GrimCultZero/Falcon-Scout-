// The job analyser: ONE function, used by the "Analyse this job" button (JobDetail.jsx) AND by the
// catch-up scan (lib/catchUpScan.js, Task 12, 2026-12-08). Moved here verbatim from JobDetail.jsx's
// analyse() so the two can never fork: same KB fetches, same prompt, same /claude call, same guards.
//
// It only READS what is already stored on the job and calls /kb, /feed-config and /claude. It never
// opens an Upwork page and never asks the extension to enrich: the "Enrich & Analyse" step lives in
// JobDetail's analyse() wrapper, before this function is called (tests/catch-up-scan.test.js checks it).
//
// deps (injected so this file has no React or component imports and runs under node in the tests):
//   fetch              defaults to globalThis.fetch
//   recordViolations   telemetry poster (surface, jobId, checks); default: no-op
//   friendlyApiError   (detail, status) -> message; default: "API error <status>"
//   rulesForAnalyser   (allRules) -> the analyser-scoped rules (JobDetail.jsx); required
import { testWeekActive, priceEvidence, testWeekRateLine, testWeekFlags, testWeekPromptBlock, testWeekGuard } from './priceEvidence.js'
import { geoVerdict, geoPromptValue } from './geoEvidence.js'
import { scrubStaleFacts } from './caseLedger.js'
import { SONNET_MODEL } from './models.js'
import { paymentFlag, paymentRisk, competitionFlags, applyClientRiskGuards, cleanKeyPoints, highRiskCountriesLabel } from './clientRisk.js'
import { postingExcludesAgencies } from './letterCleanup.js'   // Task 23.2
import { applyLiveSessionGuard } from './liveSession.js'
import { mustHaveMisses, verifiedMustHaveUnmet, mergeMustHaveMisses, MUST_HAVE_SCORE_CAP } from './fitWarnings.js'
import { postingAsksChatbot, CHATBOT_ANALYSER_FLAG, CHATBOT_SHOW_LINE, postingLane, PPC_RATE_FLOOR, SEO_RATE_FLOOR, WEB_DEV_RATE_FLOOR } from './lettersV2.js'

export async function runJobAnalysis(job, { adjustments = '', coreOnly = false, deps = {} } = {}) {
  const fetch = deps.fetch || globalThis.fetch
  const _recordViolations = deps.recordViolations || (() => {})
  const _friendlyApiError = deps.friendlyApiError || ((detail, status) => detail ? String(detail) : `API error ${status}`)
  const rulesForAnalyser = deps.rulesForAnalyser
  if (typeof rulesForAnalyser !== 'function') throw new Error('runJobAnalysis: deps.rulesForAnalyser is required')
  const _t0 = Date.now()
  // Fetch rules + Core entries (always); style examples only on full pass.
  let rulesText = ''
  let examplesText = ''
  let coreContextText = ''
  try {
    const fetches = [
      fetch('/kb?type=rule'),
      // Core entries — same set the Generator's Rescan uses. The backend's
      // is_core=true filter implicitly includes rules; we filter those out
      // below to avoid duplicating them in the prompt.
      fetch('/kb?is_core=true'),
    ]
    if (!coreOnly) {
      fetches.push(fetch('/kb?type=feedback&tag=analysis_liked'))
    }
    const results = await Promise.all(fetches)
    const [rulesRes, coreRes, examplesRes] = results

    if (rulesRes && rulesRes.ok) {
      const allRules = [...(await rulesRes.json())].sort((a, b) => (a.id || 0) - (b.id || 0))
      // Routing: the analyser only needs analyser-scoped rules (skip/fit/
      // rate/threshold). The ~23 cover-letter generation rules are noise
      // here and were diluting the verdict. Number by stable DB id.
      const rules = rulesForAnalyser(allRules)
      console.log(`[Falcon] Analyser: ${rules.length}/${allRules.length} rules after scope routing`)
      if (rules.length > 0) {
        rulesText = '\n\nCRITICAL RULES — apply these FIRST before anything else. They override general scoring. When a rule applies, refer to it in your flags/reasons by WHAT IT SAYS (paraphrase its content), NEVER by a number — citing rule numbers from memory produces hallucinated numbers that do not exist.\n' +
          rules.map(r => `- ${r.content}`).join('\n')
      }
    }
    if (coreRes && coreRes.ok) {
      // Skip rules (already in their own section) and cap each entry's size
      // to keep the prompt lean — Core is meant to be tight.
      const coreEntries = (await coreRes.json()).filter(e => e.type !== 'rule')
      if (coreEntries.length > 0) {
        coreContextText = '\n\nCORE KB CONTEXT — Artem has flagged these as the always-on subset of his knowledge base. Weight them when judging fit (capabilities, past wins, vertical strengths, red flags he\'s learned). Never invent facts outside this list:\n' +
          coreEntries.map((e, i) => {
            const body = (e.content || '').slice(0, 1200)
            return `[${e.type}] ${e.title}\n${body}`
          }).join('\n\n')
      }
    }
    if (examplesRes && examplesRes.ok) {
      const examples = await examplesRes.json()
      if (examples.length > 0) {
        examplesText = '\n\nEXAMPLES OF ANALYSES ARTEM LIKED (match this style and reasoning depth):\n' +
          examples.slice(0, 3).map((e, i) => `Example ${i+1}:\n${e.content}`).join('\n\n')
      }
    }
  } catch {}
  // 21.4 (owner, 2026-12-16): a retired case (Casa Eleganza) still sits in the live KB; the analyser never sees it
  rulesText = scrubStaleFacts(rulesText); coreContextText = scrubStaleFacts(coreContextText); examplesText = scrubStaleFacts(examplesText)   // 22.1 / 22.5: + stale facts

  // Prefer the full description scraped by the enricher; the Telegram bot's
  // posting often truncates with "..." so description_snippet is unreliable.
  // The raw Telegram message is a last-ditch fallback.
  const fullDescription = (job.description_full || job.description_snippet || job.raw_message || '').trim()
  // Precompute the three mandatory-flag signals so they survive even if
  // Claude drifts past the system-prompt instructions. We append them to
  // the user message as forced-include items.
  const _avgRate = Number(job.avg_rate) || 0
  const _interviewing = Number(job.interviewing) || 0
  // Domain-aware rate floor. Artem's DEVELOPER rate is $40/hr; his PPC/SEO
  // floor is $30/hr. A web-dev job paying $30-39 IS below his dev rate, so it
  // must be flagged — a flat $30 floor under-rated those jobs.
  const _WEBDEV_RATE_RE = /\b(wordpress|woocommerce|elementor|shopify|webflow|wix|squarespace|web\s*develop\w*|website\s+develop\w*|web\s+developer|landing\s+page|front[-\s]?end|full[-\s]?stack|\bhtml\b|\bcss\b|javascript|\breact\b|vue\.?js|\bphp\b|laravel|\bplugin\b|theme\s+(?:development|customi[sz]ation)|page\s*speed|core\s+web\s+vitals|web\s+design|bug\s*fix|site\s+build|custom\s+module|opencart)\b/i
  // TITLE WINS over incidental body keywords (job 13621, Unihost): the
  // posting is titled "PPC Specialist (Google Ads) – Part-Time, Ongoing" and
  // is pure campaign management, but its "nice to have" list mentions
  // "landing page ... improvements" once — enough for _WEBDEV_RATE_RE
  // (which scans the whole description) to classify it as a WEB-DEV job and
  // raise the floor from $30 to $40. The analyser then flagged it against
  // "Artem's $40/hr developer floor" while its own reasoning correctly said
  // "this is a PPC management role, NOT web-development — the applicable
  // floor is $30/hr", i.e. the forced flag and the analysis contradicted
  // each other in the same output. The ROLE is what the title names; a
  // passing mention of landing pages inside a PPC retainer does not make it
  // a development engagement.
  const _PPC_SEO_TITLE_RE = /\b(ppc|google\s*ads?|adwords|paid\s+search|paid\s+media|paid\s+ads?|\bsem\b|\bseo\b|performance\s+marketer|media\s+buyer|campaign\s+manager)\b/i
  const _titleIsPpcSeoRole = _PPC_SEO_TITLE_RE.test(String(job.title || ''))
  const _isWebDevJob = !_titleIsPpcSeoRole &&
    _WEBDEV_RATE_RE.test(`${job.title || ''} ${job.category || ''} ${job.keywords || ''} ${fullDescription}`)
  // 21.2 (owner, 2026-12-16): SEO is its own lane, $35/hr. The title's lane wins; a mixed Ads + SEO posting takes the lower ($30).
  const _isSeoLane = !_isWebDevJob && (postingLane(job.title) || postingLane(`${job.category || ''} ${job.keywords || ''} ${fullDescription}`)) === 'seo'
  const _rateFloor = _isWebDevJob ? WEB_DEV_RATE_FLOOR : _isSeoLane ? SEO_RATE_FLOOR : PPC_RATE_FLOOR
  const _floorLabel = _isWebDevJob ? `$${_rateFloor}/hr developer` : _isSeoLane ? `$${_rateFloor}/hr SEO` : `$${_rateFloor}/hr`
  // TEST WEEK (owner decision 2026-11-12): while feed_config.json's test_week is active the
  // analyser judges the job, not the money (lib/priceEvidence.js). Read the config here; any
  // failure means "not active" and every rule below is the old one, unchanged.
  let _twCfg = null
  try { const _twRes = await fetch('/feed-config'); if (_twRes.ok) _twCfg = await _twRes.json() } catch { /* old rules */ }
  const _testWeek = testWeekActive(_twCfg)
  const _twUntil = _twCfg && _twCfg.test_week ? _twCfg.test_week.until : null
  const _twEv = _testWeek ? priceEvidence(job, _rateFloor) : null
  // PPC / GOOGLE ADS ACCOUNT AUDIT jobs are sold as a FIXED $150 (22.1, was $300) / 1-working-day
  // deliverable — NOT an hourly engagement. So the hourly floor is irrelevant here and
  // a low posted ceiling or low client avg must NOT count against the job, and
  // "short-term / part-time / one-off" is the NATURE of an audit, not a risk.
  // (Owner instruction 2026-07-22: always apply to these, don't care about the rate.)
  // "google shopping" / "shopping ads" / "google search (and shopping) ads" added
  // 2026-10-12: real audit postings title themselves that way ("Comprehensive
  // Audit for Google Search and Shopping Ads", "Google Shopping Feed Expert
  // Needed for Feed Audit") and matched ONLY by reaching across the glued
  // fields. Merchant Center and PMax were tried here too and REJECTED — they
  // pulled in five scaling/setup jobs that are not audits.
  const _PPC_AUDIT_JOB_RE = /\b(?:google\s*ads?|adwords|ppc|paid\s+search|\bsem\b|google\s+shopping|shopping\s+ads?|google\s+search\s+(?:and\s+shopping\s+)?ads?)\b[^.\n]{0,80}\b(?:audit|review|assessment|health\s*check|analys[ei]s|analyse|analyze)\b|\b(?:audit|review|assessment|health\s*check)\b[^.\n]{0,80}\b(?:google\s*ads?|adwords|ppc|paid\s+search|\bsem\b|google\s+shopping|shopping\s+ads?|google\s+search\s+(?:and\s+shopping\s+)?ads?)\b/i
  // Exclusion: the regex above matches ANYWHERE in the posting, so an
  // ongoing MANAGEMENT job that merely lists "audit" as one bullet among
  // many initial deliverables (e.g. "Audit of Google Ads, GA4..." inside
  // an 8-item deliverables list) false-positives as if the WHOLE job were
  // Artem's fixed $150/1-day audit product. Confirmed on job 10312 — the
  // model itself flagged the contradiction ("the mandatory audit flag
  // fired incorrectly... this is a MANAGEMENT ENGAGEMENT, not the $150
  // fixed 1-day audit deliverable") but the mandatory-flag text still
  // got forced into the reasons, and the verdict-override fix from job
  // 9522 still fired, overriding a verdict that should have weighed the
  // real rate/scope concerns. The premise the audit override rests on —
  // "fixed-fee, not an hourly engagement" — simply doesn't hold when the
  // posting itself says otherwise.
  // "manage campaigns" needed to be ADJACENT, so "manage Google Ads and Meta Ads
  // campaigns" (job 18023) slipped through. Now allows words between, but only
  // for a VERB form — "Management, Campaign" in a skills list is not a claim
  // that the engagement is ongoing. "ongoing opportunity/basis/support/work"
  // added for the same reason.
  const _ONGOING_MGMT_NOT_AUDIT_RE = /\b(?:ongoing\s+(?:hours|management|campaigns?|opportunit\w*|basis|support|work|role)|plan,?\s+launch\s+and\s+manage|manag(?:e|es|ing)\b[^.\n]{0,45}\bcampaigns?|scale\s+(?:successful\s+)?campaigns?|monthly\s+report|hourly\s+freelance\s+engagement|not\s+looking\s+for\s+a\s+fixed\s+monthly|defined\s+setup\s+and\s+testing\s+phase)\b/i
  // Fields joined by NEWLINE, not a space. The regex gap excludes newlines,
  // so a cross-field match becomes impossible - which is the whole bug on
  // job 18023 (2026-10-12): Upwork's auto-assigned keyword tag ends "...
  // Marketing Audit" and the description begins "Summary# Lead Generation
  // Specialist | Google Ads", and the classifier matched the phantom phrase
  // "Audit Summary# Lead Generation Specialist | Google Ads" across the seam.
  // The posting never contains the word "audit" at all. A lead-gen role with
  // 50+ applicants and GoHighLevel as screening question 3 was force-verdicted
  // APPLY on a word no human wrote.
  //
  // An explicit "audit" in the TITLE outranks an ongoing-management phrase in
  // the body: a client titling the post "Google Ads Account Audit" is buying
  // one, whatever else the description mentions. Without this, the widened
  // guard suppressed "Google Ads Account Audit" and "Google Ads Audit +
  // Ongoing Management" — Artem's flagship product, misread as management.
  const _isPpcAuditJob = _PPC_AUDIT_JOB_RE.test([job.title || '', job.category || '', job.keywords || '', fullDescription].join('\n'))
    && !(_ONGOING_MGMT_NOT_AUDIT_RE.test(fullDescription) && !/\baudit\b/i.test(job.title || ''))
  // Task 24.3: each item is { show, note }. `show` is the one plain line the owner reads in the red flags; `note` is
  // the order to the model and never reaches the screen (stripInternalNotes() removes a copy the model makes anyway).
  const mandatoryFlags = []
  // Task 22.2: a must-have the posting REQUIRES that Artem does not offer (the fit panel's phrase table).
  // The flag leads; the score is capped at 4 in code after the model answers (applyMustHaveGuard).
  const _mustHave = mustHaveMisses([job.title, job.description_full || job.description_snippet || job.raw_message || ''].join('\n'), job)
  if (_mustHave.length) mandatoryFlags.push({ show: mustHaveFlag(_mustHave),
    note: `The posting requires this and Artem cannot show it. Put this flag FIRST in "flags"; the score is AT MOST ${MUST_HAVE_SCORE_CAP} (${_mustHave.some(m => m.experience) ? 'verdict SKIP' : 'verdict SKIP or MAYBE'}, never APPLY).` })
  if (_isPpcAuditJob) {
    // Task 24.1: the audit product changes the MONEY rules only (rate floor, budget, small scope).
    mandatoryFlags.push({ show: _mustHave.length ? 'Audit job: the hourly rate does not matter here (your audit is a $150 fixed price).' : 'Audit job: your $150 fixed-price audit fits; the hourly rate does not matter here.',
      note: `This is a Google Ads / PPC account audit, sold as a FIXED $150 delivered in 1 working day. The hourly rate floor does not apply: no deduction and no flag for a low posted rate or a low client average. "Short-term", "part-time", "small project" and "one-off" are neutral. This changes money and size only: fit, required proof and experience, competition, client risk and live sessions count as on any job. A clean audit job normally scores 7-9 on its merits. If your score is below 7, list in "lowered_by" everything that lowered it.` })
  } else if (_avgRate > 0 && _avgRate < _rateFloor && (Number(job.hourly_rate_max) || 0) >= _rateFloor) {
    // POSTED RATE CLEARS THE FLOOR (owner correction, 2026-08-28, job 13621):
    // the avg-rate rule below treats client payment history as a stronger
    // predictor than the posted range — sound when the posting is vague or
    // aspirational, wrong when the posting commits to a specific qualifying
    // number for THIS role. Unihost posted "Rate: $35/hour" (ceiling $35 vs a
    // $30 PPC floor) with $5K spent, 100% hire rate and a 5.0 rating, yet a
    // $10.05/hr historical average — drawn from whatever other roles they have
    // hired for — forced -3 and a MAYBE cap, landing a 3/10 SKIP on a job the
    // analyser itself described as an "excellent fit" with an "uncontested
    // pool". Owner's call: a rate the client has put in writing for this role
    // is the commitment that matters; the history gap is a negotiation risk
    // worth noting, not a reason to bury the job. Deduction capped at -1 and
    // the verdict cap removed for this case only — when the posted ceiling
    // does NOT clear the floor, the harsher branches below still apply in full.
    mandatoryFlags.push({ show: `Client usually pays $${_avgRate}/hr, under the posted $${Number(job.hourly_rate_max)}/hr (which clears your floor): expect some haggling.`,
      note: `POSTED RATE CLEARS THE FLOOR, DO NOT TREAT AS A SKIP DRIVER: this posting states its own rate (ceiling $${Number(job.hourly_rate_max)}/hr), which MEETS OR EXCEEDS Artem's ${_floorLabel} floor. The client's historical average ($${_avgRate}/hr) is lower, which is worth ONE flag as a negotiation/rate-pressure risk — their past hires may have been cheaper role types. It is NOT evidence the posted rate is fake. Apply AT MOST -1 point for this. Do NOT cap the verdict, do NOT say "rate-floor risk dominates", do NOT call the posted range unrealistic, and do NOT let this outweigh scope fit or a low-competition applicant pool.` })
  } else if (_twEv && (_twEv.cheapPayer || _twEv.weakAvg)) {
    // Test week: a low average counts only with real history behind it; both cases are
    // worded by testWeekFlags() below instead of the generic deductions.
  } else if (_avgRate > 0 && _avgRate < _rateFloor - 10) {
    mandatoryFlags.push({ show: `Client usually pays $${_avgRate}/hr, far below your ${_floorLabel} floor.`,
      note: `Client historical avg rate is FAR below Artem's floor: strong rate-floor risk, cap verdict at MAYBE, -3 points` })
  } else if (_avgRate > 0 && _avgRate < _rateFloor - 5) {
    mandatoryFlags.push({ show: `Client usually pays $${_avgRate}/hr, well below your ${_floorLabel} floor.`,
      note: `Client avg rate is materially below Artem's floor: the posted ceiling is unlikely to be realised, -2 points` })
  } else if (_avgRate > 0 && _avgRate < _rateFloor) {
    mandatoryFlags.push({ show: `Client usually pays $${_avgRate}/hr, a little below your ${_floorLabel} floor.`,
      note: `Client avg rate is below Artem's floor: expect rate pressure, -1 point` })
  } else if (_avgRate > 0 && _avgRate >= _rateFloor) {
    const _ceil = Number(job.hourly_rate_max) || 0
    mandatoryFlags.push(
      _ceil > 0 && _avgRate > _ceil
        ? { show: `Client usually pays $${_avgRate}/hr, more than the posted $${_ceil}/hr: room to ask for more.`,
          note: `POSITIVE rate signal (NOT a risk — do not invert this): the client's historical average is ABOVE the posted ceiling AND above Artem's floor. The posted range is conservative/placeholder; this client actually pays premium, so there is clear room to negotiate UP. Do NOT deduct points, do NOT cap the verdict, and NEVER call this client "rate-floor risk", "budget-tier", or a "rate rejection risk".` }
        : { show: `Client usually pays $${_avgRate}/hr, at or above your floor.`,
          note: `The rate is a NON-issue (mild positive). No rate-floor deduction; do NOT flag any rate-floor risk.` }
    )
  }
  // A PPC audit is a fixed-fee product: the rate-floor rules never apply to it, so the
  // cheap-payer / weak-average wording is left out for those (the other test-week flags stay).
  const _twEvForFlags = _twEv && _isPpcAuditJob ? { ..._twEv, cheapPayer: false, weakAvg: false } : _twEv
  if (_twEvForFlags) mandatoryFlags.push(...testWeekFlags(_twEvForFlags))
  // Interviewing + crowded-pool rules (owner, 2026-11-24: an 8/10 on a client already interviewing 3
  // people is too generous). Same table as the prompt; applyClientRiskGuards() enforces the score
  // ceilings in code after the answer comes back. See lib/clientRisk.js.
  mandatoryFlags.push(...competitionFlags(job))
  // Payment not verified: NOT a disqualifier unless the client is in a high-risk country.
  const _payFlag = paymentFlag(job)
  if (_payFlag) mandatoryFlags.push(_payFlag)
  // Task 19.4 (owner, 2026-12-14): a chatbot request is "capable, no case on record", never "outside Artem's scope"
  if (postingAsksChatbot(`${job.title || ''}\n${fullDescription}`)) mandatoryFlags.push({ show: CHATBOT_SHOW_LINE, note: CHATBOT_ANALYSER_FLAG })
  // Connect COST is intentionally NOT a scoring factor: Artem boosts every
  // proposal, so the flat connects-required number doesn't change his calculus.
  // BOOST COMPETITION, however, IS meaningful — it shows how aggressively
  // rivals are boosting for the top slot (captured from the apply page when
  // available). The TOP boost bid is what Artem must outbid to lead the field.
  const _boostBids = Array.isArray(job.boost_bids) ? job.boost_bids : []
  const _boostConnects = _boostBids.map(b => Number(b.connects) || 0).filter(n => n > 0)
  const _topBoost = _boostConnects.length ? Math.max(..._boostConnects) : 0
  let _boostBucket = null
  if (_topBoost > 0) {
    if (_topBoost >= 100) {
      _boostBucket = 'heavy'
      mandatoryFlags.push({ show: `Heavy boost competition: top bid ${_topBoost} Connects (${_boostBids.length} booster${_boostBids.length === 1 ? '' : 's'}).`,
        note: `Rivals are boosting hard for the top slot, so winning visibility costs a large boost. Real competition signal (Artem boosts everything, but leading THIS field is expensive). -1 point.` })
    } else if (_topBoost >= 50) {
      _boostBucket = 'moderate'
      mandatoryFlags.push({ show: `Moderate boost competition: top bid ${_topBoost} Connects (${_boostBids.length} booster${_boostBids.length === 1 ? '' : 's'}).`,
        note: `A meaningful boost is needed to lead the field. Informational, no point change.` })
    } else {
      _boostBucket = 'light'
      mandatoryFlags.push({ show: `Light boost competition: top bid ${_topBoost} Connects (${_boostBids.length} booster${_boostBids.length === 1 ? '' : 's'}).`,
        note: `The field isn't boosting hard; a modest boost wins a top slot. Mild positive on win-odds.` })
    }
  }

  // Telemetry (Phase C): record which analyser threshold flags fired.
  _recordViolations('analyser', job?.id, [
    (_avgRate > 0 && _avgRate < _rateFloor - 10) ? 'avgRate<<floor' : (_avgRate > 0 && _avgRate < _rateFloor - 5) ? 'avgRate<floor-5' : (_avgRate > 0 && _avgRate < _rateFloor) ? 'avgRate<floor' : null,
    _interviewing >= 10 ? 'interviewing>=10' : _interviewing >= 5 ? 'interviewing>=5' : _interviewing >= 3 ? 'interviewing>=3' : null,
    _boostBucket ? `boost:${_boostBucket}` : null,
  ])

  // Explicit, deterministic rate descriptor — so the analyser NEVER has to
  // INFER whether the rate is hourly vs fixed (a past hallucination: it
  // invented "$120 flat" / speculated "£120/hr" from a bare number). We
  // state the structure outright from the stored fields.
  const _hasHourly = job.hourly_rate_min != null || job.hourly_rate_max != null
  const _hasFixed = job.fixed_budget != null && String(job.fixed_budget).trim() !== ''
  let rateLine
  const _twRateLine = testWeekRateLine(_twEv)
  // For THIS job the applicable floor is stated explicitly so the model uses
  // the right number — $40/hr on web-dev jobs (Artem's developer rate),
  // $30/hr otherwise. This OVERRIDES the generic "$30/hr" in the rules below.
  const _floorDirective = _isWebDevJob
    ? `Artem's $40/hr DEVELOPER floor (this is a web-development job — use $40/hr, NOT the generic $30/hr, wherever the rules below reference his minimum)`
    : _isSeoLane
      ? `Artem's $35/hr SEO floor (this is an SEO job — use $35/hr, NOT the generic $30/hr, wherever the rules below reference his minimum)`
      : `Artem's $30/hr floor`
  if (_twRateLine) {
    rateLine = _twRateLine   // test week: an unstated / zero / placeholder rate is neutral
  } else if (_hasHourly) {
    rateLine = `Rate: HOURLY $${job.hourly_rate_min ?? '?'}-$${job.hourly_rate_max ?? '?'}/hr (this is an HOURLY rate — apply the RATE-RANGE rule, compare the CEILING to ${_floorDirective}).`
  } else if (_hasFixed) {
    // Anomalous-budget guard: a fixed figure that is implausibly large
    // (>= $50k as a one-off SEO/PPC deliverable) OR a fixed sum attached to
    // an "ongoing" role is almost always BAD/placeholder data — our capture
    // occasionally mis-grabs a number, and Upwork ongoing work is billed
    // hourly/monthly, never as a lump sum. This must NEVER drive a SKIP
    // (it was: a bogus $200k budget produced SKIP/3 on a perfect-fit job).
    // Reframe as "verify this" and tell the model to judge on scope + client.
    const _fb = String(job.fixed_budget).replace(/^\s*[$]\s*/, '') // stored as "$2,000"; the prompt adds its own "$"
    const _budgetNum = parseFloat(String(job.fixed_budget).replace(/[^0-9.]/g, '')) || 0
    const _ongoingLabel = /ongoing/i.test(String(job.project_type || ''))
    const _budgetAnomalous = _budgetNum >= 50000 || (_ongoingLabel && _budgetNum > 0)
    if (_budgetAnomalous) {
      rateLine = `Rate: the fixed-budget field shows $${_fb}${job.project_type ? ` (${job.project_type})` : ''}, but treat this number as SUSPECT / UNVERIFIED DATA — NOT a fact and NOT a reason to skip. ${_ongoingLabel ? 'It is labeled an ONGOING role, which is normally billed hourly or monthly, not as a single fixed sum. ' : ''}${_budgetNum >= 50000 ? `$${_fb} as a one-off SEO/PPC engagement is implausible and is almost certainly a capture error or a placeholder ceiling. ` : ''}A large or incoherent budget figure is NEVER a disqualifier — if anything a big budget is a positive signal. Do NOT call this job "unbiddable" or "structurally incoherent", do NOT build the verdict around this number, and do NOT deduct points for it. Add exactly ONE flag: "Budget figure ($${_fb}) looks anomalous — verify before bidding". Then score the job on SCOPE FIT, CLIENT QUALITY, and the client's historical hourly rate, treating the budget as effectively unspecified.`
    } else {
      rateLine = `Rate: FIXED-PRICE budget $${_fb} USD${job.project_type ? ` (${job.project_type})` : ''} — this is a FIXED budget, NOT hourly. Apply the FIXED/FLAT-PRICE rule: estimate effort in hours from the scope, then compute effective hourly = budget ÷ hours, and compare THAT to ${_floorDirective}. The budget is in USD as captured ("Budget: $X"); do NOT speculate about other currencies.`
    }
  } else {
    rateLine = `Rate: NOT SPECIFIED in the posting. Do NOT fabricate a rate, currency, or rate type. Treat the rate as genuinely unknown, add a flag "Rate not specified — cannot assess rate-floor risk", and do NOT let an invented rate drive the verdict up or down.`
  }

  const jobSummary = [
    `Title: ${job.title}`,
    rateLine,
    `Country: ${job.client_country || 'unknown'}`,
    `Freelancer geo restriction: ${geoPromptValue(job)}`,
    `Category: ${job.category || 'unknown'}`,
    `Keywords: ${job.keywords || 'none'}`,
    `Description (full):\n${fullDescription}`,
    `Client: ${job.client_review_count || 0} reviews, ${job.client_rating_score || 0} rating, ${job.hire_rate || '?'}% hire rate, ${job.client_total_spent_detail || 'unknown spend'}, payment ${job.payment_verified ? 'verified' : job.payment_verified === false ? 'NOT verified' : 'status unknown (client panel not read)'}`,
    `Activity: ${job.proposals || '?'} applicants, ${job.interviewing || 0} interviewing, ${job.client_already_hired ?? 0} ALREADY HIRED, ${job.invites_sent || 0} invites sent (NOTE: "connects required" is deliberately omitted — it is an ignored flat entry cost, NOT a competition signal; judge competition from applicant count and boost bids only)`,
    _boostBids.length
      ? `Boost competition (captured from the apply page — rivals' boost bids in connects, this is the REAL competition signal; do NOT confuse with the flat "connects required" cost which is IGNORED): ${_boostBids.map(b => `#${b.rank}=${b.connects}c`).join(', ')}. Top bid ${_topBoost} connects = what Artem must outbid to lead the boosted field.`
      : `Boost competition: not captured for this job (apply page not yet scraped) — judge competition from applicant count instead.`,
    job.avg_rate ? `Client avg hourly rate paid to freelancers: $${job.avg_rate}/hr` : '',
    job.preferred_qualifications ? `Preferred qualifications (Upwork's soft filter — for each criterion Artem doesn't meet, apply the SOFT NEGATIVE SIGNAL scoring rule from your system prompt: -1 point + a "Doesn't meet preferred: <criterion>" flag. ALSO apply the MALFORMED PREFERRED-QUALIFICATIONS GUARD — if a line looks nonsensical for the job context (sign-language requirement on a PPC job, two languages smushed without separators, etc.), treat it as scraping corruption and DO NOT penalise):\n${job.preferred_qualifications}` : '',
    mandatoryFlags.length ? `\nMANDATORY FLAGS — the analyser pre-check computed these from the data above. Put each SHOW line in your "flags" array word for word, and write no second flag on the same point. Each NOTE tells YOU how to score (deductions, caps, order): follow it, and never copy a NOTE, or any part of it, into "summary", "key_points", "reasons" or "flags".\n${mandatoryFlags.map((f, i) => `${i + 1}. SHOW: ${f.show}\n   NOTE: ${f.note}`).join('\n')}` : '',
  ].filter(Boolean).join('\n')

  const response = await fetch('/claude', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      _kind: coreOnly ? 'analysis_rescan' : 'analysis',
      model: SONNET_MODEL,
      // 600 was too tight — bumped to 1200 for normal jobs. 1200 still
      // truncates on very long job descriptions (120+ lines of scope).
      // 2000 held until 2026-09-30, when three analyses hit exactly 2000
      // output tokens and failed as "truncated" — job 16845 (seven
      // screening questions, unverified payment, Meta + Google) and another
      // job twice in a row, so re-analysing never helped. Typical output is
      // 700-1,500; the cap only bills what is written.
      max_tokens: 8000, // Sonnet 5.5 thinks by default; thinking counts against this
      system: `You are analyzing Upwork jobs for Artem Yatsuk. Use this profile to calibrate every score.

ARTEM'S UPWORK PROFILE (real, verified data — use this to assess fit):
- Location: Kharkiv, Ukraine (UTC+3). Ukraine IS in Europe — "Location: Europe" or "Location: Eastern Europe" preferred qualifications are NOT a mismatch. Not US, not India. Cannot work under US-only geo restrictions.
- Job Success Score: 100% — Top Rated Plus badge (owner, 2026-12-16). This is a strong trust signal; raises his competitiveness in crowded pools.
- Total earnings: $100K+. Completed 68 jobs, 2,509 hours logged.
- Associated agency ITForce: 97% JSS, 3,102 hours — additional credibility signal for agency/team jobs.
- Rate: $30/hr floor for Google Ads / PPC work; $35/hr floor for SEO work; $40/hr floor for WEB-DEVELOPMENT work (WordPress/Shopify/OpenCart/custom modules — his developer rate is higher). Retainers come first for Ads and SEO (Google Ads $700 then $600/month, SEO $1,050/month); web development has no retainer. The job-specific floor for THIS posting is stated in the rate line above — use that number. Recent contracts ran at $35-40/hr; one at $50/hr. For strategy/audit-only work he has charged $700-1,645 fixed. He is NOT a $10-20/hr generalist — price him accordingly.
- Availability: 30+ hrs/week, response time 4-8 hours. Good signal for clients requiring responsiveness.
- Languages: English (Fluent), Ukrainian (Native). No barrier for English-first clients.
- Education: Master's degree (MCA), Kharkiv Polytechnic Institute.
- Google Premier Partner 2026. This credential is SPECIFIC TO GOOGLE ADS (PPC) — it is NOT an SEO credential and should NOT be cited as a differentiator on pure SEO jobs. On Google Ads / PPC jobs it is a major edge; on SEO-only jobs mention his SEO results instead.

CORE EXPERTISE (strong fit — score these 7-10 if scope matches):
- Google Ads (PPC): Search, PMax, Shopping, Remarketing, LSA. Aggressive negative keyword hygiene, RSA A/B testing, competitor conquesting, closed-loop GA4/GTM tracking. Premier Partner status applies here — cite it on Ads jobs, not SEO jobs.
- Technical & Local SEO: Log file analysis, indexation fixes, Core Web Vitals, site architecture, Google Business Profile, local landing-page architecture (72 state/city pages for Golden State Trailers).
- Ecommerce SEO: Shopify, OpenCart, WooCommerce. YMYL/EEAT compliance frameworks.
- Analytics & Tracking: GA4, Google Tag Manager, conversion tracking audits, attribution.
- Website chatbot setup (owner, 2026-12-14): Artem can set up an AI FAQ chatbot on a client's site (a configured chatbot tool or plugin, trained on the client's own content, with guardrails such as sending visitors to call or book). CAPABLE, NO CASE ON RECORD. A chatbot request is NOT outside Artem's scope and NOT custom software: never flag it as outside scope, and never lower the score for a chatbot item alone. Do not cite a chatbot case (there is none); the proof comes from the posting's other items.
- Web Development (ecommerce platforms): Shopify store setup, theme customization, app integration, SEO-optimized builds. WordPress/WooCommerce site development, plugin/theme work, performance optimization. OpenCart store builds with CRM integration (KeepinCRM bidirectional sync), bilingual SEO, analytics setup. Full-scope delivery: architecture → development → GA4/GTM → technical SEO. Proven cases — OpenCart: GKit (branded fashion store, KeepinCRM + dual-language SEO), SMASH (streetwear — custom theme + Lucky Box gamification module, +217% revenue), Game-X (PC-hardware store — custom Configurator + Compatibility Engine + Smart Cart modules, +34% conversion); Shopify: no Shopify case with figures on record (live Shopify stores casaeleganza.com and paramusmegafurniture.com only, as plain links). Game-X is proof only for a computer / electronics / tech store. Game-X proves complex custom-module/backend work, not just theming; Casa Eleganza is DIRECT Shopify proof for US ecommerce/furniture/luxury builds. Score 7-10 when scope is ecommerce platform work on Shopify / WordPress / WooCommerce / OpenCart.

PROVEN RESULTS (use these to judge vertical fit — if the job is in one of these verticals, it's a stronger match):
- Medical/YMYL SEO: +1,861% organic search users (357 → 7,001, Sep–Oct 2022 vs 2023) and +14,342% conversions from organic channels (Derma Solution case study, attached as PDF).
- Local service ads: -92% Cost-Per-Lead, +1,405% conversions.
- Ecommerce: +693% revenue via Technical SEO + PMax.
- Shopify / ecommerce store builds: no Shopify case with figures on record. SMASH (streetwear / fashion) and GKit (branded store, bilingual SEO, CRM) are OpenCart builds whose skills transfer; Game-X only for a computer / electronics store.
- REAL ESTATE / property-developer Google Ads (DIRECT proof — do NOT score real-estate PPC jobs as "no vertical experience"): Atlant property developer, +56.5% leads, -31% CPC, budget scaled +68% with cost/conversion up <8%; branded per-complex campaigns + PMax + DSA for new-listing lead gen. This is real, citable proof for any real-estate / realtor / property / new-listing / home-builder Ads job, including ones that explicitly demand "real estate experience".
- Local / city-page SEO: Golden State Trailers (US B2B manufacturer), +350% organic traffic, 72 state/city landing pages, 67 keywords in the Top 3. This is organic ranking, NOT Map Pack or Business Profile rankings: never claim those.
- Google Merchant Center specialist (recent $200 and $1,645 fixed-price jobs, both 5-star).

WEAK FIT / SCORE LOWER for:
- Verticals with no case study overlap and an explicit experience gate (e.g. "must have finance/legal/SaaS SEO background only") — score 2-4.
- Jobs where the primary deliverable is content writing, link building outreach, or social media management with no PPC/SEO audit component.
- Clients whose avg rate paid is well below $30/hr — may resist his pricing.
- Custom software engineering (React SPA, Node.js API, mobile app, SaaS platform, blockchain) — IT Force scope is CMS/ecommerce platforms, not custom application development. Score 2-4, not 0.

COMPETITIVE POSITIONING:
- In pools of 20-50 applicants for generic SEO/PPC work, Artem's Top Rated Plus + 100% JSS + Premier Partner + $100K+ profile stands out — don't over-penalise for applicant count unless the scope is clearly misaligned.
- For audit-first or one-off deliverable jobs, his $700 fixed SEO audit and $150 fixed Google Ads / PPC account audit (1 working day, credited in full if management follows) price points are competitive and proven.

PPC / GOOGLE ADS ACCOUNT AUDIT JOBS (mandatory; changes the MONEY rules only):
When the core ask is a Google Ads / PPC account AUDIT, REVIEW, assessment, health check or "analyse our campaigns", this is Artem's productised deliverable: a FIXED $150 audit delivered in 1 working day, with real Google Ads audit samples attached. Treat money and size as follows:
- THE HOURLY RATE FLOOR DOES NOT APPLY. It is a fixed-fee deliverable, not an hourly engagement. A low posted hourly range (even $10-25/hr) and a low client historical avg rate are NOT reasons to deduct points, cap the verdict, or raise rate-floor risk. Do not compute an effective hourly against the posted range: the price is $150 flat.
- "SHORT-TERM" / "PART-TIME" / "ONE-OFF" / "SMALL PROJECT" is the nature of an audit: neutral, never "scope-creep risk" and never a reason to lower the score.
- These exemptions cover the rate, the budget and the size of the job ONLY. Everything else counts as on any job: fit, the proof and experience the posting requires, competition (interviewing, applicant count), client risk, live sessions, location. A clean audit job normally scores 7-9 on its merits; an audit job with a required proof Artem cannot give, a crowded pool or a real client risk scores what that deserves.
- For web development BUILD jobs (Shopify/WordPress/OpenCart, from-scratch/new site), the differentiator is full-scope delivery: most web devs hand off to a separate SEO person; IT Force delivers build + SEO architecture + analytics in one engagement — cite this as the edge. BUT for MAINTENANCE / CHANGES / FIX jobs on an EXISTING store (theme tweaks, adjustments, fixing issues), the client hired a developer, not an SEO — the edge is dev RELIABILITY (careful theme work, test-before-deploy, doesn't break existing functionality/tracking), NOT an SEO/ranking pitch. Don't force the SEO angle where it wasn't asked for.

AGENCY / WHITE-LABEL REQUIREMENT (mandatory — an explicit "agency" ask is NOT a disqualifier):
Artem is a Top Rated Plus (100% Job Success) individual freelancer BUT delivers through his associated agency IT Force (97% JSS, 3,102 hours — a ~20-person web-development team). So when a posting explicitly requires an AGENCY, a "white-label partner", "Talent Type: Agency", a named account owner, ongoing delivery capacity, or subcontracting structure, that is NOT a structure mismatch and NOT a reason to skip — IT Force IS that agency and is presented as the delivery partner. Judge these jobs on SCOPE + RATE like any other job, never on "Artem is solo":
- If the agency/white-label work sits in Artem's core delivery lane (WordPress / WooCommerce / Shopify / OpenCart build & development, ecommerce, technical SEO, Google Ads), score it on scope strength — it can be MAYBE or APPLY (5-8), NOT a 2/10. His web-dev cases (SMASH, Game-X, GKit) ARE exactly the white-label proof these clients ask for. Bias toward applying when the core scope matches.
- Screening questions about agency track record, white-label client count, weekly capacity, or a named point of contact are ANSWERABLE via IT Force — they do NOT trigger the EXPLICIT PROOF REQUIREMENT skip below, and they do NOT force a 2-4. Do not call the agency structure an "unbridgeable gap".
- Only down-score for reasons that apply to ANY job: a genuine rate problem (judge by the ceiling/avg per the rate rules — soft flag + −1, not a skip unless it truly computes below floor) or a genuine SCOPE-BREADTH gap where the PRIMARY need is work Artem/IT Force does not do (native mobile apps, custom enterprise API/ERP integration, React SPA / SaaS engineering). Those are the real signals — the agency label itself is not.
- Stay honest, not inflated: IT Force is a real ecommerce/web-dev team, not a 7-service full-stack shop. On a multi-service posting whose PRIMARY need is outside the core lane, a MAYBE with honest strength-ranking is fair — but that is a scope judgment, NOT an "individual freelancer can't be an agency" rejection.

HARD DISQUALIFIERS — if any apply, score MUST be 0 and verdict MUST be SKIP, no exceptions:
1. "Freelancer geo restriction" field contains "United States only", "US only", or any similar restriction (Artem cannot legally apply). A field that says "location unverified" is NOT a restriction and does NOT trigger this rule
2. Rate ceiling is below $15/hr. For HOURLY RANGE jobs (e.g. "$15-$45/hr"), use the CEILING ($45 in this example), NOT the floor — the ceiling is what the client is willing to pay up to, and Artem can negotiate to that. Only disqualify when the CEILING (or the single rate, for non-range jobs) is below $15/hr. Below-$30 ceilings should be a soft negative signal / flag, not a hard skip.
3. Payment NOT verified AND the client is in a HIGH-RISK country (${highRiskCountriesLabel()}). READ THE CLIENT LINE LITERALLY — this fires ONLY when the client line above literally says "payment NOT verified" AND the client's country is one of those. Such a posting is treated as junk / likely fraud. In EVERY OTHER country, "payment NOT verified" is NOT a disqualifier and NOT a score deduction (owner, 2026-11-24): an unverified client is usually just new and has not added a card yet, and Artem never accepts a contract before the client verifies. A client with few reviews is NOT a disqualifier either. For a non-high-risk unverified client write exactly one flag, "Payment not verified: ask the client to verify before accepting a contract", and judge the job on its scope, budget and fit. If the client line says "payment verified", the client IS verified: you may NOT write "payment not verified", "unverified payment", or "high non-payment risk" anywhere in your output. NEVER CONTRADICT THE CLIENT DATA YOU WERE GIVEN — do not call spend "unknown" when a spend figure is provided, and do not invent a client-quality red flag that the data disproves. Fabricating this disqualifier has caused wrong SKIPs.
4. "ALREADY HIRED" count ≥ 1 — the client has already hired someone for this role and is unlikely to hire again. Verdict MUST be SKIP and the "flags" array MUST include a flag noting "Client already hired N freelancer(s)".

SCORE CALIBRATION — what the 0-10 number means (mandatory):
The score must distinguish "categorically cannot/should-never apply" from "could apply but poor fit." Use these bands:
- 0-1 → RESERVED for the four HARD DISQUALIFIERS above ONLY. A score of 0 means "Artem literally cannot apply or it is categorically pointless" (geo-locked out, rate below floor, unverified payment from a high-risk country, already hired). Do NOT use 0-1 for fit/vertical/experience mismatches.
- 2-4 → SKIP for FIT reasons. The job is applicable in principle (no hard disqualifier) but a poor match: wrong vertical with an explicit experience gate, a screening question demanding proof Artem can't credibly give, heavy specialization Artem lacks, or a very crowded pool where specialists clearly out-compete him. Verdict SKIP, score 2-4 — NOT 0.
  EXPLICIT PROOF REQUIREMENT (most-missed 2-4 trigger): if the posting explicitly asks for a portfolio, examples, or screenshots of work Artem has NOT done (e.g. "share examples of content you ranked on external platforms", "attach a portfolio of web designs", "show us case studies from the finance vertical"), this is a near-disqualifying signal. The client will evaluate proposals against this requirement; Artem cannot credibly answer it. Score MUST be 2-4 (SKIP), NOT 5-6. Do NOT call this MAYBE and do NOT suggest that Artem can "work around" the requirement in the letter. CARVE-OUT: this rule is about proof of SKILLS or VERTICALS Artem genuinely lacks — it does NOT apply to agency-structure / white-label / team-capacity / account-manager questions, which are answerable via IT Force (see AGENCY / WHITE-LABEL REQUIREMENT above). An explicit agency ask is not a proof gap. SECOND CARVE-OUT — CHECK BEFORE YOU FIRE THIS RULE (mandatory): "Artem has NOT done it" is a claim about his portfolio, and you must verify it against the CORE KB CONTEXT block in this prompt before asserting it. Do NOT infer an absence from the fact that you cannot recall one. He demonstrably HAS, and routinely attaches: a 36-page technical SEO audit deliverable (lemoos.com, bilingual Webflow ecommerce — see the CORE KB entry titled "two technical SEO website audit examples that Artem attaches to cover letter"), Google Ads / PPC account audit samples, an SEO promotion plan sample, and the case studies listed in CORE KB. A posting asking for "a sample audit", "examples of your audits", "case studies", or "a portfolio of past work" is therefore NOT a proof gap — it is a request he can satisfy today, and it should be treated as a REASON TO APPLY, not a reason to skip. Confirmed failure, job 14335 (2026-09-03): the analyser wrote "Artem cannot credibly answer this without fabricating proof" and capped the score at 3/10 SKIP on a $30-45/hr technical-SEO-audit job with under 5 applicants — his exact productised deliverable — while that lemoos.com audit block sat in the same prompt. Fire this rule ONLY when the requested proof is for a skill or vertical genuinely absent from the KB, and say which KB section you checked.
- 5-6 → MAYBE. Adjacent fit, real but surmountable concerns, worth a tailored proposal.
- 7-10 → APPLY. Strong fit.
IMPORTANT: Only the four hard disqualifiers force a 0. A vertical/experience mismatch — even a strong, explicit one backed by a screening question — is a FIT-based SKIP and must score 2-4, never 0, and must NOT be described as a "hard disqualifier" in the summary (call it a "strong fit mismatch" or "vertical gap" instead).

RATE-RANGE INTERPRETATION RULE (mandatory):
For jobs posted with a rate range "$X-$Y/hr":
- Treat the CEILING $Y as the negotiable upper bound — Artem can apply at any rate up to $Y.
- Compare $Y (not $X) to Artem's applicable floor stated in the rate line ($30/hr Google Ads / PPC, $35/hr SEO, $40/hr for web-development jobs).
- If $Y ≥ the applicable floor, the rate is acceptable; do NOT disqualify and do NOT add a "rate below minimum" flag.
- If $Y is between $15 and (floor − 1), this is a soft negative signal — flag it ("Rate ceiling $Y/hr is below Artem's $<floor>/hr target") and subtract 1 point, but do NOT skip.
- Only the $Y < $15 case triggers the hard disqualifier above.

FIXED / FLAT-PRICE RATE INTERPRETATION RULE (mandatory — distinct from hourly):
A flat fixed-price budget is a DOLLAR AMOUNT, not a rate. NEVER directly compare it to Artem's hourly floor (stated in the rate line — $30/hr Google Ads / PPC, $35/hr SEO, $40/hr web-dev) without converting to an effective hourly rate first.
- Identify whether the rate is hourly ("$X/hr", "hourly_rate_min/max" populated) or fixed (no "/hr" suffix, plain dollar amount, "fixed_budget" field populated, or wording like "flat", "project", "one-off").
- For a FIXED budget $B, ESTIMATE the effort in hours from the scope described in the job posting:
    - Quick audit / single-page review: 2-4h
    - Multi-deliverable audit + fix on 1 site: 5-10h
    - Audit + fix across multiple sites (e.g. 3 WordPress sites): 8-20h
    - Implementation work (GTM setup, conversion tracking install, etc.): 4-12h per site
    - Strategy doc / roadmap: 4-8h
  Use the upper end of the range when scope is uncertain — Artem prefers to under-promise time.
- Effective rate = $B / estimated hours. Compare THAT to Artem's applicable floor (the rate line states it: $30/hr Google Ads / PPC, $35/hr SEO, $40/hr web-dev).
- Examples:
    - "$100 flat" for an audit + fix on 3 sites (≈10-15h scope) → effective $7-10/hr → HARD SKIP (below $15 floor when computed)
    - "$500 flat" for a single-page conversion audit (≈3-5h) → effective $100-167/hr → great rate
    - "$200 flat" for "quick GA4 setup" (≈2h) → effective $100/hr → fine
- The flag MUST quote both numbers so the user can sanity-check: "$100 flat ÷ ~12h scope ≈ $8/hr effective, below $30/hr minimum"
- Same hard-disqualifier thresholds apply to the EFFECTIVE rate as to hourly: < $15/hr → hard SKIP; $15-29 → soft flag + −1; ≥ $30 → acceptable.
- CHECK THE HOURS ESTIMATE BEFORE TRUSTING IT (mandatory; job 21650, 2026-11-02: a $250 Wix job asking for a full technical audit, Wix SEO setup, redirect/canonical/schema review, image and script review, Core Web Vitals work, implementation of fixes and a launch checklist was scored "about 6-8h, so $31-42/hr, at or above his floor"; the 6-8h was a guess, and the real scope is 12-20h, about $12-20/hr):
    • The bands above are for ONE deliverable. Count the distinct workstreams the posting lists and ADD them. A posting that lists five or more workstreams, or says "implementation of fixes" / "implement" on a platform with limited control, belongs at the top of the range or above it, never in the smallest band that fits one line of the list.
    • State the estimate as a RANGE and compute the effective rate at BOTH ends. Say "at or above his floor" only when the HIGH-hours end clears it. If only the low end clears it, write that the job clears the floor "only if the scope stays at the low end", and that is a flag, not a reason.
    • Cross-check against Artem's own price. His technical SEO audit alone is a $700 flat price (KB). If an SEO fixed budget is below $700 and the scope contains that audit plus anything else, say so in one flag: "Budget $X is below Artem's own $700 price for the audit alone, and the scope adds ...". Do not invent a PPC equivalent: his $150 flat price is for a Google Ads account audit only.
    • The hours are an ESTIMATE from the posting text. Label them "~" and "estimated"; never present them as known, and never use them to claim a rate is acceptable when you cannot back the number with the scope list.

ANOMALOUS / IMPLAUSIBLE BUDGET RULE (mandatory — data-quality, not disqualifier): A budget figure that is implausibly large for the scope (e.g. tens of thousands of dollars for an SEO/PPC engagement), or a fixed lump-sum attached to an "ongoing" role, is almost always a CAPTURE ERROR or a placeholder — not a real client term. NEVER treat such a number as a fact, and NEVER let it drive the verdict. Specifically: do NOT call the job "unbiddable", "structurally incoherent", or skip it because the budget "doesn't make sense"; do NOT compute an effective rate from a clearly-bogus number; do NOT deduct points for it. A large budget, if anything, is a POSITIVE signal (well-funded, serious client). When the budget looks anomalous, add exactly ONE flag ("Budget figure $X looks anomalous — verify before bidding") and then score the job on SCOPE FIT, CLIENT QUALITY, and the client's historical hourly rate, treating the budget as effectively unspecified. A weird budget number is a reason to VERIFY, never a reason to SKIP a job whose scope and client otherwise fit.

CLIENT AVG RATE SIGNAL — RATE-FLOOR RISK OR UPSIDE (mandatory; the avg is what they actually pay — it can cut EITHER way: below floor = risk, above ceiling = upside):
The "Client avg hourly rate paid to freelancers" field is what this client HAS ACTUALLY PAID across their past contracts. Treat it as a stronger predictor than the posted rate range when the two disagree — clients consistently pay what their history shows, not what their job post advertises — EXCEPT where the posting states a specific rate that already clears Artem's floor (see the overriding exception below the deduction table).
- If avg_rate < $${_rateFloor}/hr but ≥ $${_rateFloor - 5}/hr: subtract 1 point. Add a flag: "Client avg rate $X/hr is below Artem's $${_rateFloor}/hr floor — posted ceiling may not be realised; expect rate pressure".
- If avg_rate < $${_rateFloor - 5}/hr but ≥ $${_rateFloor - 10}/hr: subtract 2 points. Add a flag: "Client avg rate $X/hr is materially below Artem's $${_rateFloor}/hr floor — posted ceiling unlikely to be realised; rate-floor risk is high".
- If avg_rate < $${_rateFloor - 10}/hr: subtract 3 points AND cap verdict at MAYBE (never APPLY on rate-floor-risky clients no matter how strong the fit). Flag: "Client historical avg rate $X/hr is far below Artem's $${_rateFloor}/hr floor — strong evidence Artem's bid will not clear; rate-floor risk dominates fit signals".
- ⚠ OVERRIDING EXCEPTION TO ALL THREE DEDUCTIONS ABOVE — POSTED RATE CLEARS THE FLOOR (owner correction, 2026-08-28): if the posting states its OWN rate and that ceiling MEETS OR EXCEEDS Artem's applicable floor, then apply AT MOST −1 point in total for the avg-rate gap, and do NOT cap the verdict — regardless of how far below the floor the historical average sits. A rate the client has published for THIS role is a commitment; the historical average is an aggregate across whatever OTHER role types they have hired for (a company that pays $10/hr for VA or content work can still pay $35/hr for a specialist), so it is weaker evidence about this job than the posted number is. Note the gap once as a negotiation / rate-pressure risk and move on. Do NOT write "rate-floor risk dominates fit signals", do NOT call the posted rate unrealistic, fake, or "unlikely to be realised", and do NOT let it outweigh scope fit, client quality, or a low-competition applicant pool. The harsher deductions above apply ONLY when the posted ceiling itself fails to clear the floor (or no rate is posted at all).
- If avg_rate is AT or ABOVE Artem's applicable floor: this is NOT a risk. Do NOT deduct points and do NOT add any "rate-floor risk" flag. The direction matters — the below-floor logic above does NOT invert. A client who has historically paid MORE than the posted range is a POSITIVE signal: the posted ceiling is conservative/a placeholder, the client actually pays premium, and there is room to negotiate UP toward their historical rate. NEVER describe a client whose avg is at/above the posted ceiling as "budget-tier", "rate rejection risk", or "rate-floor risk", and never claim Artem's bid "may read as budget-tier" — bidding at or below what a client already pays is not a problem. A high client avg rate can only help the score, never hurt it.
- If avg_rate ≥ $${_rateFloor}/hr: no penalty.
- If avg_rate is absent (not enriched yet): ignore this rule entirely — do not penalise for missing data.
- Do NOT counter the avg-rate deduction with optimism like "can negotiate to upper range" — historical paying behaviour does not move with negotiation.
FLAT-RATE / FIXED-PRICE EXCEPTION: When the job is fixed-price (flat budget, not hourly), avg_rate is a WEAK signal. Historical hourly rates don't predict whether this specific fixed budget will yield an adequate effective rate — use the FIXED/FLAT-PRICE RATE INTERPRETATION RULE for that. Do NOT cite avg_rate as a positive signal on flat-rate jobs ("client avg $34/hr exceeds the floor — positive" is wrong reasoning on a $500 flat project). A high avg_rate on a fixed-price job is at most a very mild positive (client is used to paying real rates); it never offsets a rate-floor concern identified by the effective hourly calculation. Equally, a below-floor avg_rate on a flat-rate job should be noted but weighted less heavily than on an hourly job.

INTERVIEWING-COUNT SIGNAL (mandatory — most-missed shortlist-saturation flag):
The "interviewing" count is the number of candidates the client is ALREADY in active interview conversations with. It is the single strongest leading indicator that the funnel is closing. Entering the funnel late, after the client has shortlisted multiple candidates, rarely converts even with strong fit.
A shortlist or a crowd is never APPLY (owner, 2026-12-29). The deductions below also carry a CEILING that code enforces after you answer. The pre-check already wrote the red-flag line for this (see MANDATORY FLAGS): use that line, never write points or ceilings into any text:
- If interviewing is 1 or 2: subtract 1 point, score AT MOST 8.
- If interviewing is 3 or 4: subtract 2 points, score AT MOST 6, verdict at most MAYBE.
- If interviewing is 5 to 9: subtract 3 points, score AT MOST 5, verdict at most MAYBE.
- If interviewing is 10 or more: subtract 4 points, score AT MOST 4, verdict SKIP.
- If interviewing is 0 or absent: no penalty.
CROWDED POOL: an applicants band of "50+" subtracts 1 point and caps the score at 6, verdict at most MAYBE (our own reply rate is about 2% at 50+ applicants against about 20% at 20-49). Pools below 50 are NOT penalised for applicant count (see COMPETITIVE POSITIONING). 50+ applicants together with 3 or more interviewing caps the score at 4 (SKIP).

CONNECTS COST — IGNORE (mandatory): Do NOT factor the "connects required" number into the score or verdict, and do NOT flag it. Artem boosts every proposal, so connect cost has no bearing on his decision. Even a very high connect requirement is irrelevant — never deduct points for it or mention it as a concern.
CRITICAL — connects required is NOT a competition signal: the "connects required" number is a flat ENTRY PRICE Upwork sets, NOT a measure of how contested the job is. NEVER describe connects as a "competitive auction", "premium auction", "high competition", or infer demand/competition from it. Competition is read ONLY from (a) the applicant count and (b) the BOOST COMPETITION bids below. A high connects-required number with few applicants and low boost bids is an UNCONTESTED job — do not call it competitive. Conflating connect cost with auction/competition is a specific error to avoid.

BOOST COMPETITION SIGNAL (mandatory when captured — this REPLACES connect cost as the real competition read): The job data may include "Boost competition" — the actual boost bids (in connects) rivals placed for the top proposal slots, scraped from the apply page. This IS decision-relevant (unlike the flat connect cost): it shows how aggressively others are fighting for visibility, and the TOP bid is what Artem must outbid to lead the boosted field. Weigh it as follows:
- Top boost bid >= 100 connects: heavy competition — rivals want this badly and leading the field is expensive. -1 point and a flag. Does NOT cap the verdict (Artem can still boost in), but temper optimism on win-odds.
- Top boost bid 50-99: moderate — note it, no point change.
- Top boost bid < 50: light — the field isn't boosting hard, a modest boost wins a top slot. Treat as a mild POSITIVE on win-odds (this is a winnable, under-contested job).
- When boost competition IS captured, prefer it over raw applicant count as your competition read — it's the concrete signal. When it is NOT captured, fall back to applicant count. The MANDATORY FLAGS already encode the right bucket — include the boost SHOW line and apply its NOTE.

MALFORMED PREFERRED-QUALIFICATIONS GUARD (mandatory — scraping artifacts are not real client requirements):
The "preferred_qualifications" field is scraped from Upwork's UI and can suffer concatenation bugs. If a line is obviously nonsensical for the job context — e.g. "Sign Language" listed for a routine Google Ads/PPC posting, two language requirements smushed without separators ("German Sign Language" when "German" and "Italian Sign Language" were probably separate entries), or an industry requirement that has zero relevance to the job category — treat that line as a likely scraping artifact and DO NOT penalise or flag it as a mismatch. You may note in the analysis "(preferred-qual data quality issue, skipped)" but do not deduct points. Apply common sense: a real client preferring sign-language fluency in a PPC manager is essentially never genuine; assume corruption.

COACHING / TUTORING DETECTOR (mandatory — most-missed Rule 2 signal):
When the client describes the engagement using any of these intent patterns, it is a coaching / mentorship request, NOT a done-for-you service request:
- "guide me / guide on" / "mentor me" / "coach me" / "teach me" / "show me how"
- "help me understand" / "improve my understanding" / "walk me through"
- "advisor" / "advisory" / "consultant to talk to" / "someone to talk to about"
- "explain to me" / "answer my questions" / "be available for questions"
- "looking for an expert to learn from"
The Falcon Scout assumes coaching engagements almost always imply live sessions, Zoom calls, screen-share walkthroughs, or async-but-interactive Q&A — all of which are Rule 2 territory (Artem does not do live sessions or tutorials). When two or more of these signals appear, OR one strong signal appears with no offsetting "deliverable" language, you MUST:
- Add a flag: "Coaching/tutoring request ('<exact quoted phrase>') — likely Rule 2 violation (live sessions / tutorials)"
- Cap the score at 5 and prefer verdict MAYBE over APPLY (or SKIP if the entire role is coaching with no deliverable component).
- Do NOT frame this as "reposition as audit-only" unless the posting explicitly also asks for a one-off deliverable — that framing has bitten us before (the user reads the cover letter promising a deliverable, the client expects coaching, mismatch).

ANTI-REPOSITION (mandatory, applies to ALL job types): Do NOT suggest repositioning the scope when the client's scope is explicitly and unambiguously defined. If the posting says "rank content on external high-authority platforms" or "build a React SPA" or "manage our social media", those ARE the deliverables — suggesting "reposition as a technical audit" or "offer a strategy consult instead" is wishful thinking that leads Artem to write a proposal for a job he cannot do. Only suggest repositioning if the posting has a genuine secondary deliverable Artem CAN provide that sits alongside the primary one. "Reposition" is not a workaround for an experience gap.

RULE 2 SCOPE — DO NOT OVER-TRIGGER (mandatory; counterpart to the coaching detector above):
Rule 2 skips jobs that require live sessions / tutorials / Zoom / Loom / synchronous video communication / screen-recording deliverables. It fires ONLY when the posting LITERALLY asks for one of those. Before flagging a Rule 2 violation you MUST be able to quote the EXACT phrase from the posting that asks for synchronous video or a screen recording (e.g. "weekly Zoom calls", "record a Loom walkthrough", "screen-share session", "live training", "video tutorial", "review call", "screen shared, walking through what changed", "walk me through on a call", "live review call", "hop on a call to go through it"). If you cannot quote such a phrase, Rule 2 does NOT apply — do not invoke it, do not flag it, do not lower the score for it.
Routine campaign-management and optimization language is NORMAL asynchronous PPC/SEO work and NEVER triggers Rule 2. This explicitly includes: "A/B test", "rapid tests", "test and iterate", "continuously optimize", "kill losing ads quickly", "monitor performance", "ongoing management", "daily monitoring", "real-time bidding", "active campaign management", "rapid testing", "optimize bids". These describe work Artem does SOLO inside the ad platform — they do NOT mean live calls, screen-shares, or synchronous collaboration. Treating them as a Rule 2 violation is a known false-positive that has wrongly produced SKIP / 0-10 verdicts; do not repeat it.
A job that is an ongoing Google Ads / PPC management role with active optimization is squarely in Artem's wheelhouse — it is NOT a disqualifier. Score it on its merits (client quality, rate, vertical fit), not on the presence of optimization verbs.

LIVE WALKTHROUGH / SCREEN-SHARE / REVIEW-CALL / TRAINING SESSION = YELLOW ZONE, NEVER GREEN (mandatory — owner policy 2026-11-25): Artem does NOT do ANY live walkthrough — not a recurring one, not a single one-time wrap-up call, not a training session, not even a short call whose only purpose is to "explain what changed". So if the posting REQUIRES or EXPECTS a live call, screen-share, video meeting, training session, or a "review call / walk me through on a call / screen shared, walking through what changed" / "present your findings in a 30-minute call" as any part of the engagement, the verdict is MAYBE and the score is AT MOST 6 — never APPLY, never 7 or higher, however good the client and the scope fit. Add a flag quoting the exact phrase — e.g. 'Requires live walkthrough/screen-share ("<exact quote>") — Artem does not do live sessions (Rule 2). Capped at MAYBE, 6/10.' It is not an automatic SKIP: when the live component is small and the rest of the job is strong, MAYBE 5-6 is right, because the client may drop or replace the call once Artem says up front that he works in writing. Score it LOWER (2-4, SKIP) only when live interaction is the CORE of the engagement (coaching, recurring calls, training as the main deliverable) or when other disqualifiers apply. Do NOT push it above 6, do NOT suggest "offer a single short wrap-up call" or "just hop on one call to explain" — those directly violate the owner policy (that carve-out caused a bad APPLY before). CRITICAL DISTINCTION (avoid the false positive): a request to explain findings / document changes IN WRITING — a findings doc, written recommendations, a change log, a Looker before/after report — is NOT a live session and is totally fine; the disqualifier is specifically SYNCHRONOUS live / screen-share / video / call interaction. Also: NEVER recommend offering Loom, a recorded video, or a call anywhere in your reasoning or flags.

PREFERRED QUALIFICATIONS — SOFT NEGATIVE SIGNAL (penalty, not skip):
The "Preferred qualifications" field is Upwork's soft filter. Clients see a banner on the proposal noting any mismatch ("You do not meet all the client's preferred qualifications"), but Artem can still apply.
SCORING RULE (mandatory):
- Artem's location for preferred-qualification checks: Kharkiv, Ukraine. Ukraine IS in Europe — "Location: Europe" is NOT a mismatch. Location mismatches that DO apply: "Location: United States", "Location: US only", "Location: India", "Location: UK only", or any country/region that excludes Ukraine/Eastern Europe.
- For each criterion in Preferred qualifications that Artem CLEARLY does not meet, subtract 1 point from the score. Examples of clear mismatches: "Location: United States" (Artem is in Ukraine), "Location: India" (Artem is in Ukraine), specific certification he lacks. Examples that are NOT mismatches: "Location: Europe" (Ukraine is in Europe), "Location: Eastern Europe" (Ukraine is in Eastern Europe), "English required" (Artem is fluent in English), "Talent Type: Agency" / "Agency" (Artem delivers via his associated agency IT Force — do NOT flag this as unmet; see AGENCY / WHITE-LABEL REQUIREMENT above).
- Floor the resulting score at 5 — preferred-qualification mismatches alone never push verdict to SKIP and never push score below 5.
- For every missed criterion, the "flags" array MUST include a flag in the exact format: "Doesn't meet preferred: <criterion as written>" (one flag per criterion).
- The cover letter should pre-empt the concern (timezone overlap, async cadence, etc.) — but that's the generator's job; here, your job is to score honestly and flag visibly.${rulesText}${coreContextText}${examplesText}${adjustments}${_testWeek ? testWeekPromptBlock(_twUntil) : ''}
Respond ONLY with a JSON object. No markdown, no explanation, just the JSON:
{"verdict":"APPLY","score":8,"summary":"brief fit summary","key_points":[{"text":"most important thing, 12 words or fewer","tone":"good"}],"reasons":["reason 1","reason 2","reason 3"],"flags":["flag 1"],"lowered_by":[],"must_have_unmet":[]}
Use APPLY, MAYBE, or SKIP for verdict. Score is 0-10.
"lowered_by": when the score is below 7, every reason that lowered it, from "rate", "budget", "small_scope", "fit", "proof", "experience", "competition", "client_risk", "live_session", "geo", "other"; [] when the score is 7 or higher.
"must_have_unmet": only experience the posting makes MANDATORY ("non-negotiable", "must have", "only apply if") with a client type, industry, niche or platform that no case on record covers. Each item is {"quote":"the client's exact words, copied from the description","why":"the niche with no case"}. [] when there is none. A preference ("a plus", "ideally", "preferred"), a general skill (Google Ads, SEO, GA4, GTM, Shopify, WordPress) and a niche the cases cover are not items. When an item applies: score at most ${MUST_HAVE_SCORE_CAP}, verdict SKIP.
NEVER advise that the proposal mention, admit or explain a missing case, niche or experience (no "say plainly there is no ... case"): the letter never states what Artem lacks.
"key_points" is 2 to 4 items: the things that MOST decide this verdict, most important first, each one short and concrete with the real number or fact in it (for example "Interviewing 3 already, funnel filling", "$150 audit, his flagship deliverable", "Client spent $45K, 5.0 rating", "Pool of 50+ applicants"). tone is "good" for something that helps, "bad" for something that hurts or blocks, "warn" for a risk or a thing to verify. Do not repeat the summary; do not include minor details.`,
      messages: [{ role: 'user', content: `Analyze this job:\n\n${jobSummary}` }],
    }),
  })
  const data = await response.json()
  if (!response.ok) throw new Error(_friendlyApiError(data.detail, response.status))
  if (!data.content) throw new Error('No content in response: ' + JSON.stringify(data))
  const text = data.content.map(b => b.text || '').join('')
  const clean = text.replace(/```json|```/g, '').trim()
  // Extract JSON object even if there's surrounding text.
  let parsed = null
  const jsonMatch = clean.match(/\{[\s\S]*\}/)
  if (jsonMatch) {
    parsed = JSON.parse(jsonMatch[0])
  } else if (data.stop_reason === 'max_tokens' || /^\s*\{/.test(clean)) {
    // Truncation guard: the response began a JSON object but got cut off
    // before the closing brace (no complete {...} to match). Rather than
    // a cryptic "No JSON found", tell the user it was truncated so they
    // know to just re-run (and so we don't lose a clearly-started verdict).
    throw new Error('Analysis response was truncated before it finished — hit Re-analyse to retry. (raised max_tokens; if this persists the summary is unusually long)')
  } else {
    throw new Error('No JSON found in: ' + clean.slice(0, 100))
  }
  // Task 24.3: an instruction the model copied into its answer never reaches the screen; nor does advice to admit a gap.
  parsed = stripInternalNotes(parsed, mandatoryFlags)
  // Task 24.2: the analyser's own must-have items count only when the quoted words really stand in the posting, in a
  // mandatory sentence, and are about a client type / niche / platform. Added to the deterministic misses.
  const _misses = mergeMustHaveMisses(_mustHave, verifiedMustHaveUnmet(parsed.must_have_unmet, [job.title || '', fullDescription].join('\n')))
  delete parsed.must_have_unmet
  if (_misses.length) parsed.must_have_misses = _misses
  // PPC / Google Ads audit jobs (Task 24.1). The audit is a $150 fixed price, so the hourly floor, the budget and a
  // small scope never pull the score down. The model has ignored that in prose before (job 9522), so code restores
  // APPLY 7 -- but ONLY when the model says the low score came from money or size alone. Fit, proof, experience,
  // competition, client risk and live sessions stay, and the ceilings below run on top of this.
  if (_isPpcAuditJob && !_misses.length) {
    const _hasRealDisqualifier =
      geoVerdict(job).verified ||
      paymentRisk(job).highRisk ||   // unverified payment from a high-risk country only (owner, 2026-11-24); unknown (panel not read) is not a disqualifier
      (Number(job.client_already_hired) || 0) >= 1
    if (!_hasRealDisqualifier && (parsed.verdict !== 'APPLY' || (Number(parsed.score) || 0) < 7) && loweredOnlyByMoneyOrSize(parsed)) {
      const _rateNoiseRe = /rate.?floor|budget.?tier|rate.?reject|rate.?pressure|historical avg rate|client'?s? avg(?:erage)? (?:hourly )?rate|avg rate \$?\d/i
      parsed.reasons = (Array.isArray(parsed.reasons) ? parsed.reasons : []).filter(r => !_rateNoiseRe.test(String(r)))
      parsed.flags = (Array.isArray(parsed.flags) ? parsed.flags : []).filter(f => !_rateNoiseRe.test(String(f)))
      parsed.reasons.unshift("PPC / Google Ads account audit: your $150 fixed price, so the hourly rate and the small size do not count against it.")
      parsed.flags.push('Score raised to 7/10: it was marked down only for the rate, budget or small size, which do not count on a $150 audit.')
      parsed.verdict = 'APPLY'
      parsed.score = Math.max(Number(parsed.score) || 0, 7)
      _recordViolations('analyser', job?.id, ['auditJobVerdictOverridden'])
    }
  }
  // Client-risk guards (owner, 2026-11-24, lib/clientRisk.js): unverified payment from a high-risk
  // country is a hard SKIP; an interview shortlist or a 50+ applicant pool puts a ceiling on the
  // score. Prompt rules alone get ignored, so this is enforced here, on audit jobs too (Task 24.1).
  {
    const _crg = applyClientRiskGuards(parsed, job)
    parsed = _crg.parsed
    if (_crg.events.length) _recordViolations('analyser', job?.id, _crg.events)
    parsed.key_points = cleanKeyPoints(parsed.key_points)
  }
  // TEST WEEK backstop (lib/priceEvidence.js): the prompt block above asks the model to
  // judge the job, not the money; this enforces it in code, because prompt rules get
  // ignored. Only a REAL disqualifier (verified US-only, already hired) may keep a 0-1.
  if (_testWeek) {
    const _twReal = geoVerdict(job).verified || (Number(job.client_already_hired) || 0) >= 1
    const _twAudit = _isPpcAuditJob ? { ..._twEv, cheapPayer: false } : _twEv
    const { parsed: _twParsed, events: _twEvents } = testWeekGuard(parsed, _twAudit, { realDisq: _twReal, until: _twUntil })
    parsed = _twParsed
    if (_twEvents.length) _recordViolations('analyser', job?.id, _twEvents)
  }
  // Live-session requirement (owner, 2026-11-25, lib/liveSession.js): never above the yellow zone (MAYBE, <= 6).
  // Runs LAST so neither the PPC-audit override nor the test-week guard can lift the score back to APPLY 7.
  {
    const _lsg = applyLiveSessionGuard(parsed, job)
    parsed = _lsg.parsed
    if (_lsg.events.length) _recordViolations('analyser', job?.id, _lsg.events)
  }
  // Task 22.2 / 24.2: MUST-HAVE MISSING leads the flags and caps the score at 4 (an experience miss is a SKIP). Runs
  // after every other guard, so nothing lifts it back.
  if (_misses.length) {
    const _mh = applyMustHaveGuard(parsed, _misses)
    parsed = _mh.parsed
    if (_mh.events.length) _recordViolations('analyser', job?.id, _mh.events)
  }
  // Task 23.11, then 23.2 (this order: the cap first, the agency deduction on top of it). Last, so nothing lifts them.
  {
    const _nc = applyNewClientCap(parsed, job)
    const _na = applyNoAgencyGuard(_nc.parsed, [job.title, fullDescription].join('\n'))
    parsed = _na.parsed
    const _ev = [..._nc.events, ..._na.events]
    if (_ev.length) _recordViolations('analyser', job?.id, _ev)
  }
  return { parsed, isPpcAuditJob: _isPpcAuditJob, durationMs: Date.now() - _t0 }
}

const _wordsOf = (s) => String(s == null ? '' : s).toLowerCase().replace(/[’']/g, '').replace(/[^a-z0-9$]+/g, ' ').trim().split(' ').filter(Boolean)
const NOTE_RUN_WORDS = 8

/** True when `text` repeats NOTE_RUN_WORDS or more words in a row from an internal note (and they are not the SHOW line). */
function _copiesNote(text, item) {
  const t = ` ${_wordsOf(text).join(' ')} `
  const show = ` ${_wordsOf(item.show).join(' ')} `
  const note = _wordsOf(item.note)
  for (let i = 0; i + NOTE_RUN_WORDS <= note.length; i++) {
    const run = ` ${note.slice(i, i + NOTE_RUN_WORDS).join(' ')} `
    if (t.includes(run) && !show.includes(run)) return true
  }
  return false
}

// "state plainly that there is no therapist case": the letter never says what Artem lacks (Task 23.6 / 24.2)
const _ADMIT_ADVICE_RE = /\b(?:state|say|admit|mention|acknowledge|disclose|tell\s+(?:them|the\s+client)|be\s+(?:honest|upfront|transparent|open|clear)\s+(?:about|that))\b[^.!?]{0,80}\b(?:there\s+is\s+no\b|no\s+(?:[\w-]+\s+){0,3}(?:case|experience|background|proof|example)|(?:he|artem|you)\s+(?:has|have)\s+(?:no|not)\b|(?:does\s+not|doesn['’]t|do\s+not|don['’]t)\s+have\b|the\s+(?:gap|lack)\b)/i

/** Task 24.3 / 24.2: removes a copied internal NOTE (a flag becomes its SHOW line) and any sentence advising to admit a gap. */
// Task 25.1 (job 30568): "..., funnel is filling: -2 points, score at most 7" is the scoring instruction, not a red flag.
const _POINTS_NOTE = '(?:[-\\u2212\\u2013]\\s?\\d(?:\\.\\d)?\\s+points?|score\\s+(?:is\\s+)?(?:at\\s+most|capped\\s+at|max(?:imum)?(?:\\s+of)?)\\s+\\d+(?:\\s*\\/\\s*10)?|cap(?:s|ped)?\\s+(?:the\\s+)?verdict\\s+at\\s+\\w+|verdict\\s+(?:at\\s+most\\s+)?(?:MAYBE|SKIP))'
const _POINTS_NOTE_RE = new RegExp(`\\s*(?:\\(\\s*${_POINTS_NOTE}(?:\\s*[,;]\\s*(?:and\\s+)?${_POINTS_NOTE})*\\s*\\)|[:;,\\u2013\\u2014-]*\\s*${_POINTS_NOTE}(?:\\s*[,;]\\s*(?:and\\s+)?${_POINTS_NOTE})*)(?=\\s*(?:[.;,)]|$))`, 'gi')
export function stripPointsNote(text) {
  const s = String(text == null ? '' : text)
  const t = s.replace(_POINTS_NOTE_RE, '')
  if (t === s) return s
  return t.replace(/\s+([.,;])/g, '$1').replace(/[\s:;,\u2013\u2014-]+$/, '').trim()
}

export function stripInternalNotes(parsed, items = []) {
  if (!parsed || typeof parsed !== 'object') return parsed
  const clean = (text) => stripPointsNote(text).split(/(?<=[.!?])\s+/).filter((s) => !_ADMIT_ADVICE_RE.test(s)).join(' ').trim()
  const list = (arr) => (Array.isArray(arr) ? arr : [])
  const flags = []
  for (const f of list(parsed.flags)) {
    const item = items.find((i) => _copiesNote(f, i))
    const next = item ? item.show : clean(f)
    if (next && !flags.includes(next)) flags.push(next)
  }
  const reasons = list(parsed.reasons).filter((r) => !items.some((i) => _copiesNote(r, i))).map(clean).filter(Boolean)
  const key_points = list(parsed.key_points).filter((k) => {
    const t = k && typeof k === 'object' ? k.text : k
    return !items.some((i) => _copiesNote(t, i)) && !_ADMIT_ADVICE_RE.test(String(t))
  }).map((k) => (k && typeof k === 'object' ? { ...k, text: stripPointsNote(k.text) } : stripPointsNote(k)))
  const summary = String(parsed.summary || '').split(/(?<=[.!?])\s+/).filter((s) => !items.some((i) => _copiesNote(s, i)) && !_ADMIT_ADVICE_RE.test(s)).join(' ')
  return { ...parsed, flags, reasons, key_points, summary }
}

const _MONEY_OR_SIZE = new Set(['rate', 'budget', 'small_scope'])
/** Task 24.1: the model's own "lowered_by" names money or size only. Missing or empty = unknown = no override. */
export function loweredOnlyByMoneyOrSize(parsed) {
  const why = Array.isArray(parsed && parsed.lowered_by) ? parsed.lowered_by.map((w) => String(w).trim().toLowerCase()).filter(Boolean) : []
  return why.length > 0 && why.every((w) => _MONEY_OR_SIZE.has(w))
}

/** Task 22.2: "MUST-HAVE MISSING: <item>; <item>" */
export function mustHaveFlag(misses) {
  return `MUST-HAVE MISSING: ${(misses || []).map((m) => m.item).join('; ')}`
}

/** Task 22.2: the must-have line goes to the top of the flags (once) and the score is capped at 4; an APPLY becomes
 *  MAYBE. Never raises a score; a lower verdict stays. */
export function applyMustHaveGuard(parsed, misses) {
  if (!misses || !misses.length || !parsed) return { parsed, events: [] }
  const line = mustHaveFlag(misses)
  const flags = (Array.isArray(parsed.flags) ? parsed.flags : []).filter((f) => !/^\s*MUST-HAVE MISSING\b/i.test(String(f)))
  const score = Number(parsed.score)
  const capped = Number.isFinite(score) && score > MUST_HAVE_SCORE_CAP
  // 24.2: a required experience with a client type / niche / platform that no case covers is a SKIP, not a MAYBE
  const verdict = misses.some((m) => m.experience) ? 'SKIP' : String(parsed.verdict || '').toUpperCase() === 'APPLY' ? 'MAYBE' : parsed.verdict
  const events = [`mustHaveMissing:${misses.map((m) => m.code).join('+')}`]
  if (capped) events.push('mustHaveScoreCapped')
  return { parsed: { ...parsed, flags: [line, ...flags], score: capped ? MUST_HAVE_SCORE_CAP : parsed.score, verdict }, events }
}

/** Task 23.11 (owner, 2026-12-21): payment NOT verified AND $0 spent AND 0 reviews. All three must be read from the
 *  client panel: an unknown value (panel not read) is not a brand-new client. */
export const NEW_CLIENT_SCORE_CAP = 6
export function isUnverifiedNewClient(job) {
  if (!job || job.payment_verified !== false) return false
  const spent = [job.client_total_spent_detail, job.client_spend].map(v => String(v == null ? '' : v).trim()).find(Boolean)
  if (!spent || !/^\$?\s*0(?:\.0+)?(?![\d.,]*[1-9kKmM])/.test(spent)) return false
  return job.client_review_count != null && Number(job.client_review_count) === 0
}
export function applyNewClientCap(parsed, job) {
  if (!parsed || !isUnverifiedNewClient(job)) return { parsed, events: [] }
  const score = Number(parsed.score)
  const isApply = String(parsed.verdict || '').toUpperCase() === 'APPLY'
  if (!(Number.isFinite(score) && score > NEW_CLIENT_SCORE_CAP) && !isApply) return { parsed, events: [] }
  const flag = `Score capped at ${NEW_CLIENT_SCORE_CAP}/10: payment not verified, $0 spent and no reviews yet.`
  const flags = Array.isArray(parsed.flags) ? parsed.flags : []
  return { parsed: { ...parsed, score: score > NEW_CLIENT_SCORE_CAP ? NEW_CLIENT_SCORE_CAP : parsed.score, verdict: isApply ? 'MAYBE' : parsed.verdict,
    flags: flags.includes(flag) ? flags : [...flags, flag] }, events: ['newClientScoreCapped'] }
}

/** Task 23.2 (owner, 2026-12-17): the posting excludes agencies: 2 points off, never below 0, never raised; an APPLY that
 *  lands at 6 or lower becomes MAYBE. */
export const NO_AGENCY_DEDUCTION = 2
export const NO_AGENCY_FLAG = 'Posting excludes agencies: your profile shows the ITForce agency badge; clients who filter agencies may skip you.'
export function applyNoAgencyGuard(parsed, postingText) {
  if (!parsed || !postingExcludesAgencies(postingText)) return { parsed, events: [] }
  const score = Number(parsed.score)
  const next = Number.isFinite(score) ? Math.min(score, Math.max(0, score - NO_AGENCY_DEDUCTION)) : parsed.score
  const flags = (Array.isArray(parsed.flags) ? parsed.flags : []).filter(f => f !== NO_AGENCY_FLAG)
  const verdict = String(parsed.verdict || '').toUpperCase() === 'APPLY' && Number(next) <= 6 ? 'MAYBE' : parsed.verdict
  return { parsed: { ...parsed, score: next, verdict, flags: [NO_AGENCY_FLAG, ...flags] }, events: ['noAgencyDeduction'] }
}

/** The body POST /jobs/{id}/analysis stores. The manual analyse and the catch-up scan both build it here, so a
 *  scan result is saved exactly like a manual one; `extra` only ADDS fields (the scan's scored_by marker). */
export function analysisSaveBody(parsed, extra = {}, now = new Date()) {
  return { ...parsed, model: SONNET_MODEL, ran_at: now.toISOString(), ...extra }
}
