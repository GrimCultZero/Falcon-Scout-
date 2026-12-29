// Task 23 (owner, 2026-12-17 / 12-21): letter clean-ups. Pure functions, no React.
//   23.1  "I do this myself" only when the posting asks for it   postingWantsSoloWorker / selfClaims / soloWorkerNote
//   23.2  postings that exclude agencies                         postingExcludesAgencies (the analyser deducts, analyseJob.js)
//   23.5  the case limit, said per posting                       caseLimitNote
//   23.6  one offer: the SEO plan only when it is asked for      postingAsksSeoPlan / planOfferUnasked
//   23.7  never "not an agency"                                  notAgencyClaims / stripNotAgencyClaims
//   23.9  proof matches the service first                        proofLaneMismatch
//   23.10 the opener never restates the brief                    openerRestatesBrief
// The checks are record-only. The only function here that changes a letter is stripNotAgencyClaims.
import { CASE_LEDGER, CASE_BY_ID, casesMentioned, casesRequestedByPosting } from './caseLedger.js'
import { directMatchCaseIds } from './digitBombMatch.js'

const _sents = (t) => String(t || '').split(/(?<=[.!?])\s+|\n+/).map(s => s.trim()).filter(Boolean)

// ── 23.2 the posting excludes agencies ───────────────────────────────────────────────────────────
const _FL = '(?:freelancers?|individuals?|independent\\s+(?:contractors?|freelancers?|consultants?|specialists?|professionals?)|solo\\s+(?:freelancers?|specialists?|experts?|consultants?))'
const _EXCLUDES_AGENCY_RES = [
  // "No agencies", "no agency please", "no agency of your own"; never "no agency experience" / "no agency layers" / "no agency settings"
  /\bno\s+(?:(?:marketing|digital|seo|ppc|dev(?:elopment)?|offshore)\s+)?agencies\b(?!\s+(?:are|have|has|is|was|were|currently|in\s+place|involved))/i,
  /\bno\s+agency\b(?=\s*(?:[.,;:!?)\n]|$|please\b|proposals?\b|applications?\b|applicants?\b|bids?\b|resell|of\s+your\s+own|or\b|and\b))/i,
  /\bno\s+(?:[\w-]+\s*(?:,|\/|or|and|&)\s*){1,3}agencies\b/i,
  /\bagenc(?:ies|y)\b[^.!?\n]{0,25}\b(?:need\s+not\s+apply|(?:please\s+)?(?:do\s+not|don['’]?t)\s+apply|will\s+(?:not\s+be\s+(?:considered|accepted|reviewed|hired)|be\s+(?:ignored|rejected|declined|disqualified))|are\s+not\s+(?:accepted|considered|welcome|eligible))/i,
  /\b(?:not|aren['’]?t|isn['’]?t|don['’]?t|do\s+not|won['’]?t|will\s+not|never)\s+(?:(?:currently|be|want(?:ing)?|to|looking|interested|open|seeking|considering|consider|accept(?:ing)?|hir(?:e|ing)|work(?:ing)?|need|for|in|with|proposals?|applications?|from|bids|outsource)\s+){1,6}(?:(?:an?|any|another|the)\s+)?(?:(?:full[\s-]service|marketing|digital|seo|ppc|dev(?:elopment)?)\s+)*agenc(?:ies|y)\b(?!\s+(?:experience|background|that|which|who))/i,
  // "a freelancer rather than an agency", "an individual, not an agency", "a freelancer (not an agency)", "over an agency"
  new RegExp(`\\b(?:${_FL}(?!\\s+will\\s+be\\s+prioriti)|one\\s+person|someone|a\\s+person|specialist|expert|consultant|contractor|developer|manager|professional)\\b[^.!?\\n]{0,45}?[\\s,(]+(?:rather\\s+than|instead\\s+of|over|not|and\\s+not|as\\s+opposed\\s+to)\\s+(?:with\\s+|from\\s+)?(?:an?\\s+|another\\s+)?(?:(?:marketing|digital|seo|ppc)\\s+)?agenc(?:y|ies)\\b(?!\\s+(?:experience|background))`, 'i'),
]
const _FL_ONLY_RE = new RegExp(`\\b${_FL}\\s+only\\b(?!\\s+(?:needs?|has|have|after|if|when|works?|once|to)\\b)|\\bonly\\s+(?:hire|hiring|accept(?:ing)?|consider(?:ing)?|work(?:ing)?\\s+with|looking\\s+for|want)\\s+(?:individual|independent|solo)\\s*(?:${_FL})?\\b`, 'gi')
/** 23.2: the words in which the posting excludes agencies, or null. */
export function postingExcludesAgencies(text) {
  const t = String(text || '').replace(/\*\*/g, '')
  for (const re of _EXCLUDES_AGENCY_RES) {
    const m = t.match(re)
    if (m) return { phrase: m[0].replace(/\s+/g, ' ').trim() }
  }
  // "Freelancers only", "individuals only, not agencies", "we only hire individuals"; never "execution-only freelancer",
  // "shared with shortlisted freelancers only, after ...", "Agencies and senior freelancers only", "U.S.-based freelancers only"
  for (const m of t.matchAll(_FL_ONLY_RE)) {
    const before = t.slice(Math.max(0, m.index - 32), m.index)
    if (/-\s*$|agenc(?:y|ies)\s+(?:and|or|&)\s+(?:[\w-]+\s+)?$|\b(?:shortlisted|selected|based|located|resident)\s+$/i.test(before)) continue
    return { phrase: m[0].replace(/\s+/g, ' ').trim() }
  }
  return null
}

// ── 23.1 the posting says the applicant must do the work personally ──────────────────────────────
const _SOLO_RES = [
  /\bno\s+(?:(?:sub[\s-]?contract(?:ing|ors?)|out[\s-]?sourc(?:ing|ed)|delegat(?:ing|ion)|middle\s?m[ae]n|teams?)\b)/i,
  /\b(?:do\s+not|don['’]?t|must\s+not|may\s+not|cannot|can['’]?t|not\s+(?:be\s+)?|never|without)\s+(?:plan\s+to\s+|to\s+)?(?:sub[\s-]?contract(?:ed|ing)?|out[\s-]?sourc(?:e|ed|ing)|delegat(?:e|ed|ing))\b/i,
  /\byou\s+(?:will|must|should|need\s+to|['’]ll|are\s+expected\s+to|have\s+to)\s+(?:be\s+)?(?:do(?:ing)?|perform(?:ing)?|complet(?:e|ing)|handl(?:e|ing)|execut(?:e|ing))\s+(?:all\s+(?:of\s+)?)?(?:the\s+|this\s+)?(?:actual\s+)?work\s+(?:yourself|personally)\b/i,
  /\b(?:must|should|will|need(?:s)?\s+to|has\s+to|have\s+to|want(?:s)?\s+(?:someone|you)\s+(?:who\s+(?:will|does)|to))\b[^.!?\n]{0,30}\b(?:do|perform|complete|handle|execute|carry\s+out)\b[^.!?\n]{0,25}\b(?:personally|yourself|themselves|themself|himself|herself)\b/i,
  /\b(?:the|all)\s+work\s+(?:must|should|has\s+to|needs\s+to|is\s+to)\s+be\s+(?:done|performed|completed|carried\s+out)\s+(?:personally|by\s+you\b(?!r)|by\s+the\s+(?:person|applicant|freelancer))/i,
  /(?<!\bdid\s)\byou(?:['’]ll|\s+will|\s+must|\s+should)?\s+(?:personally|yourself)\s+(?:do|perform|complete|handle|execute)\b/i,
  /\bsolo\s+(?:freelancer|specialist|expert|consultant|contractor|professional|operator|developer)s?\b(?!\s*(?:or|and|\/|,)\s+(?:an?\s+)?(?:small\s+|tiny\s+|boutique\s+)?(?:team|agenc|compan|studio))|\b(?:work(?:s|ing)?|someone|person)\s+solo\b/i,
  /\b(?:individual|one\s+person|person|freelancer|specialist|expert|someone|contractor|consultant|you)\b[^.!?\n]{0,30}?[\s,(]+(?:not|rather\s+than|instead\s+of)\s+a\s+team\b/i,
]
// 24.5: "work out what's in the way and make the changes yourself". Not when the CLIENT is the one who will ("you can make
// the changes yourself after the audit", "so we can implement it ourselves").
const _DO_IT_YOURSELF_RE = /\b(?:make|do|implement|carry\s+out|apply|perform|execute|handle)\b(?:\s+[\w'’-]+){0,5}?\s+(?:yourself|yourselves|personally)\b/gi
const _CLIENT_DOES_IT_RE = /\b(?:you\s+(?:can|may|could|might)|(?:i|we)\s+(?:can|will|could|may|want\s+to|would\s+like\s+to)|how\s+to|so\s+(?:that\s+)?(?:i|we)|teach\w*|show\s+(?:me|us))\b[^.!?\n]*$/i
function _asksToDoItYourself(t) {
  for (const m of t.matchAll(_DO_IT_YOURSELF_RE)) {
    const before = t.slice(Math.max(0, m.index - 80), m.index).split(/[.!?\n]/).pop()
    if (!_CLIENT_DOES_IT_RE.test(before)) return true
  }
  return false
}
/** 23.1: true when the posting says the work must be done by the applicant personally (an agency exclusion counts). */
export function postingWantsSoloWorker(text) {
  const t = String(text || '').replace(/\*\*/g, '')
  // "an agency or team (not a solo freelancer)" asks for the opposite
  const own = t.replace(/\b(?:I\s+am|I['’]m|we\s+are|we['’]re)\s+an?\s+solo\b/gi, ' ').replace(/\b(?:do\s+not|don['’]?t)\s+(?:need|have)\s+to\s+do\b[^.!?\n]*/gi, ' ').replace(/\b(?:not|no|rather\s+than|instead\s+of)\s+(?:an?\s+)?solo\s+\w+/gi, ' ')
  return !!postingExcludesAgencies(t) || _SOLO_RES.some(re => re.test(own)) || _asksToDoItYourself(own)
}
// "involves the client's developer or team": the only posting where who does what is worth a clause
const _CLIENT_TEAM_RE = /\b(?:our|my|your|the|an?|in[\s-]?house|existing|current)\s+(?:[\w-]+\s+){0,2}(?:developers?|devs?|dev\s+team|development\s+team|web\s+team|marketing\s+team|team|webmaster|designers?|content\s+writers?)\b/i
export function postingInvolvesClientTeam(text) {
  return _CLIENT_TEAM_RE.test(String(text || ''))
}

const _SELF_CLAIM_RES = [
  /\bmyself\b/i,
  /\bI\s+(?:personally|do\s+(?:all\s+(?:of\s+)?)?(?:the|this)\s+(?:actual\s+)?work)\b/i,
  /\bpersonally\b/i,
  /\bhands[\s-]on\b/i,
  /\b(?:nothing\s+is\s+(?:passed|handed|outsourced|delegated)|no\s+sub[\s-]?contract(?:ors?|ing)|no\s+out[\s-]?sourcing|I\s+(?:don['’]?t|do\s+not|never)\s+(?:sub[\s-]?contract|out[\s-]?source|delegate))\b/i,
  /\byou(?:['’]d|['’]ll|\s+would|\s+will)?\s+(?:be\s+)?work(?:ing)?\s+(?:with\s+me\s+directly|directly\s+with\s+me)\b/i,
]
/** The letter's sentences in which Artem claims he does the work in person. */
export function selfClaims(letter) {
  return _sents(letter).filter(s => _SELF_CLAIM_RES.some(re => re.test(s)))
}
/** 23.1 (record-only): a self-claim on a posting that does not ask for one. */
export function selfClaimUnasked(letter, postingText) {
  return postingWantsSoloWorker(postingText) ? [] : selfClaims(letter)
}

// 24.5 (record-only): "the changes are then made there" -- the work with nobody doing it
const _AGENTLESS_RE = /\b(?:changes?|fix(?:es)?|corrections?|updates?|edits?|adjustments?|optimi[sz]ations?|improvements?|recommendations?|restructur\w+|implementation|the\s+work)\b[^.!?\n]{0,30}?\b(?:is|are|gets?|will\s+be|would\s+be|can\s+be)\s+(?:then\s+|also\s+|all\s+)?(?:made|implemented|applied|carried\s+out|done|handled|executed|performed|completed|fixed)\b(?!\s+by\b)/i
/** 24.5 (record-only): the sentences that say work "is made / done" without saying who does it. */
export function agentlessWork(letter) {
  return _sents(letter).filter(s => _AGENTLESS_RE.test(s))
}

export const NEVER_NOT_AGENCY_RULE = `NEVER WRITE "not an agency", "I'm not an agency", "no agency" or "individual freelancer, not an agency" (owner, 2026-12-21): the profile shows an agency badge, so the client disproves it in one click. This holds even when the posting asks for a freelancer or says "no agencies".`
export const SELF_CLAIM_RULE = `WHO DOES THE WORK (owner, 2026-12-17): never write that Artem does the work himself ("myself", "I do this work", "hands-on", "personally", "nothing is passed to a team") unless the per-posting note WHO DOES THE WORK ON THIS POSTING allows it. Say what gets done in plain first person: "I make the changes in the account", "I fix the tags", "site fixes go to your developer as tickets". An ordinary "I" sentence about the work is always fine. Never a passive with nobody doing it ("the changes are made", "fixes are implemented"). Past letters shown as examples may contain such lines: do not copy them.
${NEVER_NOT_AGENCY_RULE}`
/** 23.1 / 23.7: the per-posting note, sent with every letter prompt. */
export function soloWorkerNote(postingText) {
  if (postingWantsSoloWorker(postingText)) {
    return `WHO DOES THE WORK ON THIS POSTING: the client wants the work done by the person they hire. ONE short line in the whole letter may say how they work with Artem, never in the first two sentences, and true to this posting: "You'd work with me directly, and I make the changes in your account." or "I do the work myself; nothing is passed to a team." One of them, once. ${NEVER_NOT_AGENCY_RULE}`
  }
  return `WHO DOES THE WORK ON THIS POSTING: the posting does not ask, so the letter says nothing about it: no "myself", "I do this work", "hands-on", "personally". Say what gets done in plain first person ("I make the changes in the account").${postingInvolvesClientTeam(postingText)
    ? ' The posting mentions the client\'s own developer or team, so one clause may say what goes to them ("site fixes go to your developer as tickets with the URLs"), without "myself".'
    : ' Do not split the work between Artem and a developer: the posting mentions no developer or team.'}`
}

// ── 23.7 "not an agency" ─────────────────────────────────────────────────────────────────────────
const _AG = '(?:an?\\s+)?(?:(?:big|large|marketing|digital|seo|ppc|faceless|full[\\s-]service)\\s+)*agency'
const _NOT_AGENCY_RE = new RegExp(`\\b(?:not|isn['’]?t|rather\\s+than|instead\\s+of)\\s+(?:with\\s+|through\\s+)?${_AG}\\b(?!\\s+(?:account|side))|\\bno\\s+agency\\b(?!\\s+(?:account|side))`, 'i')
// about the client's own past or present agency, not about Artem: "your last agency", "the agency you left"
const _CLIENT_AGENCY_RE = /\byour\s+(?:[\w-]+\s+){0,2}agency\b|\bthe\s+agency\s+(?:you|that|who)\b/i
/** 23.7: the sentences claiming Artem is not an agency. */
export function notAgencyClaims(letter) {
  return _sents(letter).filter(s => _NOT_AGENCY_RE.test(s) && !_CLIENT_AGENCY_RE.test(s))
}
const _cap = (s) => s.replace(/^(\W*)([a-z])/, (_, a, b) => a + b.toUpperCase())
function _dropClaim(s) {
  let t = s
  // "I'm not an agency, so you'd work with me directly." -> "You'd work with me directly."
  t = t.replace(new RegExp(`^\\s*(?:and\\s+|but\\s+)?(?:I(?:['’]m|\\s+am)|this\\s+is|there(?:['’]s|\\s+is))\\s+(?:not\\s+${_AG}|no\\s+agency)(?:\\s+(?:involved|here|in\\s+(?:the\\s+)?(?:between|middle)))?\\s*(?:[,;:]\\s*(?:so|and|but)?\\s*|\\s+(?:so|and|but)\\s+|\\s*[—–-]\\s*|[.!?]*\\s*$)`, 'i'), '')
  // ", not an agency," / "(not an agency)" / ", no agency layers" / "rather than an agency"
  t = t.replace(new RegExp(`\\s*\\(\\s*(?:and\\s+)?(?:not|no)\\s+${_AG}\\s*\\)`, 'gi'), '')
  t = t.replace(new RegExp(`\\s*[,;—–-]?\\s*(?:and\\s+)?\\b(?:(?:not|rather\\s+than|instead\\s+of)\\s+(?:with\\s+|through\\s+)?${_AG}|no\\s+agency(?:\\s+(?:layers?|overhead|middle\\s?m[ae]n|team|involved|in\\s+(?:the\\s+)?(?:between|middle)))?)\\b(?=\\s*(?:[,;:.!?]|[—–]|$|\\s+(?:and|so|but|who|with)\\b))`, 'gi'), '')
  return t.replace(/\s+([,.;:!?])/g, '$1').replace(/^[\s,;:]+/, '')
}
/** 23.7 (deterministic): take the "not an agency" words out; a sentence that was only that claim goes. */
export function stripNotAgencyClaims(text) {
  const src = String(text || '')
  const changed = []
  if (!_NOT_AGENCY_RE.test(src)) return { text: src, changed }
  const out = src.split('\n').map(line => {
    if (!_NOT_AGENCY_RE.test(line)) return line
    return line.split(/(?<=[.!?])(\s+)/).map(p => {
      if (!notAgencyClaims(p).length) return p
      const next = _cap(_dropClaim(p))
      if (next === p) return p
      changed.push(p.trim())
      return next.split(/\s+/).filter(w => /\w/.test(w)).length < 3 ? '' : next
    }).join('').replace(/[ \t]{2,}/g, ' ').trim()
  }).join('\n').replace(/\n{3,}/g, '\n\n')
  return { text: changed.length ? out : src, changed }
}

// ── 23.9 proof matches the service first, the industry second ────────────────────────────────────
const _SEO_RE = /\bseo\b|\bsearch\s+engine\s+optimi[sz]ation\b|\blink[\s-]?building\b|\borganic\s+(?:search|traffic|rankings?)\b/i
const _ADS_RE = /\bgoogle\s+ads?\b|\badwords\b|\bppc\b|\bpaid\s+(?:search|media|ads?|advertising)\b|\bpmax\b|\bperformance\s+max\b|\bshopping\s+ads?\b|\bmeta\s+ads?\b|\bfacebook\s+ads?\b/i
/** 'seo' | 'ads' | 'mixed' | null: the lane(s) the posting buys. */
export function proofLane(postingText) {
  const t = String(postingText || '')
  const seo = _SEO_RE.test(t), ads = _ADS_RE.test(t)
  return seo && ads ? 'mixed' : seo ? 'seo' : ads ? 'ads' : null
}
const _servicesOf = (id) => { const c = CASE_BY_ID[id]; return c ? (c.services || [c.service]) : [] }
const _MULTI_MARKET_RE = /\bmulti[\s-]?lingual\b|\bmulti(?:ple)?[\s-]+(?:languages?|markets?|countries)\b/i
/** 23.9 (record-only): the cases a letter cites from the wrong lane on a single-lane posting. */
export function proofLaneMismatch(letter, postingText) {
  const lane = proofLane(postingText)
  if (lane !== 'seo' && lane !== 'ads') return []
  const want = lane === 'seo' ? 'seo' : 'ppc', wrong = lane === 'seo' ? 'ppc' : 'seo'
  return casesMentioned(letter).filter(id => {
    const s = _servicesOf(id)
    if (!s.includes(wrong) || s.includes(want)) return false
    // the standing exception: Multilingual Site supports a multi-market paid job
    return !(id === 'multilingual-site' && lane === 'ads' && _MULTI_MARKET_RE.test(String(postingText)))
  })
}
export const PROOF_SERVICE_FIRST_RULE = `PROOF MATCHES THE SERVICE FIRST, THE INDUSTRY SECOND (owner, 2026-12-18; wins over every "closest industry" / "exact vertical" rule): on an SEO posting the proof is an SEO case (Golden State Trailers for local, city or service pages; Derma Solution for technical SEO). A Google Ads case (FridgeFix, Nectar Flowers, House Painting, Atlant, ChronoCash) is never the proof on an SEO-only posting, even when its industry is closer, and an SEO case is never the proof on a Google Ads-only posting. On a mixed posting each item takes its own lane's case, within the case limit.`

// ── 23.5 the case limit, with the names ──────────────────────────────────────────────────────────
/**
 * How many cases this letter may name and which second case would be allowed. An explicit number in the posting
 * ("at least 5 case studies") still wins (Task 21.3, max 5).
 */
export function caseAllowance(postingText) {
  const asked = Math.min(5, casesRequestedByPosting(postingText) || 0)
  const lane = proofLane(postingText)
  const inLane = (id) => lane === 'seo' ? _servicesOf(id).includes('seo') : lane === 'ads' ? _servicesOf(id).includes('ppc') : true
  const direct = CASE_LEDGER.filter(c => directMatchCaseIds(postingText).has(c.id) && inLane(c.id)).map(c => c.id)
  return { limit: asked >= 2 ? asked : direct.length >= 2 ? 2 : 1, direct, asked }
}
export function caseLimitNote(postingText, { openerCaseId = null } = {}) {
  const { limit, direct, asked } = caseAllowance(postingText)
  const names = direct.map(id => CASE_BY_ID[id].name)
  const opener = openerCaseId && CASE_BY_ID[openerCaseId] ? CASE_BY_ID[openerCaseId].name : ''
  const lines = []
  if (asked >= 2) lines.push(`CASE LIMIT FOR THIS LETTER: the posting asks for ${asked} examples, so up to ${asked} DIFFERENT cases in the whole letter, numbered answers included.`)
  else if (limit === 2) lines.push(`CASE LIMIT FOR THIS LETTER: at most 2 cases in the WHOLE letter (opener, body and numbered answers together), and only from the direct matches: ${names.join(', ')}. Anything else: 1 case.`)
  else lines.push(`CASE LIMIT FOR THIS LETTER: exactly ONE case in the WHOLE letter (opener, body and numbered answers together)${names.length ? `; the direct match is ${names[0]}` : '; no case is a direct match, so name the single closest one from the right service'}.`)
  if (opener) lines.push(`${opener} opens this letter: it counts towards the limit and its name is never written again. Later answers say "that account" / "the same project".${asked < 2 && !names.some(n => n !== opener) ? ' No second case.' : ''}`)
  if (asked < 2) lines.push('A question asking for "examples", "projects" or "clients" (plural) does not raise the limit: name the allowed case(s) once, and answer the rest from method. ' + (opener
    ? `A numbered question about past work is answered with how that account was run ("On that account ..."), without the name ${opener} and without its opening figures again.`
    : 'When a numbered question asks for past results, put the case in THAT answer and nowhere else.'))
  return lines.join(' ')
}

/** The missing-answer repair call sees only the questions, so it is told which cases the letter already names. */
export function casesAlreadyNamedNote(letter) {
  const names = casesMentioned(letter).map(id => CASE_BY_ID[id].name)
  if (!names.length) return ''
  return `CASES ALREADY IN THE LETTER: ${names.join(', ')}. They count towards the limit: do not repeat their figures, refer to them as "the ${names[0]} project above", and add another case only if the limit still allows it. Never write what Artem has not done ("I haven't worked with ..."); start with the closest match instead ("My closest match is ...").`
}

// ── 23.6 one offer: the SEO plan only when the posting asks for a plan ───────────────────────────
const _PLAN_ASK_RES = [
  /\b(?:send|share|provide|include|submit|give|attach|prepare|create|develop|outline|present|propose|deliver|need|want|require|looking\s+for|with)\b[^.!?\n]{0,50}\b(?:seo|marketing|growth|promotion|content|link[\s-]?building|organic|90[\s-]day|(?:3|6|12|three|six)[\s-]month)\s+(?:[\w-]+\s+){0,2}(?:plan|strategy|roadmap|proposal)\b/i,
  /\b(?:send|share|provide|include|submit|give|attach|outline|present|propose)\b[^.!?\n]{0,30}\b(?:your|a|an)\s+(?:[\w-]+\s+){0,3}(?:plan|strategy|roadmap)\b/i,
  /\b(?:strategy|plan)\s+proposal\b/i,
]
/** 23.6: the posting asks the applicant for a plan / strategy proposal. */
export function postingAsksSeoPlan(postingText) {
  return _PLAN_ASK_RES.some(re => re.test(String(postingText || '')))
}
const _PLAN_OFFER_RE = /\b(?:3|three)[\s-]month\s+(?:custom\s+)?(?:seo\s+)?(?:promotion\s+)?plan\b|\bseo\s+promotion\s+plan\b|\bpromotion\s+plan\b/i
const _AUDIT_OFFER_RE = /\bI(?:['’]ll|['’]d|\s+will|\s+would|\s+can)\b[^.?!\n]{0,80}\baudit\b|\baudit\s+samples?\b|\bsample\s+(?:of\s+a\s+recent\s+)?(?:technical\s+)?(?:seo\s+|google\s+ads\s+)?audit\b/i
/** 23.6 (record-only): 'plan-unasked' | 'plan-and-audit' | '' */
export function planOfferUnasked(letter, postingText) {
  const t = String(letter || '')
  if (!_PLAN_OFFER_RE.test(t)) return ''
  if (_AUDIT_OFFER_RE.test(t)) return 'plan-and-audit'
  return postingAsksSeoPlan(postingText) ? '' : 'plan-unasked'
}
/** 23.6: which single offer an SEO posting gets. */
export function oneOfferNote(postingText) {
  if (proofLane(postingText) !== 'seo') return ''
  return postingAsksSeoPlan(postingText)
    ? 'ONE OFFER FOR THIS LETTER: the posting asks for a plan, so the offer is the 3-month SEO promotion plan with its sample. No audit offer and no audit sample next to it.'
    : 'ONE OFFER FOR THIS LETTER: the posting does not ask for a plan or strategy proposal, so never offer the 3-month SEO promotion plan and never attach its sample, also when the work is ongoing. This wins over any KB rule that calls the plan mandatory for SEO jobs.'
}

// ── 23.10 the opener never restates the brief ────────────────────────────────────────────────────
export const OPENER_RULE = `THE FIRST SENTENCE NEVER RESTATES THE BRIEF (owner, 2026-12-21): never "You want ...", "You need ...", "You're looking for ...", "You'd like ...", and no paraphrase of what the client asked for. It says what Artem would check or do FIRST on THIS client's site, account or business ("I'd start by checking whether each repair service has its own page that can rank locally"). A list of the client's own items never comes first either.`
const _RESTATE_START_RE = /^\W*(?:so\s+)?you(?:\s+(?:want|need|are\s+(?:looking|after|seeking)|would\s+like|asked\s+for)|['’]re\s+(?:looking|after|seeking)|['’]d\s+like)\b/i
const _REQ_RE = /\b(?:need|want|looking\s+for|seeking|would\s+like|should|must|hiring|help\s+(?:us|me|with))\b/i
const _STOP = new Set('the and for you your our are with this that have from will can not but all any who what when where which how into about need needs want wants looking look help would could should more most also than they them their there here then just start starting first'.split(' '))
const _stem = (w) => w.replace(/(?:ing|ed|es|s)$/, '')
const _toks = (s) => [...new Set((String(s || '').toLowerCase().match(/[a-z][a-z0-9-]{2,}/g) || []).filter(w => !_STOP.has(w)).map(_stem))]
/** 23.10 (record-only). `lead` = the letter's first sentence with any requested code word taken off. */
export function openerRestatesBrief(lead, postingText) {
  const s = String(lead || '')
  if (_RESTATE_START_RE.test(s)) return { why: 'starts with what the client wants' }
  const own = _toks(s)
  if (own.length < 5) return null
  for (const req of _sents(String(postingText || '')).filter(x => _REQ_RE.test(x))) {
    const set = new Set(_toks(req))
    const share = own.filter(w => set.has(w)).length / own.length
    if (share >= 0.65) return { why: `shares ${Math.round(share * 100)}% of its words with the request`, request: req.slice(0, 160) }
  }
  return null
}

/** Every per-posting note of Task 23, for the letter prompts (standard, Short reply, chat edit). */
export function cleanupNotes(postingText, opts = {}) {
  return [soloWorkerNote(postingText), caseLimitNote(postingText, opts), oneOfferNote(postingText)].filter(Boolean).join('\n\n')
}
