// Task 14 Part 2 B / E (2026-12-09): the "Short reply" letter. Pure functions only; JobDetail.jsx wires them.
//
// Shape (owner research, 2026-12-09): 60-110 words. No headings, no bullet lists, no em-dashes, no case-study block,
// no pleasantries, no greeting line, signed "Artem". Part 1 still applies, compactly: one "what you get" line, at most
// one checkable proof line, the posting's read-check (A.3 inserts a missing one after generation).
//
// The FIRST LINE is chosen by rule, and the rule used is recorded (generations / proposals.first_line_rule):
//   1  the posting asks Artem directly about price / what is included / timing / availability -> answer those first,
//      with the real figures from the facts block
//   2  agency replacement / takeover (lettersV2.postingIsAgencyReplacement) -> what Artem keeps and what he checks first
//   3  otherwise -> the owner's observation (typed in the Short reply box), or one the generator writes
// Then: what he would do first, one receive line, at most one proof line, one direct question the client can answer
// in a line, "Artem".
//
// Every check here is RECORD-ONLY. The only text-changing steps on a Short reply are the ones every letter already
// has (markdown / dash cleanup, the never-state-what-Artem-lacks strip, the placeholder gate) plus A.3.
import { postingIsAgencyReplacement, postingInstructionsNote, LETTERS_V2_RULES, agencyReplacementNote } from './lettersV2.js'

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

/** 1 / 2 / 3, the rule that picks the first line (see the header). */
export function firstLineRule(postingText) {
  if (directQuestions(postingText).asks.length) return 1
  if (postingIsAgencyReplacement(postingText)) return 2
  return 3
}

export function cleanObservation(s) {
  return String(s || '').replace(/\s+/g, ' ').trim().slice(0, 400)
}

const RULE_TEXT = {
  1: (dq) => `FIRST LINE (rule 1): the posting asks you directly about ${dq.asks.join(' / ')}. Answer that FIRST, in the opening sentence, with the real figures from ARTEM'S BUSINESS FACTS (fixed fees, turnaround). If the posting's question has no figure on record, answer the part that does and say nothing about the rest. The questions:\n${dq.lines.map(l => `  - ${l}`).join('\n')}`,
  2: () => 'FIRST LINE (rule 2): this posting moves the work away from someone who ran it before. Open with what Artem KEEPS (the account history and the learning the campaigns have built, the campaigns that work; no rebuild from scratch) and the ONE thing he CHECKS FIRST, taken from this posting. Never criticise the previous agency or freelancer.',
  3: (dq, obs) => obs
    ? `FIRST LINE (rule 3): open with ARTEM'S OWN OBSERVATION, typed by him: "${obs}". Keep it in substance: same claim, same specifics; light grammar polish only. It is the core of the letter.`
    : 'FIRST LINE (rule 3): open with ONE specific observation about THIS posting: what a symptom or setup like theirs usually means, or what you would check first and why. Named and concrete, never a restatement of the title. Candidates, never findings: you have not seen the account.',
}

/**
 * The Short reply prompt. facts = buildArtemFactsBlock(...) + renderCaseFactsBlock() text from JobDetail (the same
 * facts the standard letter uses). screeningBlock = shortScreeningBlock(sq) or ''.
 */
export function buildShortReplyPrompt({ title = '', postingText = '', rule, observation = '', instr = null, facts = '', kbRules = '', screeningBlock = '' }) {
  const dq = directQuestions(postingText)
  const obs = cleanObservation(observation)
  const system = `You write a SHORT REPLY to an Upwork job posting for Artem Yatsuk, a Google Ads / PPC / SEO and ecommerce web development specialist (12 years). It is a reply, not a cover letter: the client should be able to read all of it in the preview.

SHAPE (absolute):
- ${SHORT_MIN_WORDS}-${SHORT_MAX_WORDS} words for the reply itself, aim for 80-95 (screening answers, if any, come after it and do not count). Proof runs on 2026-12-09 landed at 112-121 words when aiming at the limit.
- No credential sentence (years of experience, Partner status, "I've run Google Ads for..."): the proof line is the only proof.
- Plain prose in 3-5 short paragraphs. No headings, no labels, no bullet or numbered lists, no em-dashes or en-dashes, no case-study block, no greeting line ("Hi", "Hello", "Dear"), no pleasantries ("thanks for posting", "I hope", "I'd love to"), no credential opener.
- Order: the first line (rule below); then what Artem would do FIRST; then ONE line saying what the client receives; then at most ONE proof line; then ONE direct question the client can answer in a line; then "Artem" alone on the last line.
- If the posting LISTS two or more things to include in the application (a "please include" list, numbered questions), answer each one AFTER the reply as a numbered answer ("1. ", "2. ", ...), 1-3 sentences, the answer first, one specific detail. They do not count toward the word limit and are not repeated in the reply. "Artem" stays the very last line, after them. Never write labelled paragraphs ("Audit price:") or anything after "Artem".
- The receive line uses only deliverables on record (see the rules below); the proof line names ONE case from the case facts with ONE of its real figures that fits this brief and where to see it ("attached as PDF" / "attached in profile highlights"). No proof line is better than a weak one.

FACTS (non-negotiable): 12 years is Artem's only experience figure (you may leave it out). Never state what Artem lacks. Never invent a number, client, timeline, fee or result: figures come only from ARTEM'S BUSINESS FACTS and the case facts. GEO/AEO: describe the approach only, never a result. Capacity only when the posting asks. NEVER write anything about AI, bots, being human, a "real person" or ChatGPT.

${RULE_TEXT[rule] ? RULE_TEXT[rule](dq, obs) : RULE_TEXT[3](dq, obs)}${obs && rule !== 3 ? `

ARTEM'S OWN OBSERVATION, typed by him: "${obs}". It is the core of the letter: it comes RIGHT AFTER the first line (it replaces the generic "what I would do first"), kept in substance: same claim, same specifics; light grammar polish only. Never drop it.${rule === 2 ? ' It IS the "checks first" part of the first line: open with what Artem keeps, then this; never write a second "I\'d check ... first".' : ''}` : ''}

LENGTH CHECK: count the words of the reply before you answer; over ${SHORT_MAX_WORDS}, cut (drop the proof line before anything else).${obs && rule === 1 ? ' With a price answer AND Artem\'s observation, leave the proof line out.' : ''}

${LETTERS_V2_RULES}
${facts}${kbRules}`
  const v2 = [postingInstructionsNote(instr), agencyReplacementNote(`${title}\n${postingText}`)].filter(Boolean).join('\n\n')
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
  if (wc < SHORT_MIN_WORDS || wc > SHORT_MAX_WORDS) codes.push('shortReplyLengthOff')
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
  if (rule === 1) {
    const first = _sentences(body)[0] || ''
    if (!/[$€£]\s?\d|\b\d+\s*(?:working\s+)?(?:days?|hours?|weeks?|h)\b/i.test(first)) codes.push('shortReplyRule1NoFigureFirst')
  }
  return codes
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
