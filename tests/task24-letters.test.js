// Task 24.5-24.8 (owner, 2026-12-28; job 30290): the letter sounds like the person who does the work.
import path from 'path'
import { fileURLToPath, pathToFileURL } from 'url'
const dir = path.dirname(fileURLToPath(import.meta.url))
const L = (f) => import(pathToFileURL(path.resolve(dir, '../frontend/src/lib', f)).href)
const V = await L('lettersV2.js'), C = await L('letterCleanup.js'), F = await L('fitWarnings.js'), CL = await L('caseLedger.js')
let failed = 0
const assert = (ok, name) => { if (ok) console.log('PASS ' + name); else { console.log('FAIL ' + name); failed++ } }

const TITLE = 'Digital Marketeer Meta & Google Ads'
const DESC = 'We run small, therapy-led retreats in Thailand and Marrakech for people going through divorce, bereavement or a major life change. I’m looking for someone hands-on who can help us attract more enquiries from people who are a good fit for the retreats and are seriously considering booking.\n\nI’ve already run Meta ads, but the quality of the leads has been mixed. I also have a Google Ads campaign that shows as eligible but has had little or no delivery. I’d like you to review what’s already in place, work out what’s getting in the way and make the changes yourself.'
const POST = `${TITLE}\n${DESC}`
const OLD = "A Google Ads campaign that's eligible but barely delivering makes me check keyword statuses for low search volume first, then whether the bid strategy or a tight target is holding it back.\n\nYou'd get a Google Ads audit within 1 working day with prioritized fixes you can check against the account, and the changes are then made there. Since you've already run Meta ads with mixed lead quality, I'd scope that side with you before quoting it.\n\nIn the FridgeFix case (attached in profile highlights), Local PMax and Search cut cost per recorded call or form by 92%.\n\nWhich countries should your enquiries come from?\n\nArtem"

// 24.5 the voice
assert(C.agentlessWork(OLD).length === 1, '24.5 "the changes are then made there" is agentless')
for (const s of ['Fixes are implemented within a week.', 'The changes will be made in the account.', 'Corrections are applied directly.'])
  assert(C.agentlessWork(s).length === 1, `24.5 fires: ${s}`)
for (const s of ['I make the changes in the account.', 'I fix the tags and check them.', 'The changes are made by your developer from my tickets.', 'Your ads are limited by the bid strategy.'])
  assert(C.agentlessWork(s).length === 0, `24.5 quiet: ${s}`)
assert(/I make the changes in the account/.test(C.SELF_CLAIM_RULE) && !/changes and fixes are made in the account/.test(C.SELF_CLAIM_RULE), '24.5 the rule teaches first person')
assert(/I make the changes in the account/.test(V.LETTERS_V2_RULES) && !/account changes are made in the account/.test(V.LETTERS_V2_RULES), '24.5 letter rules teach first person')
assert(C.selfClaims('I make the changes in the account.').length === 0, '24.5 a plain "I" sentence is not a self-claim')
assert(C.selfClaims('I do this work myself.').length === 1, '24.5 self-claims are still recorded')
assert(C.postingWantsSoloWorker(POST), '24.5 "make the changes yourself" asks for the person')
for (const s of ['You must do the setup yourself.', 'We need someone to implement the tracking fixes personally.'])
  assert(C.postingWantsSoloWorker(s), `24.5 solo: ${s}`)
for (const s of ['We want someone hands-on.', 'You can make the changes yourself after the audit.', 'Show us how to do it so we can make the changes ourselves.', 'We will implement the fixes ourselves.'])
  assert(!C.postingWantsSoloWorker(s), `24.5 not solo: ${s}`)

