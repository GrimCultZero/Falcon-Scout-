// Task 20 (2026-12-14): the offer and the proof fit the ask.
//   20.1 scope counting: Google Ads + tracking = 1 item, local SEO + Business Profile = 1 item; description_full first
//   20.2 standard letter 150-220 words, cut order in the prompt
//   20.3 no unasked audit on a build posting (prompt, inserts, record-only auditOfferOnBuildPosting); no item count
//   20.4 the proof on a build posting is a build (record-only buildPostingNonBuildProof); "Casa Eleganza.com"
//   20.5 lecture opener: the first TWO sentences, generic cause lists ("it's usually one of four things")
//   20.6 "(attached as PDF)" next to "attached ... (PDF)"; the doubled audit offer; "$1,050 a Month"
//   20.7 no build price / timeline / maintenance figure the posting did not ask for (record-only unaskedBuildPrice)
// The letters G127-G133 are the Task 19 proof generations (scratch copy, 2026-12-14), unchanged.
//
// Run: node tests/letters-v2-fit.test.js
const fs = require('fs')
const path = require('path')
const { pathToFileURL } = require('url')
const H = require('./jobDetailHarness.cjs').load()

let bad = 0
const assert = (ok, msg) => { if (!ok) bad++; console.log(`${ok ? 'PASS' : 'FAIL'}  ${msg}`) }
const read = (...p) => fs.readFileSync(path.join(__dirname, '..', ...p), 'utf8').replace(/\r\n/g, '\n')
const SRC = read('frontend', 'src', 'components', 'JobDetail.jsx')
const SR_SRC = read('frontend', 'src', 'lib', 'shortReply.js')
const lib = (f) => import(pathToFileURL(path.join(__dirname, '..', 'frontend', 'src', 'lib', f)).href)

