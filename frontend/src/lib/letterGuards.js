// ── Letter guards: call offers + the audit-sample mention (2026-09-24) ───────
//
// Two owner rules the prompt already states in full, both broken by the same
// draft (job 16113, 2026-09-24):
//   - Artem does not do ANY live call (analyser Rule 2, "zero exceptions") —
//     the draft asked for "Admin access … plus a quick call to confirm what
//     counts as a qualified lead on your end".
//   - an offered audit always comes with its sample — the draft quoted "$300
//     flat for the audit" and never mentioned the sample.
// Both are made certain here instead of re-asked of the model, in the same
// spirit as _ensureManualAuditClaim / _stripUnaskedRate in JobDetail.jsx. Pure
// functions: JobDetail.jsx wraps them to record telemetry.

import { casesMentioned, CASE_BY_ID } from './caseLedger.js'
import { postingIsBuildNoAudit, intentBlocksAudit } from './lettersV2.js'
import { stripNotAgencyClaims } from './letterCleanup.js'

// ── call offers ──────────────────────────────────────────────────────────────
// Offer shapes only. A bare "call" is nearly always a phone-call CONVERSION in
// these letters ("call tracking", "booked calls", "a phone call or a form
// fill") — of 58 sentences in the sent-letter corpus that mention a call or a
// meeting, one was an offer ("I'd be delighted to jump on a call with you
// guys"). So every pattern needs an offer verb, an offer frame or a
// session-only noun, never the word alone. `nounOnly` marks the patterns that
// match just a noun phrase, where "your …" means the client's own meetings.
const _SESSION_KINDS = 'kick-?off|onboarding|intro(?:ductory)?|handover|hand-?off|walk-?through|wrap-?up|alignment|planning|scoping|training|q&a'
const _SESSION_NOUN_SRC = new RegExp(`\\b(?:${_SESSION_KINDS})\\s+(?:call|meeting|session|zoom)s?\\b`, 'i')
const _CALL_OFFER_RES = [
  // "jump/hop/get on a (quick) call"
  { re: /\b(?:jump|hop|get)\s+on\s+(?:a\s+|the\s+)?(?:quick\s+|short\s+|brief\s+|\d+[- ]?min(?:ute)?s?\s+)?(?:phone\s+|video\s+|zoom\s+)?(?:call|zoom|meeting|chat)\b/i },
  // "a quick / short / 15-minute call, chat or meeting"
  { re: /\b(?:a|one)\s+(?:quick|short|brief|free|\d+[- ]?min(?:ute)?s?)\s+(?:intro(?:ductory)?\s+|discovery\s+|kick-?off\s+|strategy\s+|phone\s+|video\s+|zoom\s+)?(?:call|chat|meeting|zoom)\b/i },
  // "let's / I can / happy to … schedule / book / set up / have a call"
  { re: /\b(?:let'?s|let\s+us|we\s+(?:can|could|should)|i\s+(?:can|could|would|will)|i'?d\s+(?:love|like|be\s+(?:happy|glad|keen))\s+to|happy\s+to|glad\s+to|keen\s+to|feel\s+free\s+to)\s+(?:\w+\s+){0,2}?(?:schedule|book|set\s+up|arrange|have|do|grab|organi[sz]e)\s+(?:a|an)\s+(?:\w+\s+){0,2}?(?:call|meeting|zoom|chat)\b/i },
  // "open / available / free to (a) call", "available for a call(s)"
  // Plural added 2026-10-12: the posting on job 18075 required "Available for
  // meetings between 9:00 and 14:00 EST" and the letter answered in kind, so
  // "meetings" never matched the singular noun.
  { re: /\b(?:open|available|free)\s+(?:to|for)\s+(?:a\s+)?(?:quick\s+|short\s+|brief\s+)?(?:phone\s+|video\s+|zoom\s+)?(?:call|chat|meeting|zoom)s?\b/i },
  // "a call with me / us"
  { re: /\b(?:call|meeting|zoom|chat)\s+with\s+(?:me|us)\b/i },
  // "on / over a call", "over Zoom", "via Google Meet"
  { re: /\b(?:on|over)\s+a\s+(?:quick\s+|short\s+)?(?:phone\s+|video\s+)?call\b(?!\s+(?:tracking|extension|conversion|asset|button|recording))/i },
  { re: /\b(?:on|over|via)\s+(?:zoom|google\s+meet|ms\s+teams|microsoft\s+teams)\b/i },
  // "I'll walk you through the findings" — a live walkthrough, which the
  // prompt bans alongside calls; not when the sentence is about the written
  // deliverable ("the report walks you through…" doesn't match at all).
  { re: /\bwalk\s+you\s+through\b/i, unlessWritten: true },
  // sessions that only ever mean a meeting with Artem. Handover, walkthrough &
  // co. added 2026-09-30 (job 16869: "…, 60-minute handover call walking through
  // dashboards and next steps." went undetected — the posting asked for "a
  // handover session"). Not discovery / strategy: in 537 real letters every one
  // of those was the client's conversion ("booked discovery calls", "free
  // strategy call" on a landing page); none of these was ever anything but an offer.
  { re: _SESSION_NOUN_SRC, nounOnly: true },
  { re: /\bscreen[- ]?shar(?:e|es|ing)\b/i, nounOnly: true },
  { re: /\b(?:zoom|video|teams)\s+(?:call|meeting|session)s?\b/i, nounOnly: true },
]
// Context that makes a match NOT an offer by Artem. Each one has to govern the
// matched phrase directly — "No fluff, happy to jump on a call" is still an
// offer.
//   negated      "instead of a screen-share", "without waiting on a call", "no Zoom calls"
//                (a real sent letter: "written updates so your team always has
//                current status without waiting on a call")
//   client-owned "your weekly Zoom calls" (noun-only patterns)
//   their funnel "a CTA so prospects can book a quick call", "every lead who books a quick call"
//   written      "I'll walk you through every fix in the written report"
const _NEGATED_TAIL_RE = /(?:\b(?:without|instead\s+of|rather\s+than|no\s+need\s+(?:for|to))\s+(?:[\w'-]+\s+){0,2}|\bskip(?:ping)?\s+(?:the\s+)?|\b(?:don'?t|do\s+not|won'?t|will\s+not|doesn'?t|never)\s+(?:need|require|have|do|offer|schedule|book)\s+(?:(?:a|an|the|any)\s+)?|\b(?:no|not)\s+(?:(?:a|an|the|any)\s+)?)$/i
const _CLIENT_OWNED_TAIL_RE = /\byour\s+(?:[\w-]+\s+){0,2}$/i
const _FUNNEL_TAIL_RE = /\b(?:cta|button|landing\s+page|booking\s+page|booking\s+form|calendar\s+link)\b[^.!?\n]{0,60}$|\b(?:visitors?|prospects?|leads?|customers?|buyers?|users?|patients?|homeowners?|people|clients?)\b[^.!?\n]{0,30}\b(?:book|books|booking|booked|schedule|schedules|scheduling|request|requests)\s+$/i
const _WRITTEN_RE = /\b(?:written|in\s+writing|report|document|doc|pdf)\b/i

const _ABBREV_TAIL_RE = /(?:\b[A-Z]\.[A-Z]|\be\.g|\bi\.e|\bvs|\betc|\bapprox|\bInc|\bLtd|\bCo|\bSt|\bNo|\bMr|\bMs|\bDr)$/

// Sentences of one line, keeping the whitespace after each so a line can be
// rebuilt byte-for-byte when nothing in it changes.
function _sentencePieces(line) {
  const pieces = []
  let start = 0
  const re = /[.!?]+(?=\s|$)/g
  let m
  while ((m = re.exec(line))) {
    if (_ABBREV_TAIL_RE.test(line.slice(Math.max(0, m.index - 8), m.index))) continue
    const end = m.index + m[0].length
    let next = end
    while (next < line.length && /\s/.test(line[next])) next++
    pieces.push({ text: line.slice(start, end), sep: line.slice(end, next) })
    start = next
  }
  if (start < line.length) pieces.push({ text: line.slice(start), sep: '' })
  return pieces
}

// Is a match preceded by `before` Artem's own offer? Not when negated, the
// client's own meeting (noun-only patterns), their funnel, or quoted CTA copy.
// ACCEPTING a call is as forbidden as offering one, and until 2026-10-12 only
// offering was detected. Job 18075 closed with "EST meetings (9:00 - 14:00) work
// for me." and nothing fired: the posting listed "Available for meetings between
// 9:00 and 14:00 EST" as a hard requirement, so the letter simply agreed. KB #5
// is explicit that confirming counts ("do NOT confirm availability for a call"),
// and the prescribed answer is to redirect to the written deliverable rather
// than agree or refuse.
//
// "call" in these letters nearly always means a CONVERSION ("call tracking",
// "booked calls"), so a scheduling signal must appear in the same sentence — a
// clock time, a timezone, a window, a weekday. Checked against all 326 sent
// letters: zero matches, while "Call tracking works for me", "booked calls are
// the metric that works for me" and "I can make your calls convert" stay clear.
const _SCHEDULING_SIGNAL_RE = /\b\d{1,2}[:.]\d{2}\b|\b\d{1,2}\s*[-–]\s*\d{1,2}\b|\b(?:est|edt|cst|cdt|pst|pdt|gmt|utc|cet|cest|eest|eet)\b|\btimes?\b|\btime\s*zone\b|\bwindow\b|\bslots?\b|\bschedul\w*|\bmornings?\b|\bafternoons?\b|\b(?:mon|tues|wednes|thurs|fri)day\b|\bavailabilit\w*/i
const _CALL_ACCEPT_RES = [
  // "EST meetings (9:00 - 14:00) work for me", "those meeting times work for me"
  /\b(?:calls?|meetings?|zooms?|chats?|sessions?)\b[^.\n]{0,45}\bworks?\s+for\s+me\b/i,
  // "I can make 9-14 EST for calls"
  /\bi\s+(?:can|could)\s+(?:make|do|manage)\b[^.\n]{0,35}\b(?:calls?|meetings?|zooms?)\b/i,
]
function _acceptIn(sentence) {
  if (!_SCHEDULING_SIGNAL_RE.test(sentence)) return null
  if (_WRITTEN_RE.test(sentence)) return null
  for (const re of _CALL_ACCEPT_RES) {
    const m = sentence.match(re)
    if (m) return { index: m.index, match: m[0] }
  }
  return null
}

function _offerContextOk(before, nounOnly) {
  if (_NEGATED_TAIL_RE.test(before)) return false
  if (nounOnly && _CLIENT_OWNED_TAIL_RE.test(before)) return false
  if (_FUNNEL_TAIL_RE.test(before)) return false
  if (((before.match(/["“”]/g) || []).length % 2) === 1) return false   // inside quoted CTA copy
  return true
}

// Earliest call offer in one sentence, or null.
function _offerIn(sentence) {
  let best = null
  for (const { re, nounOnly, unlessWritten } of _CALL_OFFER_RES) {
    const g = new RegExp(re.source, re.flags.includes('g') ? re.flags : re.flags + 'g')
    let m
    while ((m = g.exec(sentence))) {
      if (!_offerContextOk(sentence.slice(0, m.index), nounOnly)) continue
      if (unlessWritten && _WRITTEN_RE.test(sentence)) continue
      if (!best || m.index < best.index) best = { index: m.index, match: m[0] }
      break
    }
  }
  return best
}

// A session woven into a sentence — "…, 60-minute handover call walking through
// dashboards and next steps." (job 16869, 2026-09-30), "Week 1: kick-off call to
// align on goals, then the audit." Until 2026-09-30 these were only reported
// ("cutting it safely needs judgment"); the owner: never. KB #5: never offer a
// call; #400 bans video walkthroughs and #3 recordings — so the counterpart is
// WRITTEN. It replaces the session in place and the sentence keeps its shape:
// "…, a written handover walking through dashboards and next steps."
const _WOVEN_SESSION_RE = new RegExp(
  `(\\b(?:a|an|one)\\s+)?((?:(?:quick|short|brief|free|live|final|\\d+[- ]?min(?:ute)?s?|\\d+[- ]?hours?|one[- ]hour|half[- ]hour)\\s+){0,2})\\b(${_SESSION_KINDS})\\s+(?:call|meeting|session|zoom)(s?)\\b`, 'gi')
// Already has a determiner ("the handover call", "our final kick-off call"):
// the written counterpart takes no article of its own.
const _DETERMINED_TAIL_RE = /\b(?:a|an|one|the|this|that|these|those|our|my|their|its|each|every|any|same)\s+(?:[\w-]+\s+){0,2}$/i
function _writtenFor(kind, plural) {
  const k = kind.toLowerCase().replace(/-/g, '')
  const noun = /^(?:handover|handoff|wrapup)$/.test(k) ? 'handover'
    : k === 'walkthrough' ? 'walkthrough'
    : k === 'training' ? 'guide'
    : k === 'q&a' ? 'Q&A'
    : 'brief'   // kick-off, onboarding, intro, alignment, planning, scoping
  return `written ${noun}${plural ? 's' : ''}`
}
function _rewriteWovenSessions(sentence) {
  let changed = false
  const out = sentence.replace(_WOVEN_SESSION_RE, (m, art, mods, kind, plural, offset, whole) => {
    const before = whole.slice(0, offset)
    if (!_offerContextOk(before, true)) return m
    changed = true
    const noun = _writtenFor(kind, !!plural)
    const rep = plural || (!art && _DETERMINED_TAIL_RE.test(before)) ? noun : `a ${noun}`
    return before.trim() ? rep : rep[0].toUpperCase() + rep.slice(1)
  })
  return changed ? out : null
}

// Every call offer left in a letter: [{ match, sentence }].
export function findCallOffers(text) {
  const out = []
  for (const line of String(text || '').split('\n')) {
    for (const p of _sentencePieces(line)) {
      const o = _offerIn(p.text) || _acceptIn(p.text)
      if (o) out.push({ match: o.match, sentence: p.text.trim() })
    }
  }
  return out
}

// "…, plus a quick call to confirm X." — the call is one item in a list of
// things Artem needs. Rewritten to ask in writing when the verb is about
// getting information; otherwise the clause goes. The call may be named
// ("…, and a 20-minute kick-off call to confirm lead definitions" — job 16869,
// the same shape as 16113 with one word more, which this used to miss).
const _CALL_CLAUSE_RE = /(\s*,?\s+(?:plus|and|or|along\s+with|as\s+well\s+as)\s+)((?:a|one)\s+(?:quick\s+|short\s+|brief\s+|\d+[- ]?min(?:ute)?s?\s+)?(?:(?:phone|video|zoom|strategy|discovery|kick-?off|onboarding|intro(?:ductory)?|handover|hand-?off|walk-?through|wrap-?up|alignment|planning|scoping)\s+)?(?:call|chat|meeting|session))\b(\s+to\s+([a-z]+))?([^.!?]*)([.!?]*)\s*$/i
const _WRITTEN_OK_VERBS = new Set(['confirm', 'clarify', 'define', 'agree', 'align', 'pin', 'nail', 'specify', 'outline', 'lock', 'settle', 'verify', 'check', 'map', 'list', 'flag', 'note', 'share'])
// A sentence whose whole point is the call: "Happy to hop on a quick call…",
// "If it helps, I can also jump on a call…", "Would you be open to a call?",
// "Once you share access, we can set up a short call…".
const _OFFER_FRAME_RE = /^\s*(?:(?:once|after|when|if|before|ideally|first)[^,]{0,60},\s*|(?:and|also|plus|or|then)[,\s]+)?(?:(?:i'?m|i\s+am|i'?d\s+be|i\s+would\s+be|i'?ll\s+be)\s+(?:also\s+)?(?:happy|glad|keen|open|available|free|delighted|more\s+than\s+happy)|i'?d\s+(?:love|like|welcome)|i\s+would\s+(?:love|like|welcome)|happy|glad|keen|open|available|free|delighted|let'?s|let\s+us|we\s+(?:can|could|should)|i\s+(?:can|could)\s+(?:also\s+)?(?:jump|hop|get|schedule|set\s+up|do|have|arrange|book|walk)|i'?ll\s+(?:also\s+)?walk|would\s+you|are\s+you|could\s+we|can\s+we|shall\s+we|feel\s+free|(?:a|one)\s+(?:quick|short|brief|\d+[- ]?min(?:ute)?s?)\s+(?:call|chat|meeting)|(?:jump|hop)\s+on|book|schedule)\b/i

export function stripCallOffers(text) {
  const src = String(text || '')
  const removed = [], rewritten = []
  const paras = src.split(/\n\s*\n/)
  const outParas = paras.map(para => {
    const lines = para.split('\n').map(line => {
      const pieces = _sentencePieces(line)
      let touched = false
      for (let i = 0; i < pieces.length; i++) {
        const s = pieces[i].text
        const offer = _offerIn(s)
        if (!offer) continue
        const clause = s.match(_CALL_CLAUSE_RE)
        const lead = clause ? s.slice(0, clause.index) : ''
        if (clause && clause.index <= offer.index && lead.trim().split(/\s+/).length >= 4) {
          const verb = (clause[4] || '').toLowerCase()
          const next = clause[3] && _WRITTEN_OK_VERBS.has(verb)
            ? lead + clause[1] + 'a short written note' + clause[3] + clause[5] + (clause[6] || '.')
            : lead.replace(/[\s,;:]+$/, '') + (clause[6] || '.')
          rewritten.push({ from: s.trim(), to: next.trim() })
          pieces[i] = { text: next, sep: pieces[i].sep }
          touched = true
        } else if (_OFFER_FRAME_RE.test(s)) {
          removed.push(s.trim())
          // Removing the last sentence must not leave the previous one's
          // trailing whitespace behind.
          if (i === pieces.length - 1 && i > 0) pieces[i - 1] = { text: pieces[i - 1].text, sep: '' }
          pieces.splice(i, 1)
          i--
          touched = true
        } else {
          // Woven into a plan line or a list: the session becomes its written
          // counterpart in place. A verb-framed call woven into a longer
          // sentence ("…, then we can jump on a call to review") is still only
          // reported — offersCall surfaces it.
          const woven = _rewriteWovenSessions(s)
          if (woven) {
            rewritten.push({ from: s.trim(), to: woven.trim() })
            pieces[i] = { text: woven, sep: pieces[i].sep }
            touched = true
          }
        }
      }
      return touched ? pieces.map(p => p.text + p.sep).join('') : line
    })
    return lines.filter(l => l.trim() !== '').join('\n')
  })
  if (!removed.length && !rewritten.length) return { text: src, changed: false, removed, rewritten }
  const out = outParas.filter(p => p.trim() !== '').join('\n\n')
  return { text: out, changed: out !== src, removed, rewritten }
}

// ── the audit sample ─────────────────────────────────────────────────────────
// Client already had the audit done — a "review + implement" job. Offering the
// sample there reads as if the posting wasn't read. Shared with the
// missingAuditSampleMention check in JobDetail.jsx, so the two cannot drift.
export const ALREADY_AUDITED_RE = /\balready\s+(?:have\s+|had\s+)?(?:done|completed|conducted|run|performed)\s+(?:a|an|the)?\s*(?:full\s+|complete\s+)?(?:technical\s+)?(?:seo\s+)?audit\b|\balready\s+(?:have|had|has)\s+(?:a|an|the)\s+(?:technical\s+)?(?:seo\s+)?audit\b/i

// Any existing mention: "I'm attaching a sample of a recent Google Ads audit",
// "audit sample attached", "sample technical SEO audit".
const _SAMPLE_MENTION_RE = /\bsamples?\b[^.\n]{0,80}\baudits?\b|\baudits?\b[^.\n]{0,80}\bsamples?\b/i
// One deliverable per letter: a letter offering the SEO promotion plan does
// not also get the audit sample.
const _SEO_PLAN_RE = /\b(?:seo\s+(?:promotion\s+)?plan|seo\s+roadmap|promotion\s+plan)\b/i
// The audit being OFFERED: its fixed price and the word "audit" in the same
// sentence. "$300/month" is an ad budget and "$700 first month" is the
// retainer, so neither counts.
// 22.1: $150 since 2026-12-16 ($300 before; an old letter is still read)
const _PPC_AUDIT_OFFER_RE = /\$(?:150|300)\b(?!\s*(?:\/|per\b|a\s+(?:mo|month|day|week)))[^.\n]{0,60}\baudit\b|\baudit\b[^.\n]{0,60}\$(?:150|300)\b(?!\s*(?:\/|per\b|a\s+(?:mo|month|day|week)))/i
const _SEO_AUDIT_OFFER_RE = /\$700\b(?!\s*(?:\/|per\b|a\s+(?:mo|month))|[^.\n]{0,30}\b(?:first|1st|setup|set-up)\s+month)[^.\n]{0,60}\baudit\b|\b(?:seo|technical|site)\s+audit\b[^.\n]{0,60}\$700\b/i
// Artem's own wording — the most-used sample sentences in his sent letters
// (33 and 9 uses respectively).
export const AUDIT_SAMPLE_SENTENCES = {
  ppc: "I'm attaching a sample of a recent Google Ads audit so you can see the format and depth.",
  seo: "I'm attaching a sample technical SEO audit so you can see the format and depth.",
  both: "I'm attaching a sample of a recent Google Ads audit and a sample technical SEO audit so you can see the format and depth.",
}

// ── what the posting asks for (2026-09-25, job 16242) ───────────────────────
// Validated against all 476 postings in the DB; every added alternative was
// read match by match (WORKLOG.md, 2026-09-25).

// Does the posting ask for a timeline? The first alternative group is the
// original inline regex from JobDetail.jsx, unchanged. It missed "timeline" as
// one item in a list of requested things — job 16242: "Please apply with a
// relevant before-and-after project example, your proposed first steps,
// timeline, and cost." — so coverHasTimeline flagged the timeline the client
// had asked for. The added shapes found 11 more genuine requests in the DB
// ("Give us a timeline and a fixed price", "Your timeline in business days",
// "confirm your fixed price and timeline"). A label followed by a colon is the
// client stating THEIR terms ("**Project Timeline & Budget:** …"), not a
// request, so it is excluded.
export const _TIMELINE_ASK_ORIGINAL_RE = /\b(rough\s+timelines?|timelines?\s+for|provide\s+(?:a\s+)?timelines?|estimated?\s+(?:timelines?|completions?|deliver(?:y|ies)|durations?)|how\s+long\s+(?:will|would|does|it|to)\b|turn[\s-]?around\s+times?|delivery\s+times?(?:frames?|lines?)?|when\s+(?:can|could|will)\s+you\s+(?:complete|finish|deliver|start|have)|time\s*frames?|timeframes?|\beta\b|how\s+(?:soon|quickly)|completion\s+times?|expected\s+(?:timelines?|durations?|completions?))\b/i
const _PRICE_WORD = '(?:costs?|budget|price|pricing|rates?|quotes?|fees?|estimates?)'
const _LIST_JOIN = '(?:\\s*,\\s*(?:and\\s+)?|\\s+and\\s+|\\s*&\\s*|\\s*\\/\\s*|\\s*\\+\\s*)'
const _TIMELINE_ASK_ADDED_RES = [
  // "timeline, and cost" / "timeline and fixed-price quote"
  new RegExp(`\\btimelines?${_LIST_JOIN}(?:(?:the|your|a|an)\\s+)?(?:estimated\\s+|proposed\\s+|expected\\s+|total\\s+|fixed[\\s-]price\\s+)?${_PRICE_WORD}\\b(?!\\s*\\*{0,2}\\s*:)`, 'i'),
  // "fixed price and timeline" / "costs and timelines"
  new RegExp(`\\b${_PRICE_WORD}${_LIST_JOIN}(?:(?:the|your|a|an)\\s+)?(?:estimated\\s+|proposed\\s+|expected\\s+)?timelines?\\b(?!\\s*\\*{0,2}\\s*:)`, 'i'),
  // "Your timeline", "your proposed timeline", "realistic timeline"
  /\b(?:your|proposed|estimated|anticipated|approximate|realistic|suggested)\s+timelines?\b(?!\s*\*{0,2}\s*:)/i,
  // "Give us a timeline …", "share … your proposed strategy, timeline …"
  /\b(?:include|provide|share|send|give|outline|submit|propose|state|tell\s+us|let\s+us\s+know|apply\s+with)\b[^.\n?!]{0,120}\btimelines?\b(?!\s*\*{0,2}\s*:)/i,
  // "What's your timeline?"
  /\btimelines?\s*\?/i,
]
export function postingAsksForTimeline(text) {
  const t = String(text || '')
  return _TIMELINE_ASK_ORIGINAL_RE.test(t) || _TIMELINE_ASK_ADDED_RES.some(re => re.test(t))
}

// Does the posting ask for an example / case study / portfolio? Returns the
// phrase that asks (for the note under the letter), or null. On the DB, 131 of
// 476 postings ask; the matches read as genuine asks. Deliberately NOT matched:
// "for example", "e.g.", and a posting describing its OWN reporting ("reporting
// should show results by campaign").
const _EXAMPLE_ASK_RES = [
  /\bbefore[\s/-]+(?:and|&)?[\s/-]*after\b/i,
  /\b(?:an?|one|two|three|\d+)(?:\s*[-–]\s*\d+)?\s+(?:(?:relevant|recent|specific|real|concrete|similar|detailed|past|previous|brief|short|quick|good|comparable)\s+)*examples?\s+(?:of|where|when|in\s+which|from|that|you|showing)\b/i,
  /\bexamples?\s+of\s+(?:[\w'-]+\s+){0,3}?(?:work|projects?|campaigns?|results?|clients?|sites?|websites?|accounts?|stores?|audits?|successes|wins)\b/i,
  /\b(?:share|send|include|provide|show|attach|link|with|relevant|similar|recent)\b[^.\n]{0,40}\bcase\s+stud(?:y|ies)\b|\bcase\s+stud(?:y|ies)\s+(?:of|from|showing|that|where|you)\b/i,
  /\byour\s+portfolio\b|\bportfolio\s+(?:links?|samples?|examples?|of\s+(?:your|past|previous|similar|relevant)\b)|\b(?:share|send|include|provide|attach|show)\s+(?:us\s+)?(?:a\s+|your\s+)?portfolio\b/i,
  /\b(?:share|describe|tell\s+(?:us|me)\s+about|walk\s+(?:us|me)\s+through|give\s+(?:us|me))\s+(?:an?\s+|one\s+|your\s+)?(?:[\w-]+\s+){0,3}?(?:project|campaign|account|client|site|website|store|situation|time)\s+(?:where|when|that|you|in\s+which)\b/i,
  /\b(?:share|show|include|provide)\s+(?:us\s+)?(?:your\s+|some\s+)?(?:past|previous|recent|proven|measurable|real)\s+results\b/i,
  /\blinks?\s+to\s+(?:[\w'-]+\s+){0,3}?(?:sites?|websites?|stores?|projects?|examples?)\b/i,
]
export function findRequestedExample(text) {
  const t = String(text || '')
  let best = null
  for (const re of _EXAMPLE_ASK_RES) {
    const m = t.match(re)
    if (m && (!best || m.index < best.index)) best = { index: m.index, phrase: m[0] }
  }
  if (!best) return null
  // The sentence around the ask, trimmed, so the note can quote it.
  const from = Math.max(t.lastIndexOf('.', best.index) + 1, t.lastIndexOf('\n', best.index) + 1, best.index - 90)
  const endDot = t.slice(best.index).search(/[.\n?!]/)
  const to = Math.min(endDot === -1 ? t.length : best.index + endDot, best.index + best.phrase.length + 70)
  return { phrase: best.phrase, sentence: t.slice(from, to).replace(/\s+/g, ' ').trim() }
}

// Does the letter give an example — a named case, or a link to real work?
// A live URL answers a portfolio ask as well as a case study does (KB #518:
// "Live proof sites — share the URL when a client wants examples").
const _URL_RE = /\bhttps?:\/\/\S+|\b[a-z0-9-]+\.(?:com|net|org|io|co|build|store|shop|ua|ca|de|uk|us)(?:\.[a-z]{2})?\b/i
export function letterGivesExample(text) {
  const t = String(text || '')
  return casesMentioned(t).length > 0 || _URL_RE.test(t)
}

// ── the audit case (2026-11-02, job 21630) ──────────────────────────────────
// Does the posting ask to SEE an audit Artem has done: an audit case, an audit
// sample, examples of past audits? Job 21630: "One redacted audit or performance
// case showing the problem, your analysis, recommended actions, and what you
// personally did." The letter offered Derma Solution (a results case) as the
// audit case. Artem: "why are you picking Derma solution as audit case and not
// the real audit case?" Not matched: the audit the client is buying ("deliver an
// audit report", "a full SEO audit of our site").
const _AUDIT_KIND = String.raw`(?:(?:seo|technical(?:\s+seo)?|site|website|google\s+ads|ppc|ads?|account|paid\s+media)\s+)*`
const _AUDIT_CASE_ASK_RES = [
  // "audit or performance case", "audit examples", "audit or growth strategy examples"
  new RegExp(String.raw`\baudits?\s+(?:or\s+[\w-]+\s+(?:[\w-]+\s+)?)?(?:cases?|case\s+stud(?:y|ies)|samples?|examples?)\b`, 'i'),
  // "examples of previous SEO audits", "examples of similar large-scale WordPress content audits"
  new RegExp(String.raw`\b(?:samples?|examples?|copy)\s+of\s+(?:an?\s+|your\s+|one\s+of\s+your\s+)?(?:[\w-]+\s+){0,4}?audits?\b`, 'i'),
  // "a redacted sample audit", "sample technical SEO audit"
  new RegExp(String.raw`\b(?:sample|redacted|anonymi[sz]ed)\s+${_AUDIT_KIND}audits?\b`, 'i'),
  // "a technical SEO audit you've delivered", "an audit you've conducted"
  /\baudits?\s+(?:that\s+)?you(?:['’]ve|\s+have)?\s+(?:personally\s+)?(?:done|completed|delivered|conducted|performed|written|produced|run)\b/i,
  // "full-scope website audits (please share samples)"
  /\baudits?\s*\(\s*(?:please\s+)?(?:share|send|attach|include|provide)\s+(?:some\s+)?(?:samples?|examples?)\b/i,
]
export function findAuditCaseAsk(text) {
  const t = String(text || '')
  let best = null
  for (const re of _AUDIT_CASE_ASK_RES) {
    const m = t.match(re)
    if (m && (!best || m.index < best.index)) best = { index: m.index, phrase: m[0] }
  }
  if (!best) return null
  const from = Math.max(t.lastIndexOf('.', best.index) + 1, t.lastIndexOf('\n', best.index) + 1, best.index - 90)
  const endDot = t.slice(best.index).search(/[.\n?!]/)
  const to = Math.min(endDot === -1 ? t.length : best.index + endDot, best.index + best.phrase.length + 70)
  return { phrase: best.phrase, sentence: t.slice(from, to).replace(/\s+/g, ' ').trim() }
}

// Is this KB entry one of the audit samples Artem attaches (#419 technical SEO,
// #6 Google Ads)? Same test as the chat's "Audit Samples" section in api/main.py.
export function isAuditSampleEntry(e) {
  const title = String((e && e.title) || '')
  return /\baudits?\b.*\b(?:examples?|samples?)\b|\b(?:examples?|samples?)\b.*\baudits?\b|\bwork\s+samples?\b/i.test(title) ||
    /^\s*WORK SAMPLE/i.test(String((e && e.content) || ''))
}

// Is this a from-scratch LAUNCH? A negated mention is the opposite signal — job
// 16378: "improve performance rather than simply starting over from scratch" (an
// existing account) read as a launch, so wrongAuditOfferOnLaunch flagged the
// correct audit offer and launchJobMissingCTA asked for a launch CTA. Blank the
// negated phrases before the launch patterns run.
// "a (basic) (Google Ads) setup job" is a THIRD negated target, added 2026-10-07:
// job 16131 is titled "Audit & Fix Existing Search Campaigns" and says "This is
// **not a basic Google Ads setup job**" — the only false positive thrown up by the
// new noun-phrase launch pattern (LAUNCH_FROM_SCRATCH_RE in JobDetail.jsx). The
// article is required ("a … setup"), so an ordinary "we do not have conversion
// tracking setup" is left alone — that is not a claim about the job's type.
export const NEGATED_LAUNCH_RE = /\b(?:rather\s+than|instead\s+of|not|n['’]t|no\s+need\s+to|without|never|avoid(?:ing)?|(?:don['’]?t|do\s+not|does\s+not|doesn['’]?t)\s+(?:want|need)\s+to|isn['’]?t|is\s+not|are\s+not|aren['’]?t)\b[^.\n]{0,40}?\b(?:(?:start(?:ing)?|build(?:ing)?|rebuild(?:ing)?|begin(?:ning)?|launch(?:ing)?|redo(?:ing)?)\s+(?:(?:it|everything|the\s+account|over|again|all\s+over)\s+)*)?(?:from\s+(?:scratch|zero)|a\s+(?:brand[-\s]?)?new\s+(?:google\s+ads?\s+|ad\s+)?account|a\s+(?:basic\s+|simple\s+)?(?:google\s+ads?\s+|ppc\s+)?set\s*-?\s*up(?:\s+(?:job|project))?)\b/gi
export function blankNegatedLaunch(text) {
  return String(text || '').replace(NEGATED_LAUNCH_RE, ' ')
}

// ── letter shapes the generator's checks read (2026-09-25, job 16252) ────────
// Does the letter say it attaches an AUDIT sample? Any word order, singular or
// plural, within one sentence. The old inline test only accepted "attach … sample
// … audit" and "audit … sample … attach" with singular words, so it missed 85 of
// the 173 sent letters that do attach one ("I'm attaching recent audit samples",
// "Attaching a recent technical SEO audit sample") — and missingSeoPlanOffer then
// demanded the SEO plan on top of an audit offer that was already there.
export function draftAttachesAuditSample(text) {
  return String(text || '').split('\n').some(line =>
    _sentencePieces(line).some(({ text: s }) => /\battach/i.test(s) && /\bsamples?\b/i.test(s) && /\baudits?\b/i.test(s)))
}

// Are two different case studies run together in one paragraph? (The rule: each
// case study is its own paragraph.) The old inline test counted METRICS, so one
// case quoting two figures — "Derma Solution: +1,861% organic traffic, +14,342%
// conversions" — read as crammed: 22 of its 26 corpus hits were a single case.
// A short lead-in label naming the cases that follow ("Here are some relevant
// results, FridgeFix and House Painting are:") is not cramming. Known limit: two
// ANONYMIZED cases in one paragraph go unseen (1 corpus letter) — those break the
// named-case rule anyway.
export function caseStudiesCrammed(text) {
  return String(text || '').split(/\n\s*\n/).some(p => {
    const t = p.trim()
    if (t.length <= 160 && /:\s*$/.test(t)) return false
    return casesMentioned(t).length >= 2
  })
}

// ── SEO prices (KB Rule 426) ─────────────────────────────────────────────────
// Artem's SEO prices are fixed: the technical audit is $700 flat, and it is
// included in the $1,050/month optimization retainer. Job 16242 quoted "$3,500
// flat" for "the diagnostic phase + implementation coordination + follow-up
// audit" and no check saw it: the SEO price checks only ran when the POSTING
// was classified as an audit request, and this one asked for fixes from an
// audit the client already had. This reads what the LETTER quotes instead.
// Allowed: $700 flat, $1,050/month, the posting's own fixed budget, anything
// hourly (the rate-anchor checks own those), and money that isn't Artem's
// price — case metrics, the client's budget or spend, CPC / CPA / revenue.
const _NOT_A_PRICE_NEAR_RE = /\b(?:ad\s+spend|spend|budget|revenue|sales|cpc|cpa|cpl|roas|aov|per\s+(?:lead|conversion|click|sale|order|customer|booking|call)|cost\s+per|avg|average|mrr|arr|profit|turnover|valuation|funding)\b/i
export function findOffLedgerSeoPrices(text, { postedFixed = null, postingText = '' } = {}) {
  const out = []
  const posted = Number(String(postedFixed ?? '').replace(/[^0-9.]/g, '')) || null
  // A figure the POSTING itself gives is the client's money (their budget or ad
  // spend) restated — "$1K a month only works hard if…" — never Artem's price.
  const postingAmounts = new Set([...String(postingText || '').matchAll(/\$\s?(\d[\d,]*(?:\.\d+)?)\s*([kK])?\b/g)]
    .map(m => parseFloat(m[1].replace(/,/g, '')) * (m[2] ? 1000 : 1)))
  for (const para of String(text || '').split(/\n\s*\n/)) {
    if (casesMentioned(para).length) continue          // a case's own figures
    for (const line of para.split('\n')) {
      for (const { text: s } of _sentencePieces(line)) {
        // A range ("$1,200 - $1,800") is ONE quote: the ledger prices are fixed
        // numbers, so a range is never on it.
        const re = /\$\s?(\d[\d,]*(?:\.\d+)?)\s*([kK])?\b(?:\s*(?:-|–|to)\s*\$?\s?(\d[\d,]*(?:\.\d+)?)\s*([kK])?\b)?/g
        let m
        while ((m = re.exec(s))) {
          const num = (d, k) => parseFloat(d.replace(/,/g, '')) * (k ? 1000 : 1)
          const amount = num(m[1], m[2])
          const high = m[3] ? num(m[3], m[4]) : null
          const after = s.slice(m.index + m[0].length, m.index + m[0].length + 30)
          const around = s.slice(Math.max(0, m.index - 30), m.index + m[0].length + 30)
          if (/^\s*(?:\/\s*(?:hr|hour|h)\b|per\s+hour|an\s+hour|hourly|за\s+годину)/i.test(after)) continue
          if (_NOT_A_PRICE_NEAR_RE.test(around)) continue
          const before = s.slice(Math.max(0, m.index - 40), m.index)
          if (/\byour\b/i.test(before)) continue   // their money
          // "$950/month", and "monthly around $1,200" / "Monthly retainer $950" (a real letter each)
          const monthly = /^\s*(?:\/\s*(?:mo|month)\b|per\s+month|a\s+month|monthly)/i.test(after)
            || /\b(?:monthly|per\s+month|a\s+month)\b[^$\n]{0,15}$|\bretainer\s*(?:of|at|is|:)?\s*$/i.test(before)
          if (high == null) {
            if (monthly ? amount === 1050 : amount === 700) continue
            if (posted && amount === posted) continue
            if (postingAmounts.has(amount)) continue
          }
          out.push({ amount, ...(high != null ? { high } : {}), kind: monthly ? 'monthly' : 'flat', sentence: s.trim() })
        }
      }
    }
  }
  return out
}

export function ensureAuditSampleMention(text, { postingLower = '' } = {}) {
  const src = String(text || '')
  const none = { text: src, inserted: null }
  if (!src || _SAMPLE_MENTION_RE.test(src) || _SEO_PLAN_RE.test(src)) return none
  if (postingLower && ALREADY_AUDITED_RE.test(postingLower)) return none
  // Task 20.3: a build posting that does not ask for an audit never gets an audit sample line added
  if (postingLower && postingIsBuildNoAudit(postingLower)) return none
  // 22.4: a fix / launch / unasked-quote posting never gets an audit sample line added
  if (postingLower && intentBlocksAudit(postingLower)) return none
  const paras = src.split(/\n\s*\n/)
  const ppcIdx = paras.findIndex(p => _PPC_AUDIT_OFFER_RE.test(p))
  const seoIdx = paras.findIndex(p => _SEO_AUDIT_OFFER_RE.test(p))
  if (ppcIdx === -1 && seoIdx === -1) return none
  const kind = ppcIdx !== -1 && seoIdx !== -1 ? 'both' : ppcIdx !== -1 ? 'ppc' : 'seo'
  const idx = Math.max(ppcIdx, seoIdx)
  const p = paras[idx].trimEnd()
  paras[idx] = p + (/[.!?]$/.test(p) ? ' ' : '. ') + AUDIT_SAMPLE_SENTENCES[kind]
  return { text: paras.join('\n\n'), inserted: kind }
}

// ── agency / white-label framing (2026-09-29, jobs 16678 + 16504) ────────────
// Artem pitches himself as a white-label agency ("I run IT Force", "behind other
// agencies' brands", "zero contact with your end clients") ONLY when the posting
// asks for that arrangement. The buyer BEING an agency is not an ask: job
// 16678 ("a growth agency … looking for an experienced Google Ads
// specialist to join us") got "I run IT Force, a small agency that's been
// delivering Google Ads behind other agencies' brands for years", and job 16504
// (two travel brands of the client's own) got "white-label behind other
// agencies' brands … zero contact with your end clients".
//
// The ask, in the posting's own words. Deliberately NOT an ask: the word agency,
// "our clients", "Agency Partner" (16678's title), "looking for an agency" (a
// brand hiring an agency is a direct client — a white-label pitch is wrong there
// too), "reseller" (the DB only has "no markup or reselling of ad spend" and
// "our own resellers"), and white-label as the client's own PRODUCT
// ("white-label payroll", "white-label merchant services brands"). A negated
// sentence is the opposite signal: "No agencies, account managers, or
// white-label providers", "Agencies and subcontracting arrangements are not a
// good fit for this role".
const _WL_PRODUCT = '(?:payroll|merchant|payments?|products?|brands?|apps?|software|platforms?|solutions?|goods|supplements?|skincare|cosmetics|cards?|banking|wallets?)'
const _WL_PRODUCT_RE = new RegExp(`\\bwhite[\\s-]?label(?:ed)?[\\s-]+${_WL_PRODUCT}\\b`, 'i')
const _WHITE_LABEL_ASK_RES = [
  new RegExp(`\\bwhite[\\s-]?label(?:ed|ing)?\\b(?![\\s-]+${_WL_PRODUCT}\\b)`, 'i'),
  /\bwhitelabel\b/i,
  /\bunder\s+(?:our|my)\s+(?:own\s+)?(?:agency['’]?s?\s+)?(?:brand(?:ing)?|name|logo|banner|umbrella)\b/i,
  /\bbehind[\s-]the[\s-]scenes\b/i,
  // the client contact the posting rules out
  /\b(?:no|zero|without)\s+(?:direct\s+)?(?:client|customer)[\s-]?(?:facing|contact)\b/i,
  /\b(?:do\s+not|don['’]?t|never|won['’]?t|will\s+not|must\s+not|should\s+not|not\s+to)\s+(?:directly\s+)?(?:contact|communicate\s+with|talk\s+to|reach\s+out\s+to|speak\s+(?:to|with)|interact\s+with)\s+(?:(?:our|the|any|their)\s+(?:end[\s-]?)?|end[\s-]?)(?:clients?|customers?)\b/i,
  /\b(?:clients?|customers?)\s+(?:won['’]?t|will\s+not|wouldn['’]?t|don['’]?t|do\s+not|never|shouldn['’]?t|should\s+not|must\s+not)\s+(?:know|see|interact|talk|communicate|deal|be\s+aware|hear)\b/i,
  // "a dependable SEO subcontractor", "as a subcontractor"
  /\b(?:an?|as|our)\s+(?:[\w-]+\s+){0,2}sub-?contractors?\b/i,
  // "Paid Media Fulfillment Partner", "looking for a delivery partner"
  /\b(?:seo|ppc|sem|ads?|advertising|media|marketing|digital|web|google\s+ads)\s+(?:fulfil(?:l)?ment|delivery|outsourcing|production|execution)\s+partners?\b/i,
  /\b(?:looking\s+for|seeking|need|hire|hiring|want|searching\s+for)\s+(?:an?\s+|our\s+)?(?:[\w-]+\s+){0,3}?(?:fulfil(?:l)?ment|delivery|outsourcing|production)\s+partners?\b/i,
]
const _WHITE_LABEL_NEGATED_RE = /\b(?:no|not|never|nor)\s+(?:(?:an?|any|the)\s+)?(?:[\w-]+\s+){0,2}?(?:agenc|white[\s-]?label|sub-?contract|intermediar|middlem[ae]n)|\bnot\s+(?:a\s+)?(?:good\s+)?fit\b|\bwill\s+(?:be\s+)?(?:rejected|declined|ignored|disqualified|removed)\b|\bwon['’]?t\s+be\s+considered\b|\bdo\s+not\s+apply\b|\bdon['’]?t\s+apply\b|\b(?:individuals?|freelancers?)\s+only\b/i
export function postingAsksForWhiteLabel(text) {
  for (const line of String(text || '').split('\n')) {
    for (const { text: s } of _sentencePieces(line)) {
      if (_WHITE_LABEL_NEGATED_RE.test(s)) continue
      for (const re of _WHITE_LABEL_ASK_RES) {
        const m = s.match(re)
        if (m) return { phrase: m[0], sentence: s.replace(/\s+/g, ' ').trim() }
      }
    }
  }
  return null
}

// The pitch, in a letter: the white-label arrangement, or Artem calling himself
// an agency. Never "IT Force" or "my team" alone — web-dev letters name the
// team on purpose (KB #478, build + SEO + analytics in one engagement). When
// white-label is the client's own PRODUCT, a letter about their market says the
// word without pitching anything (a sent letter to a payroll bureau: "an
// accountancy firm evaluating white-label partners"), so the bare word is only
// counted when the posting doesn't sell it.
const _WHITE_LABEL_WORD_RES = [/\bwhite[\s-]?label(?:ed|ing)?\b/i, /\bwhitelabel\b/i]
const _WHITE_LABEL_PITCH_RES = [
  /\bbehind\s+(?:other\s+|partner\s+)?agenc(?:y|ies)['’]?s?\s+(?:own\s+)?brands?\b/i,
  /\bbehind\s+your\s+(?:agency['’]?s?\s+)?(?:brand|name|logo)\b/i,
  /\bunder\s+(?:your|their|other\s+agencies['’]?)\s+(?:agency['’]?s?\s+)?(?:own\s+)?(?:brand(?:ing)?|name|logo|banner)\b/i,
  /\b(?:zero|no|without(?:\s+any)?)\s+(?:direct\s+)?contact\s+with\s+(?:your\s+|their\s+)?(?:end[\s-]?)?clients?\b/i,
  /\bpresent\s+(?:(?:it|them|this|these|those)\s+|(?:the|my|our)\s+[\w-]+\s+)?as\s+your\s+own\b/i,
  /\byou\s+(?:stay|remain)\s+(?:front|client)[\s-]?facing\b/i,
  /\binvisible\s+(?:partner|to\s+your\s+clients)\b/i,
  /\bI\s+run\s+(?:IT\s+Force,?\s+)?(?:a|an)\s+(?:[\w-]+\s+){0,2}agency\b/i,
  /\bIT\s+Force,?\s+(?:is\s+)?(?:a|my|our)\s+(?:[\w-]+\s+){0,2}agency\b/i,
  /\b(?:my|our)\s+(?:own\s+)?agency\b/i,
]
export function findWhiteLabelPitch(text, { postingText = '' } = {}) {
  const t = String(text || '')
  const out = []
  const res = _WL_PRODUCT_RE.test(String(postingText || '')) ? _WHITE_LABEL_PITCH_RES : [..._WHITE_LABEL_WORD_RES, ..._WHITE_LABEL_PITCH_RES]
  for (const re of res) {
    const m = t.match(re)
    if (m && !out.some(o => o.toLowerCase() === m[0].toLowerCase())) out.push(m[0])
  }
  return out
}

// ── logistics the client didn't ask about (KB Rule 436, 2026-09-29) ──────────
// "Never volunteer logistics (timezone, hours, reporting cadence, availability)
// the client did not ask for." The check (moved here from JobDetail.jsx) had no
// posting side: its comment said a rewrite pass would keep the ones the client
// asked for, and that pass was deleted on 2026-09-02. So job 16684, whose posting
// lists "Your availability to start.", got "Available to start immediately"
// flagged as volunteered. Each group's patterns are the old ones, unchanged; the
// posting side is new.
const _LOGISTICS = [
  { kind: 'timezone',
    res: [/\b(?:i'?m|i\s+am|based|operate|working)\s+(?:in\s+)?(?:UTC|GMT|EST|PST|CET|EET|CST|MST)\b/i, /\btime\s*zone\s+(?:overlap|isn'?t|is\s+not|won'?t)\b/i],
    asked: /\btime\s*zones?\b|\b(?:UTC|GMT|EST|EDT|PST|PDT|CET|CEST|EET|CST|MST|AEST|BST)\b|\boverlap\b|\b(?:business|working|office)\s+hours\b/i },
  { kind: 'working hours',
    res: [/\b(?:working\s+hours?|work\s+async|async\s+(?:work|with\s+structured))\b/i, /\bdaily\s+stand-?ups?\b/i],
    asked: /\b(?:business|working|office)\s+hours\b|\basync(?:hronous(?:ly)?)?\b|\bstand-?ups?\b|\bwork(?:ing)?\s+schedule\b|\boverlap\b/i },
  { kind: 'reporting cadence',
    res: [/\bstructured\s+(?:weekly|monthly|biweekly)\s+report/i, /\b(?:weekly|monthly|biweekly)\s+(?:performance\s+)?report(?:s|ing)\s+(?:so|on|of|covering|against)\b/i],
    asked: /\b(?:weekly|monthly|bi-?weekly|daily|regular)\s+(?:reports?|reporting|updates?|summar(?:y|ies)|check-?ins?|calls?)\b|\breport(?:s|ing)?\s+(?:weekly|monthly|every|on\s+a\s+(?:weekly|monthly))\b|\bhow\s+(?:often|frequently)\b[^.?\n]{0,60}\b(?:report|update|communicat)/i },
  { kind: 'availability',
    res: [/\b(?:i'?m\s+)?available\s+(?:immediately|right\s+away|asap|now|to\s+start)\b/i, /\bcan\s+start\s+(?:immediately|right\s+away|asap|today|tomorrow|this\s+week|next\s+week)\b/i, /\b\d+\+?\s*hours?\s+(?:per|a)\s+week\s+available\b/i],
    asked: /\byour\s+availability\b|\bavailability\s+(?:to\s+start|for\s+(?:this|the)\s+(?:role|project|job))\b|\bavailable\s+to\s+(?:start|begin)\b|\b(?:when|how\s+soon)\s+(?:can|could|would)\s+you\s+(?:start|begin)\b|\bstart\s+date\b|\b(?:able|ready)\s+to\s+start\b|\bstart\s+(?:immediately|asap|right\s+away|within|this\s+week|next\s+week)\b|\bhow\s+many\s+hours\b|\bhours?\s+(?:per|a|each)\s+week\b|\bweekly\s+hours\b/i },
]
export function findUnsolicitedLogistics(text, { postingText = '' } = {}) {
  const t = String(text || '')
  const p = String(postingText || '')
  const out = []
  for (const g of _LOGISTICS) {
    if (g.asked.test(p)) continue
    // Task 15.1 (owner, 2026-12-10): the weekly + detailed monthly Looker Studio report is on record for ongoing
    // management and may be the letter's "what you receive" line; it is not volunteered logistics.
    if (g.kind === 'reporting cadence' && /\blooker\s+studio\b/i.test(t)) continue
    for (const re of g.res) {
      const m = t.match(re)
      if (m) { out.push({ kind: g.kind, phrase: m[0] }); break }
    }
  }
  return out
}

// ── the posting turns down an audit as the deliverable (2026-09-29) ──────────
// Job 16684: "Please focus on concrete actions and implementation rather than a
// general audit or review process" — and missingAuditPriceEntirely still demanded
// the $300 audit. Two opposite shapes, read posting by posting on 758 postings:
//   declined   "not just an audit", "NOT an audit-only project", "rather than a
//              standalone CRO audit", "We do not want someone who only gives us
//              an audit document", "not looking for another audit" — they want
//              the work done; an audit is not the product.
//   NOT declined  "not a generic / standard / basic SEO audit", "not looking for
//              an automated audit" — they still want an audit, a real one, which
//              is what Artem's manual audit is.
// Bare "reviews" is never read: in these postings it is nearly always customer
// reviews ("not simply to collect more reviews", "no fake reviews").
const _AUDIT_DECLINED_RES = [
  /\bnot\s+(?:just|only|simply|merely)\s+(?:[\w-]+\s+){0,3}?(?:audits?|audit\s+(?:documents?|reports?))\b/i,
  /\bnot\s+(?:an?\s+)?audit[\s-]only\b/i,
  /\bnot\s+(?:looking\s+for|after|interested\s+in|seeking|asking\s+for|paying\s+for)\s+(?:another|an?)\s+(?:(?:seo|ppc|google\s+ads|account|site)\s+)?audits?\b/i,
  /\b(?:rather\s+than|instead\s+of)\s+(?:(?:simply|just|only)\s+)?(?:(?:send(?:ing)?|provid(?:e|ing)|deliver(?:ing)?|giv(?:e|ing))\s+(?:us\s+)?)?(?:an?\s+)?(?:(?:general|standalone|full|lengthy|formal|big|long|separate|one[\s-]off|automated)\s+)?(?:(?:seo|ppc|cro|google\s+ads|account|site|technical)\s+)?audits?\b/i,
  /\b(?:do\s+not|don['’]?t)\s+(?:want|need)\s+(?:(?:someone|anyone)\s+who\s+(?:only|just)\s+(?:gives?|provides?|sends?|delivers?)\s+(?:us\s+)?)?(?:another\s+|an?\s+)?(?:[\w-]+\s+){0,2}?(?:audits?|audit\s+documents?)\b/i,
]
export function postingDeclinesAudit(text) {
  const t = String(text || '')
  for (const re of _AUDIT_DECLINED_RES) {
    const m = t.match(re)
    if (m) return { phrase: m[0] }
  }
  return null
}

// ── Google Ads AND Meta in scope (2026-09-29) ────────────────────────────────
// Job 16684 asked to "take over and directly manage our existing Google Ads and
// Meta Ads accounts" (Meta: 3 active Sales campaigns) and the letter planned its
// 24 h / 48 h / week 1 in Google alone — Meta was never named. Meta is in scope
// when the TITLE names it, or when a sentence gives the freelancer Meta work
// ("manage Google Ads and Meta Ads campaigns") outside a nice-to-have. Not in
// scope, each seen in the DB: a nice-to-have (job 16678, "Nice to have •
// Experience with Meta Ads alongside Google"; "Nice to Have (Not Required) Meta
// Ads experience"), a maybe-later ("Possibly … adding Meta Ads"), and the
// client's own channel ("growing two brands through Meta and Google Ads, and
// we're looking for someone who can assess our Google Ads").
const _GOOGLE_ADS_RE = /\b(?:google\s+ads?|adwords|google\s+shopping|performance\s+max|pmax|google\s+ppc)\b/i
const _META_ADS_RE = /\bmeta\s+(?:ads?|advertising|campaigns?|sales\s+campaigns?|business\s+(?:manager|suite)|pixel|ads\s+manager)\b|\bfacebook\s+(?:ads?|advertising|campaigns?|pixel)\b|\binstagram\s+(?:ads?|advertising)\b|\bgoogle(?:\s+ads)?\s*(?:and|&|\+|\/)\s*meta\b|\bmeta\s*(?:and|&|\+|\/)\s*google\b/i
const _OPTIONAL_RE = /\bnice[\s-]to[\s-]haves?\b|\b(?:a|big|huge|major)\s+plus\b|\bbonus\b|\bpreferred\b|\bideally\b|\boptional\b|\bwould\s+be\s+(?:great|nice|helpful|a\s+plus)\b|\bbeneficial\b|\badvantage(?:ous)?\b|\bnot\s+required\b|\bpossibly\b|\bpotentially\b|\bin\s+the\s+future\b|\blater\s+on\b|\bdown\s+the\s+(?:line|road)\b/i
const _WORK_VERB_RE = /\b(?:manag(?:e|es|ed|ing|ement)|run(?:s|ning)?|handl(?:e|ing)|take\s+over|taking\s+over|optimi[sz](?:e|ing|ation)|scal(?:e|ing)|launch(?:ing)?|set(?:ting)?\s+up|build(?:ing)?|audit(?:ing)?|own(?:ing)?|oversee(?:ing)?|improv(?:e|ing)|execut(?:e|ing)|specialist|expert|manager|buyer)\b/i
// A short line without end punctuation is a heading; one naming a normal section
// (or ending in ":") closes a nice-to-have section, a nice-to-have heading opens one.
const _SECTION_HEADING_RE = /:\s*$|^(?:what\s+(?:you['’]?ll|you\s+will)\s+do|what\s+we['’]?re\s+looking\s+for|what\s+we\s+need|requirements?|responsibilities|key\s+responsibilities|qualifications|must[\s-]haves?|about\s+(?:us|you|the\s+(?:role|job|project|company))|how\s+to\s+apply|to\s+apply|scope|deliverables|budget|timeline|summary|the\s+(?:role|project)|your\s+role|skills|in\s+your\s+proposal|please\s+include|account\s+context|immediate\s+priority|goals?|kpis?|tools|who\s+you\s+are|ideal\s+candidate)\b/i
export function postingNamesGoogleAndMeta(text) {
  const t = String(text || '')
  if (!_GOOGLE_ADS_RE.test(t)) return false
  const [title = '', ...body] = t.split('\n')
  if (_META_ADS_RE.test(title) || /\bmeta\b/i.test(title)) return true
  let optionalSection = false
  for (const raw of body) {
    const line = raw.trim()
    if (!line) continue
    const bullet = /^(?:[•\-*–]|\d+[.)])\s*/.test(line)
    if (!bullet && line.length <= 60 && !/[.!?]\s*$/.test(line)) {
      if (_OPTIONAL_RE.test(line)) optionalSection = true
      else if (_SECTION_HEADING_RE.test(line)) optionalSection = false
    }
    if (optionalSection) continue
    for (const { text: s } of _sentencePieces(line)) {
      if (_META_ADS_RE.test(s) && _WORK_VERB_RE.test(s) && !_OPTIONAL_RE.test(s)) return true
    }
  }
  return false
}
// Does the letter name any Meta work? Meta / Facebook / Instagram as a platform,
// the Conversions API. "meta description / meta tags" are SEO and don't count.
const _META_IN_LETTER_RE = /\bmeta\b(?![\s-]*(?:descriptions?|tags?|titles?|data|keywords?|fields?|robots)\b)|\bfacebook\b|\binstagram\b|\bcapi\b|\bconversions\s+api\b/i
export function letterCoversMeta(text) {
  return _META_IN_LETTER_RE.test(String(text || ''))
}

// ── the posting says the account is already running (2026-09-29) ────────────
// Owner: "I dont understand why generator stopped offering audits as CTA in the
// end where the job posting explicitly states that accounts are already running.
// It is happening constantly." The prompt's audit rules keyed on audit / review
// vocabulary ("optimise", "fix", "our campaigns", "audit"), so a takeover posting
// ("take over and directly manage our existing Google Ads and Meta Ads accounts",
// job 16684) never counted as an existing account — and "we're not starting from
// scratch" read as a launch. This is the posting stating a live account in its
// own words. Returns the phrase that says so, or null.
const _RUNNING_ACCOUNT_RES = [
  /\bexisting\s+(?:(?:google\s+ads|google|ads?|ppc|sem|meta(?:\s+ads)?|facebook|paid|search|shopping|and|&|\/)\s+){0,5}(?:accounts?|campaigns?|setup|set[\s-]up|structure)\b/i,
  /\b(?:current|active|live|running)\s+(?:(?:google\s+ads|ppc|search|shopping|pmax|performance\s+max|ad)\s+)?(?:campaigns?|accounts?)\b/i,
  /\b(?:campaigns?|accounts?|ads)\s+(?:are|is|have\s+been|has\s+been)\s+(?:already\s+|currently\s+)?(?:running|live|active)\b/i,
  /\balready\s+(?:running|live|spending|advertising|have\s+(?:an?\s+|our\s+)?(?:google\s+ads\s+|ads?\s+)?(?:account|campaigns?))\b/i,
  /\bcurrently\s+(?:running|spending|advertising|have\s+(?:\d+|an?|two|three|four|five|several)\b)/i,
  /\b(?:take|taking)\s+over\s+(?:and\s+(?:directly\s+)?manage\s+)?(?:our|the|an?|this|my)\s+(?:existing\s+|current\s+)?(?:google\s+ads|ppc|ads?|accounts?|campaigns?|management)\b/i,
  /\bhistorical\s+(?:data|performance)\b|\baccount\s+history\b/i,
  /\bmonthly\s+(?:ad\s+)?spend\b|\b(?:ad\s+)?spend(?:ing)?\s+(?:is\s+)?(?:currently\s+)?(?:around|about|approximately|~)?\s*[$€£]\s?[\d,.]+\s?k?\s*(?:\/|per|a)\s*(?:month|mo|day)\b/i,
  /\b(?:underperform\w*|not\s+converting|wasted?\s+(?:ad\s+)?spend|(?:cpa|cpc|roas|conversions?|sales|performance)\s+(?:has|have)\s+(?:dropped|declined|increased|risen|fallen|gone\s+(?:up|down)|decreased|tanked))\b/i,
  /\b(?:optimi[sz]e|improve|fix|audit|review|restructure|clean\s+up|scale)\s+(?:our|my|the)\s+(?:existing\s+|current\s+)?(?:google\s+ads\s+|ppc\s+|ads?\s+)?(?:account|campaigns)\b/i,
  // "manage and optimize our advertising campaigns", "review and improve my Google
  // AdWords search and shopping campaigns" — THEIR campaigns, to be run on
  /\b(?:manag(?:e|ing)|optimi[sz](?:e|ing)|improv(?:e|ing)|enhanc(?:e|ing)|review(?:ing)?|audit(?:ing)?|maintain(?:ing)?)\s+(?:and\s+(?:manag|optimi[sz]|improv|maintain|enhanc)\w*\s+)?(?:our|my)\s+(?:(?:existing|current|google|adwords|ads|ppc|paid|search|shopping|advertising|ad|and|&)\s+){0,6}(?:campaigns?|accounts?|ads)\b/i,
]
const _NO_ACCOUNT_RE = /\bno\s+(?:existing|current|active|prior|previous)\s+(?:(?:google\s+ads|ad|ads|ppc)\s+)?(?:accounts?|campaigns?|data|history)\b|\b(?:don['’]?t|do\s+not)\s+(?:yet\s+)?have\s+(?:an?\s+|any\s+)?(?:(?:google\s+ads|ad|ads)\s+)?(?:account|campaigns?)\b|\bnever\s+(?:run|ran|advertised|used\s+google\s+ads)\b/i
// A launch, or a setup — the prompt's rule: "a client asking you to SET UP
// campaigns has nothing running yet to audit". Negated mentions are blanked first.
const _LAUNCH_ONLY_RE = /\b(?:from\s+scratch|from\s+zero|brand[\s-]new\s+(?:ad\s+|google\s+ads\s+)?account|zero[\s-]?pixel|launch(?:ing)?\s+(?:our|a|the)\s+(?:first|new)\b|set(?:ting)?[\s-]*up\s+(?:and\s+(?:manage|run|optimi[sz]e)\s+)?(?:(?:a|an|our|my|the|new|first|google|ads|adwords|ppc|search)\s+){1,4}(?:account|campaigns?))\b/i
export function postingHasRunningAccount(text) {
  const t = String(text || '')
  if (_NO_ACCOUNT_RE.test(t)) return null
  if (_LAUNCH_ONLY_RE.test(blankNegatedLaunch(t))) return null
  for (const re of _RUNNING_ACCOUNT_RES) {
    const m = t.match(re)
    if (m) return { phrase: m[0] }
  }
  return null
}

// Future work after the audit — the FEE STRUCTURE's "credited back" trigger — and
// its opposite, an audit-only engagement. Moved here from JobDetail.jsx unchanged
// so the check block and the closing-audit insert below share one definition.
export const ONGOING_SIGNAL_RE = /\b(?:could\s+lead\s+to|potential\s+for|possibility\s+of|may\s+lead\s+to|if\s+(?:this|it)\s+(?:works?\s+out|goes\s+well)|looking\s+for\s+a\s+long[\s-]?term|ongoing\s+(?:management|support|optimi[sz]ation|work|help|relationship|basis)|continu(?:e|ed|ing)\s+(?:to\s+)?(?:work|manage|optimi[sz]e)|\bretainer\b|long[\s-]?term\s+(?:partner|partnership|relationship|engagement|collaboration|role)|monthly\s+(?:management|retainer)|future\s+work|potential\s+long[\s-]?term|room\s+for\s+ongoing|this\s+could\s+(?:turn\s+into|become)\s+(?:ongoing|regular|recurring))\b/i
export const AUDIT_ONLY_NO_ONGOING_RE = /\b(?:one[\s-]?time|one[\s-]?off|single|standalone|isolated)\b[^.\n]{0,40}\b(?:audit|project|task|engagement|job)\b|\baudit\s+only\b|\bnot\s+(?:looking\s+for|seeking|interested\s+in|needing)\s+(?:ongoing|recurring|a\s+retainer|long[\s-]?term|monthly)\b|\bno\s+(?:ongoing|recurring|retainer|long[\s-]?term)\s+(?:work|commitment|engagement|management|help)\b|\bthis\s+is\s+(?:a\s+)?(?:one[\s-]?time|one[\s-]?off|single|standalone)\s+(?:project|job|task|engagement|audit)\b/i

// ── the closing audit offer on a running account (owner rule, 2026-09-29) ────
// Made certain rather than re-asked of the model, like the audit sample above:
// on a Google Ads posting that says its account is already running, a letter
// with no audit offer anywhere gets Artem's standard one as its last paragraph,
// right before the sign-off. Every sentence is his standing offer — by hand, no
// automated tools, 1 working day (KB #402), a recent sample attached (#404) —
// worded so the audit checks read it as complete (_MANUAL_AUDIT_CLAIM_RE, the
// sample mention, _DRAFT_COMPLIMENTARY_RE). The $300 only when the posting asks
// for pricing (owner rule, 2026-08-28); the fee credit only when it also signals
// ongoing work. A letter that already offers an audit anywhere is left alone —
// where it sits is auditOfferNotClosingCta's business, not a rewrite.
export const RUNNING_ACCOUNT_AUDIT_CTA = {
  plain: 'I can audit your Google Ads account entirely by hand, with no automated tools or templated reports, delivered within 1 working day.',
  priced: 'I can audit your Google Ads account for $150 flat, entirely by hand with no automated tools or templated reports, delivered within 1 working day.',
  credit: 'If we continue, the $150 is credited, so the first month is $550, then $600 a month.',
}
const _PPC_POSTING_RE = /\b(?:google\s+ads?|adwords|ppc|pmax|performance\s+max|google\s+shopping|paid\s+search)\b/i
// An audit OFFER in the letter, any wording — each shape from a letter Artem sent
// ("Account Audit: I will analyze…", "starting on a paid audit", "I run every audit
// entirely by hand", "I'm attaching a sample Google Ads audit"). Not the plan's own
// steps ("audit whether current conversion actions map…", "conversion-tracking
// audit complete"). Any sample + audit mention counts (_SAMPLE_MENTION_RE).
const _LETTER_OFFERS_AUDIT_RE = /\bi(?:\s+(?:can|could|would|will)|['’](?:d|ll))\s+(?:(?:start\s+with|run|do|deliver|begin\s+with|offer)\s+)?(?:a\s+|an\s+|the\s+|your\s+)?(?:(?:full|quick|manual|hands[\s-]on|complete|thorough|google\s+ads|ppc|account)\s+)*audit\b|\b(?:my|the|this|an?)\s+(?:(?:full|manual|hands[\s-]on|complete|google\s+ads|ppc|account)\s+)*audit\s+(?:is\s+done|takes|comes|covers|delivered|within|will)\b|\baudit\s+(?:delivered|within\s+1)\b|\baudit\b[^.\n]{0,60}\b(?:1|one)\s+working\s+day\b|\$300\s+flat\b|\bevery\s+audit\b|\b(?:start(?:ing)?|begin(?:ning)?)\s+(?:on|with)\s+(?:a|an|the)\s+(?:[\w-]+\s+){0,2}audit\b|^[ \t]*(?:(?:google\s+ads|ppc|account|full)\s+)*audit\s*:/im
export function ensureRunningAccountAuditCta(text, { postingText = '', asksRate = false } = {}) {
  const src = String(text || '')
  const none = { text: src, inserted: null }
  const post = String(postingText || '')
  if (!src.trim() || !_PPC_POSTING_RE.test(post) || !postingHasRunningAccount(post)) return none
  if (postingIsBuildNoAudit(post)) return none   // Task 20.3: no audit added to a build posting
  if (intentBlocksAudit(post)) return none       // 22.4: the client buys fixes / a launch / a quote, not an audit
  if (ALREADY_AUDITED_RE.test(post.toLowerCase()) || _LETTER_OFFERS_AUDIT_RE.test(src) || _SAMPLE_MENTION_RE.test(src)) return none
  const ongoing = ONGOING_SIGNAL_RE.test(post) && !AUDIT_ONLY_NO_ONGOING_RE.test(post)
  const para = asksRate
    ? [RUNNING_ACCOUNT_AUDIT_CTA.priced, ongoing ? RUNNING_ACCOUNT_AUDIT_CTA.credit : '', AUDIT_SAMPLE_SENTENCES.ppc].filter(Boolean).join(' ')
    : `${RUNNING_ACCOUNT_AUDIT_CTA.plain} ${AUDIT_SAMPLE_SENTENCES.ppc}`
  const paras = src.replace(/\s+$/, '').split(/\n\s*\n/)
  const last = paras.length - 1
  if (/^artem\.?$/i.test(paras[last].trim())) paras.splice(last, 0, para)
  else paras.push(para)
  return { text: paras.join('\n\n'), inserted: asksRate ? (ongoing ? 'priced+credit' : 'priced') : 'plain' }
}

// ── the audit paragraph opens with the offer (owner rule, 2026-09-29) ────────
// Owner, job 16684: "last paragraph starts with 'Every audit I run is done
// entirely by hand, no automated tools' - so we describing audit without even
// offering it. We need to say that we are ready to run audit in 1 working day and
// then describe what is it." 20 of the sent letters close the same way — "I'm
// attaching a sample of a recent Google Ads audit…" alone, "Audit delivered
// within 1 working day, flat $300." A letter with no offer SENTENCE anywhere gets
// one at the start of its closing Google Ads audit paragraph, and that
// paragraph's own turnaround clause goes, so the day isn't said twice. SEO audit
// paragraphs are never touched (a technical SEO audit states no turnaround, KB
// #416), nor a launch posting (nothing to audit, KB #450).
export const AUDIT_OFFER_LEAD = 'I can run a full audit of your Google Ads account within 1 working day.'
// An offer, as a sentence: "I can / I'd / I'll … audit", "I can deliver it in 1
// working day" (the audit as "it"), "happy to run an audit", "starting on a paid
// audit", "can have a full review of your account back to you", and a labelled
// offer ("Google Ads audit (1 working day, $300 flat): …").
const _AUDIT_OFFER_SENTENCE_RE = /\b(?:i\s+(?:can|could|will|would)|i['’](?:d|ll)|happy\s+to|ready\s+to|glad\s+to)\b[^.!?\n]{0,60}\b(?:audit|review\s+of\s+your\s+(?:google\s+ads\s+)?account)\b|\b(?:i\s+(?:can|could|will|would)|i['’](?:d|ll))\s+(?:do|deliver|complete|run|have|get|turn\s+around)\s+(?:it|this|that|one)\b|\b(?:starting|start)\s+(?:on|with)\s+(?:a|an|the)\s+(?:[\w-]+\s+){0,2}audit\b|\bcan\s+have\s+(?:a|an|the)\s+(?:[\w-]+\s+){0,2}(?:audit|review)\b|^[ \t]*(?:(?:google\s+ads|ppc|account|full)\s+)*audit\s*(?:\([^)\n]{0,60}\))?\s*:/im
const _PPC_AUDIT_PARA_RE = /\$(?:150|300)\b|\bgoogle\s+ads\s+audit|\bppc\s+audit|\b1\s+working\s+day\b/i
const _SEO_AUDIT_RE = /\b(?:seo|technical)\s+(?:site\s+)?audit/i
export function ensureAuditOfferLeads(text, { postingText = '' } = {}) {
  const src = String(text || '')
  const none = { text: src, inserted: false }
  if (!src.trim() || _AUDIT_OFFER_SENTENCE_RE.test(src)) return none
  if (_LAUNCH_ONLY_RE.test(blankNegatedLaunch(String(postingText || '')))) return none
  if (postingText && postingIsBuildNoAudit(postingText)) return none   // Task 20.3
  if (postingText && intentBlocksAudit(postingText)) return none       // 22.4
  const paras = src.split(/\n\s*\n/)
  let idx = -1
  for (let i = paras.length - 1; i >= 0; i--) {
    const p = paras[i].trim()
    if (/^artem\.?$/i.test(p)) continue
    if (/\baudit/i.test(p) && _PPC_AUDIT_PARA_RE.test(p) && !_SEO_AUDIT_RE.test(p)) { idx = i; break }
  }
  if (idx === -1) return none
  // The lead goes right before the paragraph's first audit sentence (usually its
  // first; not always — a credential line can open the paragraph).
  const pieces = _sentencePieces(paras[idx].trim())
  const at = Math.max(0, pieces.findIndex(p => /\baudit/i.test(p.text)))
  const head = pieces.slice(0, at).map(p => p.text + p.sep).join('')
  // Drop the audit sentences' own turnaround (the lead says it): "$300 flat,
  // delivered within 1 working day, and …" → "$300 flat, and …"; "Audit delivered
  // within 1 working day, flat $300." → "Flat $300."
  let rest = pieces.slice(at).map(p => p.text + p.sep).join('').trim()
    .replace(/,\s*(?:and\s+)?(?:it['’]?s\s+|it\s+is\s+)?(?:completed\s+and\s+)?delivered\s+(?:with)?in\s+1\s+working\s+day(?=[,.;]|\s+as\b)/i, '')
    .replace(/^(?:the\s+)?(?:google\s+ads\s+)?audit\s+(?:is\s+|gets\s+)?(?:completed\s+and\s+)?delivered\s+(?:with)?in\s+1\s+working\s+day[,.]?\s*/i, '')
    // Task 20.6 (job 26601, Task 17 proof): "$300 for an account audit delivered within 1 working day, or $700 ..."
    // has no comma before "delivered", so the turnaround stayed and the letter said the audit and its day twice
    .replace(/(\baudit)\s+(?:(?:is\s+)?(?:completed\s+and\s+)?delivered\s+)?(?:with)?in\s+(?:1|one)\s+working\s+day\b/i, '$1')
  // Still a turnaround left in the paragraph (a shape none of the above knows): the paragraph already states the
  // audit with its day, which IS the offer. Adding the lead would say it twice, so leave the letter as it is.
  if (/\b(?:1|one)\s+(?:full\s+)?working\s+day\b/i.test(rest)) return none
  rest = rest.charAt(0).toUpperCase() + rest.slice(1)
  paras[idx] = `${head}${AUDIT_OFFER_LEAD}${rest ? ` ${rest}` : ''}`
  return { text: paras.join('\n\n'), inserted: true }
}

// ── is there a case study in the letter? (2026-09-29, job 16684) ─────────────
// Owner: "where are case studies?" The letter named FridgeFix once, inside the
// credentials line ("FridgeFix appliance repair went from chaos to -92% cost per
// conversion…") — no paragraph of its own, no attachment note — and
// missingCaseStudy stayed quiet. A case study is a paragraph that names an
// approved case AND carries its attachment note, or opens with the case's name.
const _ATTACHMENT_NOTE_RE = /\battached\s+(?:as\s+a?\s*pdf|in\s+(?:the\s+)?profile\s+highlights?)\b/i
export function letterHasCaseStudy(text) {
  return String(text || '').split(/\n\s*\n/).some(p => {
    const t = p.trim()
    if (!casesMentioned(t).length) return false
    return _ATTACHMENT_NOTE_RE.test(t) || casesMentioned(t.slice(0, 40)).length > 0
  })
}

// Did the armed Digit Bomb case actually open the letter? A correct opener puts
// one of the case's own metrics in the first 80 characters, names the case inside
// the first 400, and puts the metric BEFORE the name.
//
// Returns null when nothing is armed or the opener is right. Otherwise the reason
// and — the useful part — which case took the slot instead: the misses that reach
// Artem are not malformed openers but flawless ones written for the wrong case
// (job 16926, 2026-10-01: Skin Reboot armed, Derma Solution opened in textbook
// Digit Bomb form because it was the on-vertical SEO case; job 16872 the day
// before, same armed case, opened with FridgeFix).
//
// `allCases` is a parameter rather than an import so a test can lift this function
// without dragging the ledger in behind it.
export function digitBombOpenerMiss(letter, armedCase, allCases = []) {
  if (!letter || !armedCase) return null
  const opening = String(letter).slice(0, 400)
  const positions = (armedCase.metrics || [])
    .map(m => (String(m).match(/[\d,]+\.?\d*/) || [])[0])
    .filter(Boolean)
    .map(n => opening.indexOf(n))
    .filter(pos => pos !== -1)
  const metricPos = positions.length ? Math.min(...positions) : -1
  const namePos = opening.indexOf(armedCase.name)
  const hasName = namePos !== -1
  const metricLeads = metricPos !== -1 && metricPos <= 80
  const metricFirst = metricPos !== -1 && hasName && metricPos < namePos
  if (hasName && metricLeads && metricFirst) return null

  const openedWith = (allCases || [])
    .filter(c => c && c.name && c.id !== armedCase.id)
    .map(c => ({ name: c.name, pos: opening.indexOf(c.name) }))
    .filter(c => c.pos !== -1)
    .sort((a, b) => a.pos - b.pos)[0] || null

  const reason = !hasName
    ? (openedWith ? 'other-case' : 'absent')
    : !metricLeads ? 'metric-not-leading'
    : 'name-before-metric'
  return { reason, openedWith: openedWith ? openedWith.name : null }
}

// ── the posting's verification word (KB #427) (2026-10-05, job 17254) ────────
// Clients test reading with "Start your proposal with the word "BUILD" so we know
// you read the full post" — KB #427: open with exactly that phrase. The old check
// (_REQUIRED_OPENER_RE in JobDetail.jsx) wanted "start your proposal|application
// with" + a quote right after "with", so it missed 10 of the 13 real ones in the
// sent corpus: "reply", "begin", "with the word …", "with the word: …", an
// unquoted "begin your application with LUXURY ECOMMERCE to confirm…". These all
// read here. Returns the phrase, or null.
const _REQ_OPENER_LEAD_RE = /\b(?:start|begin|open)\s+(?:your\s+|the\s+)?(?:proposal|cover\s+letter|application|reply|response|message|bid|answer|pitch)\s+with\s+(?:(?:the|this)\s+(?:code\s*)?(?:word|words|phrase)\s*:?\s*)?/gi
export function postingRequiredOpener(text) {
  const t = String(text || '')
  _REQ_OPENER_LEAD_RE.lastIndex = 0
  let m
  while ((m = _REQ_OPENER_LEAD_RE.exec(t))) {
    const rest = t.slice(m.index + m[0].length)
    // quoted — the closing quote is sometimes missing ("…with “SYDNEY COLIVING.")
    let q = rest.match(/^["“”'‘’]([^"“”‘’\n]{2,60}?)(?:["“”‘’]|'(?=\s|[.,;:!?]|$)|(?=\s+(?:so|to|in|and|as)\b)|$)/)
    if (q) return q[1].trim().replace(/[.,;:!?]+$/, '')
    // unquoted, in capitals: "…begin your application with LUXURY ECOMMERCE to confirm"
    q = rest.match(/^([A-Z][A-Z0-9&'-]+(?:\s+[A-Z][A-Z0-9&'-]+){0,3})(?![a-z])/)
    if (q) return q[1].trim()
  }
  return null
}

// A lone capitalised word or phrase on the letter's first line. In a sent letter
// it is always some posting's verification word — 13 of 13 in the corpus as of
// 2026-10-05 — so with no such request in THIS posting it can only be copied:
// job 17254 opened "SCALE" (from "scale profitably") after its strongest past-
// letter example opened "BUILD", the word job 17063's client had asked for.
// Acronyms that can genuinely start a letter are not code words.
const _CODE_WORD_LINE_RE = /^[ \t]*["“]?([A-Z][A-Z0-9&'-]{2,}(?:[ \t]+[A-Z][A-Z0-9&'-]+){0,2})["”]?[.!:]?[ \t]*(?:\n|$)/
const _NOT_A_CODE_WORD = new Set(['SEO', 'PPC', 'GA4', 'GTM', 'CPA', 'CPC', 'CPL', 'ROAS', 'PMAX', 'AED', 'USD', 'B2B', 'B2C', 'SAAS', 'YMYL', 'LSA', 'GBP', 'CRO', 'HVAC', 'DTC', 'D2C', 'SKU', 'API', 'CRM', 'ROI', 'KPI', 'GSC', 'NAP', 'AEO', 'CTR', 'CTA', 'FAQ', 'USA'])
// Task 23.3 (owner, 2026-12-21): a one-word or short label line at the top ("Lifecycle", "Finance", the posting's own
// category) goes too, but ONLY when this posting asked for no opening word. (Generations 132 / 134 / 135 began
// "Lifecycle" and "FINANCE" because their postings asked for exactly that word: those lines are kept.)
const _LABEL_WORDS = new Set(('lifecycle finance fintech seo aeo geo ppc ads audit launch analytics tracking marketing ecommerce e-commerce retail healthcare health medical ' +
  'biopharma pharma legal education travel hospitality automotive construction manufacturing technology software saas b2b b2c wordpress shopify woocommerce opencart ' +
  'webdev development design content regulated agency local general other beauty fashion realestate insurance nonprofit logistics consulting services').split(' '))
const _GREETING_RE = /^(?:hi|hello|hey|dear|greetings|good\s+(?:morning|afternoon|evening|day)|thanks|thank\s+you)\b/i
function _isLabelLine(line, labels) {
  const l = line.trim().replace(/^[*_"“]+|[*_"”:]+$/g, '').trim()
  if (!l || /[.!?,;]/.test(l) || _GREETING_RE.test(l) || /^artem\b/i.test(l)) return false
  const words = l.split(/\s+/)
  if (words.length > 4) return false
  const low = l.toLowerCase()
  if ((labels || []).some(x => String(x || '').trim().toLowerCase() === low)) return true
  return (words.length === 1 || l === l.toUpperCase()) && words.every(w => /^(?:&|\/|and|-)$/i.test(w) || _LABEL_WORDS.has(w.toLowerCase()))
}
/** `ctx.requested`: the posting asks for something at the top (a word, or an answer); `ctx.labels`: its category / skills. */
export function stripUnrequestedOpenerWord(text, requiredPhrase, ctx = {}) {
  const src = String(text || '')
  if (requiredPhrase || ctx.requested) return { text: src, removed: null }
  const first = src.match(/^\s*([^\n]+)\n[ \t]*\n\s*(?=\S)/)
  if (first && _isLabelLine(first[1], ctx.labels)) return { text: src.slice(first[0].length), removed: first[1].trim() }
  const lead = src.match(/^\s*/)[0].length
  const m = src.slice(lead).match(_CODE_WORD_LINE_RE)
  if (!m || _NOT_A_CODE_WORD.has(m[1])) return { text: src, removed: null }
  return { text: src.slice(0, lead) + src.slice(lead + m[0].length).replace(/^\s*\n/, ''), removed: m[1] }
}

// A past letter shown to the generator as an example starts with ITS client's
// verification word ("BUILD", "STREETWEAR", "LOCAL Google …"). That word belongs to
// another posting, so it comes off before the letter is shown: the phrase that
// letter's own posting asked for (when the stored entry carries the posting), or
// a lone capitalised first line.
export function dropPastLetterCodeWord(letter, postingText = '') {
  const src = String(letter || '')
  const req = postingRequiredOpener(postingText)
  if (req) {
    const esc = req.replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/\s+/g, '\\s+')
    const m = src.match(new RegExp(`^\\s*["“]?${esc}["”]?[.!:,]?[ \\t]*\\n?`, 'i'))
    if (m) return src.slice(m[0].length).replace(/^\s+/, '')
  }
  return stripUnrequestedOpenerWord(src, null).text.replace(/^\s+/, '')
}

// ── the ongoing Google Ads fee (2026-10-09, job 17799) ───────────────────────
// After the $300 audit, ongoing Google Ads management is Artem's FIXED fee: $700
// for the first month, then $600/month — never hourly (the generator prompt says
// so and _forceFixOngoingFee enforces it on generated letters; SEO's $1,050/month
// is KB Rule 426). The letter chat had neither, and on job 17799 wrote "I work at
// $30/hr or $1,500/month flat retainer…". Returns the sentence and the figures that
// are not the fixed fee, or null. Only on a Google Ads posting whose letter pitches
// the $300 audit (an hourly bid on an hourly contract is a different, legitimate
// shape); client budgets and ad spend ("$500/month budget", "budgets I've managed:
// $1,500 - $15,000/month") are not fees. A note, not a rewrite — Artem may name a
// different figure on purpose.
const _ONGOING_FEE_CTX_RE = /\b(?:ongoing|management|manage|managing|retainer|after\s+the\s+audit|per\s+month|monthly)\b|\/\s*mo(?:nth)?\b/i
// One figure, or a range read as one ("$1,500 - $15,000/month"): groups 1-2 the
// low end, 3 set for a range, 4 an hourly unit, 5 a monthly unit.
const _FEE_FIGURE_RE = /\$\s?(\d[\d,]*(?:\.\d+)?)\s*(k)?(\s*[-–]\s*\$?\s?\d[\d,]*(?:\.\d+)?\s*k?)?(?:(\s*\/\s*(?:hr|hour|h)\b|\s+per\s+hour\b|\s+an\s+hour\b|\s+hourly\b)|(\s*\/\s*mo(?:nth)?\b|\s+per\s+month\b|\s+a\s+month\b|\s+monthly\b))/gi
const _BUDGET_AFTER_RE = /^[^.\n]{0,22}\b(?:budgets?|ad\s+spend|in\s+spend|spend|in\s+ads?)\b/i
const _BUDGET_BEFORE_RE = /\b(?:budgets?|spend(?:ing)?|spent|managed|from|revenue)\b[^.\n$]{0,28}$/i
export function findOffStandardOngoingFee(letter, { postingText = '', allowed = [] } = {}) {   // allowed: the figures of the owner's own audit price (Task 25.5)
  const t = String(letter || '')
  if (!/\b(?:google\s+ads|adwords|ppc|pmax|performance\s+max|search\s+campaigns?|shopping\s+(?:ads|campaigns?))\b/i.test(postingText)) return null
  if (!/\$(?:150|300)\b/.test(t) || !/\baudit\b/i.test(t)) return null   // 22.1: $150 since 2026-12-16
  for (const line of t.split('\n')) {
    for (const { text: s } of _sentencePieces(line)) {
      if (!_ONGOING_FEE_CTX_RE.test(s)) continue
      const off = []
      for (const m of s.matchAll(_FEE_FIGURE_RE)) {
        const before = s.slice(0, m.index), after = s.slice(m.index + m[0].length)
        if (_BUDGET_AFTER_RE.test(after) || _BUDGET_BEFORE_RE.test(before)) continue
        const n = parseFloat(m[1].replace(/,/g, '')) * (m[2] ? 1000 : 1)
        // hourly: never; a range: never ("never a range"); otherwise the fixed figures
        if (m[4] || m[3] || (n !== 550 && n !== 600 && n !== 700 && n !== 1050 && !allowed.includes(n))) off.push(m[0].trim())   // 22.1: $550 = first month after the $150 audit
      }
      if (off.length) return { sentence: s.trim(), figures: off }
    }
  }
  return null
}

// ── an ad-platform restriction claimed for the client (2026-10-09, job 17799) ─
// "For a branded-search campaign on a restricted-niche lingerie brand (Facebook
// Ads won't approve it), …" — nothing in the posting, the KB or the prompt says
// any of that; the model assumed it of a lingerie brand and told the client as
// fact. A sentence about a CASE may say "restricted niche" (Skin Reboot, Vape
// Shop really are); a sentence about the client may say it only when the posting
// does. strip… removes such a claim when it is an aside — a parenthetical, or the
// "restricted-niche" adjective — and find… reports what is left.
const _RESTRICTION_CLAIM_RE = /\b(?:facebook|meta|instagram|tiktok|google|youtube|amazon)(?:\s+ads?)?\b[^.()\n]{0,40}\b(?:won'?t|will\s+not|doesn'?t|does\s+not|refuses?\s+to|can'?t|cannot|never)\s+(?:approve|allow|run|accept|permit)\b|\b(?:banned|disapproved|rejected|blocked|restricted|suspended)\s+(?:on|by|from)\s+(?:facebook|meta|instagram|tiktok|google|youtube|amazon)\b|\brestricted[- ]niche\b|\b(?:your|their)\s+(?:ads?|advertising|products?|category|niche)\s+(?:are|is|get|gets|being)\s+(?:banned|blocked|restricted|disapproved|rejected)\b/i
const _POSTING_RESTRICTION_RE = /\brestrict|\bbann?ed?\b|\bban\b|disapprov|\breject|\bpolic(?:y|ies)\b|suspen|\bapproval|not\s+allowed|prohibit|complian|regulated|\bcbd\b|\bvap(?:e|ing)\b|cannabis|\bhemp\b|nicotine|supplement|peptide|kratom|\byMYL\b|medical|pharma|gambling|casino|crypto|firearm|adult/i
export function stripUnfoundedRestrictionAsides(letter, { postingText = '' } = {}) {
  const src = String(letter || '')
  if (_POSTING_RESTRICTION_RE.test(postingText)) return { text: src, removed: [] }
  const removed = []
  const out = src.split('\n').map(line => _sentencePieces(line).map(({ text: s, sep }) => {
    if (casesMentioned(s).length) return s + sep
    let t = s.replace(/\s*\(([^()]{0,120})\)/g, (m, inner) => {
      if (!_RESTRICTION_CLAIM_RE.test(inner)) return m
      removed.push(m.trim()); return ''
    })
    t = t.replace(/\b(an?\s+)?restricted[- ]niche\s+/gi, (m, art) => {
      removed.push(m.trim()); return art ? 'a ' : ''
    })
    return t + sep
  }).join('')).join('\n')
  return { text: out, removed }
}
export function findUnfoundedRestrictionClaims(letter, { postingText = '' } = {}) {
  if (_POSTING_RESTRICTION_RE.test(postingText)) return []
  const out = []
  for (const line of String(letter || '').split('\n')) {
    for (const { text: s } of _sentencePieces(line)) {
      if (casesMentioned(s).length) continue
      const m = s.match(_RESTRICTION_CLAIM_RE)
      if (m) out.push({ phrase: m[0], sentence: s.trim() })
    }
  }
  return out
}

// ── work credited to a case its record does not show (2026-10-09, job 17799) ──
// The posting asked for "examples of branded search campaigns you've optimized";
// the letter answered "the Skin Reboot rebuild segmented branded queries by intent
// … and fed offline conversions back into the algorithm" — neither is in Skin
// Reboot's record (feed-based PMax, enhanced conversions, wasted-spend pruning).
// The case that HAS branded campaigns is Atlant ("per-complex branded campaigns").
// A sentence naming exactly one case, that credits it with one of these kinds of
// work, is reported when that case's record (one-liner + metrics) never mentions
// it. A note, not a rewrite.
const _CASE_WORK_KINDS = [
  { label: 'branded search', claim: /\bbrand(?:ed)?\s+(?:search|campaigns?|quer(?:y|ies)|terms?|keywords?|traffic)\b|\bbranded\b/i, record: /\bbrand(?:ed)?\b/i },
  { label: 'offline conversions', claim: /\boffline\s+conversions?\b/i, record: /\boffline\b/i },
  { label: 'call tracking', claim: /\bcall\s+tracking\b/i, record: /\bcall/i },
  { label: 'Local Services Ads', claim: /\blocal\s+services\s+ads?\b|\bLSA\b/, record: /\blocal\s+services|\bLSA\b/i },
  { label: 'Dynamic Search Ads', claim: /\bdynamic\s+search\s+ads?\b|\bDSA\b/, record: /\bDSA\b|dynamic\s+search/i },
  { label: 'server-side tracking', claim: /\bserver[- ]side\b/i, record: /\bserver[- ]side\b/i },
  { label: 'Demand Gen', claim: /\bdemand\s+gen\b/i, record: /\bdemand\s+gen\b/i },
  { label: 'YouTube / video', claim: /\byoutube\b|\bvideo\s+(?:ads?|campaigns?)\b/i, record: /\byoutube\b|\bvideo\b/i },
  { label: 'remarketing', claim: /\bremarketing\b|\bretargeting\b/i, record: /\bremarketing\b|\bretargeting\b/i },
]
export function findUnbackedCaseWork(letter) {
  const out = []
  for (const line of String(letter || '').split('\n')) {
    for (const { text: s } of _sentencePieces(line)) {
      const ids = casesMentioned(s)
      if (ids.length !== 1) continue
      const c = CASE_BY_ID[ids[0]]
      if (!c) continue
      const record = `${c.one_liner || ''} ${(c.metrics || []).join(' ')}`
      for (const k of _CASE_WORK_KINDS) {
        if (k.claim.test(s) && !k.record.test(record)) out.push({ case: c.name, kind: k.label, sentence: s.trim() })
      }
    }
  }
  return out
}

// ── unfinished placeholders ("[[ ARTEM: … ]]") ───────────────────────────────
// Owner, 2026-10-27, on a draft for job 20655 that ended up with the line
//   "Availability: [[ ARTEM: weekly availability and hours]]"
// "I want us to block things like this forever, its a bug." It was not the first:
// proposals 349 and 351 were SAVED AS SENT with "[[ ARTEM: approximate monthly
// spend for Skin Reboot]]" and "[[ ARTEM: name the AI tools or automations used]]"
// inside them. The prompt used to TELL the model to write one for any fact it did
// not have ("a visible [[ ARTEM: … ]] placeholder so he fills it before sending"),
// and the only unwrap (_unwrapFilledPlaceholders) left every placeholder without a
// dollar figure in place. A client-facing letter has no use for an unfinished
// slot, so none may reach the textarea, the clipboard or a saved proposal: the
// slot goes, and the claim it stood for goes with it. Never invented, never left.
//
// Pure: JobDetail.jsx records the telemetry. Returns the cleaned text and the
// placeholders it removed (so a caller can say so, and a test can see them).
const _PH_SRC = String.raw`\[\[(?:(?!\]\])[^\n]){0,300}\]\]|\[\[\s*ARTEM\b[^\n]*|\[\s*ARTEM\s*:[^\]\n]*\]`
// A short "Availability:" / "- Team size:" label that only introduced the slot.
const _PH_LABEL_RE = /^\s*(?:[-•*]\s*)?[A-Z][\w &/'’()+-]{0,40}:\s*$/
// The connector that only introduced the slot: "…revenue, at [[…]]." → "…revenue."
const _PH_LEAD_RE = /(?:[\s,;:–-]*\b(?:at|of|with|for|about|around|approximately|approx|roughly|circa|from|over|and|or|plus)\b\.?)?[\s,~≈]*$/i
const _PH_PUNCT_ONLY_RE = /^[\s.,;:!?)\]]*$/

function _joinAroundPlaceholder(before, after) {
  const bEmpty = !before.trim()
  const aEmpty = _PH_PUNCT_ONLY_RE.test(after)
  // The whole line was the slot (or a label + the slot): drop the line.
  if ((bEmpty || _PH_LABEL_RE.test(before)) && aEmpty) return ''
  // The slot was its own sentence: it goes, the sentence before it stays.
  if (bEmpty || /[.!?]["'”’)\]]*\s*$/.test(before)) {
    return aEmpty ? before.trimEnd() : `${before.trimEnd()} ${after.trimStart()}`.trimStart()
  }
  // The slot sat inside a sentence: take it and its lead-in word, keep the rest.
  const lead = before.replace(_PH_LEAD_RE, '')
  return /^\s*[.,;:!?)]/.test(after) ? lead.trimEnd() + after.trimStart() : `${lead.trimEnd()} ${after.trimStart()}`
}

export function stripPlaceholders(text) {
  const removed = []
  if (!text || typeof text !== 'string' || !/\[\s*\[?\s*ARTEM|\[\[/i.test(text)) return { text, removed }
  const out = []
  for (const line of text.split('\n')) {
    let cur = line
    for (let guard = 0; guard < 20; guard++) {
      const m = new RegExp(_PH_SRC, 'i').exec(cur)
      if (!m) break
      removed.push(m[0].trim())
      cur = _joinAroundPlaceholder(cur.slice(0, m.index), cur.slice(m.index + m[0].length))
    }
    // A line that held nothing but the slot leaves no empty line behind.
    if (cur === '' && line !== '') continue
    out.push(cur)
  }
  let cleaned = out.join('\n').replace(/\n{3,}/g, '\n\n')
  // A slot that closed the letter leaves no blank tail the letter did not have.
  if (!/\n$/.test(text)) cleaned = cleaned.replace(/\n+$/, '')
  return { text: cleaned, removed }
}


// ── Never state what Artem lacks (owner rule T22, 2026-11-16) ────────────────
// "The letter must not volunteer missing proof, cases or experience." A job that asks for something
// Artem has no case for gets NOTHING about the gap: no apology, no disclaimer. The letter uses the
// closest real proof and introduces it normally. Real examples:
//   "I have no SaaS case, and none of my results are Meta results. These are the Google Ads proofs for ..."
//   "I don't have a visual proof / screenshot of that, so I won't state that I have one."
//
// This only REMOVES words. It never adds a claim; every guard against invented cases, numbers and
// timeframes stays as it was. Owner exception to the "freeze new regex guards" note (T10), on purpose.
// A sentence is cut only when a CLAUSE of it admits a lack: "I haven't looked at your account yet"
// (about the job) and "I have run Google Ads for 12 years" (a positive claim) are never touched.
const _LACK_NOUN = '(?:case(?:s|\\s+stud(?:y|ies))?|examples?|proofs?|screenshots?|portfolio|experience|results?|track\\s+record|references?|samples?|visuals?|work\\s+to\\s+show|figures?|numbers|metrics)'
// up to five words between "have" and the noun, but never "your": "I don't have your account data" is about the job
const _MID = "(?:(?!your\\b)[\\w-]+\\s+){0,5}?"
const _ADMISSION_RES = [
  // "I don't have a (visual) proof / screenshot / case in this niche", "I don't have a documented ... reinstatement case"
  new RegExp(`\\bI\\s+(?:do\\s*n[o'’]?t|do\\s+not|don['’]t)\\s+(?:currently\\s+|really\\s+|yet\\s+)?have\\s+(?:(?:any|a|an|much|direct|specific|relevant|real|visual|actual|exact|similar|documented)\\s+)*${_MID}${_LACK_NOUN}\\b`, 'i'),
  // "I don't have a hospice redesign to show you"
  /\bI\s+(?:do\s*n[o'’]?t|do\s+not|don['’]t)\s+have\b(?![^.!?]*\byour\b)[^.!?]{0,70}\bto\s+(?:show|name|cite|mention|quote|point\s+to)(?:\s+you)?\b/i,   // 23.6: "I don't have a finance account to name" (job 27092)
  // "I have no SaaS case", "I have no YouTube CPA or ROAS figures at 8-figure scale", "I've no experience with ..."
  new RegExp(`\\bI(?:\\s+have|['’]ve)\\s+no\\s+${_MID}${_LACK_NOUN}\\b`, 'i'),
  // "none of my results are Meta results"
  /\bnone\s+of\s+my\s+(?:[\w-]+\s+){0,2}?(?:cases?|results?|work|projects?|clients?|experience)\s+(?:are|is|were|involve[sd]?|include[sd]?|come\s+from)\b/i,
  // "I haven't managed a hospitality brand", "I haven't PERSONALLY led a 100k+ recovery" (strong verbs: no tail needed)
  /\bI\s+(?:haven['’]t|have\s+not)\s+(?:yet\s+|really\s+|actually\s+|personally\s+|directly\s+)?(?:worked|run|managed|handled|delivered|built|led|launched|scaled|owned|had\s+(?:any\s+)?experience)\b(?![^.!?]*\b(?:your|you|you['’]re)\b)/i,
  // "I haven't done / used X before" (weaker verbs need a "before / yet / in this ..." tail)
  /\bI\s+(?:haven['’]t|have\s+not)\s+(?:yet\s+|really\s+|actually\s+|personally\s+)?(?:done|used)\b(?![^.!?]*\b(?:your|you|you['’]re)\b)[^.!?]*\b(?:before|yet|directly|specifically|in\s+this|with\s+(?:a|an|any|this)\b)/i,
  // "I can't share ...", "I'm not able to share ..."
  /\b(?:I\s+(?:can['’]?t|cannot|can\s+not|am\s+unable\s+to)|I(?:['’]m|\s+am)\s+not\s+able\s+to)\s+share\b/i,
  // "so I won't claim one", "I won't pretend otherwise", "I'm not going to pretend otherwise", "so I won't invent any"
  /\b(?:I\s+(?:won['’]?t|will\s+not)|I(?:['’]m|\s+am)\s+not\s+going\s+to)\s+(?:(?:state|claim|say|pretend|invent|fake|fabricate|present)\s+(?:that\s+I\s+have\s+)?(?:one|any|anything|it|that|those|these|otherwise)|dress\s+(?:one|it|that)\s+up|make\s+(?:one|any|it|that)\s+up)\b/i,
  // "Unfortunately I don't have ..." (any first-person lack)
  new RegExp(`\\bunfortunately,?\\s+(?:I|my)\\b[^.!?]*\\b(?:don['’]t|do\\s+not|haven['’]t|have\\s+not|no|can['’]t|cannot|lack)\\b[^.!?]*\\b(?:${_LACK_NOUN}|worked|work\\s+with|niche|industry)\\b`, 'i'),
  // "Neither is a Business Profile or AI-citation case"
  /\b(?:neither|none)\s+(?:of\s+(?:them|these|those|the\s+\w+)\s+)?(?:is|are)\s+(?:a|an)\b[^.!?]*\b(?:case|proof|result)s?\b/i,
  // "no case in this niche / industry"
  /\bno\s+(?:[\w-]+\s+){0,2}?(?:case|cases|case\s+study|experience)\s+(?:in|for|with)\s+(?:this|that|your)\s+(?:niche|industry|vertical|space|sector)\b/i,
  // "I lack experience in ..."
  /\bI\s+(?:lack|am\s+lacking)\s+(?:[\w-]+\s+){0,3}?(?:experience|cases?|proof)\b/i,
  // IMPERSONAL admission of lack ("No measured AI-search result is on record
  // yet", job 24349 Q5, GEO/AEO) — every pattern above is first-person ("I
  // don't have..."), so this phrasing slipped past all of them even though it
  // states exactly what Artem lacks. Catches "no/not any <result/case/proof/
  // data/metric/figure/track record> is/are (currently) on record / documented
  // / available", whoever the subject is.
  /\b(?:no|not\s+any)\s+(?:[\w-]+\s+){0,3}?(?:results?|cases?|proof|data|measurements?|metrics?|figures?|track\s+record|numbers?)\s+(?:is|are)\s+(?:currently\s+)?(?:on\s+record|documented|available)\b/i,
  // "I'm not claiming a measured AI-search result" (job 24349, the SECOND
  // generation's exact Q5 sentence — a different impersonal-admission shape
  // than the "no X is on record" pattern above, same violation: it states
  // outright that Artem has no result to show). Also covers "I'm not saying
  // I have ..." / "I don't claim ...".
  /\bI(?:'?m|\s+am)\s+not\s+(?:claiming|saying\s+(?:I\s+have|there'?s))\s+(?:a|an|any)\b[^.!?]*\b(?:result|results|case|proof|win|track\s+record)\b/i,
  /\bI\s+(?:don'?t|do\s+not)\s+claim\s+(?:a|an|any)\b[^.!?]*\b(?:result|results|case|proof|win|track\s+record)\b/i,
]
const _CLAUSE_SPLIT_RE = /(,\s*(?:but|however|though|although|yet|while|and|so)\s+|;\s*|\s+[—–]\s+)/i
const _LEAD_IN_RE = /^(?:that\s+said|that\s+being\s+said|however|but|still|instead|even\s+so|nevertheless|nonetheless|though|although|what\s+i\s+(?:do\s+)?have\s+is)\s*[,:]?\s+(?=\S)/i

export function isAdmissionClause(clause) {
  return _ADMISSION_RES.some(re => re.test(String(clause || '')))
}

const _capFirst = (s) => s.replace(/^(\W*)([a-z])/, (_, a, b) => a + b.toUpperCase())

/** Remove every sentence (or clause) that admits a missing case, proof or experience. */
export function stripAdmissions(text) {
  const src = String(text || '')
  const removed = [], rewritten = []
  const outParas = src.split(/\n\s*\n/).map(para => {
    const lines = para.split('\n').map(line => {
      const pieces = _sentencePieces(line)
      let touched = false
      for (let i = 0; i < pieces.length; i++) {
        const s = pieces[i].text
        if (!isAdmissionClause(s)) continue
        // Task 23.6 (generation 132): "1. <the client's question>: I haven't worked with X, but my closest match is Y".
        // The label is not part of the admission: it stays, and only the text after it is split into clauses.
        const _lab = (s.match(/^[^:]{1,300}:(?:\*\*)?\s+(?=\S)/) || [''])[0]
        const label = _lab && !isAdmissionClause(_lab) && isAdmissionClause(s.slice(_lab.length)) ? _lab : ''
        const own = s.slice(label.length)
        // split into clauses; keep the ones that do not admit anything
        const parts = own.split(_CLAUSE_SPLIT_RE)             // [clause, sep, clause, sep, ...]
        const clauses = parts.filter((_, k) => k % 2 === 0)
        const kept = clauses.filter(c => !isAdmissionClause(c))
        touched = true
        if (kept.length && kept.join(' ').trim().split(/\s+/).length >= 4) {
          let next = kept.map(c => c.trim().replace(/^[,;\s—–-]+/, '')).join(', ').replace(/[,;\s]+$/, '')
          // a sentence that ended in ':' (a lead-in to a list) keeps it; one that ended in . ! ? keeps that
          if (!/[.!?:]$/.test(next)) next += (s.trim().match(/[.!?:]+$/) || ['.'])[0]
          next = label + _capFirst(next)
          rewritten.push({ from: s.trim(), to: next })
          pieces[i] = { text: next, sep: pieces[i].sep }
        } else {
          removed.push(own.trim())
          if (label) {   // the label moves to the next sentence of the answer
            if (pieces[i + 1]) { pieces[i + 1] = { text: label + _capFirst(pieces[i + 1].text.replace(_LEAD_IN_RE, '')), sep: pieces[i + 1].sep }; pieces.splice(i, 1); i-- }
            else { pieces.splice(i, 1); i-- }
            continue
          }
          // a lead-in left on the NEXT sentence ("That said, ...") goes with it
          if (pieces[i + 1]) pieces[i + 1] = { text: _capFirst(pieces[i + 1].text.replace(_LEAD_IN_RE, '')), sep: pieces[i + 1].sep }
          if (i === pieces.length - 1 && i > 0) pieces[i - 1] = { text: pieces[i - 1].text, sep: '' }
          pieces.splice(i, 1)
          i--
        }
      }
      return touched ? pieces.map(p => p.text + p.sep).join('').trim() : line
    }).filter((l, k, arr) => l !== '' || arr.length === 1)
    return lines.join('\n')
  }).filter(p => p.trim() !== '')
  let cleaned = outParas.join('\n\n')
  if (/\n$/.test(src) && !/\n$/.test(cleaned)) cleaned += '\n'
  return { text: removed.length || rewritten.length ? cleaned : src, removed, rewritten }
}

// Shared whole-sentence strip: remove every sentence matched by `isBad`, never
// a clause or a token. Used by the two Task 1 (owner, 2026-11-21) guards below.
function _stripWholeSentences(text, isBad) {
  const src = String(text || '')
  const removed = []
  const outLines = src.split('\n').map(line => {
    const pieces = _sentencePieces(line)
    let touched = false
    for (let i = 0; i < pieces.length; i++) {
      const s = pieces[i].text
      if (!isBad(s)) continue
      touched = true
      removed.push(s.trim())
      pieces.splice(i, 1)
      i--
    }
    return touched ? pieces.map(p => p.text + p.sep).join('').trim() : line
  }).filter((l, k, arr) => l !== '' || arr.length === 1)
  const cleaned = outLines.join('\n')
  return { text: removed.length ? cleaned : src, removed }
}

// ── Task 1 item 3 (owner, 2026-11-21): a meta sentence about the KB/ledger
// ITSELF leaking into the letter. Job 24349 Q4: "Timeline not documented in
// the case record." — the client reads about Falcon Scout's own internal
// bookkeeping, not about Artem's work. Distinct from the impersonal "no X is
// on record" admission above (which states what Artem lacks, in the client's
// own terms, and is itself stripped by _ADMISSION_RES): this is specifically
// about the record-keeping MECHANISM, named outright. Whole-sentence strip —
// a sentence whose entire point is to reference internal bookkeeping has no
// safe partial rewrite.
const _RECORD_LEAK_RE = /\bnot\s+documented\b|\bin\s+(?:the\s+)?case\s+record\b|\bon\s+record\b|\bin\s+the\s+(?:ledger|kb|knowledge\s+base)\b/i
export function isRecordLeakSentence(s) {
  return _RECORD_LEAK_RE.test(String(s || ''))
}
/** Remove any sentence that talks about the record/ledger/KB/documentation itself. */
export function stripRecordLeakSentences(text) {
  return _stripWholeSentences(text, isRecordLeakSentence)
}

// ── Task 1 item 4 (owner, 2026-11-21): an implied-future-result admission.
// Job 24349 Q5 ended: "The strategy is in place; measured results in AI
// Search are still being gathered as the platforms mature." This promises a
// result is coming — exactly the GEO/AEO claim the owner's standing rule
// forbids (no measured result and no confirmed case exist; describe the
// approach only, never invent, never imply one is on its way). Whole-sentence
// strip — Q5 should describe the approach and stop.
const _RESULTS_COMING_RE = /\bresults?\s+(?:are\s+|is\s+)?(?:still\s+being\s+gathered|coming\b|on\s+(?:the|their)\s+way)|\bstill\s+(?:being\s+)?gather(?:ed|ing)\b|\bearly\s+results?\b|\bwe(?:'re|\s+are)\s+(?:currently\s+)?tracking\s+(?:the\s+)?(?:results?|progress|this|it)\b/i
export function isResultsComingSentence(s) {
  return _RESULTS_COMING_RE.test(String(s || ''))
}
/** Remove any sentence implying a measured result is coming / in progress (never invent, never imply "on its way"). */
export function stripResultsComingSentences(text) {
  return _stripWholeSentences(text, isResultsComingSentence)
}

// ── years-experience guard (owner, 2026-11-20) ───────────────────────────────
// Artem's ONE standing experience figure is "12 years" (ARTEM_EXPERIENCE_YEARS
// in JobDetail.jsx), stated as that number, never as a start year. Job 24349
// invented "US and Canada work since 2016" out of nothing — not drawn from any
// fact or KB entry, the same shape of fabrication every other strip here
// exists to catch, just for Artem's own tenure instead of a case's metrics.
// Removes the CLAUSE (comma-split, including a bare comma — these ride in as
// a second half of the same sentence as the real "12 years" claim, e.g. "12
// years in technical SEO, US and Canada work since 2016.") rather than the
// whole sentence, so a valid "12 years" claim sharing a sentence with the
// fabrication survives.
const _OFF_STANDARD_YEARS_RES = [
  /\bsince\s+(?:19|20)\d{2}\b/i,
  // any "<N> years" where N isn't 12 — the negative lookahead lets "12 years" through
  /\b(?!12\b)\d{1,2}\+?\s*years?\b/i,
]
// A sentence about the CLIENT's own history ("your 5-year-old business") is
// left alone — this guard is about Artem's claimed tenure, not theirs.
const _CLIENT_OWNED_HISTORY_RE = /\byour\b/i
export function isOffStandardYearsClaim(s) {
  const t = String(s || '')
  if (_CLIENT_OWNED_HISTORY_RE.test(t)) return false
  return _OFF_STANDARD_YEARS_RES.some(re => re.test(t))
}

/** Remove any "since <year>" or "<N> years" (N != 12) claim about Artem's own tenure. */
export function stripOffStandardYearsClaim(text) {
  const src = String(text || '')
  const removed = [], rewritten = []
  const outLines = src.split('\n').map(line => {
    const pieces = _sentencePieces(line)
    let touched = false
    for (let i = 0; i < pieces.length; i++) {
      const s = pieces[i].text
      if (!isOffStandardYearsClaim(s)) continue
      const clauses = s.split(/,\s*/)
      const kept = clauses.filter(c => !isOffStandardYearsClaim(c))
      if (kept.length === clauses.length) continue
      touched = true
      if (kept.length && kept.join(' ').trim().split(/\s+/).length >= 3) {
        let next = kept.map(c => c.trim().replace(/^[,;\s—–-]+/, '')).join(', ').replace(/[,;\s]+$/, '')
        if (!/[.!?:]$/.test(next)) next += (s.trim().match(/[.!?:]+$/) || ['.'])[0]
        next = _capFirst(next)
        rewritten.push({ from: s.trim(), to: next })
        pieces[i] = { text: next, sep: pieces[i].sep }
      } else {
        removed.push(s.trim())
        pieces.splice(i, 1)
        i--
      }
    }
    return touched ? pieces.map(p => p.text + p.sep).join('').trim() : line
  }).filter((l, k, arr) => l !== '' || arr.length === 1)
  const cleaned = outLines.join('\n')
  return { text: removed.length || rewritten.length ? cleaned : src, removed, rewritten }
}

// ── Vape Shop misrepresented as local/multi-location SEO (KB Rule 437) ──────
// KB Rule 437's own text: the Vape Shop case (KB #1, case #3) is a NEW-SITE
// e-commerce build -- "It is NOT a multi-location retail chain. It did NOT
// involve Google Business Profile work, local citations, map pack rankings,
// multi-location landing pages, or any local-SEO work." The rule's own
// anti-fabrication clause is about a CLAIM MADE ABOUT the case, not mere
// proximity to the words elsewhere in the letter -- citing it correctly as a
// new-site ramp-up example ("restricted ecommerce new site, 7,000 monthly
// visitors, 54 keywords Top 1, 80 referring domains") is exactly what the
// rule wants and must never be touched.
//
// 2026-11-20 correction: the original detector used a WIDE ±100/+500-char
// window around "vape", so an unrelated local-SEO discussion two sentences
// later (job 24349, Q2's "Map Pack" mention) falsely flagged a correct,
// ledger-accurate ramp-up citation in Q1 AND a correct "Example: Vape Shop, a
// restricted niche new site, hit 54 Top-1 keywords..." in Q3 -- the strip then
// cascaded across the WHOLE letter from that one false trigger, leaving
// "Example:," and ".: (attached in profile highlights), restricted ecommerce
// new site, ..." orphans. Detection is now scoped to the SAME SENTENCE as
// "vape": only a sentence that ITSELF makes a local-SEO/multi-location claim
// about Vape Shop is fabrication; one that doesn't is left alone regardless of
// what the rest of the letter discusses.
export const VAPE_FABRICATION_NEAR_RES = [
  /\d+\s*[-\s]?\s*locations?\b/i,
  /\bmulti-?location\b/i,
  /\bgoogle\s+business\s+profile/i,
  /\bGBP\b/,
  /\bmap\s+pack\b/i,
  /\blocal\s+(?:pack|citations?|seo)\b/i,
  /\bretail\s+chain\b/i,
  /\bfoot\s+traffic\b/i,
  /\bstore\s+visits?\b/i,
  /\bin-?store\b/i,
]
/** Sentences where "vape" and a local-SEO/multi-location claim (KB Rule 437) co-occur IN THE SAME SENTENCE -- never a wider window. */
export function vapeFabricationSentences(text) {
  const out = []
  for (const line of String(text || '').split('\n')) {
    for (const { text: s } of _sentencePieces(line)) {
      if (/\bvape\b/i.test(s) && VAPE_FABRICATION_NEAR_RES.some(re => re.test(s))) out.push(s)
    }
  }
  return out
}
/**
 * Strike "Vape Shop" from the letter wherever ITS OWN sentence makes a
 * local-SEO/multi-location claim about it (KB Rule 437) -- never merely
 * because such language appears elsewhere in the letter. Two real shapes seen
 * in practice (job 24349, two separate generations):
 *   - a comma LIST with other cases ("Golden State Trailers, Vape Shop,
 *     Luxury Parfums") -- remove just its clause, keep the rest of the list.
 *   - its OWN sentence, "Name (attachment): stats." style -- removing only the
 *     name token orphans the stats with no subject, so the WHOLE sentence goes
 *     instead.
 * `casesMentioned` on the sentence tells the two apart: Vape Shop alone in its
 * sentence -> whole-sentence removal; Vape Shop alongside other named cases ->
 * clause removal only.
 */
export function stripVapeNearLocalSeo(text) {
  const src = String(text || '')
  const bad = new Set(vapeFabricationSentences(src))
  if (!bad.size) return { text: src, removed: [], rewritten: [] }

  const removed = [], rewritten = []
  const outLines = src.split('\n').map(line => {
    const pieces = _sentencePieces(line)
    let touched = false
    for (let i = 0; i < pieces.length; i++) {
      const s = pieces[i].text
      if (!bad.has(s)) continue
      touched = true
      if (casesMentioned(s).length <= 1) {
        // Vape Shop is the ONLY named case in this sentence -- it IS the
        // sentence (its own "Name (attachment): stats." entry); remove it whole.
        removed.push(s.trim())
        pieces.splice(i, 1)
        i--
      } else {
        // shares the sentence with other named cases (a comma list) -- drop
        // just its clause.
        const clauses = s.split(/,\s*/)
        const kept = clauses.filter(c => !/\bvape\s*shop\b/i.test(c))
        let next = kept.map(c => c.trim().replace(/^[,;\s]+/, '')).join(', ').replace(/[,;\s]+$/, '')
        if (!/[.!?:]$/.test(next)) next += (s.trim().match(/[.!?:]+$/) || ['.'])[0]
        rewritten.push({ from: s.trim(), to: next })
        pieces[i] = { text: next, sep: pieces[i].sep }
      }
    }
    return touched ? pieces.map(p => p.text + p.sep).join('').trim() : line
  }).filter((l, k, arr) => l !== '' || arr.length === 1)
  const cleaned = outLines.join('\n')
  return { text: removed.length || rewritten.length ? cleaned : src, removed, rewritten }
}

// ── unledgered case-competitiveness qualifier (owner, 2026-11-20) ───────────
// A case's record names its vertical, metrics, location and timeframe — never
// a competitive-intensity assessment. Job 24349 invented "a B2B manufacturing
// niche with moderate competition" for Golden State Trailers; nothing in its
// ledger entry (vertical, one_liner, metrics) says how competitive its niche
// is. Strips just the unverified qualifier phrase from a sentence that also
// names a ledger case, when that exact wording isn't in the case's own
// one_liner (a case whose one_liner DOES say e.g. "a saturated niche" keeps it).
// Two distinct shapes, handled differently so neither one ever breaks grammar
// (item 5, owner 2026-11-20: strips must never leave a broken fragment):
//   - a PREPOSITIONAL PHRASE ("with moderate competition") -- safely removable
//     whole, it's a trailing/leading modifier with nothing else depending on it.
//   - a bare ADJECTIVE in front of a noun phrase that is otherwise TRUE
//     ("a competitive B2B manufacturing vertical" -- "B2B manufacturing
//     vertical" is real, per Golden State Trailers' own ledger vertical; only
//     the competitive-intensity judgment is invented). Removing the whole noun
//     phrase up to "vertical" breaks the sentence ("ranking across a required
//     steady authority building" — confirmed on job 24349's real Q3 sentence);
//     removing just the adjective word does not.
const _COMPETITION_PHRASE_RE = /\b(?:with\s+|in\s+a\s+)?(?:low|moderate|medium|high|fierce|intense|heavy|light|minimal)[\s-]?competition\b/gi
const _COMPETITIVE_ADJECTIVE_RE = /\b(?:easy|hard|difficult|saturated|crowded|uncompetitive|competitive)\b(?=\s+(?:[\w-]+\s+){0,3}(?:niche|market|vertical|category|space)\b)/gi
/** Strip an invented competitive-intensity claim about a named case (e.g. "with moderate competition", "a competitive ... vertical") that isn't in its ledger record. */
export function stripUnledgeredCaseQualifiers(text) {
  const src = String(text || '')
  const removed = []
  const outParas = src.split(/\n\s*\n/).map(para => {
    const ids = casesMentioned(para)
    if (!ids.length) return para
    let p = para.replace(_COMPETITION_PHRASE_RE, (m) => {
      const bare = m.toLowerCase().replace(/^(?:with|in\s+a)\s+/, '')
      const inLedger = ids.some(id => String(CASE_BY_ID[id]?.one_liner || '').toLowerCase().includes(bare))
      if (inLedger) return m
      removed.push(m.trim())
      return ''
    })
    p = p.replace(_COMPETITIVE_ADJECTIVE_RE, (m) => {
      const inLedger = ids.some(id => String(CASE_BY_ID[id]?.one_liner || '').toLowerCase().includes(m.toLowerCase()))
      if (inLedger) return m
      removed.push(m.trim())
      return ''
    })
    return p
  })
  let cleaned = outParas.join('\n\n').replace(/\s+,/g, ',').replace(/,\s*,/g, ',').replace(/[ \t]{2,}/g, ' ')
  return { text: removed.length ? cleaned : src, removed }
}

// ── timingViolation: WHICH sentence matched (owner request 2026-11-17) ───────────────────────────
// The generator's timing pre-check collects every "N days" / "N working days" phrase in the draft and flags the
// draft when one is not in the set the KB rules allow. The flag said "timingViolation" and nothing else. This
// returns the sentences carrying the phrases that are NOT allowed. Same phrase regex as the pre-check in
// JobDetail.jsx (a test keeps the two equal).
export const TIMING_PHRASE_RE_SOURCE = String.raw`\d+\s*(?:-\s*\d+\s*)?(?:working\s+|business\s+)?days?\b`
const _normTiming = (s) => String(s || '').toLowerCase().replace(/\s+/g, ' ').replace(/\s*-\s*/g, '-').trim()
export function timingViolationSentences(text, allowedTimings) {
  const allowed = allowedTimings instanceof Set ? allowedTimings : new Set(allowedTimings || [])
  const out = []
  const sentences = String(text || '').split(/(?<=[.!?])\s+|\n+/)
  for (const s of sentences) {
    const hits = (s.match(new RegExp(TIMING_PHRASE_RE_SOURCE, 'gi')) || []).map(_normTiming).filter(t => !allowed.has(t))
    if (hits.length) out.push({ phrases: hits, sentence: s.trim().slice(0, 240) })
  }
  return out
}

// ── final cleanup guard (owner, 2026-11-20) ──────────────────────────────────
// Every deterministic strip in this file is designed to remove a whole
// sentence or a comma-bounded clause, never a bare name/word token with no
// regard for what's left around it (item 5) — but job 24349's second
// generation shipped exactly that failure anyway ("Golden State Trailers
// (...):, USA...", "...67 keywords Top 3.: (attached in profile highlights),
// restricted ecommerce new site...", "Example:, a restricted niche new
// site..."): a bare name-token removal left the surrounding colon/comma
// structure stranded with nothing to attach to. This is the safety net for
// that failure mode specifically — and for any future one shaped like it —
// not a substitute for writing each strip correctly in the first place.
// Task 1 item 5 (owner, 2026-11-21): added `\):\s*\(` -- "): (" -- the shape
// repairDoubleParenOrphan (below) targets directly; this is the safety net for
// any case that repair doesn't fully normalize (e.g. a THIRD stacked clause).
export const ORPHAN_PUNCTUATION_RE = /:\s*,|\.\s*:|\(\s*\)|,\s*,|,\s*\.|\bExample\s*:\s*,|\):\s*\(/i
export function hasOrphanPunctuation(text) {
  return ORPHAN_PUNCTUATION_RE.test(String(text || ''))
}

// ── "12 years" must be in every letter, deterministically (owner, 2026-11-20) ──
// KB Rule 439 and the system prompt both already tell the model to state it
// early — job 24349's second generation simply didn't, in favor of an IT Force
// team-size opener instead (missingYearsExperience fired). Rather than rely on
// the model a third time, insert the one standing figure into the first
// paragraph outright when it's missing. A literal fact insert, same spirit as
// ensureRunningAccountAuditCta — it only adds the one sentence Artem's facts
// already guarantee, never anything generated.
export function ensureExperienceYearsStated(text) {
  const src = String(text || '')
  if (/\b12\s+years\b/i.test(src)) return { text: src, inserted: false }
  const idx = src.indexOf('\n\n')
  const firstPara = idx === -1 ? src : src.slice(0, idx)
  const rest = idx === -1 ? '' : src.slice(idx)
  const sentence = '12 years in SEO/PPC and ecommerce web development.'
  const newFirstPara = firstPara ? `${sentence} ${firstPara}` : sentence
  return { text: newFirstPara + rest, inserted: true }
}

// ── Task 1 item 2 (owner, 2026-11-21): never append anything after the
// signature. Job 24349's regeneration dumped "For SEO, the flat rate is
// $1,050/month, all inclusive." AFTER "Artem" because the pricing fallback
// branch just did `src.trim() + '\n\n' + fact` with no idea where the letter
// actually ends. A trailing sign-off ("Best,\nArtem" / "Regards, Artem" / a
// bare "Artem" as the letter's last line) is detected here so any fallback
// insert can land in the last paragraph of the BODY instead.
const TRAILING_SIGNOFF_RE = /\n+\s*(?:(?:best|kind)\s+regards?|regards|thanks|thank\s+you|cheers|sincerely|best)?\s*[,.]?\s*\n*\s*artem\s*[.!]?\s*$/i

/** Does `text` end with a detectable "Artem" sign-off (with or without a closer line)? */
export function hasTrailingSignoff(text) {
  return TRAILING_SIGNOFF_RE.test(String(text || ''))
}

/**
 * Split `text` into { body, signoff } at the trailing "Artem" sign-off, on
 * the WHOLE STRING (never just "is the last paragraph exactly the sign-off?"
 * — real letters often run the sign-off onto the SAME paragraph as the
 * previous sentence with a single newline, e.g. "...all inclusive.\nArtem",
 * which a paragraph-boundary check misses entirely). `signoff` is '' when
 * none is detectable, in which case `body` is the whole, right-trimmed text.
 * The one shared primitive insertBeforeSignature and insertNumberedAnswers
 * (screeningQuestions.js) both build on, so neither can drift from the other.
 */
export function splitSignoff(text) {
  const src = String(text || '')
  const m = src.match(TRAILING_SIGNOFF_RE)
  if (!m) return { body: src.replace(/\s+$/, ''), signoff: '' }
  return { body: src.slice(0, m.index).replace(/\s+$/, ''), signoff: src.slice(m.index) }
}

/**
 * Insert `addition` into the LAST PARAGRAPH of the letter BODY, never after
 * the signature. Falls back to appending at the very end only when no
 * sign-off is detectable at all (nothing to protect against).
 */
export function insertBeforeSignature(text, addition) {
  const add = String(addition || '').trim()
  if (!add) return String(text || '')
  const { body, signoff } = splitSignoff(text)
  if (!signoff) return body ? `${body}\n\n${add}` : add
  const newBody = body ? `${body} ${add}` : add
  return newBody + signoff
}

// ── Task 1 item 5 (owner, 2026-11-21): the orphan guard missed one shape ────
// "Derma Solution (attached as PDF): (USA medical aesthetics): +1,861%..." and
// "Vape Shop (attached in profile highlights): (restricted ecommerce):" — a
// case-label colon immediately followed by a second, parenthetical colon
// clause. Earlier strips only ever reverted the WHOLE chain when this shape
// slipped through (hasOrphanPunctuation below); this repairs the shape
// directly, merging the two clauses with a comma: "(attached as PDF), USA
// medical aesthetics: +1,861%..." -- the exact repair the owner specified.
const DOUBLE_PAREN_ORPHAN_RE = /\):\s*\(([^()]+)\):/g

const _CASE_LABEL_SRC = String.raw`(\((?:[^()\n]*,\s*)?(?:case\s+study\s+)?attached\s+(?:as\s+(?:a\s+)?[Pp][Dd][Ff]|in\s+(?:the\s+)?profile\s+highlights?)\))`
export const LABEL_VERBS = '(?:is|was|are|were|has|had|shows?|showed|reached|went|grew|rose|saw|got|gained|proves?|covers?|came|dropped|moved)'
const LABEL_COLON_COMMA_RE = new RegExp(`${_CASE_LABEL_SRC}\\s*:\\s*,\\s*`, 'gi')
const LABEL_COLON_VERB_RE = new RegExp(`${_CASE_LABEL_SRC}\\s*:\\s*(?=${LABEL_VERBS}\\b)`, 'g')

/** Merge a "): (CLAUSE):" orphan into "), CLAUSE:" wherever it appears. */
export function repairDoubleParenOrphan(text) {
  const src = String(text || '')
  const repaired = []
  const cleaned = src.replace(DOUBLE_PAREN_ORPHAN_RE, (m, clause) => {
    repaired.push(m)
    return `), ${clause.trim()}:`
  // Task 23.4: a case label's colon in front of a comma or a verb ("(attached in profile highlights):, a US ...",
  // "(attached as PDF): is a YMYL ...")
  }).replace(LABEL_COLON_COMMA_RE, (m, label) => { repaired.push(m); return `${label}, ` })
    .replace(LABEL_COLON_VERB_RE, (m, label) => { repaired.push(m); return `${label} ` })
  return { text: repaired.length ? cleaned : src, repaired }
}

/** Task 23.6: a repair-call answer never went through the letter's strips; the ones that matter run here. */
export function cleanInsertedAnswer(answer) {
  const t = repairDoubleParenOrphan(stripNotAgencyClaims(stripAdmissions(answer).text).text).text.trim()
  if ((t.match(/[A-Za-z]{2,}/g) || []).length < 4) return ''   // nothing left but the number
  // "1. <question>.: answer": the client's question echoed as a label with its own full stop
  return t.replace(/^(\s*\d{1,2}[.)]\s+[^:\n]*?)[.?!]:\s+/, '$1: ')
}

// ── Task 7.5 (owner, 2026-11-23, job 25615): record-only deliverable checks ──
// warnings shown to the owner, never rewritten (consistent with the project's
// "ENFORCER DELETED" lesson above). Non-global copies for a single .test()/
// .exec() each — NEVER share a `g`-flagged regex's lastIndex across these,
// a stateful bug that would silently skip matches on a later call.
const _AUDIT_ATTACH_MENTION_SRC = String.raw`attach(?:ing|ed)?\b[^.?!]{0,60}\b(?:technical\s+seo\s+)?audit\s+samples?\b|samples?\s+of\s+(?:recent\s+)?audits?\b|audit\s+samples?\s+(?:are|is)\s+attached\b|attaching\s+a\s+sample\s+(?:of\s+a\s+recent\s+)?(?:technical\s+seo\s+)?audit\b`
const _PLAN_ATTACH_MENTION_SRC = String.raw`attach(?:ing|ed)?\b[^.?!]{0,60}\b(?:seo\s+promotion\s+)?plan\s+samples?\b|sample\s+seo\s+promotion\s+plan\b`
const _AUDIT_COMMITMENT_RE = /\bI(?:'ll|'d|\s+will|\s+would|\s+can)\b[^.?!]{0,60}\b(?:run|do|perform|prepare|handle|conduct|deliver)\b[^.?!]{0,40}\baudit\b/i
const _PLAN_COMMITMENT_RE = /\bI(?:'ll|'d|\s+will|\s+would|\s+can)\b[^.?!]{0,60}\b(?:run|do|perform|prepare|handle|conduct|deliver)\b[^.?!]{0,40}\bplan\b/i

/**
 * An audit or plan sample is attached (mentioned) but no commitment sentence
 * ("I'll/I'd/I would/I can" + run/do/perform/prepare/handle/conduct/deliver +
 * audit/plan) appears BEFORE that mention — the attachment with no preceding
 * offer, job 25615's core defect in both correction drafts.
 */
export function offerMissingBeforeAttachment(text) {
  const src = String(text || '')
  const checks = [
    { attachRe: new RegExp(_AUDIT_ATTACH_MENTION_SRC, 'i'), commitRe: _AUDIT_COMMITMENT_RE },
    { attachRe: new RegExp(_PLAN_ATTACH_MENTION_SRC, 'i'), commitRe: _PLAN_COMMITMENT_RE },
  ]
  for (const { attachRe, commitRe } of checks) {
    const m = attachRe.exec(src)
    if (!m) continue
    if (!commitRe.test(src.slice(0, m.index))) return true
  }
  return false
}

/** The same sample type (audit, or plan) is attached/mentioned in two separate sentences. */
export function duplicateAttachment(text) {
  const src = String(text || '')
  const countMatches = (source) => {
    const re = new RegExp(source, 'gi')
    let n = 0
    while (re.exec(src)) n++
    return n
  }
  return countMatches(_AUDIT_ATTACH_MENTION_SRC) >= 2 || countMatches(_PLAN_ATTACH_MENTION_SRC) >= 2
}

const _PLAN_MENTION_RE = /\b(?:seo\s+(?:promotion\s+)?plan|seo\s+roadmap|promotion\s+plan)\b/i
const _AUDIT_SAMPLE_MENTION_RE = new RegExp(_AUDIT_ATTACH_MENTION_SRC, 'i')

/**
 * The wrong deliverable for this job's scope: the 3-month SEO plan offered on
 * an audit-only job (no ongoing work asked for), or a technical SEO audit
 * sample offered on a growth/retainer job that never asked for an audit.
 * Returns a reason string, or null. `isAuditJob` / `wantsOngoingWork` are the
 * SAME classifier-first, regex-fallback values JobDetail.jsx computes for the
 * generation prompt — pass them through so this check and the prompt can
 * never disagree about what the job asked for.
 */
export function wrongDeliverableForScope(text, { wantsOngoingWork = false, isAuditJob = false, asksPlan = true } = {}) {
  const src = String(text || '')
  const hasPlanMention = _PLAN_MENTION_RE.test(src)
  const hasAuditSampleMention = _AUDIT_SAMPLE_MENTION_RE.test(src)
  if (hasPlanMention && isAuditJob && !wantsOngoingWork) return 'plan-on-audit-only'
  if (hasAuditSampleMention && !isAuditJob && wantsOngoingWork && asksPlan) return 'audit-on-growth-retainer'   // 23.6: the plan is owed only when the posting asks for one
  return null
}
