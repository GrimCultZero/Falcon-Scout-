// Task 23 (owner, 2026-12-17 / 12-21): letter clean-ups, and the analyser's "no agencies" / brand-new-client guards.
// Run: node tests/letters-v2-cleanup.test.js
const fs = require('fs');
const path = require('path');
const { pathToFileURL } = require('url');

let bad = 0;
const assert = (ok, msg) => { if (!ok) bad++; console.log(`${ok ? 'PASS' : 'FAIL'}  ${msg}`); };
const ROOT = path.join(__dirname, '..');
const lib = (f) => import(pathToFileURL(path.join(ROOT, 'frontend', 'src', 'lib', f)).href);
const src = fs.readFileSync(path.join(ROOT, 'frontend', 'src', 'components', 'JobDetail.jsx'), 'utf8').replace(/\r\n/g, '\n');

const P29827 = 'SEO Expert for Auto Repair Website\nSummaryI need an individual SEO expert to improve my auto repair business website. I prefer to work directly with a freelancer rather than an agency, so I’m looking for someone who can take ownership of the project and focus on practical optimization. The work should include improving site structure, identifying and fixing technical issues, and helping the site perform better in local search. Please share relevant experience with similar businesses and your approach to ongoing SEO improvements. I\'d also like this person to be able to implement the changes on my Wordpress website.';
const L29827 = `You want someone to own this and make the changes in WordPress, so I'd start with your site structure: how the service pages are organized and what each one targets for local search.

I'm an individual SEO freelancer, not an agency, and I do the work myself: you get a prioritized technical audit with the exact URLs and fixes, and I implement them in WordPress.

Closest example is Golden State Trailers (US, attached in profile highlights): localized landing pages that lifted organic traffic 350%.

Is your Google Business Profile already set up?

Artem`;
const P28992 = 'Technical SEO & AEO Specialist for Biopharma Consulting Firm (WordPress)\nWe help biotech and pharmaceutical companies with regulatory strategy. We need a technically strong SEO/AEO specialist who can audit, fix, and maintain the technical side of the site.\n\nPlease begin your proposal with the word "Lifecycle." Generic proposals will not be considered.\n\nScope: full audit with prioritized findings, implementation (directly or with our web developer), and monthly reporting for the first 3 to 6 months.\n\nScreening questions:\n\n1) Describe one or two life sciences, pharma, CRO, or technical B2B clients you\'ve worked with, and the results you achieved.\n\n2) How would you approach the first 30 days?\n3) What results would you consider realistic at 3, 6, and 12 months for a firm like ours?';
const P27092 = 'Meta / Google Ads Manager for Finance App\nWe\'re looking for a Meta Ads specialist to manage a low-touch account for a finance app. The campaigns are already live and running.\n\n**To apply, answer these:**\n1. What finance accounts have you run, and what did leads or applications cost?\n2. How do you target when you\'re restricted by the special ad category?\n3. Send 2 finance ad creatives you made.\n\nStart your application with "FINANCE" so we know you read this.';

