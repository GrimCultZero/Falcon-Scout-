// Task 14 Part 2 B / E (2026-12-09): the "Short reply" letter. Pure functions only; JobDetail.jsx wires them.
//
// Shape (owner research, 2026-12-09): 60-110 words. No headings, no bullet lists, no em-dashes, no case-study block,
// no pleasantries, no greeting line, signed "Artem". Part 1 still applies, compactly: one "what you get" line, at most
// one checkable proof line, the posting's read-check (A.3 inserts a missing one after generation).
//
// The OPENING is chosen by rule, and the rule used is recorded (generations / proposals.first_line_rule).
// Task 15.3 (2026-12-10): sentence 1 is ALWAYS the observation (the owner's typed sentence, or one the generator
// writes), specific to this client; a fixed rule-1 / rule-2 sentence in first place would make every Short reply of
// that type open identically (clients archive same-opening proposals; previewRepeatsRecent would fire). Sentence 2:
//   1  the posting asks Artem directly about price / what is included / timing / availability -> the answer, with the
//      real figures from the facts block (exception: the posting says to START with the price -> price first)
//   2  agency replacement / takeover (lettersV2.postingIsAgencyReplacement) -> what Artem keeps and what he checks
//      first, phrased for this account
//   3  otherwise -> what he would do first
// A read-check phrase the posting requires first always comes first (A.3 inserts it when missing).
// Then: one receive line, at most one proof line, one direct question the client can answer in a line, "Artem".
// Task 16.4 (owner, 2026-12-10): NO separate method sentence ("Next, I'd go through search terms, location targeting,
// bidding and ad copy..." made proof 28223 run 127 words). What Artem checks or does first is said once, in the
// opening; rule 1 does not add "keep your account history" unless the posting says there is an existing account.
//
// Every check here is RECORD-ONLY. The only text-changing steps on a Short reply are the ones every letter already
// has (markdown / dash cleanup, the never-state-what-Artem-lacks strip, the placeholder gate) plus A.3.
import { cleanupNotes } from './letterCleanup.js'   // Task 23
import { classifyAdsIntent, adsIntentNote, postingIsAgencyReplacement, postingInstructionsNote, LETTERS_V2_RULES, agencyReplacementNote, usdCurrencyNote, subFloorRateNote, vaguePostingNote, postingIsVague, scopeItemsNote, shortMaxWords, buildPostingNote } from './lettersV2.js'

export const SHORT_MIN_WORDS = 60
export const SHORT_MAX_WORDS = 110
export const OBSERVATION_PROMPT = 'What did you notice, or what would you check first? (one sentence)'

