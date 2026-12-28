// Task 19 (2026-12-14): answer the WHOLE posting.
//   19.1 postingScopeItems: the pieces of work the client listed (deterministic lexicon, synonyms merged)
//   19.2 a posting with 3+ items gets Standard by rule (the backend side is in tests/test_letters_experiment.py);
//        a Short reply on one may run to 130 words and carries the scope line
//   19.3 SCOPE THE CLIENT LISTED in every prompt (standard, Short reply, chat edit); record-only scopeItemsMissing
//   19.4 the chatbot fact (ARTEM'S BUSINESS FACTS, analyser); the no-AI rule does not block the client's AI deliverables
//
// Run: node tests/letters-v2-scope.test.js
const fs = require('fs')
const path = require('path')
const { pathToFileURL } = require('url')

let bad = 0
const assert = (ok, msg) => { if (!ok) bad++; console.log(`${ok ? 'PASS' : 'FAIL'}  ${msg}`) }
const read = (...p) => fs.readFileSync(path.join(__dirname, '..', ...p), 'utf8').replace(/\r\n/g, '\n')
const SRC = read('frontend', 'src', 'components', 'JobDetail.jsx')
const lib = (f) => import(pathToFileURL(path.join(__dirname, '..', 'frontend', 'src', 'lib', f)).href)

const T28883 = 'WordPress Developer and SEO Specialist'
const P28883 = `${T28883}\nSummaryI need one WordPress developer and SEO specialist to upgrade my local daycare website into a complete lead-capture system. The work includes improving website speed and conversion performance, strengthening local SEO, and adding AEO/GEO with schema markup and structured FAQs to improve visibility in Google and AI search tools. I also need clean conversion tracking for tour-request forms and a custom AI FAQ chatbot trained on our daycare hours, tuition, curriculum, and policies. The chatbot should include guardrails that direct parents to call or book an in-person tour instead of automated CRM follow-ups.`
// the Short reply the owner flagged (corrections/20261214T183537-job-28883.md)
const L28883 = `Since a tour request is your real conversion, I'd first check whether the form submissions fire as clean GA4 events, so every speed and local SEO change can be tied back to tour requests.

You get a faster site with local SEO, schema markup and structured FAQs live on it, so Google and AI search tools can read your hours, tuition and policies, plus tour-request tracking wired in. I make the WordPress changes myself.

Which form plugin do your tour requests run through today?

Artem`
// the auditor's reference letter (TASK_FOR_CLAUDE_CODE.md, Task 19)
const AUDITOR = `You've listed five pieces: speed and conversion, local SEO, AEO/GEO schema with structured FAQs, tour-request tracking, and the FAQ chatbot with call-or-tour guardrails. I can run it as one WordPress project.

I'd set up tour-request tracking first, so every speed and SEO change shows up in tour requests, then fix speed and the path to the tour form, then add local SEO and the schema and FAQ content that Google and AI search tools can read. The chatbot would answer only from your hours, tuition, curriculum and policies, and send parents to a call or a tour booking.

Which form plugin handles tour requests today?

Artem`
const P28627 = 'Google Ads specialist for electrician in USA\nHey,\n\nI need someone to help me with Google marketing for  my electrical company in USA.'

