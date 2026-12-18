// ─────────────────────────────────────────────────────────────────────────────
//  li-limits.js - pure rules for the LinkedIn message sender and reply checker.
//  METRO (P5 Part B): copied from DevScout (baba-leada extension/li-limits.js, 1 Dec 2026) with Metro's numbers: 3 messages an
//  hour (METRO_PLAN Phase 5 / decision 26: 20 a day, 60 a week, 3 an hour, 9-18 weekdays in the ACCOUNT's local time; DevScout had
//  dropped the working hours, Metro keeps them, `withinHours`). Only 'new' campaigns: any earlier message = nothing is sent.
//
//  No chrome.* and no DOM in here, so tests/li-sender/verify-limits.mjs can load
//  it in plain Node. background.js pulls it in with importScripts().
//
//  Where the numbers come from: Linked Helper's own support pages (checked
//  2 Nov 2026). Its recommended overall limit is 150 actions per 24 h, "Load
//  LinkedIn profile via URL" defaults to 40 per 24 h "to help avoid logouts",
//  and its worked example is 50 messages per 24 h paced at 3 per hour, with
//  30-120 s pauses. (Its 9-18 working hours are not used here: the user
//  writes to different continents at different hours.) LinkedIn counts everything on the
//  account (this extension, Linked Helper and manual browsing together), so the
//  extension takes a deliberately small slice. NONE of these are LinkedIn's own
//  numbers; LinkedIn publishes none.
//
//  HARD_MAX is a ceiling the settings can never be raised past, so a typo or a
//  bug in DevScout cannot turn a 20-message batch into a 200-message burst.
// ─────────────────────────────────────────────────────────────────────────────
(function (root) {
  const DEFAULTS = {
    visitCapDay: 40,     // LinkedIn page visits per day, shared with scraping
    convoCapDay: 60,     // conversations opened in Messages per day (reply checks; NOT profile visits)
    msgCapDay: 20,       // messages sent per day
    msgCapWeek: 60,      // messages sent per ISO week
    totalCapDay: 60,     // visits + messages per day, extension only
    msgPerHour: 3,       // METRO: 3 an hour (DevScout moved to 15). Pacing between SENT messages. Published safe
                         // ranges are per day (Linked Helper: 100 conservative to 1st-degree, pauses of 30-120 s
                         // between actions); none gives an hourly cap, and a person can write 15 an hour.
    typeWpm: 100,        // typing speed when a message is entered, words a minute; 0 pastes it at once
    pauseMinSec: 30,     // pause between profiles that send nothing (dry run, reply check)
    pauseMaxSec: 120,
    hourStart: 9,        // METRO: messages only 9:00-18:00 on weekdays, in the account's time zone (tz)
    hourEnd: 18,
    tz: 'Europe/Kyiv',
  }

  const HARD_MAX = {
    visitCapDay: 80,     // was 60; raised 6 Nov 2026 at the user's request (still never above totalCapDay)
    convoCapDay: 100,
    msgCapDay: 25,
    msgCapWeek: 80,
    totalCapDay: 80,
    msgPerHour: 15,
    sendBatch: 25,       // most messages in one send run
    replyBatch: 60,      // most profiles in one reply check (UI warns above 50)
  }

  const HARD_MIN = { pauseMinSec: 20, msgPerHour: 1 }
  const TYPE_WPM = { min: 40, max: 160 }   // 0 is also allowed: paste at once
  const TYPE_MAX_MS = 90000                // a message never takes longer than this to type

  const num = (v, d) => (Number.isFinite(Number(v)) && v !== '' && v !== null ? Number(v) : d)

  function sanitizeConfig(raw) {
    const r = raw && typeof raw === 'object' ? raw : {}
    const c = { ...DEFAULTS }
    for (const k of ['visitCapDay', 'convoCapDay', 'msgCapDay', 'msgCapWeek', 'totalCapDay', 'msgPerHour']) {
      const lo = HARD_MIN[k] ?? 1
      c[k] = Math.min(HARD_MAX[k], Math.max(lo, Math.round(num(r[k], DEFAULTS[k]))))
    }
    const w = Math.round(num(r.typeWpm, DEFAULTS.typeWpm))
    c.typeWpm = w <= 0 ? 0 : Math.min(TYPE_WPM.max, Math.max(TYPE_WPM.min, w))
    c.pauseMinSec = Math.max(HARD_MIN.pauseMinSec, Math.round(num(r.pauseMinSec, DEFAULTS.pauseMinSec)))
    c.pauseMaxSec = Math.max(c.pauseMinSec, Math.round(num(r.pauseMaxSec, DEFAULTS.pauseMaxSec)))
    c.hourStart = Math.min(23, Math.max(0, Math.round(num(r.hourStart, DEFAULTS.hourStart))))
    c.hourEnd = Math.min(24, Math.max(c.hourStart + 1, Math.round(num(r.hourEnd, DEFAULTS.hourEnd))))
    c.tz = typeof r.tz === 'string' && r.tz ? r.tz : DEFAULTS.tz
    return c
  }

  // ── Dates (local time, because "9 to 18" means the user's clock) ───────────
  const pad = n => String(n).padStart(2, '0')
  const dayKey = d => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`

  // ISO week, so a week that straddles a month or a year still counts as one.
  function weekKey(d) {
    const t = new Date(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()))
    const dow = t.getUTCDay() || 7
    t.setUTCDate(t.getUTCDate() + 4 - dow)
    const y0 = new Date(Date.UTC(t.getUTCFullYear(), 0, 1))
    const wk = Math.ceil(((t - y0) / 86400000 + 1) / 7)
    return `${t.getUTCFullYear()}-W${pad(wk)}`
  }

  // METRO: working hours ARE a rule (decision 26): weekdays, hourStart <= hour < hourEnd, in the account's time zone.
  function localParts(now, tz) {
    try {
      const f = new Intl.DateTimeFormat('en-GB', { timeZone: tz || 'Europe/Kyiv', weekday: 'short', hour: '2-digit', hourCycle: 'h23' })
      const o = Object.fromEntries(f.formatToParts(now).map(x => [x.type, x.value]))
      return { wd: o.weekday, hour: Number(o.hour) }
    } catch (_) { return { wd: ['Sun','Mon','Tue','Wed','Thu','Fri','Sat'][now.getDay()], hour: now.getHours() } }
  }
  function withinHours(now, cfg) {
    const c = cfg || DEFAULTS
    const p = localParts(now, c.tz)
    if (p.wd === 'Sat' || p.wd === 'Sun') return false
    return p.hour >= c.hourStart && p.hour < c.hourEnd
  }

  // ── Pacing ─────────────────────────────────────────────────────────────────
  // After a SENT message: 3 per hour means a 20-minute average gap, varied by
  // +/-25% so the rhythm is not a metronome.
  // ── Typing ─────────────────────────────────────────────────────────────────
  // The message goes into LinkedIn's box one character at a time with human-sized
  // pauses, instead of appearing whole. Pure: it only builds the plan; the page
  // script carries it out. A step is { k: 't', s: <one character>, wait } or
  // { k: 'p', wait } (a new paragraph, the same as Shift+Enter); wait is the pause
  // after it in ms. wpm 0 gives the whole line in one step and no pauses.
  function typingPlan(text, wpm, rand = Math.random) {
    const lines = String(text == null ? '' : text).replace(/\r\n?/g, '\n').split('\n')
    const w = Number(wpm)
    const steps = []
    if (!(w > 0)) {
      lines.forEach((line, i) => { if (i > 0) steps.push({ k: 'p', wait: 0 }); if (line) steps.push({ k: 't', s: line, wait: 0 }) })
      return steps
    }
    const base = 60000 / (Math.min(TYPE_WPM.max, Math.max(TYPE_WPM.min, w)) * 5)   // ms a character
    lines.forEach((line, i) => {
      if (i > 0) steps.push({ k: 'p', wait: Math.round(line ? 350 + rand() * 450 : 150 + rand() * 250) })
      for (const ch of Array.from(line)) {
        let d = base * (0.55 + rand() * 0.9)
        if (ch === ' ') { d *= 1.25; if (rand() < 0.04) d += 500 + rand() * 900 }
        else if (/[.!?]/.test(ch)) d += 250 + rand() * 450
        else if (/[,;:]/.test(ch)) d += 120 + rand() * 250
        steps.push({ k: 't', s: ch, wait: Math.round(d) })
      }
    })
    const total = steps.reduce((a, s) => a + s.wait, 0)
    if (total > TYPE_MAX_MS) { const f = TYPE_MAX_MS / total; steps.forEach(s => { s.wait = Math.round(s.wait * f) }) }
    return steps
  }
  const typingMs = plan => (plan || []).reduce((a, s) => a + (s.wait || 0), 0)

  function sendGapMs(cfg, rand = Math.random) {
    const base = 3600000 / cfg.msgPerHour
    return Math.round(base * (0.75 + rand() * 0.5))
  }
  // After a profile that sent nothing: 30-120 s.
  // After a conversation read in a reply check: 30-45 s. It only reads the user's
  // own Messages page, so it needs less spacing than a profile visit. 30 s is also
  // the floor for a Chrome alarm, which is what wakes the extension between people.
  function replyGapMs(rand = Math.random) {
    return Math.round(30000 + rand() * 15000)
  }
  function pauseGapMs(cfg, rand = Math.random) {
    const lo = cfg.pauseMinSec * 1000, hi = cfg.pauseMaxSec * 1000
    return Math.round(lo + rand() * (hi - lo))
  }

  // ── Counters and caps ──────────────────────────────────────────────────────
  // counters = { day, visits, msgs, week, msgsWeek }; rolled over by rollCounters.
  function rollCounters(c, now) {
    const day = dayKey(now), week = weekKey(now)
    const o = { day, visits: 0, msgs: 0, convos: 0, week, msgsWeek: 0, ...(c || {}) }
    if (o.day !== day) { o.day = day; o.visits = 0; o.msgs = 0; o.convos = 0 }
    if (o.week !== week) { o.week = week; o.msgsWeek = 0 }
    return o
  }

  // May one more profile be opened? `kind` is 'send' | 'dry' | 'replies'.
  // `visitsToday` is the shared counter that scraping also spends.
  function canOpenProfile(counters, visitsToday, cfg, kind) {
    // A reply check reads the Messages page, not profiles: it spends the separate
    // conversation counter and never the profile-visit budget.
    // A dry run only searches Messages too: no profile is opened in a dry run.
    if (kind === 'replies' || kind === 'dry') {
      if ((counters.convos || 0) >= cfg.convoCapDay) return { ok: false, reason: 'convo-cap-day' }
      return { ok: true }
    }
    if (visitsToday >= cfg.visitCapDay) return { ok: false, reason: 'visit-cap-day' }
    if (visitsToday + counters.msgs >= cfg.totalCapDay) return { ok: false, reason: 'total-cap-day' }
    if (kind === 'send') {
      if (counters.msgs >= cfg.msgCapDay) return { ok: false, reason: 'msg-cap-day' }
      if (counters.msgsWeek >= cfg.msgCapWeek) return { ok: false, reason: 'msg-cap-week' }
    }
    return { ok: true }
  }

  const REASON_TEXT = {
    'visit-cap-day': 'Daily LinkedIn visit cap reached (shared with scraping).',
    'total-cap-day': 'Daily total of visits plus messages reached.',
    'convo-cap-day': 'Daily cap on conversations opened in Messages reached.',
    'msg-cap-day': 'Daily message cap reached.',
    'msg-cap-week': 'Weekly message cap reached.',
    'auth-wall': 'LinkedIn showed a login or security check. Stopped.',
    'unusual-activity': 'LinkedIn showed an unusual-activity or verification notice. Stopped. Pause 48-72 hours, then restart at half volume.',
    'stopped-by-user': 'Stopped by you.',
    'too-many-errors': 'Three failures in a row. Stopped to be safe.',
    'outside-hours': "Outside 9-18 on a weekday in the account's time zone: paused until the next working hour.",
    'week-mode': 'This account is in a Linked Helper week: Metro sends no LinkedIn message from it.'
  }

  // ── Input checks (defence in depth: DevScout validates too) ────────────────
  const LI_PROFILE = /^https:\/\/(www\.)?linkedin\.com\/in\/[^/?#\s]+\/?([?#].*)?$/i

  function profileKey(url) {
    const m = String(url || '').match(/linkedin\.com\/in\/([^/?#\s]+)/i)
    return m ? decodeURIComponent(m[1]).toLowerCase() : ''
  }

  const MERGE_LEFTOVER = /<field_|\{\{|\}\}|\[\[|<First Name>|\bTODO\b|\bTBC\b|\bXXX\b/i

  // Returns { items, rejected } where items are safe to process, deduplicated
  // by profile id, and rejected carry the reason. Never throws.
  function validateItems(rawItems, mode) {
    const items = [], rejected = [], seen = new Set()
    const max = mode === 'replies' ? HARD_MAX.replyBatch : HARD_MAX.sendBatch
    for (const it of Array.isArray(rawItems) ? rawItems : []) {
      const id = String(it?.id ?? '')
      const isReply = mode === 'replies'
      const key = (isReply && !LI_PROFILE.test(String(it?.url || '')))
        ? 'n:' + String(it?.name || '').toLowerCase().replace(/\s+/g, ' ').trim() + '|' + String(it?.company || '').toLowerCase().trim()
        : profileKey(it?.url)
      const bad = reason => rejected.push({ id, url: it?.url || '', reason })
      if (!id) { bad('missing-id'); continue }
      // Reply checks search the Messages page by name and never open a profile, so no URL is needed there.
      if (!isReply && !LI_PROFILE.test(String(it?.url || ''))) { bad('not-a-profile-url'); continue }
      if (seen.has(key)) { bad('duplicate-profile'); continue }
      if (isReply) {
        const w = String(it?.name || '').trim().split(/\s+/).filter(x => x.length > 1).map(x => x.toLowerCase())
        if (w.length < 2 || new Set(w).size < 2) { bad('name-incomplete'); continue }
      }
      if (mode === 'send') {
        const text = String(it?.text || '').trim()
        if (!text) { bad('empty-message'); continue }
        if (text.length > 1900) { bad('message-too-long'); continue }
        if (MERGE_LEFTOVER.test(text)) { bad('unfilled-placeholder'); continue }
      }
      if (items.length >= max) { bad('over-batch-limit'); continue }
      seen.add(key)
      items.push({
        id, url: String(it.url || '').trim(), name: String(it.name || '').trim(),
        company: String(it.company || '').trim(),
        text: mode === 'send' ? String(it.text).trim() : '',
        account: String(it.account || '').trim(),
        approvedThread: it.approvedThread === true,
        status: 'PENDING', detail: '',
      })
    }
    return { items, rejected }
  }

  // ── Company matching ───────────────────────────────────────────────────────
  const SUFFIX = /\b(gmbh|ltd|limited|inc|incorporated|llc|corp|corporation|co|company|bv|b\.v|srl|s\.r\.l|spa|s\.p\.a|ag|sa|sas|oy|ab|as|a\/s|plc|group|holding|holdings|technologies|technology|international|europe|usa|japan|global)\b\.?/g
  const normCompany = s => String(s || '').toLowerCase()
    .normalize('NFKD').replace(/[̀-ͯ]/g, '')
    .replace(/\([^)]*\)/g, ' ').replace(SUFFIX, ' ')
    .replace(/[^a-z0-9]+/g, ' ').trim()

  function companyMatches(expected, found) {
    const a = normCompany(expected), b = normCompany(found)
    if (!a || !b) return null            // cannot tell
    if (a === b || a.includes(b) || b.includes(a)) return true
    const A = new Set(a.split(' ')), B = b.split(' ')
    return B.some(w => w.length > 3 && A.has(w))
  }

  // ── Decisions ──────────────────────────────────────────────────────────────
  // thread: { messages: [{ from: 'me'|'them', text, time }], readable: bool }
  // profile: { currentCompany, headline, hasMessageButton }
  //
  // The one rule that must never bend: ANY earlier message in either direction
  // means we do not send. The user reads the thread first.
  // Campaign types (Task 47). 'new' is the default and the safe one; a missing or
  // unknown type is 'new'. Sending into an earlier conversation needs BOTH a type
  // that allows it ('existing' | 'mixed') AND approvedThread === true on the row.
  const CAMPAIGN_TYPES = ['new', 'existing', 'mixed']
  function campaignType(t) { return CAMPAIGN_TYPES.includes(t) ? t : 'new' }
  // Task 50 item 29: one plain sentence for an earlier conversation: how many messages, who wrote last, when.
  function threadSummary(messages) {
    const last = messages[messages.length - 1] || {}
    return `Earlier conversation found (${messages.length} message${messages.length === 1 ? '' : 's'}, last from ${last.from === 'me' ? 'you' : 'them'}${last.time ? ', ' + last.time : ''})`
  }
  const STALE_THEM_DAYS = 30
  // "JAN 3, 2025 1:12 AM", "Jan 3", "3 Jan 2025", "1/3/25", "03.01.2025", "2y", "8mo", "3 years ago", "Yesterday", "Monday", "3:28 AM" -> ms, or 0.
  // P11 Part B (DevScout item 38, 14 Dec 2026): numeric, day-first and relative dates. An ambiguous numeric date takes the LATER reading
  // (an older date is what lets a send through); a date in the future is not plausible.
  const MONTHS = ['jan','feb','mar','apr','may','jun','jul','aug','sep','oct','nov','dec']
  const DAY = 86400000
  function numericDate(s, nowMs) {
    const m = s.match(/\b(\d{1,2})([\/.\-])(\d{1,2})\2(\d{2}|\d{4})\b/)
    if (!m) return 0
    const y = m[4].length === 2 ? 2000 + +m[4] : +m[4]
    const a = +m[1], b = +m[3]
    const reads = []
    const add = (mo, d) => { if (mo >= 1 && mo <= 12 && d >= 1 && d <= 31) { const t = Date.UTC(y, mo - 1, d); if (t <= nowMs + DAY && new Date(t).getUTCDate() === d) reads.push(t) } }
    add(a, b)   // month first (US)
    add(b, a)   // day first (most of Europe)
    return reads.length ? Math.max(...reads) : 0
  }
  function relativeDate(s, nowMs) {
    const m = s.match(/\b(\d{1,3})\s*(y|yr|yrs|year|years|mo|mos|month|months|w|wk|wks|week|weeks|d|day|days|h|hr|hrs|hour|hours|m|min|mins|minute|minutes)\b(?:\s+ago)?/)
    if (!m) return 0
    const n = +m[1], u = m[2]
    const ms = /^(y|yr|yrs|year|years)$/.test(u) ? n * 365 * DAY : /^(mo|mos|month|months)$/.test(u) ? n * 30 * DAY : /^(w|wk|wks|week|weeks)$/.test(u) ? n * 7 * DAY
      : /^(d|day|days)$/.test(u) ? n * DAY : /^(h|hr|hrs|hour|hours)$/.test(u) ? n * 3600000 : n * 60000
    return nowMs - ms
  }
  function threadDate(t, nowMs = Date.now()) {
    const s = String(t || '').toLowerCase()
    const m = s.match(/\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(\d{1,2})(?!\d)(?:,?\s+(\d{4}))?/) || (() => {
      const x = s.match(/\b(\d{1,2})\.?\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?(?:,?\s+(\d{4}))?/)   // "3 Jan 2025" (day first)
      return x ? [x[0], x[2], x[1], x[3]] : null
    })()
    if (m) {
      const now = new Date(nowMs), y = m[3] ? +m[3] : now.getFullYear()
      let d = Date.UTC(y, MONTHS.indexOf(m[1]), +m[2])
      if (!m[3] && d > nowMs + DAY) d = Date.UTC(y - 1, MONTHS.indexOf(m[1]), +m[2])   // "Dec 30" seen in January = last year
      return d
    }
    const n = numericDate(s, nowMs); if (n) return n
    if (/\b(today|now|just now)\b/.test(s)) return nowMs
    if (/yesterday/.test(s)) return nowMs - DAY
    if (/\b(mon|tue|wed|thu|fri|sat|sun)[a-z]*\b/.test(s)) return nowMs - 6 * DAY   // this week: at most 6 days ago
    const r = relativeDate(s, nowMs); if (r) return r
    if (/\b\d{1,2}:\d{2}\b/.test(s)) return nowMs   // a bare time = today
    return 0
  }
  // P11 Part B (DevScout item 38f): "Bret Jordan, MS, CISSP", "Dr. Anna Smith, PhD", "José Pérez (he/him)" are one person. Credentials after a
  // comma, parenthesised parts, emojis, pronoun tags, titles and accents are dropped before names are compared; a comma followed by
  // something that is not a credential (another person) is kept, so a group chat still reads as a group.
  const CREDENTIALS = new Set(['ms', 'msc', 'm sc', 'ma', 'mba', 'mbe', 'phd', 'ph d', 'pmp', 'cissp', 'cpa', 'pe', 'p eng', 'peng', 'dr', 'jr', 'sr', 'ii', 'iii', 'iv', 'md', 'bsc', 'bs', 'ba', 'beng', 'meng', 'cfa', 'csm', 'cspo', 'pmi acp', 'itil', 'ccna', 'ccnp', 'mcp', 'msee', 'bsee', 'mfa', 'llm', 'jd', 'esq', 'cism', 'cisa', 'ceh', 'oscp', 'six sigma', 'lssbb', 'facs', 'rn', 'frsa', 'mbcs', 'ceng', 'fiet', 'miet'])
  const foldName = s => String(s || '').normalize('NFKD').replace(/[\u0300-\u036f]/g, '')
  const credKey = w => foldName(w).toLowerCase().replace(/[^a-z0-9 ]+/g, ' ').replace(/\s+/g, ' ').trim()
  // DevScout item 55d: the second Messages search spells the name in plain letters ("Pražma" -> "Prazma", ł ø đ ß æ œ ı spelled out)
  const PLAIN = { 'ł': 'l', 'Ł': 'L', 'ø': 'o', 'Ø': 'O', 'đ': 'd', 'Đ': 'D', 'ß': 'ss', 'æ': 'ae', 'Æ': 'AE', 'œ': 'oe', 'Œ': 'OE', 'ı': 'i' }
  const asciiName = name => foldName(name).replace(/[łŁøØđĐßæÆœŒı]/g, c => PLAIN[c])
  function cleanPersonName(name) {
    let s = foldName(name).replace(/\([^)]*\)|\[[^\]]*\]/g, ' ')
    s = s.replace(/[\u{1F000}-\u{1FAFF}\u{2600}-\u{27BF}\u{FE0F}\u{200D}]/gu, ' ')
    s = s.replace(/\b(he|she|they)\s*\/\s*(him|her|them|his|hers|theirs)\b/gi, ' ')
    const parts = s.split(',')
    if (parts.length > 1 && parts.slice(1).every(p => { const k = credKey(p); return !k || CREDENTIALS.has(k) || k.split(' ').every(w => CREDENTIALS.has(w)) })) s = parts[0]
    s = s.replace(/^\s*(dr|prof|mr|mrs|ms|mx|ing|eng)\.?\s+/i, ' ')
    const words = s.split(/\s+/).filter(Boolean)
    while (words.length > 2 && CREDENTIALS.has(credKey(words[words.length - 1]))) words.pop()   // "Anna Smith PhD" (no comma)
    return words.join(' ').replace(/\s+/g, ' ').trim()
  }
  // same first and last name after cleaning (case and accents ignored)
  function samePerson(a, b) {
    const x = credKey(cleanPersonName(a)).split(' ').filter(Boolean), y = credKey(cleanPersonName(b)).split(' ').filter(Boolean)
    if (!x.length || !y.length) return false
    return x[0] === y[0] && x[x.length - 1] === y[y.length - 1]
  }
  // DevScout item 38c: their last message older than 30 days = an old chat, sent as usual; the line says so.
  function oldChatNote(messages, nowMs = Date.now()) {
    const last = messages[messages.length - 1]
    if (!last || last.from !== 'them') return ''
    const at = threadDate(last.time, nowMs)
    if (!at || nowMs - at <= STALE_THEM_DAYS * DAY) return ''
    const months = Math.max(1, Math.round((nowMs - at) / (30 * DAY)))
    return `Their last message was on ${new Date(at).toISOString().slice(0, 10)} (${months} month${months === 1 ? '' : 's'} ago): an old chat, sent as usual.`
  }
  function threadGate(type, approved, messages, nowMs = Date.now(), opts = {}) {
    // P11 (18 Dec 2026), DevScout 9c2d85f: a chat that holds ONLY our own earlier steps (L1 before L2 ...) is not "an earlier
    // conversation": it never holds the next step. `opts.ours` = the texts of the steps Metro already sent to this person.
    if (opts && opts.ours && onlyOurSteps(messages, opts.ours)) return null
    // P11 Part A 3: DevScout item 50 (their answer after our steps = REPLIED), widened for Metro (`opts.metro`): ANY message from them,
    // in a chat Metro started or not (they wrote first after connecting: Michael, 18 Dec), is a reply. Nothing is sent; the backend
    // stores it as a reply (every channel of the company stops, a CRM card).
    if (opts && opts.metro) {
      const rep = theyWrote(messages, opts.ours)
      if (rep) return { status: 'REPLIED', replied: true, wroteFirst: rep.first, detail: rep.first ? `They wrote first (${rep.when || 'date not read'}), in a chat Metro did not start: a reply. Nothing was sent; answer by hand.` : `They answered after our step${rep.steps === 1 ? '' : 's'} (${rep.when || 'date not read'}): the chain stops for this person. Answer by hand.`, reply: rep.text, replyTime: rep.when }
    }
    const last = messages[messages.length - 1]
    const who = last.from === 'me' ? 'you' : 'them'
    if (type === 'new' || !approved) {
      return { status: 'HOLD_THREAD', needsDecision: type === 'mixed', detail: `Earlier messages exist (${messages.length}, last from ${who}). Read the thread before sending.${type === 'mixed' ? ' Not approved yet: choose Send or Skip for this person in the Mixed review.' : ''}` }
    }
    // "They wrote last" means they are waiting for us only when it is recent. A closing "See you then" from a year ago is an old, finished
    // conversation (live 1 Dec 2026, George Yin: last message JAN 3, 2025). Older than STALE_THEM_DAYS by the thread's own date = send.
    // A date that cannot be read keeps the hold (safe side).
    if (last.from === 'them') {
      const at = threadDate(last.time, nowMs)
      if (at && nowMs - at > STALE_THEM_DAYS * 86400000) return null
      if (!at) return { status: 'HOLD_THREAD', waitingForUs: true, undated: true, detail: 'Their message is the newest in the thread and its date could not be read. Open the chat: answer by hand, or send the step if it is an old chat.' }
      return { status: 'HOLD_THREAD', waitingForUs: true, detail: 'They are waiting for your answer (their message is the newest in the thread, ' + new Date(at).toISOString().slice(0, 10) + '). Answer by hand.' }
    }
    return null
  }

  // Hard account check (Task 47): the row's account (first name) must equal the
  // first name of the signed-in account. No row account or no known signed-in
  // account = not a match, so nothing is sent.
  function accountMatches(signedInName, rowAccount) {
    const first = s => String(s || '').trim().split(/\s+/)[0].toLowerCase()
    return !!first(signedInName) && !!first(rowAccount) && first(signedInName) === first(rowAccount)
  }

  function decideSend(profile, thread, expectedCompany, opts) {
    const type = campaignType(opts && opts.type), approved = !!(opts && opts.approvedThread === true)
    if (profile && profile.topCardFound === false) return { status: 'REVIEW', technical: true, detail: 'Could not find the profile header, so nothing was sent. LinkedIn may have changed its page.' }
    if (!profile || !profile.hasMessageButton) return { status: 'NO_MESSAGE_BUTTON', detail: 'No Message button on the profile (not a 1st-degree connection, or LinkedIn changed the page).' }
    if (profile.degree && profile.degree !== '1st') return { status: 'NOT_CONNECTED', detail: `Profile shows ${profile.degree} degree, not a 1st-degree connection, so nothing was sent.` }
    if (!profile.degree) return { status: 'REVIEW', technical: true, detail: 'Could not read the connection degree, so nothing was sent.' }
    if (!thread || thread.readable === false) return { status: 'REVIEW', detail: 'Could not read the conversation, so nothing was sent.' }
    if (thread.messages.length) {
      const g = threadGate(type, approved, thread.messages, Date.now(), { ours: opts && opts.ours, metro: !!(opts && opts.metro) })
      if (g) return g
    }
    if (expectedCompany) {
      // Experience is the authority: a role dated "... - Present" is a current
      // job, wherever it sits in the list. Header chip and headline are fallbacks
      // for when Experience did not load.
      const ex = profile.experience
      if (ex && ex.loaded && ex.jobs && ex.jobs.length) {
        const hit = ex.jobs.find(j => companyMatches(expectedCompany, j.company) === true || (j.alsoCompany && companyMatches(expectedCompany, j.alsoCompany) === true))
        if (hit) return { status: 'OK', detail: `Experience shows a current role at ${hit.company}${hit.title ? ' (' + hit.title + ')' : ''}${hit.start ? ' since ' + hit.start : ''}.` }
        // A current role whose company name could not be read says nothing about leaving.
        // Look at the header and headline; if they do not settle it, a person decides.
        const unnamed = ex.jobs.filter(j => !String(j.company || '').trim())
        if (unnamed.length) {
          const hay2 = [profile.currentCompany, profile.headline].filter(Boolean)
          if (hay2.some(h => companyMatches(expectedCompany, h) === true)) return { status: 'OK', detail: `Experience shows a current role (${unnamed[0].title || 'title unknown'}) whose company could not be read; the header matches ${expectedCompany}.` }
          return { status: 'REVIEW', detail: `Experience shows a current role (${unnamed[0].title || 'title unknown'}${unnamed[0].start ? ' since ' + unnamed[0].start : ''}) but its company could not be read, and the header does not name "${expectedCompany}". Check by hand.` }
        }
        // The header's current-company chip and the headline are LinkedIn's own "works at". When either names the
        // expected company, the person has not left: the Experience reader can misread a grouped entry (30 Nov 2026:
        // the role title "VP - Head of Product" read as the company for an Aeva contact).
        const hay3 = [profile.currentCompany, profile.headline].filter(Boolean)
        if (hay3.some(h => companyMatches(expectedCompany, h) === true)) return { status: 'REVIEW', detail: `The header names ${expectedCompany}, but Experience shows current role(s) at ${ex.jobs.map(j => j.company + (j.start ? ' since ' + j.start : '')).join('; ')}. Check the profile by hand; nothing was sent.` }
        const list = ex.jobs.map(j => j.company + (j.start ? ' since ' + j.start : '')).join('; ')
        return { status: 'LEFT_COMPANY', detail: `Experience shows current role(s) at ${list}, not "${expectedCompany}".` }
      }
      const hay = [profile.currentCompany, profile.headline].filter(Boolean)
      if (!hay.length) return { status: 'REVIEW', detail: 'Could not read the current employer, so nothing was sent.' }
      const results = hay.map(h => companyMatches(expectedCompany, h))
      if (results.some(r => r === true)) return { status: 'OK', detail: `Employer matches ${expectedCompany}.` }
      // LinkedIn's new profile page has no Experience section and shows the
      // employer only as a chip in the header, which people can switch off.
      // No chip means "not shown", not "left": hold for a human, do not call it left.
      if (ex && ex.loaded) return { status: 'REVIEW', detail: `Experience lists no current role, and the profile does not mention "${expectedCompany}". Check by hand.` }
      if (!profile.currentCompany) return { status: 'REVIEW', detail: `Experience did not load, no current employer is shown in the header, and the headline does not mention "${expectedCompany}". Check by hand.` }
      return { status: 'LEFT_COMPANY', detail: `Profile shows "${profile.currentCompany}" as the current employer, the list says "${expectedCompany}".` }
    }
    return { status: 'OK', detail: 'No expected company given; employer not checked.' }
  }

  // Reply check. Not a send decision: it only reads.
  function classifyReply(profile, thread) {
    if (profile && profile.topCardFound === false) return { status: 'UNREADABLE', detail: 'Could not find the profile header. LinkedIn may have changed its page.' }
    if (!profile || !profile.hasMessageButton) return { status: 'NOT_CONNECTED', detail: 'No Message button, so there is no thread to read.' }
    if (profile.degree && profile.degree !== '1st') return { status: 'NOT_CONNECTED', detail: `Profile shows ${profile.degree} degree, so there is no conversation to read.` }
    if (!thread || thread.readable === false) return { status: 'UNREADABLE', detail: 'Could not read the conversation.' }
    const m = thread.messages
    if (!m.length) return { status: 'NO_THREAD', detail: 'No messages in either direction.' }
    let lastMe = -1
    m.forEach((x, i) => { if (x.from === 'me') lastMe = i })
    const theirs = m.map((x, i) => ({ ...x, i })).filter(x => x.from === 'them' && x.i > lastMe)
    const lastThem = [...m].reverse().find(x => x.from === 'them')
    if (lastMe === -1) return { status: 'THEY_WROTE', detail: 'They wrote, and you have not messaged them in this thread.', reply: lastThem?.text || '', replyTime: lastThem?.time || '' }
    if (theirs.length) {
      return { status: 'REPLIED', detail: `${theirs.length} message(s) from them after your last one.`, reply: theirs[theirs.length - 1].text || '', replyTime: theirs[theirs.length - 1].time || '' }
    }
    return { status: 'NO_REPLY', detail: lastThem ? 'They replied earlier, nothing since your last message.' : 'No reply yet.', lastFromMe: m[lastMe].text || '', lastFromMeTime: m[lastMe].time || '' }
  }

  // Reply check from the Messages page. `found` is how many conversations matched
  // the name: 0 = no conversation, >1 = ambiguous (never guessed).
  function classifyInbox(found, thread) {
    if (found === 0) return { status: 'NO_THREAD', detail: 'No conversation with this name in Messages.' }
    if (found > 1) return { status: 'AMBIGUOUS', detail: `${found} conversations match this name. Check by hand.` }
    if (!thread || thread.readable === false) return { status: 'UNREADABLE', detail: 'Could not read the conversation.' }
    return classifyReply({ hasMessageButton: true, degree: '1st', topCardFound: true }, thread)
  }

  // Does the text LinkedIn shows start with the text we typed? Spaces and line breaks
  // are ignored: a thread shows paragraphs as text with or without spaces between them.
  const squash = s => String(s || '').replace(/\s+/g, '')
  function sameStart(sent, seen, n = 50) {
    const a = squash(sent).slice(0, n)
    return a.length > 0 && squash(seen).startsWith(a)
  }
  // P11 (DevScout li-limits.js 16 Dec, items 9c2d85f and 50): is a message one of the steps we already sent? The first 40 characters,
  // spaces ignored, either one may be the shorter; a step under 10 characters never counts.
  const stepList = ours => (Array.isArray(ours) ? ours : []).map(squash).filter(s => s.length >= 10)
  const isOurStep = (m, list) => {
    if (!m || m.from !== 'me') return false
    const t = squash(m.text)
    return list.some(o => { const n = Math.min(40, o.length, t.length); return n >= 10 && t.slice(0, n) === o.slice(0, n) })
  }
  // Every message in the chat is ours AND starts like one of the steps we already sent. Empty chat, no steps or any message from them = false.
  function onlyOurSteps(messages, ours) {
    const list = stepList(ours)
    if (!list.length || !Array.isArray(messages) || !messages.length) return false
    return messages.every(m => isOurStep(m, list))
  }
  // DevScout item 50: the chat starts with one of our sent steps, every message of ours is one of those steps, and they wrote after it.
  function repliedAfterOurSteps(messages, ours) {
    const list = stepList(ours)
    if (!list.length || !Array.isArray(messages) || messages.length < 2) return null
    if (!isOurStep(messages[0], list)) return null
    if (messages.some(m => m && m.from === 'me' && !isOurStep(m, list))) return null
    const theirs = messages.filter(m => m && m.from === 'them')
    if (!theirs.length) return null
    const last = theirs[theirs.length - 1]
    return { text: String(last.text || '').slice(0, 1000), when: String(last.time || ''), steps: messages.filter(m => m && m.from === 'me').length }
  }
  // P11 Part A 3 (Metro widens item 50): ANY message from them is a reply. `first` = Metro did not start the chat (its first message is
  // not one of our steps: they wrote first, or an older chat). Their newest message is the reply. No message from them = null.
  function theyWrote(messages, ours) {
    if (!Array.isArray(messages) || !messages.length) return null
    const theirs = messages.filter(m => m && m.from === 'them')
    if (!theirs.length) return null
    const last = theirs[theirs.length - 1]
    const list = stepList(ours)
    return { text: String(last.text || '').slice(0, 1000), when: String(last.time || ''), first: !(list.length && isOurStep(messages[0], list)),
             steps: messages.filter(m => m && m.from === 'me').length }
  }

  // Mixed run, real send: a chat the dry run did not see pauses the run and asks.
  const DECISION_WAIT_MS = 30 * 60 * 1000
  function decisionInfo(messages) {
    const last = messages[messages.length - 1] || {}
    return { count: messages.length, lastFrom: last.from === 'me' ? 'you' : 'them', when: last.time || '', text: String(last.text || '').slice(0, 200) }
  }
  function decisionExpired(run, now) {
    return !!run && run.status === 'paused' && run.pauseReason === 'decision' && (run.decisionAt || 0) + DECISION_WAIT_MS <= now
  }
  // Returns the SAME object when nothing applies. send: approve and re-check from the start.
  function applyDecision(run, itemId, decision, now) {
    if (!run || run.status !== 'paused' || run.pauseReason !== 'decision') return run
    const item = run.items[run.idx]
    if (!item || item.status !== 'NEEDS_DECISION') return run
    if (decision !== 'timeout' && item.id !== itemId) return run
    if (decision === 'timeout' && !decisionExpired(run, now)) return run
    const items = run.items.slice(), cur = { ...item }
    items[run.idx] = cur
    const out = { ...run, items, status: 'running', pauseReason: '', decisionAt: 0, nextAt: 0 }
    if (decision === 'send') { cur.approvedThread = true; cur.status = 'PENDING'; cur.detail = ''; return out }
    if (decision === 'skip') { cur.status = 'SKIPPED_BY_YOU'; cur.detail = 'You chose to skip this one.' }
    else if (decision === 'timeout') { cur.status = 'SKIPPED_NO_ANSWER'; cur.detail = 'No answer within 30 minutes, so it was skipped.' }
    else return run
    cur.doneAt = now; out.idx = run.idx + 1
    return out
  }

  const api = {
    sameStart, onlyOurSteps, repliedAfterOurSteps, theyWrote, withinHours, DEFAULTS, HARD_MAX, REASON_TEXT, sanitizeConfig, dayKey, weekKey, sendGapMs, typingPlan, typingMs, TYPE_WPM, TYPE_MAX_MS, pauseGapMs, replyGapMs, rollCounters, canOpenProfile,
    DECISION_WAIT_MS, decisionInfo, decisionExpired, applyDecision, campaignType, CAMPAIGN_TYPES, threadGate, threadDate, numericDate, relativeDate, cleanPersonName, samePerson, asciiName, oldChatNote, STALE_THEM_DAYS, threadSummary, accountMatches, validateItems, profileKey, normCompany, companyMatches, decideSend, classifyReply, classifyInbox,
  }
  // eslint-disable-next-line no-undef
  if (typeof module !== 'undefined' && module.exports) module.exports = api
  root.BLLimits = api
})(typeof self !== 'undefined' ? self : globalThis)
