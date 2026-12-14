// Task 18 (2026-12-14): tone, no lectures, talk to the client.
//   18.1 no lecture openers: NO_LECTURE_RULE in every prompt, record-only lectureOpener
//   18.2 vague postings: postingIsVague + vaguePostingNote (generator, chat edit, Short reply)
//   18.3 case intro matches the count (caseIntroCountMismatch, caseLeadInFor), one conditional offer paragraph
//
// Run: node tests/letters-v2-tone.test.js
const fs = require('fs')
const path = require('path')
const { pathToFileURL } = require('url')

let bad = 0
const assert = (ok, msg) => { if (!ok) bad++; console.log(`${ok ? 'PASS' : 'FAIL'}  ${msg}`) }
const SRC = fs.readFileSync(path.join(__dirname, '..', 'frontend', 'src', 'components', 'JobDetail.jsx'), 'utf8').replace(/\r\n/g, '\n')
const lib = (f) => import(pathToFileURL(path.join(__dirname, '..', 'frontend', 'src', 'lib', f)).href)

const P28627 = 'Google Ads specialist for electrician in USA\nHey,\n\nI need someone to help me with Google marketing for  my electrical company in USA.'
const L28627 = `Electrical work gets searched two ways, urgent repair calls and planned jobs like panel upgrades or EV chargers, and one Google Ads budget can't treat both the same. When they're mixed, an electrician ends up paying emergency-level clicks for people who are only researching.

I have 12 years running Google Ads, Google Premier Partner 2026. For your electrical company I'd split repair, installation and commercial intent into separate campaigns.

A few results from similar work:

FridgeFix (attached in profile highlights): a local repair business in Orange County, California. Cost per conversion fell 92% and conversions grew 1,405% after call and form tracking was set up through GA4 and GTM.

If an account is already running, I'll audit it by hand within 1 working day, with no automated tools or templated report, and send prioritized fixes plus a breakdown of wasted spend. I'm attaching a sample of a recent Google Ads audit so you can see the format and depth.

If you're starting from zero, I'll build and launch it within 5 working days, and I make every account change myself.

Artem`
const P28034 = 'Google Ads Specialist for Beauty Studio\nWe are seeking an experienced Google Ads specialist to manage and optimize existing campaigns for Muse + Maven, a boutique beauty studio in Port Moody, BC. We currently spend about $750 CAD/month and need help improving campaign performance, attracting local clients, increasing appointment bookings, and reducing wasted spend. Responsibilities include auditing and optimizing current campaigns, conducting keyword and competitor research, monitoring performance, maintaining conversion tracking, providing monthly reports, and identifying website SEO opportunities. Experience with beauty, wellness, or local service businesses is preferred. We are looking for a reliable, proactive specialist for a long-term partnership. Please include your experience, previous campaign results, and proposed monthly management fee.'
const P27555 = 'Google Ads Specialist for Shopify\nI run Paradise Canvas Prints, a Shopify store selling nature photography and Christian canvas wall art, primarily to customers in the United States. I am looking for an experienced ecommerce Google Ads specialist to review an existing account, fix the foundations, and potentially take over ongoing management. The campaigns have generated several hundred clicks over approximately two weeks, but no sales or genuine add-to-cart activity. Page views and product views were initially included as primary conversion actions, so the reported conversion totals did not represent purchases. The account includes Search and Performance Max campaigns, with a Shopify feed.'
const P28257 = 'Google Ads Specialist for Clothing Brand\nWe need a freelancer to help launch and manage Google Ads campaigns for our clothing brand. The work includes setting up campaigns, improving targeting, optimizing ad performance, and reporting on results. You should be able to create effective ad strategies, monitor campaign performance, and make data-driven recommendations to improve reach and conversions. Experience supporting e-commerce brands is a plus. This is a part-time project with room for ongoing collaboration.'