// 24.6 review AND fix = fix
assert(V.classifyAdsIntent(POST) === 'fix', '24.6 job 30290 is a fix job')
assert(V.intentBlocksAudit(POST), '24.6 no audit pitch or sample on it')
assert(V.offerIntentMismatch(OLD, POST) === 'auditOnFix', '24.6 the old audit pitch is recorded')
assert(/NO audit product/.test(V.adsIntentNote('fix')) && /ONE job/.test(V.adsIntentNote('fix')), '24.6 fix note')
for (const s of ['Google Ads: audit and fix our conversion tracking.', 'Review our Google Ads account and make the necessary changes.', 'Google Ads help. Review the campaigns; implementation of recommended fixes included.'])
  assert(V.classifyAdsIntent(s) === 'fix', `24.6 fix: ${s}`)
assert(V.classifyAdsIntent('Review My Google Ads and Tell Me What to Fix\nLook over my account, then tell me what to fix so I can make the changes myself.') === 'review', '24.6 the client makes them: review')
assert(V.classifyAdsIntent('Google Ads Audit\nAudit our account. We will implement the fixes ourselves.') === 'review', '24.6 "we will implement": review')
assert(V.classifyAdsIntent('Google Ads Audit\nAudit the account and list what our team should change.') === 'review', '24.6 a plain audit stays a review')
assert(!V.postingAsksChanges('You can make the changes yourself after the audit.'), '24.6 "you can make the changes" is not an ask')
assert(V.classifyAdsIntent('Google Ads Manager\nOngoing management: review weekly and make changes.') === 'manage', '24.6 ongoing work stays management')

// 24.7 a lane that is half the job
assert(V.coreLaneNotOffered(POST)?.label === 'Meta Ads', '24.7 Meta is a core lane here')
assert(!V.coreLaneNotOffered('Google Ads Specialist\nSearch campaigns. Our Meta ads are handled by another agency.'), '24.7 handled elsewhere: not core')
assert(!V.coreLaneNotOffered('Google Ads Specialist\nSearch and Shopping. A little Facebook ads help later would be fine.'), '24.7 one side mention: not core')
const scope = V.scopeItemsNote(POST, { title: TITLE })
assert(/META ADS IS A MAIN PART/.test(scope) && !/I'd scope the Meta/.test(scope), '24.7 the letter is told to say one true thing, no brush-off')
assert(/I'd scope the/.test(V.scopeItemsNote('Google Ads and email flows\nSearch campaigns, plus a small Klaviyo email flow.', { title: 'Google Ads and email flows' })), '24.7 a small side item keeps the clause')
const warns = F.fitWarnings({ title: TITLE, description_full: DESC })
const lane = warns.find((w) => w.code === 'core_lane')
assert(lane && lane.soft && lane.title === 'Half of this job is Meta Ads: no case on record', '24.7 the panel warns, softly')
assert(F.mustHaveMisses(POST).length === 0, '24.7 and it is not a must-have miss')

// 24.8 plain words, one detail about this client
assert(/never "recorded call or form"/.test(V.LETTERS_V2_RULES) && /booked jobs/.test(V.LETTERS_V2_RULES), '24.8 ledger wording banned')
assert(!/recorded/.test(JSON.stringify(CL.CASE_BY_ID.fridgefix)), '24.8 the ledger no longer says "recorded"')
assert(CL.fridgefixWording('It cut cost per recorded call or form by 92%.'), '24.8 recorded')
assert(!CL.fridgefixWording('FridgeFix: it cut cost per call or form enquiry by 92%.'), '24.8 plain wording is fine')
assert(V.noClientDetail(OLD, POST), '24.8 the old letter has nothing about retreats')
assert(!V.noClientDetail("I'd check which leads turned into people serious about booking a retreat.\n\nArtem", POST), '24.8 a retreat detail passes')
assert(!V.noClientDetail('I fix the account.\n\nArtem', 'Google Ads help\nNeed someone to manage our Google Ads campaigns.'), '24.8 a generic posting asks for no detail')
const codes = V.lettersV2Checks(OLD, { postingText: POST, standard: true })
for (const c of ['agentlessWork', 'noClientDetail', 'fridgefixWording']) assert(codes.includes(c), `record-only check on the old letter: ${c}`)

console.log(failed ? `${failed} failed` : 'all passed')
process.exit(failed ? 1 : 0)