;(async () => {
  const V = await lib('lettersV2.js')
  const S = await lib('shortReply.js')

  // ── 19.1 ──
  const it = V.postingScopeItems(P28883)
  assert(it.length === 6, `28883 lists 6 pieces of work (${it.length}: ${it.map(i => i.label).join(' | ')})`)
  assert(JSON.stringify(it.map(i => i.key)) === JSON.stringify(['wordpress', 'speed_cro', 'local_seo', 'ai_search', 'tracking', 'chatbot']),
    `28883 items in posting order: WordPress, speed + conversion, local SEO, AEO/GEO + schema + FAQs, tracking, chatbot (${it.map(i => i.key).join(', ')})`)
  assert(!it.some(i => i.key === 'email_crm'), '"instead of automated CRM follow-ups" is ruled out by the client, not a piece of work')
  const ai = it.find(i => i.key === 'ai_search') || {}
  assert(/AEO\/GEO/.test(ai.posting_words) && /schema markup/.test(ai.posting_words) && /structured FAQs/.test(ai.posting_words), `AEO/GEO, schema markup and structured FAQs merge into ONE item, in the client's words (${ai.posting_words})`)
  assert(/conversion tracking for tour-request forms/.test((it.find(i => i.key === 'tracking') || {}).posting_words || ''), 'posting_words keep the client\'s own phrase ("conversion tracking for tour-request forms")')
  assert(/AI FAQ chatbot/.test((it.find(i => i.key === 'chatbot') || {}).posting_words || ''), 'the chatbot item is the client\'s "custom AI FAQ chatbot"')
  assert(V.postingScopeItems(P28627).length === 1, `28627 (electrician one-liner) lists 1 item (${V.postingScopeItems(P28627).map(i => i.label)})`)
  const audit = V.postingScopeItems('Google Ads audit for my account').length
  assert(audit >= 1 && audit <= 2, `"Google Ads audit for my account" lists 1-2 items (${audit})`)
  assert(V.postingScopeItems('We need schema markup and structured data on our blog').filter(i => i.key === 'ai_search').length === 1, 'synonyms merge: schema markup + structured data = one item')
  assert(V.postingScopeItems('Set up GA4, GTM and conversion tracking for our forms').length === 1, 'synonyms merge: GA4 + GTM + conversion tracking = one item')
  assert(!V.postingScopeItems('Google Ads audit\nAudit and optimize Google Ads for our Shopify store').some(i => i.key === 'store'), 'a platform named as context ("our Shopify store") is not a piece of work')
  assert(V.postingScopeItems('Shopify developer to redesign our theme and fix speed').some(i => i.key === 'store'), 'a platform with development words is a piece of work')
  assert(V.postingScopeItems('WordPress developer needed').some(i => i.key === 'wordpress'), 'a platform in the title counts')
  assert(!V.postingScopeItems('Google Ads manager. Weekly reporting expected.').some(i => i.key === 'reporting'), '"weekly reporting" inside management is not its own piece of work')
  assert(V.postingScopeItems('Build a Looker Studio dashboard for our ads').some(i => i.key === 'reporting'), 'a Looker Studio dashboard build is a piece of work')
  assert(!V.postingScopeItems('Google Ads expert\nOur landing page is fine, please review the account.').some(i => i.key === 'landing'), 'a landing page mentioned in passing is not a piece of work')
  assert(V.postingScopeItems('Build a high-converting landing page and run Google Ads').some(i => i.key === 'landing'), 'building a landing page is a piece of work')
  assert(V.postingScopeItems('SEO for our clinic. We need local SEO and backlinks.').every(i => i.key !== 'seo'), 'a bare "SEO" folds into the specific SEO items the posting names')
  assert(Array.isArray(V.SCOPE_LEXICON) && V.SCOPE_LEXICON.length >= 20, 'the lexicon is one exported table')
  assert(V.postingIsMultiPart(P28883) && !V.postingIsMultiPart(P28627), 'postingIsMultiPart: 28883 yes, 28627 no')

  // ── 19.3: the record-only check ──
  const miss = V.scopeItemsMissing(L28883, P28883)
  assert(miss.includes('chatbot'), `the flagged 28883 letter misses the chatbot (${miss.join(', ')})`)
  assert(!miss.includes('WordPress') && !miss.includes('AEO/GEO'), 'it does name WordPress ("I make the WordPress changes myself") and AI search ("AI search tools can read"), so those do not fire')
  assert(V.scopeItemsMissing(AUDITOR, P28883).length === 0, `the auditor's reference letter names every item (${V.scopeItemsMissing(AUDITOR, P28883).join(', ')})`)
  const codes = V.lettersV2Checks(L28883, { postingText: P28883 })
  assert(codes.some(c => /^scopeItemsMissing: .*chatbot/.test(c)), `lettersV2Checks: the check text names the missing items (${codes.find(c => /^scopeItemsMissing/.test(c))})`)
  assert(!V.lettersV2Checks(AUDITOR, { postingText: P28883 }).some(c => /^scopeItemsMissing/.test(c)), 'lettersV2Checks: no scopeItemsMissing on the auditor letter')
  assert(V.scopeItemsMissing('Happy to help with Google Ads for your electrical company. Are ads running already?\n\nArtem', P28627).length === 0, 'a one-item posting whose letter names it does not fire')
  assert(V.scopeItemsMissing('Count me in. What budget are you planning?\n\nArtem', P28627).join() === 'Google Ads', 'a letter that never names the one item fires with it')
  assert(V.scopeItemsMissing('I will run the citation and backlink work for your single-location site and Google Business Profile.\n\nArtem', 'Local SEO Specialist\nWe need local SEO and Google Business Profile optimization.').length === 0, 'proof 28097: "citations" / "single-location site" name the local SEO work')
  assert(V.scopeItemsMissing('', P28883).length === 0 && V.scopeItemsMissing(L28883, '').length === 0, 'no letter or no posting: nothing fires')
  const conv = V.scopeItemsMissing('You get a faster site, local SEO, schema, FAQs and AEO/GEO, tour tracking and the chatbot, all in WordPress.\n\nArtem', P28883)
  assert(conv.join() === 'conversion', `each part of a merged item is checked: speed named, conversion not -> "conversion" (${conv.join(', ')})`)
  assert(V.scopeItemsMissing('Cost per conversion fell 92% for FridgeFix. Faster site, local SEO, schema, FAQs, AEO/GEO, tracking, chatbot, WordPress.\n\nArtem', P28883).join() === 'conversion',
    'a case figure ("cost per conversion") does not count as naming the conversion work')
  // telemetry keeps the bare name, the run list (fired_checks, the flag strip) the detail
  assert(/const _names = list\.map\(n => String\(n\)\.replace\(\/\^\(\[A-Za-z\]\+\): \.\*\$\/s, '\$1'\)\)/.test(SRC) && /checks: _names/.test(SRC), '_recordViolations posts "scopeItemsMissing" to telemetry, the detail stays in fired_checks')

  // ── 19.3: the prompts ──
  const note = V.scopeItemsNote(P28883, { title: T28883 })
  assert(/^SCOPE THE CLIENT LISTED \(name every item, in the client's words\):/.test(note), 'the block is headed "SCOPE THE CLIENT LISTED (name every item, in the client\'s words):"')
  assert(it.every(i => note.includes(i.posting_words)), 'it lists every item in the client\'s words')
  assert(/NOTHING SKIPPED SILENTLY/.test(note) && /one compact line that names them/.test(note) && /sequence or run them/.test(note) && /receive line says what the client gets for THEIR list/.test(note), 'it carries the rules: every item named, the compact line, sequencing, the receive line maps to their list')
  assert(/THE TITLE is "WordPress Developer and SEO Specialist": name the WordPress work and the SEO/.test(note), 'the headline ask in the title is named (WordPress AND the SEO)')
  assert(note.includes(V.CHATBOT_SETUP_FACT) && /proof line comes from the client's other items/.test(note), 'a chatbot posting gets the chatbot fact and "proof from the other items"')
  assert(!/on a call/.test(note), 'the not-offered clause never offers a call (Rule 2: no live calls)')
  assert(V.scopeItemsNote(P28627, { title: 'Google Ads specialist for electrician in USA' }) === '', 'a one-item posting gets no scope block (its letter keeps the Task 18 shape)')
  const meta = V.scopeItemsNote('Google Ads and Meta ads manager\nRun our Google Ads and Facebook ads, set up GA4 tracking.', { title: 'Google Ads and Meta ads manager' })
  // Task 24.7: Meta in the title is a main part of the job (one true thing about it); a small side item keeps the clause
  assert(/META ADS IS A MAIN PART OF THIS JOB and no case is on record/.test(meta) && !/scope the Meta/.test(meta), 'a not-offered lane that is half the job gets one true thing about it, not a brush-off')
  const mail = V.scopeItemsNote('Google Ads and email flows\nRun our Google Ads, set up GA4 tracking and a small Klaviyo email flow.', { title: 'Google Ads and email flows' })
  assert(/Not in ARTEM'S BUSINESS FACTS or the proven lanes: "[^"]*Klaviyo[^"]*"/.test(mail) && /I'd scope the [^"]+ with you before quoting it/.test(mail), 'an item not on record is addressed in one clause, never skipped')
  assert(/scopeItemsNote\(`\$\{job\.title \|\| ''\}\\n\$\{fullDescription\}`, \{ title: job\.title \|\| '' \}\)/.test(SRC.slice(SRC.indexOf('const _lettersV2Block = ['), SRC.indexOf('const _lettersV2Block = [') + 1200)), 'the standard letter gets the block (next to the Letters v2 rules)')
  assert(/const _scope = scopeItemsNote\(/.test(SRC) && /if \(_scope\) effectiveSuffix \+= /.test(SRC), 'the chat edit gets the block')
  const sr = S.buildShortReplyPrompt({ title: T28883, postingText: P28883.split('\n').slice(1).join('\n'), rule: 3 })
  assert(sr.system.includes('SCOPE THE CLIENT LISTED') && /60-130 words/.test(sr.system) && /over 130, cut/.test(sr.system), 'a Short reply on a multi-part posting gets the scope block and a 130-word cap')
  const sr2 = S.buildShortReplyPrompt({ title: 'Google Ads specialist for electrician in USA', postingText: P28627.split('\n').slice(1).join('\n'), rule: 3 })
  assert(!sr2.system.includes('SCOPE THE CLIENT LISTED') && /60-110 words/.test(sr2.system) && /over 110, cut/.test(sr2.system), 'a simple posting keeps the 60-110 Short reply shape, no scope block')
  const w120 = Array.from({ length: 118 }, (_, i) => (i === 0 ? 'Tracking' : 'word')).join(' ') + '?\n\nArtem'
  assert(!S.shortReplyChecks(w120, { postingText: P28883 }).includes('shortReplyLengthOff'), 'shortReplyLengthOff: 120 words is fine on a multi-part posting')
  assert(S.shortReplyChecks(w120, { postingText: P28627 }).includes('shortReplyLengthOff'), 'shortReplyLengthOff: 120 words is still too long on a simple posting')
  assert(V.shortMaxWords(P28883) === 130 && V.shortMaxWords(P28627) === 110, 'shortMaxWords: 130 multi-part, 110 otherwise')
  const vague5 = 'Help with my plumbing site\nI need a WordPress redesign, local SEO, Google Ads, link building and someone to build a landing page.'
  assert(V.postingIsVague(vague5) && V.postingScopeItems(vague5).length >= 5 && /at most 150 words/.test(V.vaguePostingNote(vague5)), 'a thin posting with 5+ items may run to 150 words')
  assert(/at most 130 words/.test(V.vaguePostingNote(P28627)), 'a thin one-item posting keeps 130')

  // ── 19.4 ──
  assert(/CHATBOT \(owner, 2026-12-14\): \$\{CHATBOT_SETUP_FACT\}/.test(SRC.slice(SRC.indexOf('function buildArtemFactsBlock'), SRC.indexOf('function buildArtemFactsBlock') + 5000)), 'ARTEM\'S BUSINESS FACTS carries the chatbot fact (standard with facts, chat, Short reply, screening answers)')
  assert(/NO case on record: never claim a past chatbot project, never write 'I've built\/set up chatbots before'/.test(V.CHATBOT_SETUP_FACT), 'the fact forbids claiming past chatbot work')
  const chatLetter = 'You listed WordPress, speed and conversion, local SEO, AEO/GEO schema and FAQs, and tour-request tracking. The FAQ chatbot would answer only from your hours, tuition and policies, and send parents to a person on the phone or a tour booking.\n\nArtem'
  assert(!V.mentionsAiOrHuman('the FAQ chatbot would answer only from your hours, tuition and policies', P28883), 'mentionsAiOrHuman: "the FAQ chatbot would answer only from your hours, tuition and policies" on 28883 does NOT fire')
  assert(!V.mentionsAiOrHuman(chatLetter, P28883), 'mentionsAiOrHuman: a chatbot guardrail sentence that says "a person" does not fire on a chatbot posting')
  assert(V.mentionsAiOrHuman("I'm a real person, not a bot. " + chatLetter, P28883), 'mentionsAiOrHuman: a disclaimer about Artem still fires on a chatbot posting')
  assert(V.mentionsAiOrHuman('A real person reads every account, not a bot.', P28627), 'mentionsAiOrHuman: unchanged on a posting with no AI deliverable')
  assert(/does NOT cover the client's own requested work/.test(V.LETTERS_V2_RULES) && /AI FAQ chatbot, AI search tools/.test(V.LETTERS_V2_RULES), 'LETTERS_V2_RULES (generator, chat, Short reply): the AI ban is about Artem / the letter, not the client\'s deliverables')
  assert(/the client's own AI deliverables \(an AI chatbot, AI search tools\) are work you name plainly/.test(sr.system), 'the Short reply facts line says the same')
  assert(!/Never write anything about AI, bots or being human\./.test(SRC), 'the screening-repair call no longer bans the word AI outright')
  const A = read('frontend', 'src', 'lib', 'analyseJob.js')
  assert(V.postingAsksChatbot(P28883) && !V.postingAsksChatbot(P28627), 'postingAsksChatbot: 28883 yes, 28627 no')
  assert(/if \(postingAsksChatbot\(`\$\{job\.title \|\| ''\}\\n\$\{fullDescription\}`\)\) mandatoryFlags\.push\(\{ show: CHATBOT_SHOW_LINE, note: CHATBOT_ANALYSER_FLAG \}\)/.test(A), 'the analyser gets the chatbot flag as a mandatory flag')
  assert(V.CHATBOT_ANALYSER_FLAG === 'Chatbot: Artem can set it up; no case on record, so offer it without claiming past work.', 'the flag text is the one the task gives')
  assert(/CAPABLE, NO CASE ON RECORD\. A chatbot request is NOT outside Artem's scope/.test(A) && /never lower the score for a chatbot item alone/.test(A), 'the analyser prompt: capable, no case on record, no score cut for a chatbot alone')
  const H = await lib('analyserHints.js')
  assert(H.isLetterHint(V.CHATBOT_ANALYSER_FLAG), 'the chatbot flag reaches the letter as an analyser hint')
  assert(H.isLetterHint(V.CHATBOT_SHOW_LINE) && !/offer it without claiming/.test(V.CHATBOT_SHOW_LINE), 'Task 24.3: the shown chatbot line is plain and still reaches the letter as a hint')

  // ── 19.2: the frontend side ──
  assert(/fetch\(`\/letters\/variant-suggestion\?job_id=\$\{encodeURIComponent\(job\.id\)\}&scope_items=\$\{_scopeCount\}`\)/.test(SRC), 'the suggestion request carries the scope count')
  assert(/\}, \[job\?\.id, job\?\.last_analysis_at, _scopeCount\]\)/.test(SRC), 'the suggestion is refetched when the analysis lands (it was fetched on open only, before a fresh job had a score)')
  assert(/Why: \$\{variantSuggestion\.reason \|\| 'n\/a'\}/.test(SRC), 'the chip tooltip shows the reason')
  assert(/variant_reason: variantSuggestion\?\.suggested \? \(variantSuggestion\.source \|\| 'alternation'\) : null,\n\s+observation_source/.test(SRC), 'a Short reply records the suggestion\'s reason')
  const CARD = read('frontend', 'src', 'components', 'LettersExperimentCard.jsx')
  assert(/Multi-part, standard by rule: \{\(data\.multi_part \|\| \{\}\)\.n \|\| 0\}/.test(CARD), 'the Dashboard card shows the multi-part count line')

  console.log(`\n${bad ? bad + ' FAILED' : 'all passed'}`)
  process.exit(bad ? 1 : 0)
})()