;(async () => {
  const V = await lib('lettersV2.js')
  const S = await lib('shortReply.js')

  // ═══ 18.1 lectureOpener ═════════════════════════════════════════════════════════════════════
  assert(V.lectureOpener(L28627, P28627), '18.1 the 28627 opener ("Electrical work gets searched two ways...") fires')
  assert(!V.lectureOpener("At 750 CAD a month in one town, every wasted click is a booking you don't get. I'd start with the search terms.", P28034 + ' 750 CAD'), '18.1 "At 750 CAD a month in one town, ..." on the 28034 posting does not fire')
  assert(!V.lectureOpener('Hundreds of clicks with no real add-to-cart point to tracking that counts page views, not purchases.', P27555), '18.1 "Hundreds of clicks with no real add-to-cart ..." on 27555 does not fire')
  for (const t of [
    'In dentistry, budget usually leaks into brand terms before anyone checks the search terms report.',
    'The usual leak on PPC campaigns is conversion tracking that fires on the wrong events.',
    'With apparel, budget usually slips away on broad match and discount hunters.',
    'Most local businesses overpay for clicks that never call.',
    'For a dental practice, the biggest mistake is bidding on every treatment the same way.',
  ]) assert(V.lectureOpener(t, P28257), `18.1 fires: "${t.slice(0, 60)}"`)
  for (const t of [
    'I can launch Google Ads for your clothing brand.',
    'Happy to help with Google Ads for your electrical company.',
    "Your clothing brand needs a tracked launch before it needs a big budget.",
    'Since the account already spends about $750 CAD/month, the first job is the search terms report.',
  ]) assert(!V.lectureOpener(t, P28257 + ' $750 CAD'), `18.1 does not fire: "${t.slice(0, 60)}"`)
  assert(!V.lectureOpener("For Formula Digital's accounts the leaks are usually the same few.", 'We are Formula Digital, an agency.'), '18.1 a name from the posting ties the sentence')
  assert(V.lettersV2Checks(L28627, { postingText: P28627 }).includes('lectureOpener'), '18.1 lettersV2Checks reports lectureOpener (record-only)')
  assert(V.LETTERS_V2_RULES.includes(V.NO_LECTURE_RULE) && /peer who is about to help, never as a teacher/.test(V.NO_LECTURE_RULE), '18.1 NO_LECTURE_RULE sits in LETTERS_V2_RULES (generator, chat, Short reply)')
  assert(/Sentence 2 follows the same rule/.test(V.NO_LECTURE_RULE), '18.1 the rule covers sentence 2')
  const sp = S.buildShortReplyPrompt({ title: 'T', postingText: P28257, rule: 3 })
  assert(/NEVER a general statement about their industry/.test(sp.system), '18.1 Short reply generated observation: never a general industry statement')
  assert(!/what a symptom or setup like theirs usually means/.test(sp.system), '18.1 Short reply no longer asks for "what a setup like theirs usually means"')
  const spObs = S.buildShortReplyPrompt({ title: 'T', postingText: P28257, rule: 3, observation: 'Your feed has no GTINs.' })
  assert(spObs.system.includes('ARTEM\'S OWN OBSERVATION, typed by him: "Your feed has no GTINs."') && !spObs.system.includes('THIN POSTING'), '18.1/18.2 an owner-typed observation stays sentence 1, no thin-posting override')

  // ═══ 18.2 postingIsVague ════════════════════════════════════════════════════════════════════
  assert(V.postingIsVague(P28627), '18.2 the 28627 one-liner is vague')
  assert(!V.postingIsVague(P28034), '18.2 28034 (budget, account, town, scope) is not vague')
  assert(!V.postingIsVague(P27555), '18.2 27555 (stated problem, account state, numbers) is not vague')
  assert(V.postingIsVague(P28257.split('\n').slice(1).join('\n')), '18.2 28257 (generic scope, no number, no account state, no problem) has no concrete scope signal')
  assert(V.postingIsVague('Summary Need Google Ads help.'), '18.2 a greeting / "Summary" prefix is stripped before measuring')
  assert(!V.postingIsVague('x'.repeat(5) + ' ' + 'We spend $2,000 a month and the ROAS dropped from 4 to 2. '.repeat(8)), '18.2 a long posting with numbers is not vague')
  assert(V.postingBody('Hey,\n\nI need someone.') === 'I need someone.', '18.2 postingBody strips the greeting')
  assert(!V.postingIsVague(''), '18.2 an empty posting is not "vague" (nothing to open on)')
  const note = V.vaguePostingNote(P28627)
  assert(/THIN POSTING/.test(note) && /Do NOT invent an observation/.test(note) && /ONE offer paragraph that covers both cases in one breath/.test(note) && /NOT text to copy/.test(note), '18.2 the note: direct opening, no invented observation, one offer paragraph, model letter labelled as not to copy')
  assert(/at most 130 words/.test(note) && /60-110 words/.test(V.vaguePostingNote(P28627, { short: true })), '18.2 word budgets: ~130 standard, 60-110 Short reply')
  assert(V.vaguePostingNote(P28034) === '', '18.2 no note on a concrete posting')
  const spv = S.buildShortReplyPrompt({ title: 'Google Ads specialist for electrician', postingText: 'I need someone to help me with Google marketing for my electrical company in USA.', rule: 3 })
  assert(spv.system.includes('THIN POSTING') && /60-110 words/.test(spv.system), '18.2 Short reply prompt on a vague posting carries the note')
  assert(!S.buildShortReplyPrompt({ title: 'T', postingText: P28034, rule: 3 }).system.includes('THIN POSTING'), '18.2 Short reply prompt on 28034 does not')
  assert(/vaguePostingNote\(fullDescription\)/.test(SRC), '18.2 the generator block carries the thin-posting note')
  assert(/vaguePostingNote\(job\?\.description_full/.test(SRC), '18.2 the chat edit suffix carries the thin-posting note')

  // ── owner answers, 2026-12-14 ──
  const D28257 = P28257.split('\n').slice(1).join('\n')
  assert(V.postingSaysLaunch(D28257) && V.postingSaysLaunch('I need a new account set up for my store') && !V.postingSaysLaunch('Please review our existing campaigns') && !V.postingSaysLaunch('this is not a new account, we want to optimise'), 'owner 1: postingSaysLaunch reads launch / new build, not an existing account')
  const lnote = V.vaguePostingNote(D28257)
  assert(/SETUP ONLY/.test(lnote) && /NO audit offer/.test(lnote) && /Do NOT ask whether an account or ads already exist/.test(lnote) && !/covers both cases in one breath/.test(lnote), 'owner 1: a launch posting gets the setup-only note, no audit, no account question')
  assert(/covers both cases in one breath/.test(V.vaguePostingNote(P28627)) && !/SETUP ONLY/.test(V.vaguePostingNote(P28627)), 'owner 1: an unknown account state keeps the one-paragraph both-cases offer')
  assert(/count them/.test(lnote), 'owner 1: the standard note tells the model to count words and cut')
  assert(V.postingIsVague('x'.repeat(450)) && !V.postingIsVague('x'.repeat(520)), 'owner 3: the length limit is ~500 characters')
  assert(!V.postingIsVague('Review and optimize existing ad and campaign. LGBTQ+ friendly.'), 'owner 3: a short posting WITH a scope signal ("existing") is not vague')
  assert(V.postingIsVague('I need help with Google ads for my shop'), 'owner 3: short and no scope signal is vague')
  assert(/VARY the wording/.test(note) && /never open every thin-posting letter with "Happy to help"/.test(note) && /not always "Two things decide where I'd start"/.test(note), 'owner 4: the note forbids a fixed opening template')
  assert(!/Happy to help with Google Ads for your electrical company\. Two things decide/.test(note), 'owner 4: the model letter itself no longer carries the stock opening')

  // ═══ 18.3 case intro matches the count ══════════════════════════════════════════════════════
  assert(V.caseIntroCountMismatch(L28627), '18.3 "A few results from similar work:" before ONE case fires caseIntroCountMismatch')
  assert(!V.caseIntroCountMismatch(L28627.replace('A few results from similar work:', 'Closest example:')), '18.3 "Closest example:" before one case does not fire')
  assert(!V.caseIntroCountMismatch(L28627.replace('A few results from similar work:\n\n', '')), '18.3 no intro at all does not fire')
  const TWO = L28627.replace(/(FridgeFix[^\n]*)/, '$1\n\nSkin Reboot (attached as PDF): +693.8% revenue at 17.51 PMax ROAS.')
  assert(!V.caseIntroCountMismatch(TWO), '18.3 a plural intro before TWO cases is right')
  assert(V.lettersV2Checks(L28627, { postingText: P28627 }).includes('caseIntroCountMismatch'), '18.3 lettersV2Checks reports caseIntroCountMismatch')
  assert(V.CASE_LEADINS_SINGULAR.every(l => !/\b(?:few|couple|some|results|wins|examples)\b/i.test(l)), '18.3 no singular lead-in is plural')
  for (let i = 0; i < 8; i++) assert(V.CASE_LEADINS_SINGULAR.includes(V.caseLeadInFor(1, i / 8)), `18.3 caseLeadInFor(1) is singular (pick ${i})`)
  assert(V.CASE_LEADINS_PLURAL.includes(V.caseLeadInFor(2, 0.3)), '18.3 caseLeadInFor(2) is plural')
  assert(!/_HIGHLIGHTS_LEADINS\[Math\.floor/.test(SRC) && (SRC.match(/caseLeadInFor\(/g) || []).length >= 4, '18.3 all three inserts use the count-aware lead-in')
  assert(/CASE_LEADINS_PLURAL\.includes\(prev\)/.test(SRC), '18.3 a plural insert-style lead-in already in the letter is swapped when ONE case is cited')
  assert(/The intro matches the count: with ONE case never/.test(V.LETTERS_V2_RULES), '18.3 prompt rule: the intro matches the count')

  // ═══ 18.3 one conditional offer paragraph ═══════════════════════════════════════════════════
  assert(V.splitConditionalOffers(L28627), '18.3 "If an account is already running..." + "If you\'re starting from zero..." as two paragraphs fires')
  const merged = L28627.replace("Google Ads audit so you can see the format and depth.\n\nIf you're starting from zero", "Google Ads audit so you can see the format and depth. If you're starting from zero")
  assert(!V.splitConditionalOffers(merged), '18.3 one paragraph does not fire')
  assert(!V.splitConditionalOffers('If the budget is $500, I start with Search.\n\nI can audit it first.'), '18.3 an unrelated "If" paragraph does not fire')
  assert(V.lettersV2Checks(L28627, { postingText: P28627 }).includes('splitConditionalOffers'), '18.3 lettersV2Checks reports splitConditionalOffers')
  assert(/ONE OFFER PARAGRAPH FOR BOTH CASES/.test(V.LETTERS_V2_RULES), '18.3 prompt rule: one paragraph for both cases')
  assert(!/If you're starting from zero|If an account is already running/.test(SRC.replace(/WHEN NOT TO OFFER/g, '')), '18.3 no insert writes the second conditional paragraph (the cause is the model, fixed by the prompt rule)')

  // the proof-run letter shape passes every Task 18 check
  const MODEL = "Happy to help with Google Ads for your electrical company. Two things decide where I'd start: are ads already running, and which US cities do your crews cover?\n\nIf an account exists, I'll audit it by hand within 1 working day and show you where money is being wasted, $300 fixed, credited back if we continue. If you're starting from zero, I'll set up Search, Local Services Ads and call tracking, live within 5 working days.\n\nClosest example: FridgeFix, a local repair company in Orange County. Cost per conversion fell 92% once calls and forms were tracked properly (in my profile highlights).\n\nArtem"
  const mc = V.lettersV2Checks(MODEL, { postingText: P28627 })
  assert(!mc.includes('lectureOpener') && !mc.includes('caseIntroCountMismatch') && !mc.includes('splitConditionalOffers'), '18.1-3 the model letter fires none of the Task 18 checks')

  console.log(bad ? `\n${bad} FAILED` : '\nall passed')
  process.exit(bad ? 1 : 0)
})().catch(e => { console.log('FAIL  the suite threw'); console.error(e); process.exit(1) })