const P28883 = `WordPress Developer and SEO Specialist\nSummaryI need one WordPress developer and SEO specialist to upgrade my local daycare website into a complete lead-capture system. The work includes improving website speed and conversion performance, strengthening local SEO, and adding AEO/GEO with schema markup and structured FAQs to improve visibility in Google and AI search tools. I also need clean conversion tracking for tour-request forms and a custom AI FAQ chatbot trained on our daycare hours, tuition, curriculum, and policies. The chatbot should include guardrails that direct parents to call or book an in-person tour instead of automated CRM follow-ups.`
const P24950 = `Google Ads & Landing Page Conversion Specialist | Real Estate Lead Generation\nSummaryGoogle Ads & Landing Page Conversion Specialist — Real Estate Buyer Leads\n\nWe are an established real estate brokerage in Newmarket, Ontario, seeking an experienced lead-generation specialist who can improve our Google Ads performance and build conversion-focused landing pages that generate genuine, contactable homebuyer leads.\n\nLaunched Google Search campaigns targeting Townhomes and Detached Homes in Newmarket.\n\nGenerated 187 clicks with approximately CA$574 in advertising spend and a 10.4% CTR.\n\nImplemented Google Analytics 4, Google Tag Manager and conversion events.\n\n1. Campaign & Conversion Audit\n\nReview existing Google Ads campaigns, search terms, targeting, conversion tracking and landing-page performance.\n\nGoogle Ads and GA4 conversion tracking`
const P28815 = `Google Ads Analysis and Maintenance (1)\nSummaryWe’re seeking a freelancer to support our ecommerce brand in Australia with ongoing Google Ads analysis and maintenance. The role includes reviewing current campaigns, identifying performance issues, and recommending improvements to increase efficiency and return on ad spend. You’ll also help maintain campaign structure, monitor performance, and provide clear reporting on results. This is a part-time role for someone who can work independently, communicate clearly, and help improve our advertising strategy over time.`
// 28898: the posting's build list (shortened) and its section 8, verbatim
const P28898_BUILD = `Looking for an Experienced E-commerce Website Developer – Winter Clothing Brand\nSummaryI'm planning to launch a new online winter clothing store and currently looking for a highly skilled and experienced website developer to build a complete, modern, and professional e-commerce platform.\n\nProduct pricing and sale-price displays.\n\nOrder history and tracking functionality.\n\nFast loading speed and optimized performance.\n\nCan recommend the most suitable platform (Shopify, WooCommerce, or custom development).`
const P28898_ASKS = `\n\n8. What to Include in Your Proposal\n\nIf you're interested in this project, please provide:\n\nYour portfolio and previously completed e-commerce websites.\n\nEstimated total development cost.\n\nExpected project completion timeline.\n\nDetails of what's included in your development package.\n\nAvailable maintenance and post-launch support options.`
const P28898 = P28898_BUILD + P28898_ASKS
const G127 = "Tour-request tracking comes first on this daycare site, so every WordPress speed fix, local SEO change and schema addition shows up as actual tour requests instead of guesses. I can run all six pieces myself: WordPress speed and conversion work, local SEO, AEO/GEO schema with structured FAQs, form tracking, and the FAQ chatbot.\n\nI have 12 years in technical SEO, and I build and fix WordPress sites hands-on (ToTheBeauty, EnvieQ and Redwall Mural are live WordPress builds).\n\nFor AI search visibility, my approach is clear entity signals, structured data, E-E-A-T signals and FAQ content that answers parents' questions in plain language. Visibility is then checked by testing those questions in Google and the AI tools over time.\n\nThe chatbot would be a configured tool trained only on your hours, tuition, curriculum and policies, with guardrails that send parents to call or book an in-person tour instead of triggering automated CRM follow-ups.\n\nDerma Solution (case study attached as a PDF) is my closest proof for the speed and schema work: fixing site speed, canonicals and schema markup took organic users from about 357 to 25,989 a month.\n\nI'd start with one manual technical SEO audit of your site, done entirely by hand, covering speed, local SEO, schema and any gaps in form tracking. You get a prioritized findings document, and I make the fixes myself rather than handing your team a to-do list. I'm attaching a sample technical SEO audit so you can see the format and depth.\n\nArtem"
const G128 = "Tour-request tracking goes in first, so every speed, schema and FAQ change after it shows up in tour requests instead of guesswork.\n\nYour list covers WordPress development, speed and conversion, local SEO, schema markup with structured FAQs for AEO/GEO, tour-form tracking and the custom FAQ chatbot. I do the WordPress work and the SEO myself, in one plan.\n\nYou get a technical SEO audit with prioritized fixes and the exact URLs affected. I make the site changes myself and set up the chatbot on your hours, tuition, curriculum and policies, sending parents to call or book a tour.\n\nWhich form plugin do your tour requests use today?\n\nArtem"
const G129 = "187 clicks from Newmarket townhome and detached searches but one registration with unusable contact details usually means the form is counting junk as a lead before it's a keyword problem. I'd check the conversion event, the form validation and the search terms behind those clicks first.\n\n12 years running Google Ads, Google Premier Partner 2026. I'd do the Google Ads work and the landing page myself. You listed five pieces: the Google Ads campaigns, a conversion-focused landing page, GA4 and Tag Manager conversion tracking with source attribution, lead-capture forms with contact validation, and the AgentLocator CRM link. I'd put tracking and validation first so the Power of Sale launch and every change after it is judged on contactable leads. I'd scope the AgentLocator integration with you before quoting it.\n\nClosest example: Atlant (attached in profile highlights), a property developer where I fixed tracking, launched Performance Max and tightened keywords.\n\nYou keep your campaigns and their history, with no rebuild from scratch. You get a prioritised fix list for the account and tracking, and the new landing page goes live wired to your CRM and GA4. Ongoing management is $700 USD for the first month, which covers implementation and the 30-day testing, then $600 USD/month.\n\nThe landing page is a separate fixed quote once the audit shows how many pages you need.\n\nI can run a full audit of your Google Ads account within 1 working day, done entirely by hand with no automated tools. It covers search terms, targeting, conversion tracking and landing-page performance, and it's $300 USD flat. If we continue together, that fee is credited back. I'm attaching recent Google Ads audit samples so you can see the format and depth.\n\nArtem"
const G131 = "I'll build your winter clothing store myself on Shopify, from custom design to launch, with size and colour variations for puffer jackets, wool coats and knitwear that don't turn into duplicate SKUs.\n\nShopify suits a new fashion store better than WooCommerce. Variants, checkout, abandoned cart recovery and stock tracking work out of the box, and the admin is simple enough for you to manage products, orders and discounts alone. Fast loading speed comes from a lean custom theme and compressed imagery. SEO-friendly URLs, metadata and schema go in during the build, and Google Analytics with Search Console is live on launch day.\n\nI have 12 years in digital, building and ranking ecommerce stores on Shopify, WordPress and OpenCart.\n\nThe closest fashion build is SMASH (attached in profile highlights), a streetwear store on OpenCart with a fully custom theme and mobile-first rebuild. Revenue grew 217% and conversion rose 3.4x in the six months after launch. My live Shopify stores are Casa Eleganza.com and paramusmegafurniture.com.\n\nThe full build is $4,500 and takes about 6 weeks. That covers a custom premium theme, product pages with galleries, size guides and reviews, checkout with multiple payment methods, shipping rules, discount codes, wishlist, customer accounts and order emails, plus a written admin guide. After launch, 30 days of fixes are included. Ongoing maintenance is available from $800/month if you want it.\n\nArtem"
const G133 = "I can take over the Google Ads analysis and maintenance for your ecommerce brand. When the return on ad spend you want to lift is stuck, it's usually one of four things: Shopping or PMax pushing budget into low-margin products, a conversion tag counting add-to-carts as purchases, a product feed problem hiding your best sellers, or a bid target changed while a campaign was still learning.\n\n12 years running Google Ads, Google Premier Partner 2026.\n\nI don't run blanket PMax campaigns. I isolate high-margin products into dedicated structures, so we bid for profit dollars rather than top-line revenue. I make the account changes myself, and you get a weekly report and a detailed monthly report in Looker Studio showing what moved and why.\n\nThe attached Skin Reboot (attached as PDF) case (PDF) shows what that separation looks like in numbers: PMax ROAS of 17.51 reported apart from the overall ROAS of 15.04, so you can see which campaigns carry the profit.\n\nI can run a full audit of your Google Ads account within 1 working day, as the first step before ongoing maintenance. It's done entirely by hand, with no automated tools and no templated report. It covers conversion tracking, campaign structure, product feed and search terms. You get a prioritised list of fixes and a breakdown of where budget is being wasted.\n\nI'm attaching recent audit samples so you can see exactly what you'd receive.\n\nArtem"