(async () => {
  const C = await lib('letterCleanup.js'), L = await lib('lettersV2.js'), G = await lib('letterGuards.js');
  const K = await lib('caseLedger.js'), Q = await lib('screeningQuestions.js'), A = await lib('analyseJob.js'), S = await lib('shortReply.js');

  // ═══ 23.1 postingWantsSoloWorker ═══
  for (const t of ['No agencies.', 'Freelancers only please.', 'Individuals only.', 'No subcontracting.', 'No outsourcing.', 'Do not delegate this work.', 'You will do the work yourself.',
    'The person must do the work personally.', 'Looking for a solo freelancer.', 'I want one person, not a team.', 'Will you do the work yourself, or will a team member?', 'Agencies need not apply.', P29827])
    assert(C.postingWantsSoloWorker(t), `solo: ${t.slice(0, 60)}`);
  for (const t of ['Our agency needs a Google Ads specialist.', 'Agency experience a plus.', "You'll work with our team.", 'No agency experience needed.', 'A direct line to the team, no agency layers.',
    'An agency or team (not a solo freelancer).', 'You may be a solo freelancer or a small team.', 'I am a solo practitioner lawyer.', 'What did you personally do to acquire clients?',
    'You do not need to do everything yourself.', 'We are a brand, looking to replace our agency.', 'An execution-only freelancer will not fit.', 'Agencies and senior freelancers only.', P28992, P27092])
    assert(!C.postingWantsSoloWorker(t), `not solo: ${t.slice(0, 60)}`);

  assert(C.selfClaimUnasked('I make the account changes myself.', P27092).length === 1, 'selfClaimUnasked fires on "myself"');
  assert(C.selfClaimUnasked("I'm Artem, 12 years in technical SEO, and I do this work myself.", P28992).length === 1, 'the 29275 correction sentence fires');
  assert(C.selfClaimUnasked('I do the work myself.', P29827).length === 0, 'asked for: no flag');
  assert(C.selfClaimUnasked('The account changes are made in the account; site fixes go to your developer as tickets.', P27092).length === 0, 'the replacement wording is clean');
  assert(C.selfClaimUnasked('The audit is done entirely by hand.', P27092).length === 0, '"by hand" is about the audit, not a self-claim');
  assert(!/what Artem does himself|I make the account changes myself/.test(L.LETTERS_V2_RULES), 'the old "what Artem does himself" rule is gone');
  assert(!/himself/.test(L.scopeItemsNote('SEO and Google Ads help\nWe need SEO, Google Ads and conversion tracking.', { title: 'SEO and Google Ads help' })), 'the title rule no longer says "himself"');
  assert(!/himself/.test(L.adsIntentNote('fix')), 'the fix-intent note no longer says "himself"');
  assert(!/I run every audit myself/.test(src) && !/offering to start with a hands-on audit/.test(src) && !/doing the work himself/.test(src), 'JobDetail.jsx carries no self-claim source');
  assert(/says nothing about it/.test(C.soloWorkerNote(P27092)) && /ONE short line/.test(C.soloWorkerNote(P29827)) && /never in the first two sentences/.test(C.soloWorkerNote(P29827)), 'the per-posting note, both ways');
  assert(/your developer as tickets/.test(C.soloWorkerNote(P28992)) && /mentions no developer/.test(C.soloWorkerNote('Google Ads\nManage my ads.')), 'the split only when the posting has a developer / team');

  // ═══ 23.2 / 23.11 the analyser guards ═══
  assert(C.postingExcludesAgencies(P29827).phrase === 'freelancer rather than an agency', '29827 softer wording matches');
  const ap = { verdict: 'APPLY', score: 8, flags: ['x'] };
  const na = A.applyNoAgencyGuard(ap, P29827);
  assert(na.parsed.score === 6 && na.parsed.verdict === 'MAYBE' && na.parsed.flags[0] === A.NO_AGENCY_FLAG && na.events[0] === 'noAgencyDeduction', '8 -> 6, APPLY -> MAYBE, the flag');
  assert(A.applyNoAgencyGuard({ verdict: 'APPLY', score: 9 }, 'No agencies').parsed.verdict === 'APPLY', '9 -> 7 stays APPLY');
  assert(A.applyNoAgencyGuard({ verdict: 'SKIP', score: 1 }, 'No agencies').parsed.score === 0 && A.applyNoAgencyGuard({ verdict: 'SKIP', score: 0 }, 'No agencies').parsed.score === 0, 'never below 0');
  assert(A.applyNoAgencyGuard(ap, 'Our agency needs help').parsed === ap, 'no match: untouched');
  const NEW = { payment_verified: false, client_spend: '$0', client_total_spent_detail: '$0 total spent', client_review_count: 0 };
  const cap = A.applyNewClientCap(ap, NEW);
  assert(cap.parsed.score === 6 && cap.parsed.verdict === 'MAYBE' && cap.events[0] === 'newClientScoreCapped' && cap.parsed.flags.includes('x'), '23.11: 8 -> 6 MAYBE, flags kept');
  assert(A.applyNewClientCap({ verdict: 'MAYBE', score: 5 }, NEW).events.length === 0, 'never raises');
  for (const [k, v] of [['payment_verified', true], ['payment_verified', null], ['client_total_spent_detail', '$2.6K total spent'], ['client_total_spent_detail', '$0.5K total spent'], ['client_review_count', 2], ['client_review_count', null]])
    assert(!A.isUnverifiedNewClient({ ...NEW, [k]: v }), `not a brand-new unverified client: ${k}=${v}`);
  assert(A.applyNoAgencyGuard(cap.parsed, P29827).parsed.score === 4, '29827: cap 6, then -2 = 4');
  // the real analyser path, with a stubbed model answer
  const fakeFetch = async (u) => ({ ok: true, status: 200, json: async () => String(u).startsWith('/claude') ? { content: [{ type: 'text', text: JSON.stringify({ verdict: 'APPLY', score: 8, reasons: ['r'], flags: [] }) }] } : [] });
  const seen = [];
  const r = await A.runJobAnalysis({ id: 1, title: 'SEO Expert for Auto Repair Website', description_full: P29827, client_country: 'United States', ...NEW },
    { deps: { fetch: fakeFetch, rulesForAnalyser: () => [], recordViolations: (s, j, e) => seen.push(...e) } });
  assert(r.parsed.score === 4 && r.parsed.verdict === 'MAYBE' && seen.includes('newClientScoreCapped') && seen.includes('noAgencyDeduction'), 'runJobAnalysis applies both, last');

  // ═══ 23.3 a stray label line ═══
  const strip = (t, req, ctx) => G.stripUnrequestedOpenerWord(t, req, ctx).text;
  assert(strip("FINANCE\n\nI'll run your campaigns.", null) === "I'll run your campaigns.", '"FINANCE" goes when nobody asked for it');
  assert(strip("Lifecycle\n\nI'm Artem and more.", null) === "I'm Artem and more.", '"Lifecycle" goes when nobody asked for it');
  assert(strip("Email Marketing\n\nI'd start here.", null, { labels: ['Email Marketing'] }) === "I'd start here.", "the posting's own category label goes");
  for (const t of ['Hi\n\nI would start here.', 'Hello Sarah\n\nI would start here.', "Tracking first.\n\nThen the ads.", 'Artem\n\nx y z', "I'd start with SEO\n\nnext"]) assert(strip(t, null, { labels: ['SEO'] }) === t, `kept: ${JSON.stringify(t.slice(0, 24))}`);
  const i132 = L.classifyPostingInstructions(P28992), i134 = L.classifyPostingInstructions(P27092);
  assert(L.requiredStartPhrase(i132) === 'Lifecycle' && L.requiredStartPhrase(i134) === 'FINANCE', 'postings 28992 and 27092 ASK for these words');
  assert(strip("Lifecycle\n\nI'm Artem.", 'Lifecycle') === "Lifecycle\n\nI'm Artem." && strip("Finance\n\nx y", null, { requested: true }) === 'Finance\n\nx y', 'a word the client asked for is never removed');

  // ═══ 23.4 the label colon ═══
  const fix = (t) => G.repairDoubleParenOrphan(t).text;
  assert(fix('Golden State Trailers (attached in profile highlights):, a US B2B manufacturer') === 'Golden State Trailers (attached in profile highlights), a US B2B manufacturer', '"):," -> "),"');
  assert(fix('Derma Solution (attached as PDF): is a YMYL medical site') === 'Derma Solution (attached as PDF) is a YMYL medical site', '"): is" -> ") is"');
  const okLabel = 'FridgeFix (attached in profile highlights): Rebuilt the account. -92% cost per conversion.';
  assert(fix(okLabel) === okLabel, 'a normal entry keeps its colon');
  assert(/const _glue = /.test(src), 'the source (_splitCrammedCaseStudies) writes no colon in front of a comma or a verb');

  // ═══ 23.5 the case limit ═══
  const n132 = C.caseLimitNote(P28992), n135 = C.caseLimitNote(P27092, { openerCaseId: 'chronocash' });
  assert(C.caseAllowance(P28992).limit <= 2 && /WHOLE letter/.test(n132) && /does not raise the limit/.test(n132), `28992: limit ${C.caseAllowance(P28992).limit}, across the answers`);
  assert(/exactly ONE case/.test(n135) && /ChronoCash opens this letter: it counts/.test(n135) && /never written again/.test(n135) && /No second case/.test(n135), '27092 with the ChronoCash opener: it is the one case');
  assert(!/put the case in THAT answer/.test(n135) && /put the case in THAT answer/.test(n132) && /appears exactly ONCE, in the opener/.test(src), 'with an opener case the note never sends the name into an answer');
  assert(C.caseAllowance('SEO\nSEO help. Share at least 5 detailed case studies.').limit === 5, 'an explicit number still wins');
  const sq = Q.screeningFromJob({}, P28992);
  const block = Q.screeningPromptBlock(sq);
  assert(sq.questions.length === 3 && sq.questions[0].title === '' && /Describe one or two/.test(sq.questions[0].text), 'a long instruction is the question, not a title to echo');
  assert(!/and the case-study volume cap\)/.test(block) && /CASE LIMIT FOR THIS LETTER still holds/.test(block), 'the screening block no longer overrides the case limit');
  assert(!/EVERY ANSWER LEADS WITH A NAMED CASE/.test(src) && !/must still cite 1-2 OTHER relevant cases/.test(src), 'house style d) and the Digit Bomb block no longer ask for more cases');
  assert(/Derma Solution/.test(C.casesAlreadyNamedNote('Derma Solution is a case.')) && C.casesAlreadyNamedNote('nothing') === '', 'the repair call is told which cases are in the letter');
  const LS = { questions: [{ n: 1, title: '', text: 'Describe your local SEO results.' }], casesAsked: 0 };
  assert(Q.ensureLocalSeoResultsAnswer('Text only.\n\nArtem', LS).inserted === true, 'the local-SEO answer is still inserted when no case is there');
  assert(Q.ensureLocalSeoResultsAnswer('Golden State Trailers grew.\n\nArtem', LS).inserted === false && Q.ensureLocalSeoResultsAnswer('Derma Solution and Oxytec grew.\n\nArtem', LS).inserted === false, '... never a second time, never past the limit');

  // ═══ 23.6 no admissions, one offer ═══
  const a132 = "1. Describe one or two life sciences, pharma, CRO, or technical B2B clients you've worked with, and the results you achieved.: I haven't worked with a CRO or pharma company, but my closest match is Derma Solution, a US medical-skincare client I've worked with since June 2022. Organic search users grew from 357 to 7,001.";
  const f132 = G.cleanInsertedAnswer(a132);
  assert(!/haven't worked/.test(f132) && /^1\. Describe one or two.*achieved: My closest match is Derma Solution, a US medical-skincare client/.test(f132), `generation 132's answer: ${f132.slice(0, 190)}`);
  assert(!/haven't/.test(G.stripAdmissions("1. Clients: I haven't worked with a pharma company. My closest match is Derma Solution.").text) && /^1\. Clients: My closest match/.test(G.stripAdmissions("1. Clients: I haven't worked with a pharma company. My closest match is Derma Solution.").text), 'a whole-sentence admission goes, the label stays');
  assert(G.stripAdmissions("1. Finance accounts: I don't have a finance account to name. The closest lead-gen work is that same account.").text === '1. Finance accounts: The closest lead-gen work is that same account.', '27092 proof letter: "I don\'t have a finance account to name" goes, the label stays');
  assert(G.stripAdmissions("I don't have your account data to name the leak yet.").removed.length === 0, '... a line about THEIR account stays');
  assert((src.match(/cleanInsertedAnswer\(/g) || []).length === 2, 'both repair calls clean their answers before the insert');
  const PLAN = 'I can prepare a custom 3-month SEO promotion plan within 2 working days.', AUD = "I'd start with a full technical SEO audit.";
  assert(C.planOfferUnasked(`${AUD}\n${PLAN}`, P28992) === 'plan-and-audit' && C.planOfferUnasked(PLAN, P28992) === 'plan-unasked' && C.planOfferUnasked(AUD, P28992) === '', 'two offers / an unasked plan fire, one audit does not');
  assert(C.planOfferUnasked(PLAN, 'SEO\nPlease include your 3-month SEO plan.') === '' && /never offer the 3-month/.test(C.oneOfferNote(P28992)) && /the posting asks for a plan/.test(C.oneOfferNote('SEO\nPlease include your 3-month SEO plan.')), 'a plan the posting asks for is the offer');
  assert(!/you MUST include BOTH/.test(src) && !/A job offers BOTH the audit and the plan/.test(src), 'the "include both" rule is gone');

  // ═══ 23.7 never "not an agency" ═══
  const s7 = G.stripAdmissions ? C.stripNotAgencyClaims(L29827) : null;
  assert(C.notAgencyClaims(L29827).length === 1 && C.notAgencyClaims(s7.text).length === 0 && s7.text.includes("I'm an individual SEO freelancer, and I do the work myself: you get"), `29827: ${s7.text.split('\n\n')[1].slice(0, 80)}`);
  const na7 = (t) => C.stripNotAgencyClaims(t).text;
  assert(na7("I'm not an agency, so you'd work with me directly. Next line stays.") === "You'd work with me directly. Next line stays.", 'a leading claim goes');
  assert(na7("I'm not an agency. I'd start with tracking.") === "I'd start with tracking.", 'a sentence that is only the claim goes');
  assert(na7('You get one specialist (not an agency) on the account.') === 'You get one specialist on the account.', 'in brackets');
  const keep = "Your last agency left broken tags. I'd keep the agency account history.";
  assert(na7(keep) === keep && C.notAgencyClaims("You'd work with me directly, and I make the changes in WordPress.").length === 0, "the client's own agency and the allowed line are untouched");

  // ═══ 23.8 the Map Pack claim ═══
  for (const t of ['Programmatic local SEO: Top Map Pack in 70+ cities.', 'City-Silo / Map Pack ranking across 70+ cities', 'I ran a programmatic local SEO rollout that pushed a multi-location brand into the top of the map pack across 70+ US cities - GBP']) {
    const o = K.scrubStaleFacts(t);
    assert(!/70\+/.test(o) && /72 state\/city landing pages/.test(o) && K.scrubStaleFacts(o) === o, `scrubbed: ${o.slice(0, 90)}`);
  }
  assert(K.scrubStaleFacts('Maintain Google Business Profiles in the local map pack across multiple US markets') === 'Maintain Google Business Profiles in the local map pack across multiple US markets', "a client's own map-pack text stays");
  assert(!/70\+ cities/.test(fs.readFileSync(path.join(ROOT, 'frontend', 'src', 'lib', 'analyseJob.js'), 'utf8')), 'the analyser prompt no longer says it');

  // ═══ 23.9 service first ═══
  const HOME = 'SEO for a home services company\nWe need local SEO for our plumbing and appliance repair website.';
  assert(C.proofLaneMismatch('FridgeFix (attached in profile highlights): -92% cost per conversion.', HOME).join() === 'fridgefix', 'SEO posting + FridgeFix fires');
  assert(C.proofLaneMismatch('Golden State Trailers (attached in profile highlights): +350% organic traffic.', HOME).length === 0, 'SEO posting + Golden State Trailers does not');
  assert(C.proofLaneMismatch('Derma Solution grew.', 'Google Ads manager\nManage our Google Ads.').join() === 'derma-solution' && C.proofLaneMismatch('Skin Reboot grew.', 'Google Ads manager\nManage our Google Ads.').length === 0, 'the reverse fires; Skin Reboot is both');
  assert(C.proofLaneMismatch('FridgeFix and Derma Solution.', 'SEO and Google Ads\nWe need SEO and Google Ads.').length === 0, 'a mixed posting takes both lanes');
  assert(C.proofLaneMismatch(L29827, P29827).length === 0, '29827 cites Golden State Trailers: fine');

  // ═══ 23.10 the opener ═══
  assert(C.openerRestatesBrief(L.leadSentence(L29827), P29827), 'the 29827 opener fires');
  assert(!C.openerRestatesBrief("I'd start by checking whether each repair service has its own page that can rank locally.", P29827), 'a first check does not');
  assert(C.openerRestatesBrief('I can improve your site structure, fix technical issues and help the site perform better in local search.', P29827), 'a paraphrase of the request fires');

  // ═══ the wiring ═══
  const codes = L.lettersV2Checks(L29827, { postingText: P29827 });
  assert(codes.includes('notAgencyClaim') && codes.includes('openerRestatesBrief') && !codes.includes('selfClaimUnasked'), `29827 codes: ${codes.join(', ')}`);
  assert(L.lettersV2Checks("Lifecycle\n\nI'd check robots.txt first.", { postingText: P28992 }).includes('openerRestatesBrief') === false, 'a requested code word is not read as the opener');
  assert((src.match(/cleanupNotes\(/g) || []).length >= 4, 'cleanupNotes goes to the letter, the repair calls and the chat');
  const sp = S.buildShortReplyPrompt({ title: 'SEO Expert for Auto Repair Website', postingText: P29827, rule: 3 });
  assert(/WHO DOES THE WORK ON THIS POSTING/.test(sp.user) && /CASE LIMIT FOR THIS LETTER/.test(sp.user), 'and to the Short reply');

  const H = require('./jobDetailHarness.cjs').load();
  const ctx = { job: { id: 1, title: '', keywords: '', category: '' }, _postingAsksRate: false, _hMaxForRateCheck: 0, _protectedProperNouns: [], jobIsRegulatedForStrip: false, _postingTitleDescLower: '', _digitBombCase: null, _postingOnlyLowerForStrips: '', _requiredOpenerPhrase: null, _genFloor: 30 };
  const g = H.runGenerator("Finance\n\nI'd check the pages first.\n\nDerma Solution is a YMYL medical aesthetics site where I fixed robots.txt. Golden State Trailers, a US B2B manufacturer, reached +350% organic traffic.\n\nI'm not an agency, so you'd work with me directly.\n\nArtem", ctx);
  assert(!/^Finance/.test(g) && !/\):\s*(?:,|is\b)/.test(g) && !/not an agency/.test(g), `the whole generator chain: ${JSON.stringify(g.slice(0, 330))}`);

  console.log(bad ? `\n${bad} FAILED` : '\nall passed');
  process.exit(bad ? 1 : 0);
})();