// ── rule 1: direct questions to the applicant about price / included / timing / availability ──
// A question to Artem, not a fact about the client: "Budget: $500" or "we need it done in 2 weeks" is not one;
// "What is your rate?", "Please include your price", "How soon can you start?", "Are you available 20 h/week?" are.
const ASK_RE = /\?|\b(?:please\s+)?(?:share|tell\s+(?:us|me)|let\s+(?:us|me)\s+know|include|provide|state|quote|confirm|send|mention|specify|outline|indicate)\b|\b(?:what(?:'s|\s+is|\s+are|\s+would)|how\s+(?:much|soon|long|quickly|many\s+hours)|when\s+(?:can|could|would)\s+you|are\s+you\s+(?:available|free|able)|do\s+you\s+have\s+(?:availability|capacity))\b/i
const TOPICS = [
  // Artem's own price, not the client's figures: "cost per lead", "agency rates" (an article topic) are not asks.
  ['price', /\b(?:your\s+(?:(?:hourly|monthly|fixed|proposed|preferred|usual)\s+)?(?:price|pricing|rate|rates|fee|fees|quote|cost|charge)|(?:price|pricing|rate|fee|quote)\s+(?:for|per)\s+(?:the|this|each|your|milestone|month|website|hour)|how\s+much\s+(?:would|do|will|for|is)|what\s+(?:would|do)\s+you\s+charge|(?:monthly|hourly|fixed|management|proposed)\s+(?:price|rate|fee|cost)|quote\s+(?:a|your|on|for)\b|estimated\s+(?:fixed\s+)?(?:price|cost|quote)|pricing\s+(?:structure|works|model)|what(?:'s|\s+is)\s+the\s+price)\b/i],
  ['included', /\b(?:what(?:'s|\s+is)?\s+included|included\s+in|deliverables?|what\s+(?:do|would)\s+(?:we|I)\s+get|what\s+you(?:'d|\s+would)?\s+deliver|scope\s+of\s+(?:work|your))\b/i],
  ['timing', /\b(?:timeline|time\s*frame|turnaround|how\s+(?:soon|long|quickly)|when\s+(?:can|could)\s+you\s+start|start\s+date|eta|how\s+many\s+days|deadline)\b/i],
  // "share measurable results where available" is not an availability ask
  ['availability', /\b(?:your\s+(?:weekly\s+|current\s+)?availability|availability\s+(?:to\s+start|for|and)|weekly\s+availability|(?:are|is)\s+you\s+available|available\s+(?:to\s+start|for\s+(?:a\s+)?(?:call|\d)|\d+\s*(?:hours|hrs|h\b))|hours?\s+(?:per|a|each)\s+week|time\s*zone\s+overlap)\b/i],
]
const YOU_RE = /\b(?:you|your|applicants?|freelancers?|candidates?)\b/i

function _sentences(text) {
  return String(text || '').split(/(?<=[.!?])\s+|\n+/).map(s => s.trim()).filter(Boolean)
}

/** The direct price / included / timing / availability asks in a posting. { asks: ['price', ...], lines: [...] } */
export function directQuestions(postingText) {
  const asks = new Set()
  const lines = []
  for (const s of _sentences(postingText)) {
    if (s.length > 400 || !ASK_RE.test(s) || !YOU_RE.test(s)) continue
    // an instruction about the letter itself (read-checks) is not a question about the work
    if (/\bstart\s+(?:your\s+)?(?:proposal|application|reply|cover\s+letter)\s+with\b/i.test(s)) continue
    let hit = false
    for (const [k, re] of TOPICS) if (re.test(s)) { asks.add(k); hit = true }
    if (hit) lines.push(s.slice(0, 220))
  }
  // A "Please include in your application:" header asks for every bullet under it ("- Your fixed price and
  // turnaround time for the audit." has no ask verb of its own). Proof run 27555, 2026-12-09.
  let inList = false
  for (const raw of String(postingText || '').split(/\n/)) {
    const l = raw.trim()
    if (!l) continue
    const bullet = /^(?:[-*•]|\d{1,2}[.)])\s+/.test(l)
    if (!bullet) {
      inList = l.length <= 140 && /\b(?:include|provide|share|send|tell\s+(?:us|me)|answer|mention|state|let\s+(?:us|me)\s+know)\b/i.test(l)
        && /\b(?:application|proposal|apply|applying|reply|response|bid)\b|:\s*$/i.test(l)
      continue
    }
    if (!inList) continue
    let hit = false
    for (const [k, re] of TOPICS) if (re.test(l)) { asks.add(k); hit = true }
    if (hit && !lines.includes(l.slice(0, 220))) lines.push(l.slice(0, 220))
  }
  return { asks: [...asks], lines }
}

// "Start your proposal with your hourly rate" / "Begin your application by stating your fixed price": the posting
// itself puts the price first (Task 15.3 exception).
const PRICE_FIRST_RE = /\b(?:start|begin|open|lead)\s+(?:off\s+)?(?:your\s+|the\s+)?(?:proposal|application|reply|response|bid|cover\s+letter|message)?\s*(?:with|by)\s+(?:stating\s+|giving\s+|quoting\s+|including\s+|telling\s+(?:us|me)\s+|sharing\s+)?(?:your\s+|a\s+|the\s+)?(?:(?:hourly|fixed|total|monthly|proposed|expected|estimated|flat)\s+)?(?:price|pricing|rate|quote|fee|cost|budget)\b/i
export function postingWantsPriceFirst(postingText) {
  return PRICE_FIRST_RE.test(String(postingText || ''))
}

/** 1 / 2 / 3, the rule that picks the first line (see the header). */
export function firstLineRule(postingText) {
  if (directQuestions(postingText).asks.length) return 1
  if (postingIsAgencyReplacement(postingText)) return 2
  return 3
}

// Task 16.4: the posting says the client already has an account / campaigns running (an existing setup to keep).
// Without it, rule 1 writes nothing about keeping account history (proof 28034, a beauty studio with no account).
const EXISTING_ACCOUNT_RE = /\b(?:existing|current|active|live|running|old|previous)\s+(?:google\s+ads\s+|ppc\s+|ads?\s+|search\s+|pmax\s+|meta\s+)?(?:account|accounts|campaigns?|ads|setup|structure)\b|\b(?:our|my|the)\s+(?:google\s+ads|ppc|ads|adwords)\s+(?:account|campaigns?)\b|\b(?:we|i)\s+(?:have|already\s+have|currently\s+have|are\s+(?:currently\s+)?running|have\s+been\s+running|run|ran)\s+(?:a\s+|an\s+|some\s+|our\s+)?(?:google\s+ads|ppc|ads|adwords|campaigns?|search\s+campaigns?|pmax)\b|\b(?:campaigns?|ads)\s+(?:are|is)\s+(?:already\s+)?(?:running|live|active)\b|\bcurrently\s+(?:running|spending|advertising)\b|\b(?:take\s+over|takeover|inherit)\b/i
export function postingHasExistingAccount(postingText) {
  return EXISTING_ACCOUNT_RE.test(String(postingText || ''))
}
// Task 16.4: a method sentence after the opening ("Next, I'd go through ...", "Then I'd ...", "After that I'd ...").
export const METHOD_SENTENCE_RE = /^(?:next|then|after\s+that|from\s+there|after\s+(?:this|which)|second(?:ly)?|third(?:ly)?)\b[\s,]*(?:i(?:['’]d|['’]ll|\s+would|\s+will|\s+go|\s+check|\s+look|\s+review|\s+move)|we(?:['’]d|['’]ll)|comes?)\b/i

export function cleanObservation(s) {
  return String(s || '').replace(/\s+/g, ' ').trim().slice(0, 400)
}

// Task 15.3: the first sentence never has a fixed shape. These are the shapes the 2026-12-09 proof runs fell into.
export const TEMPLATE_OPENER_RE = /^(?:my\s+(?:management\s+)?fee\s+is|i(?:['’]d|\s+would)\s+keep\s+(?:your|the)\s+account\s+history)\b/i

function _observationSentence(obs) {
  return obs
    ? `ARTEM'S OWN OBSERVATION, typed by him: "${obs}". Keep it in substance: same claim, same specifics; light grammar polish only. It is the core of the letter; never drop it.`
    : 'ONE specific observation about THIS posting that you write yourself, built on something the client wrote (their budget, their account state, a number, their stated problem, their site) and what you would check first because of it. Named and concrete, never a restatement of the title, and NEVER a general statement about their industry or about how searches, buyers or budgets usually behave (that reads as teaching them something). Candidates, never findings: you have not seen the account.'
}
const NO_HISTORY_NOTE = 'This posting does NOT say there is an existing account or running campaigns: write nothing about keeping their account history, existing campaigns or learning data.'
const RULE_TEXT = {
  1: (dq, obs, { priceFirst = false, existingAccount = true } = {}) => {
    const answer = `the direct answer to what the posting asks about (${dq.asks.join(' / ')}), with the real figures from ARTEM'S BUSINESS FACTS (fixed fees, turnaround). If a question has no figure on record, answer the part that does and say nothing about the rest. The questions:\n${dq.lines.map(l => `  - ${l}`).join('\n')}`
    const history = existingAccount ? '' : `\n${NO_HISTORY_NOTE}`
    return (priceFirst
      ? `OPENING (rule 1, the posting says to START with the price): SENTENCE 1 = ${answer}\nSENTENCE 2 = ${_observationSentence(obs)}`
      : `OPENING (rule 1): SENTENCE 1 = ${_observationSentence(obs)}\nSENTENCE 2 = ${answer}\nThe figure must be in sentence 2 at the latest. Do NOT open with your fee ("My management fee is…", "My fee is…"): sentence 1 is the observation.`) + history
  },
  2: (dq, obs) => `OPENING (rule 2, this posting moves the work away from someone who ran it before): SENTENCE 1 = ${_observationSentence(obs)}\nSENTENCE 2 = ONE sentence on what Artem KEEPS and what he CHECKS FIRST, phrased for THIS account: name what is worth keeping here (their campaigns, products, the history or learning the posting mentions) and the one thing from this posting he checks first. ${obs ? 'If Artem\'s observation already names what he checks first, sentence 2 says what he keeps and builds on it; never write a second "I\'d check … first". ' : ''}Do NOT use the stock wording "I'd keep your account history" / "I'd keep the account history", and do NOT open with it. Never criticise the previous agency or freelancer.`,
  3: (dq, obs) => `OPENING (rule 3): SENTENCE 1 = ${_observationSentence(obs)}\nSENTENCE 2 (only if sentence 1 does not already say it) = the ONE thing Artem would do or check first here, in one sentence.`,
}

/**
 * The Short reply prompt. facts = buildArtemFactsBlock(...) + renderCaseFactsBlock() text from JobDetail (the same
 * facts the standard letter uses). screeningBlock = shortScreeningBlock(sq) or ''.
 */
export function buildShortReplyPrompt({ title = '', postingText = '', rule, observation = '', instr = null, facts = '', kbRules = '', screeningBlock = '', hourlyMax = null, intentFallback = null }) {
  // 22.4: the offer matches what the client is buying (review / fix / manage / launch / quote)
  const intent = adsIntentNote(classifyAdsIntent(`${title}\n${postingText}`, { fallback: intentFallback }))
  // 17.1: a posting that pays under Artem's floor gets no hourly figure, a fixed price instead
  const subFloor = subFloorRateNote(hourlyMax, `${title}\n${postingText}`)
  const dq = directQuestions(postingText)
  const obs = cleanObservation(observation)
  // 18.2: a thin posting with no observation typed by Artem opens by engaging directly (his own typed observation always stays sentence 1)
  const vague = !obs ? vaguePostingNote(postingText, { short: true }) : ''
  // 19.2 / 19.3: a multi-part posting (3+ pieces of work) may run to 130 words and must name every piece
  const maxWords = shortMaxWords(`${title}\n${postingText}`)
  const scope = scopeItemsNote(`${title}\n${postingText}`, { title })
  // 20.3: a build headline: the receive line names their list, no audit, a build proof
  const build = buildPostingNote(`${title}\n${postingText}`)
  const system = `You write a SHORT REPLY to an Upwork job posting for Artem Yatsuk, a Google Ads / PPC / SEO and ecommerce web development specialist (12 years). It is a reply, not a cover letter: the client should be able to read all of it in the preview.

SHAPE (absolute):
- ${SHORT_MIN_WORDS}-${maxWords} words for the reply itself, aim for ${maxWords > SHORT_MAX_WORDS ? '100-120 (this posting lists several pieces of work, and every one is named)' : '80-95'} (screening answers, if any, come after it and do not count). Proof runs on 2026-12-09 landed at 112-121 words when aiming at the limit.
- No credential sentence (years of experience, Partner status, "I've run Google Ads for..."): the proof line is the only proof.
- Plain prose in 3-5 short paragraphs. No headings, no labels, no bullet or numbered lists, no em-dashes or en-dashes, no case-study block, no greeting line ("Hi", "Hello", "Dear"), no pleasantries ("thanks for posting", "I hope", "I'd love to"), no credential opener.
- Order: the opening (rule below), which is the only place that says what Artem checks or does first; then ONE line saying what the client receives; then at most ONE proof line; then ONE direct question the client can answer in a line; then "Artem" alone on the last line.
- NO METHOD SENTENCE (Task 16.4): never add a sentence that walks through further steps ("Next, I'd go through search terms, location targeting, bidding and ad copy", "Then I'd ...", "After that ..."). One check, named once, in the opening.
- If the posting LISTS two or more things to include in the application (a "please include" list, numbered questions), answer each one AFTER the reply as a numbered answer ("1. ", "2. ", ...), 1-3 sentences, the answer first, one specific detail. They do not count toward the word limit and are not repeated in the reply. "Artem" stays the very last line, after them. Never write labelled paragraphs ("Audit price:") or anything after "Artem".
- The receive line uses only deliverables on record (see the rules below); the proof line names ONE case from the case facts with ONE of its real figures that fits this brief and where to see it ("attached as PDF" / "attached in profile highlights"). No proof line is better than a weak one.

WRITING: Spelling, grammar and punctuation are correct. Never add a mistake on purpose.

FACTS (non-negotiable): 12 years is Artem's only experience figure (you may leave it out). Never state what Artem lacks. Never invent a number, client, timeline, fee or result: figures come only from ARTEM'S BUSINESS FACTS and the case facts. GEO/AEO: describe the approach only, never a result. Capacity only when the posting asks. NEVER write anything about Artem being human or AI, or how the reply was written (no "real person", "not ChatGPT", "not a bot"); the client's own AI deliverables (an AI chatbot, AI search tools) are work you name plainly.

${(RULE_TEXT[rule] || RULE_TEXT[3])(dq, obs, { priceFirst: rule === 1 && postingWantsPriceFirst(postingText), existingAccount: postingHasExistingAccount(`${title}\n${postingText}`) })}
${vague ? `\n${vague}\n` : ''}The opening sentence is never a stock sentence that would open every reply of this type. If the posting requires a phrase or code word first (INSTRUCTIONS IN THE POSTING), it comes first, then sentence 1.${usdCurrencyNote(postingText) ? `

${usdCurrencyNote(postingText)}` : ''}${subFloor ? `

${subFloor}` : ''}

${scope ? `${scope}

` : ''}${build ? `${build}

` : ''}${intent ? `${intent}

` : ''}LENGTH CHECK: count the words of the reply before you answer; over ${maxWords}, cut (drop the proof line before anything else).${obs && rule === 1 ? ' With a price answer AND Artem\'s observation, leave the proof line out.' : ''}

${LETTERS_V2_RULES}
${facts}${kbRules}`
  const v2 = [postingInstructionsNote(instr), agencyReplacementNote(`${title}\n${postingText}`), cleanupNotes(`${title}\n${postingText}`)].filter(Boolean).join('\n\n')
  const user = `Write the short reply for this job.\n\nTITLE: ${title}\n\nPOSTING:\n${String(postingText).slice(0, 6000)}${v2 ? `\n\n${v2}` : ''}${screeningBlock ? `\n\n${screeningBlock}` : ''}`
  return { system, user, rule, directAsks: dq.asks }
}

// ── E. screening answers in Short reply mode ──
export function shortScreeningBlock(sq) {
  if (!sq || !sq.questions || !sq.questions.length) return ''
  const list = sq.questions.map(q => `  ${q.n}. ${q.title ? q.title + ': ' : ''}${String(q.text).slice(0, 600)}`).join('\n')
  return `SCREENING QUESTIONS (${sq.questions.length}): after the reply's last paragraph and BEFORE the "Artem" line, answer every one, in order, one paragraph each, beginning with its number exactly like "1." (and its short title if the client gave one). Each answer: 1-3 sentences, the answer first, one specific detail, never restate the question, no lists unless the question asks for a list. Figures only from the facts; a figure not on record is left out silently.
THE QUESTIONS:
${list}`
}

// ── record-only checks ──
export function wordCount(text) {
  return (String(text || '').match(/[A-Za-z0-9$€£%][\w$€£%'’.,/+-]*/g) || []).length
}

/** The reply body: everything before the first numbered screening answer (and without the "Artem" signature). */
export function replyBody(text) {
  const lines = String(text || '').split('\n')
  const i = lines.findIndex(l => /^\s*(?:\*\*)?\d{1,2}\s*[.)](?:\*\*)?\s+\S/.test(l))
  const body = (i >= 0 ? lines.slice(0, i) : lines).join('\n')
  return body.replace(/\n\s*Artem\s*$/i, '').trim()
}

/** Codes for a Short reply that misses its shape. All record-only. */
export function shortReplyChecks(letter, { postingText = '', rule = null } = {}) {
  const t = String(letter || '').trim()
  const body = replyBody(t)
  const codes = []
  const wc = wordCount(body)
  if (wc < SHORT_MIN_WORDS || wc > shortMaxWords(postingText)) codes.push('shortReplyLengthOff')   // 19.2: 130 on a multi-part posting
  if (/^\s*(?:#{1,6}\s|[A-Z][\w &/'’-]{1,40}:\s*$)/m.test(body)) codes.push('shortReplyHasHeading')
  if (/^\s*(?:[-*•]\s+|\d{1,2}[.)]\s+)/m.test(body)) codes.push('shortReplyHasList')
  if (/[—–]/.test(t)) codes.push('shortReplyHasEmDash')
  if (/^\s*(?:hi|hello|hey|dear|greetings|good\s+(?:morning|afternoon|evening))\b/i.test(body)) codes.push('shortReplyHasGreeting')
  if (/\b(?:thanks?\s+for\s+(?:posting|sharing|the\s+opportunity)|i\s+hope\s+(?:you|this)|i(?:'d|\s+would)\s+love\s+to|excited\s+to)\b/i.test(body)) codes.push('shortReplyHasPleasantry')
  if (!/\n\s*Artem\s*$/.test(t)) codes.push('shortReplyNotSignedArtem')
  if (/\bcase\s+stud(?:y|ies)\s*:|^\s*(?:relevant|results?|case)\b[^\n]{0,40}:\s*$/im.test(body)) codes.push('shortReplyCaseBlock')
  if (!/\?/.test(body)) codes.push('shortReplyNoQuestion')
  // a number left with no answer (proof run 28223: the grounding gate removed an unledgered sentence after "1.")
  if (/^\s*(?:\*\*)?\d{1,2}\s*[.)](?:\*\*)?\s*$/m.test(t)) codes.push('shortReplyEmptyNumberedAnswer')
  // Task 15.3: a code word the posting asked for on its own first line is not the opening sentence.
  const opening = _openingSentences(body)
  if (rule === 1) {
    if (!/[$€£]\s?\d|\b\d+\s*(?:working\s+)?(?:days?|hours?|weeks?|h)\b/i.test(opening.slice(0, 2).join(' '))) codes.push('shortReplyRule1NoFigureEarly')
  }
  if (TEMPLATE_OPENER_RE.test((opening[0] || '').replace(/^["“*(\[]+/, ''))) codes.push('shortReplyTemplateOpener')
  // Task 16.4: a "Next, I'd ..." method sentence after the opening
  if (opening.slice(1).some(x => METHOD_SENTENCE_RE.test(x.replace(/^["“*(\[]+/, '')))) codes.push('shortReplyMethodSentence')
  // Task 16.4: "keep your account history" when the posting names no existing account
  if (postingText && !postingHasExistingAccount(postingText) && /\bkeep(?:ing)?\s+(?:your|the)\s+(?:account\s+)?(?:history|existing\s+campaigns|learning|data)\b/i.test(body)) codes.push('shortReplyHistoryWithoutAccount')
  return codes
}

/** The reply's sentences from the first real one: a lone code-word line (no end punctuation, up to 6 words) is skipped. */
function _openingSentences(body) {
  const lines = String(body || '').replace(/^\s+/, '').split('\n')
  const first = (lines[0] || '').trim()
  const rest = lines.length > 1 && first && !/[.!?]$/.test(first) && first.split(/\s+/).length <= 6 ? lines.slice(1).join('\n') : lines.join('\n')
  return _sentences(rest)
}

/** E: numbered screening answers longer than 3 sentences (record-only). */
export function screeningAnswersTooLong(letter) {
  const out = []
  for (const para of String(letter || '').split(/\n{2,}/)) {
    const m = para.match(/^\s*(?:\*\*)?(\d{1,2})\s*[.)]/)
    if (!m) continue
    const rest = para.replace(/^\s*(?:\*\*)?\d{1,2}\s*[.)](?:\*\*)?\s*(?:[^:\n]{1,60}:\s*)?/, '')
    if (_sentences(rest).length > 3) out.push(Number(m[1]))
  }
  return out
}