const ctxFor = (posting, extra = {}) => ({ _postingAsksRate: false, _hMaxForRateCheck: NaN, _genFloor: 30, _protectedProperNouns: [],
  jobIsRegulatedForStrip: false, _postingTitleDescLower: posting.toLowerCase(), job: { id: 1, title: posting.split('\n')[0] },
  _digitBombCase: null, _postingOnlyLowerForStrips: posting.toLowerCase(), _requiredOpenerPhrase: null,
  _postingTitleDesc: posting, _postingInstr: null, fullDescription: posting.split('\n').slice(1).join('\n'), ...extra })

;(async () => {
  const V = await lib('lettersV2.js')
  const G = await lib('letterGuards.js')
  const S = await lib('shortReply.js')

  // ── 20.1 scope counting ──
  const it24950 = V.postingScopeItems(P24950)
  const ads = it24950.find(i => i.key === 'google_ads')
  assert(ads && ads.label === 'Google Ads with tracking' && !it24950.some(i => i.key === 'tracking'), `20.1 Google Ads + GA4 / conversion tracking in one posting = ONE item "Google Ads with tracking" (${it24950.map(i => i.label).join(' | ')})`)
  assert(ads && ads.members.includes('Google Ads') && ads.members.includes('tracking'), '20.1 the merged item keeps both members, so scopeItemsMissing still asks for each')
  assert(V.scopeItemsMissing('I will fix the Google Ads campaigns and the landing page conversion.\n\nArtem', P24950).includes('tracking'), '20.1 a letter that names the Ads but never the tracking still fires scopeItemsMissing: tracking')
  const ga4 = V.postingScopeItems('GA4 and GTM setup for our Shopify store\nWe need GA4 conversion tracking set up with Google Tag Manager.')
  assert(ga4.some(i => i.key === 'tracking' && i.label === 'tracking') && !ga4.some(i => i.key === 'google_ads'), '20.1 tracking alone (a GA4 setup job) stays its own item')
  const loc = V.postingScopeItems('Local SEO for my fingerprinting business\nI need local SEO and Google Business Profile optimization for my fingerprinting business.')
  assert(loc.length === 1 && loc[0].label === 'local SEO with Business Profile', `20.1 local SEO + Google Business Profile = ONE item (${loc.map(i => i.label).join(' | ')})`)
  const gbp = V.postingScopeItems('Google Business Profile manager\nPlease manage our Google Business Profile posts and reviews.')
  assert(gbp.length === 1 && gbp[0].key === 'gbp', '20.1 a Business Profile alone stays its own item')
  const aeo = V.postingScopeItems('AEO Specialist for E-commerce Brand\nWe need AEO and schema markup with FAQ content for our store.')
  assert(aeo.filter(i => i.key === 'ai_search').length === 1, '20.1 unchanged: AEO/GEO stays merged with schema / FAQ')
  const seoSchema = V.postingScopeItems('SEO Expert for Schema SEO\nWe need SEO and schema markup on our site.')
  assert(seoSchema.length === 2, `20.1 unchanged: "SEO" + "schema" stays 2 (${seoSchema.map(i => i.label).join(' | ')})`)
  // the posting text: description_full first, the 500-character snippet only when the full text is empty
  const FULL_FIRST = /description_full \|\| (?:job\??\.)?description_snippet/
  assert((SRC.match(/scopeItemsNote\([^\n]*\n?/g) || []).every(l => /fullDescription|description_full \|\| job\?\.description_snippet/.test(l)), '20.1 every scopeItemsNote call reads fullDescription or description_full || description_snippet')
  assert(/const _scopeCount = useMemo\(\(\) => postingScopeItems\(`\$\{job\?\.title \|\| ''\}\\n\$\{job\?\.description_full \|\| job\?\.description_snippet \|\| ''\}`\)/.test(SRC), '20.1 the variant suggestion counts items on description_full first')
  assert(/const fullDescription = \(job\.description_full \|\| job\.description_snippet/.test(SRC) && /const postingText = \(job\.description_full \|\| job\.description_snippet/.test(SRC), '20.1 the generator and the Short reply read description_full first')
  assert(/vaguePostingNote\(job\?\.description_full \|\| job\?\.description_snippet/.test(SRC) && FULL_FIRST.test(SRC), '20.1 the chat edit vague-posting note reads description_full first')

  // ── 20.2 length ──
  assert(V.STANDARD_TARGET_MIN === 150 && V.STANDARD_TARGET_MAX === 220 && V.STANDARD_MAX_WORDS === 220, '20.2 standard target 150-220, the check fires above 220')
  const w = (n) => Array.from({ length: n }, (_, i) => `word${i}`).join(' ')
  assert(V.standardLetterTooLong(`${w(221)}.\n\nArtem`) && !V.standardLetterTooLong(`${w(220)}.\n\nArtem`), '20.2 standardLetterTooLong: 221 fires, 220 does not')
  assert(/cut in THIS order: \(1\) an audit offer and audit sample line the posting did not ask for, \(2\) method \/ approach walkthrough sentences, \(3\) background lines \(years, Partner status\) beyond one short line, \(4\) a second case or a list of extra builds beyond the two-case limit/.test(SRC), '20.2 / 21.1 the prompt gives the cut order (filler first, the proof last)')
  for (const [g, n] of [[G127, 127], [G129, 129], [G131, 131], [G133, 133]]) assert(V.standardLetterTooLong(g), `20.2 Task 19 proof ${n} (${V.standardBodyWords(g)} words) is over 220`)
  assert(S.shortMaxWords === undefined && V.shortMaxWords(P28883) === 130, '20.2 Short reply caps unchanged (130 on 3+ items)')

  // ── 20.3 the offer fits the ask ──
  assert(V.postingBuildHeadline(P28883)?.platform === 'wordpress' && !V.postingAsksAudit(P28883), '20.3 28883: build headline (WordPress), no audit ask')
  assert(V.postingBuildHeadline(P24950) === null && V.postingBuildHeadline(P28815) === null, '20.3 Google Ads postings (24950, 28815) are not build headlines')
  assert(V.postingBuildHeadline('WordPress SEO Specialist\nImprove our rankings.') === null, '20.3 "WordPress SEO Specialist" is an SEO posting, not a build')
  assert(V.postingBuildHeadline(P28898)?.key === 'website' && V.postingBuildHeadline(P28898).platform === null, '20.3 28898: a store build, platform open (Shopify, WooCommerce or custom)')
  assert(V.auditOfferOnBuildPosting(G127, P28883), '20.3 auditOfferOnBuildPosting fires on generation 127 ("I\'d start with one manual technical SEO audit", "attaching a sample technical SEO audit")')
  assert(V.auditOfferOnBuildPosting(G128, P28883), '20.3 ... and on the Short reply 128 ("You get a technical SEO audit with prioritized fixes")')
  assert(!V.auditOfferOnBuildPosting(G129, P24950), '20.3 it does not fire on generation 129 (24950, a Google Ads posting: the audit-first offer stays)')
  assert(!V.auditOfferOnBuildPosting(G127, P28883 + ' Please start with an audit of the current site.'), '20.3 a build posting that asks for an audit may get one')
  assert(V.lettersV2Checks(G127, { postingText: P28883, standard: true }).includes('auditOfferOnBuildPosting'), '20.3 the check is in lettersV2Checks (generator, chat, Short reply)')
  const note = V.buildPostingNote(P28883)
  assert(/BUILD POSTING/.test(note) && /NO audit offer paragraph/.test(note) && /NO audit sample attachment line/.test(note) && /receive line names what THEY listed/.test(note), '20.3 the 28883 prompt block: no audit offer, no sample, the receive line names their list')
  assert(!V.buildPostingNote(P24950) && !V.buildPostingNote(P28815), '20.3 no build block on Google Ads postings')
  assert(/buildPostingNote\(`\$\{job\.title \|\| ''\}\\n\$\{fullDescription\}`\)/.test(SRC.slice(SRC.indexOf('const _lettersV2Block = ['), SRC.indexOf('const _lettersV2Block = [') + 1400)) && /const _build = buildPostingNote\(/.test(SRC) && /\$\{build \? `\$\{build\}/.test(SR_SRC), '20.3 the block goes to the standard letter, the chat edit and the Short reply')
  const sr = S.buildShortReplyPrompt({ title: 'WordPress Developer and SEO Specialist', postingText: P28883.split('\n').slice(1).join('\n'), rule: 3 })
  assert(sr.system.includes('BUILD POSTING') && sr.system.includes('receive line names what THEY listed'), '20.3 the Short reply prompt on 28883 carries it')
  // the inserts never add audit text to a build posting
  const offer = 'I can rebuild the site.\n\nI\'d run the audit for $300 flat, done entirely by hand.\n\nArtem'
  assert(!G.ensureAuditSampleMention(offer, { postingLower: P28883.toLowerCase() }).inserted, '20.3 ensureAuditSampleMention adds no sample line on a build posting')
  assert(!G.ensureAuditOfferLeads('I can rebuild the site.\n\nThe Google Ads audit is $300 flat.\n\nArtem', { postingText: P28883 }).inserted, '20.3 ensureAuditOfferLeads adds no offer on a build posting')
  // the receive line Task 20.3 asks for counts as one (missingDeliverableLine misfired on it in the proof run)
  assert(!V.missingDeliverableLine('Tracking first.\n\nYou get a faster site, tour-request tracking live, schema and FAQs live, and the chatbot answering parents.\n\nArtem'), '20.3 "You get a faster site, tracking live ..." is a receive line')
  assert(!V.missingDeliverableLine('Tracking first.\n\nWhen it\'s done you have a faster site, tour-request tracking live and the chatbot answering parents.\n\nArtem'), '20.3 "When it\'s done you have a faster site ..." is a receive line')
  assert(V.missingDeliverableLine('Your website needs a page for every city, plus a Google Business Profile.\n\nArtem'), '20.3 "plus" next to "page" is still not a receive line')
  // count words
  const scope = V.scopeItemsNote(P28883, { title: 'WordPress Developer and SEO Specialist' })
  assert(/Your list covers/.test(scope) && !/listed five pieces/.test(scope) && /NEVER state how many items there are/.test(scope), '20.3 the scope shape is "Your list covers ...", and no count is stated')

  // ── 20.4 the proof on a build posting ──
  assert(V.buildPostingNonBuildProof(G127, P28883), '20.4 buildPostingNonBuildProof fires on generation 127 (Derma Solution as the proof on 28883, 247 words)')
  const wpProof = 'Tour-request tracking goes in first.\n\ntothebeauty.com, envieq.com and redwallmural.com are live WordPress builds of mine.\n\nWhich form plugin do you use?\n\nArtem'
  assert(!V.buildPostingNonBuildProof(wpProof, P28883), '20.4 a WordPress build as the proof does not fire')
  assert(V.buildPostingNonBuildProof('Speed first.\n\nDerma Solution went from 357 to 25,989 organic users.\n\nArtem', P28883), '20.4 an SEO case with no build named fires')
  assert(!V.buildPostingNonBuildProof(G131, P28898), '20.4 generation 131 (SMASH, a build) does not fire')
  assert(!V.buildPostingNonBuildProof(G129, P24950), '20.4 a Google Ads posting is not checked')
  assert(/ToTheBeauty \(tothebeauty\.com\), EnvieQ \(envieq\.com\), Redwall Mural \(redwallmural\.com\): live WordPress builds; NO metrics on record/.test(note), '20.4 the WordPress proof: the three live builds, no figures')
  const nb = V.buildPostingNote(P28898)
  assert(!/Casa Eleganza/.test(nb) && /SMASH/.test(nb) && /ToTheBeauty/.test(nb) && /casaeleganza\.com and paramusmegafurniture\.com/.test(nb), '20.4 / 21.4 platform open (28898): SMASH + GKit as OpenCart builds, the live Shopify links, the WordPress builds; no Casa Eleganza case')
  // "Casa Eleganza.com"
  const casa = H.runGenerator('My live Shopify stores are casaeleganza.com and paramusmegafurniture.com.\n\nArtem', ctxFor(P28898))
  assert(/casaeleganza\.com/.test(casa) && !/Casa Eleganza\.com/.test(casa), `20.4 the generator chain leaves the domain alone ("Casa Eleganza.com" in 131): ${JSON.stringify(casa)}`)
  const casa2 = H.runGenerator('The closest build is casa eleganza, a custom Shopify 2.0 store.\n\nArtem', ctxFor(P28898))
  assert(!/Casa Eleganza, a custom/.test(casa2) && /casa eleganza, a custom/.test(casa2), '21.4 the retired case name is no longer re-cased or labelled (record-only retiredCaseCited reports it)')

  // ── 20.5 lecture opener ──
  assert(V.lectureOpener(G133, P28815), '20.5 lectureOpener fires on generation 133 (sentence 2: "it\'s usually one of four things: ...")')
  assert(!V.lectureOpener(G129, P24950), '20.5 it does not fire on the 24950 opener ("187 clicks from Newmarket townhome and detached searches ...", the posting\'s numbers)')
  assert(V.lectureOpener('I can take this on. Low ROAS usually comes down to tracking that counts add-to-carts, a broken feed or a learning reset.\n\nArtem', P28815), '20.5 "usually comes down to" in sentence 2 fires')
  assert(V.lectureOpener('The usual culprits are broad match and a missing negative list. I can start this week.\n\nArtem', P28815), '20.5 "the usual culprits are" in sentence 1 fires')
  assert(!V.lectureOpener('I can take over the analysis. With performance issues you want found, I\'d start with the campaign structure.\n\nArtem', P28815), '20.5 a first check tied to the posting does not fire')
  assert(!V.lectureOpener('I can help. It usually comes down to the 187 clicks and the CA$574 spend you listed.\n\nArtem', P24950), '20.5 causes taken from the posting (its numbers) do not fire')
  assert(/In the first TWO sentences never list generic causes/.test(V.NO_LECTURE_RULE) && /No methodology manifesto/.test(V.NO_LECTURE_RULE) && V.LETTERS_V2_RULES.includes('In the first TWO sentences'), '20.5 NO_LECTURE_RULE covers two sentences, cause lists and "I don\'t run blanket PMax" manifestos')
  assert(!/it comes down to \[X, Y, or Z\]/.test(SRC) && /Never a list of generic causes/.test(SRC), '20.5 the generator prompt no longer teaches "it comes down to [X, Y, or Z]"')

  // ── 20.6 glitches ──
  const sk = H.runGenerator('I can take over the account.\n\nThe attached Skin Reboot case (PDF) shows what that separation looks like in numbers: PMax ROAS of 17.51 reported apart from the overall ROAS of 15.04.\n\nArtem', ctxFor(P28815))
  assert(/The attached Skin Reboot case \(PDF\) shows/.test(sk) && !/attached as PDF/.test(sk), `20.6 no "(attached as PDF)" in a sentence that already says attached / (PDF): ${JSON.stringify(sk.split('\n')[2])}`)
  const sk2 = H.runGenerator('I can take over the account.\n\nSkin Reboot grew revenue +693.8% at 17.51 PMax ROAS.\n\nArtem', ctxFor(P28815))
  assert((sk2.match(/attached as PDF/g) || []).length === 1, '20.6 a bare "Skin Reboot" still gets its one label')
  // the doubled audit offer (26601, Task 17 proof, answer 3)
  const P_PPC = 'Google Ads Media Buyer for eCom\nWe run Google Ads for our ecom stores and need a media buyer to manage our existing account. What is your rate?'
  const dbl = 'I can take the eCom trial account.\n\n3. I work fixed-fee rather than hourly: $300 for an account audit delivered within 1 working day, or $700 for the first month including setup, then $600/month for ongoing management.\n\nArtem'
  const r = G.ensureAuditOfferLeads(dbl, { postingText: P_PPC })
  assert((r.text.match(/1 working day/g) || []).length === 1 && !V.offerStatedTwice(r.text).length, `20.6 ensureAuditOfferLeads states the day once ("$300 for an account audit delivered within 1 working day"): ${JSON.stringify(r.text.split('\n\n')[1])}`)
  const g26601 = H.runGenerator(dbl, ctxFor(P_PPC, { _postingAsksRate: true }))
  assert(!V.offerStatedTwice(g26601).includes('1 working day'), `20.6 the whole generator chain on 26601's answer 3: "1 working day" once (${V.offerStatedTwice(g26601).join(', ') || 'none twice'})`)
  const kept = G.ensureAuditOfferLeads('I can take the account.\n\nThe Google Ads audit is $300 flat and covers search terms, delivered within 1 working day.\n\nArtem', { postingText: P_PPC })
  assert(kept.inserted && (kept.text.match(/1 working day/g) || []).length === 1, '20.6 the 16684 behaviour stays: the offer lead goes in and the paragraph\'s own day goes')
  // "$1,050 a Month"
  const D28097 = 'I’m looking for an SEO specialist to handle an ongoing local SEO campaign.\n10. Google Business Profile optimization, marketing, and full management.\n11. Social signal links. Please explain what these placements involve.\n12. Review Foundation Kit in Month 1. Please describe what you would include.\n13. Weekly reports in Excel format.'
  const pn = H.extractProperNouns(D28097)
  assert(!pn.some(([k]) => k === 'month'), `20.6 "Month 1" is a label, not a proper noun (${pn.map(([, v]) => v).join(', ')})`)
  const fee = H.runGenerator('I can run the local SEO campaign myself.\n\nThe ongoing fee is $1,050 a month, all inclusive.\n\nThe review foundation kit comes in the first month, with a review-request link.\n\nArtem', ctxFor(`Local SEO Specialist\n${D28097}`, { _protectedProperNouns: pn, _postingAsksRate: true }))
  assert(/\$1,050 a month/.test(fee) && !/Month/.test(fee), `20.6 "$1,050 a month" keeps a lower-case month: ${JSON.stringify(fee)}`)
  const pn2 = H.extractProperNouns('Please deliver the Review Foundation Kit in Month 1 for our Windsor office.')
  assert(pn2.some(([k]) => k === 'review foundation kit') && pn2.some(([k]) => k === 'windsor') && !pn2.some(([k]) => k === 'month'), `20.6 real mid-sentence proper nouns are still protected, "Month" is not (${pn2.map(([, v]) => v).join(', ')})`)

  // found by the Task 20 proof (generation 131 on the scratch copy)
  const both = H.runGenerator('I build stores.\n\nFor fashion, I built SMASH, a streetwear store, and GKit, a bilingual footwear store (both attached in profile highlights).\n\nArtem', ctxFor(P28898))
  assert(/\(both attached in profile highlights\)/.test(both) && !/\(both\(/.test(both), `proof 131: "(both attached in profile highlights)" keeps one parenthesis: ${JSON.stringify(both.split('\n\n')[1])}`)
  const bare = H.runGenerator('I build stores.\n\nSMASH is a streetwear store. Attached in profile highlights.\n\nArtem', ctxFor(P28898))
  assert(/\(attached in profile highlights\)/.test(bare), 'proof 131: a bare "Attached in profile highlights." is still normalised')
  assert(!V.scopeItemsMissing('I build fast loading, SEO-friendly stores.\n\nArtem', 'Store build\nWe need a store build with fast loading speed and optimized performance.').includes('site speed'), 'proof 131: "fast loading" names the site speed item')

  // ── 20.7 unasked build price / timeline ──
  const asks = V.postingAsksPriceOrTimeline(P28898)
  assert(asks.price && asks.timeline, '20.7 28898 asks: "Estimated total development cost." and "Expected project completion timeline."')
  assert(!V.postingAsksPriceOrTimeline(P28898_BUILD).price && !V.postingAsksPriceOrTimeline(P28898_BUILD).timeline, '20.7 without section 8 it asks neither ("Product pricing and sale-price displays" is a page element, not an ask)')
  const un = V.unaskedBuildPrice(G131, P28898_BUILD)
  assert(un.some(f => f.kind === 'price') && un.some(f => f.kind === 'timeline') && un.some(f => f.kind === 'maintenance'), `20.7 unaskedBuildPrice fires on generation 131 ($4,500, about 6 weeks, from $800/month) when the posting does not ask (${un.map(f => f.kind).join(', ')})`)
  assert(V.lettersV2Checks(G131, { postingText: P28898_BUILD }).includes('unaskedBuildPrice'), '20.7 the check is in lettersV2Checks')
  assert(!V.unaskedBuildPrice(G131, P28898).length, '20.7 the real 28898 posting asks for cost and timeline: no unaskedBuildPrice')
  assert(V.buildPriceWithoutBasis(G131, P28898).length === 1, '20.7 ... but "$4,500" has no basis (no hours at an hourly rate): buildPriceWithoutBasis')
  assert(!V.buildPriceWithoutBasis('The build is about 110 hours at $40/hr, so about $4,400.\n\nArtem', P28898).length, '20.7 an estimate with its basis passes')
  assert(!V.unaskedBuildPrice(G129, P24950).length && !V.unaskedBuildPrice('Setup is live within 5 working days. Ongoing management is $700 for the first month, then $600/month.\n\nArtem', P28883).length, '20.7 the fees on record and "5 working days" are not build figures')
  assert(/Write NO build price, NO build timeline \("takes about 6 weeks"\) and NO maintenance figure/.test(V.buildPostingNote(P28898_BUILD)) && /hours RANGE at \$40\/hr with the basis stated/.test(V.buildPostingNote(P28898)), '20.7 / 21.2 the prompt: no figures unless asked; when asked, an hours range at $40/hr with its basis')

  console.log(bad ? `\n${bad} FAILED` : '\nALL PASS')
  process.exit(bad ? 1 : 0)
})().catch(e => { console.log('FAIL  crashed: ' + (e && e.stack || e)); process.exit(1) })
