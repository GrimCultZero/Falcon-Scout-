// ─────────────────────────────────────────────────────────────────────────────
//  li-page-actions.js - runs inside a LinkedIn profile tab (injected with
//  chrome.scripting.executeScript, isolated world). It only defines
//  window.__blLi; li-sender.js then calls its functions one at a time through
//  executeScript({ func }) and reads the returned values.
//
//  Reading is separated from writing on purpose: readProfile / openComposer /
//  readThread / closeComposer never write anything to LinkedIn. Only
//  typeAndSend does, and the sender calls it for one verified item at a time.
//
//  What the live page looked like on 2 Nov 2026 (checked on two real profiles):
//   - Class names on the profile are obfuscated (b6ba...), and there is no <h1>:
//     the name is an <h2>. So the top card is found by structure: the heading
//     whose text is the page-title name, then the nearest ancestor that also
//     shows the degree ("· 1st"). The degree, headline and employer chips are
//     read from that block.
//   - The Message control is an <a>, not a <button>, with no aria-label. The
//     "People also viewed" cards carry "Message <Name>" aria-labels, which is why
//     the search is limited to the top card.
//   - The messaging overlay lives in an OPEN shadow root on #interop-outlet, so
//     document.querySelector cannot see it. Inside it the older msg-s-* / msg-form
//     class names are still present.
//
//  readThread reports `readable: false` rather than guessing when it finds
//  nothing it understands. A thread that cannot be read is never treated as empty.
// ─────────────────────────────────────────────────────────────────────────────
(function () {
  if (window.__blLi && window.__blLi.v === 17) return

  const sleep = ms => new Promise(r => setTimeout(r, ms))
  const txt = el => (el?.innerText || el?.textContent || '').replace(/\s+/g, ' ').trim()
  const vis = el => !!el && (el.offsetWidth > 0 || el.offsetHeight > 0 || el.getClientRects().length > 0)
  const norm = s => String(s || '').replace(/\s+/g, ' ').trim()

  async function waitFor(fn, ms = 8000, step = 250) {
    const end = Date.now() + ms
    while (Date.now() < end) {
      try { const v = fn(); if (v) return v } catch (_) { /* keep waiting */ }
      await sleep(step)
    }
    return null
  }

  // ── Safety notices ─────────────────────────────────────────────────────────
  function warning() {
    const u = location.href
    if (/linkedin\.com\/(login|checkpoint|authwall|uas\/)/i.test(u)) return 'auth-wall'
    const body = (document.body?.innerText || '').slice(0, 6000)
    if (/unusual activity|verify (that )?you('|’)re (a )?human|we('|’)ve restricted|temporarily restricted|let('|’)s do a quick security check|security verification/i.test(body)) return 'unusual-activity'
    return ''
  }

  // ── Profile ────────────────────────────────────────────────────────────────
  function titleName() {
    return norm(document.title.replace(/^\(\d+\)\s*/, '').replace(/\s*\|\s*LinkedIn.*$/i, ''))
  }

  const DEGREE = /(?:·|•|\n|^)\s*(1st|2nd|3rd\+?)(?![\w])/

  const first = () => titleName().split(' ')[0].toLowerCase()
  function ownMessageIn(el) {
    return [...el.querySelectorAll('a, button')].filter(vis).find(c => {
      const label = norm(c.getAttribute('aria-label') || '')
      return /^message$/i.test(txt(c)) && (!label || (/^message\b/i.test(label) && label.toLowerCase().includes(first())))
    }) || null
  }

  // The block that holds name, degree, headline, employer chips AND the action
  // buttons: the nearest ancestor of the name heading that shows the degree,
  // "Contact info" and (for a connection) its own Message control. The first
  // ancestors up are smaller (the name line, then headline and location).
  function topCard() {
    const name = titleName()
    if (!name) return null
    const root = document.querySelector('main') || document.body
    let heads = [...root.querySelectorAll('h1, h2')].filter(h => vis(h) && norm(txt(h)).startsWith(name))
    // LinkedIn no longer always renders the name as a heading: fall back to the
    // first element whose own text is the name, then to the "Contact info" link.
    if (!heads.length) {
      const all = [...root.querySelectorAll('p, span, div, a')].filter(e => vis(e) && e.children.length <= 2 && norm(txt(e)) === name)
      if (all.length) heads = [all[0]]
    }
    if (!heads.length) {
      const ci = [...root.querySelectorAll('a, button, span, p')].find(e => vis(e) && /^contact info$/i.test(norm(txt(e))))
      if (ci) heads = [ci]
    }
    let withContact = null, withDegree = null
    for (const h of heads) {
      let el = h
      for (let i = 0; i < 14 && el; i++) {
        el = el.parentElement
        if (!el) break
        const t = txt(el)
        if (t.length > 2500) break
        if (DEGREE.test(t) && /contact info/i.test(t)) {
          if (ownMessageIn(el)) return el
          if (!withContact) withContact = el
        }
        if (DEGREE.test(t) && !withDegree) withDegree = el
      }
    }
    return withContact || withDegree
  }

  // Leaf text blocks of the top card, in reading order.
  function leaves(card) {
    const out = []
    const w = document.createTreeWalker(card, NodeFilter.SHOW_ELEMENT)
    let n
    while ((n = w.nextNode())) {
      if (n.children.length === 0 && vis(n)) {
        const t = norm(n.textContent)
        if (t) out.push(t)
      }
    }
    return out
  }

  function cardFacts(card) {
    if (!card) return { degree: '', headline: '', employer: '' }
    const name = titleName()
    const ls = leaves(card)
    const degMatch = txt(card).match(DEGREE)
    const degree = degMatch ? degMatch[1].replace('+', '') : ''
    // Headline: first leaf that is not the name, a degree token, or a control.
    const skip = /^(·|·\s*(1st|2nd|3rd\+?)|\(?he\/him\)?|\(?she\/her\)?|contact info|message|more|connect|follow|pending|\d[\d,+]*\s*(connections?|followers?)|view in sales navigator)$/i
    const headline = ls.find(t => t !== name && !skip.test(t) && !t.startsWith(name) && t.length > 3) || ''
    // Employer chips sit between "Contact info" and the connection count.
    const ci = ls.findIndex(t => /^contact info$/i.test(t))
    const end = ls.findIndex((t, i) => i > ci && /connections?|followers?|^message$|^more$|^connect$|^follow$/i.test(t))
    const chips = ci >= 0 ? ls.slice(ci + 1, end > ci ? end : ci + 4).filter(t => !skip.test(t)) : []
    return { degree, headline, employer: chips.join(' | ') }
  }

  function messageControl(card) {
    return card ? ownMessageIn(card) : null
  }

  // The tab is opened in the background, where LinkedIn can draw the profile late
  // (or not until it is shown), so wait for the top card instead of reading once.
  // Current jobs from the Experience section (li-experience.js, injected first).
  // Scrolls the page's inner container until Experience loads, then back up.
  async function readExperience() {
    const X = window.__blExp
    if (!X) return { loaded: false, jobs: [], why: 'reader-missing' }
    const ex = await X.read(15000)
    try { const box = document.querySelector('main#workspace'); if (box) box.scrollTo({ top: 0, behavior: 'smooth' }); window.scrollTo(0, 0) } catch (_) { /* ignore */ }
    await sleep(600)
    return ex
  }

  // opts.experience === false: the caller already read the Experience page.
  async function readProfile(opts) {
    await waitFor(() => topCard(), 14000, 500)
    const w = warning()
    const experience = w || (opts && opts.experience === false) ? { loaded: false, jobs: [], skipped: true } : await readExperience()
    const card = topCard()
    const f = cardFacts(card)
    return {
      warning: w,
      url: location.href,
      name: titleName(),
      degree: f.degree,                    // '1st' | '2nd' | '3rd' | ''
      currentCompany: f.employer,
      headline: f.headline,
      hasMessageButton: !!messageControl(card),
      topCardFound: !!card,
      experience,
      diag: { title: document.title.slice(0, 60), hidden: document.hidden, ready: document.readyState, h2: document.querySelectorAll('main h2').length, main: !!document.querySelector('main') },
    }
  }

  // ── Composer / thread (inside the shadow root) ─────────────────────────────
  function outlet() {
    const host = document.querySelector('#interop-outlet')
    return host?.shadowRoot || document
  }

  function overlay(partner) {
    const root = outlet()
    const bubbles = [...root.querySelectorAll('.msg-overlay-conversation-bubble')].filter(vis)
    if (!bubbles.length) return root.querySelector('[role="textbox"]') ? root : null
    const p = norm(partner || titleName()).toLowerCase().split(' ')[0]
    return bubbles.find(b => p && txt(b).toLowerCase().includes(p)) || bubbles[0]
  }

  // A chat window that belongs to this person: its header or the "New message"
  // recipient pill shows every word of their name. Never another person's window.
  function bubbleFor(partner) {
    const want = nameTokens(partner || titleName())
    if (want.length < 2) return null
    const bubbles = [...outlet().querySelectorAll('.msg-overlay-conversation-bubble')].filter(vis)
    return bubbles.find(b => {
      const head = txt(b.querySelector('.msg-overlay-bubble-header__title, .msg-overlay-conversation-bubble-header'))
      const pill = txt(b.querySelector('.msg-connections-typeahead__added-recipients'))
      const have = nameTokens(head + ' ' + pill)
      return want.every(w => have.includes(w))
    }) || null
  }

  // LinkedIn's profile Message link now opens a blank "New message" window with
  // the person pre-filled as recipient. It does not show earlier messages, so the
  // history is checked on the Messages page instead (readInbox), not here.
  async function openComposer(partnerName) {
    const partner = partnerName || titleName()
    if (bubbleFor(partner)) return { opened: true, reused: true }
    const btn = messageControl(topCard())
    if (!btn) { const card = topCard(); return { opened: false, reason: 'no-message-button', topCard: !!card, buttons: [...(card ? card.querySelectorAll('a,button') : [])].filter(vis).map(b => norm(txt(b) || b.getAttribute('aria-label') || '')).filter(Boolean).slice(0, 12), hidden: document.hidden, focused: document.hasFocus(), path: location.pathname.slice(0, 40) } }
    btn.click()
    const ov = await waitFor(() => bubbleFor(partner), 12000, 400)
    if (!ov) {
      const bubbles = [...outlet().querySelectorAll('.msg-overlay-conversation-bubble')]
      return {
        opened: false, reason: 'composer-did-not-open',
        seen: bubbles.map(b => norm(txt(b.querySelector('.msg-overlay-bubble-header__title, .msg-overlay-conversation-bubble-header')) + ' / ' + txt(b.querySelector('.msg-connections-typeahead__added-recipients'))).slice(0, 80)),
        hidden: document.hidden, focused: document.hasFocus(), host: !!document.querySelector('#interop-outlet'), path: location.pathname.slice(0, 40),
        control: `${btn.tagName.toLowerCase()}${btn.getAttribute('href') ? ' href=' + btn.getAttribute('href').slice(0, 40) : ''} "${txt(btn).slice(0, 20)}"`,
      }
    }
    const box = await waitFor(() => { const b = bubbleFor(partner); return b && composerBox(b) }, 6000, 300)
    if (!box) return { opened: false, reason: 'no-composer' }
    await sleep(1200)
    return { opened: true, reused: false }
  }


  const composerBox = ov => (ov || outlet()).querySelector('div.msg-form__contenteditable[contenteditable="true"], [role="textbox"][contenteditable="true"], [role="textbox"]')

  function sendButton(ov) {
    const root = ov || outlet()
    return root.querySelector('button.msg-form__send-button, button.msg-form__send-btn')
      || [...root.querySelectorAll('button')].find(b => /^send$/i.test(txt(b)) && vis(b))
  }

  // Who wrote a message group? Compare the group's name with the person whose
  // profile this is: a name that matches them is "them", anything else is "me".
  // P11 Part B (DevScout item 38f): credentials, pronouns, emojis and titles are dropped first (li-limits.js cleanPersonName, injected before this file)
  const cleanName = n => (self.BLLimits && self.BLLimits.cleanPersonName ? self.BLLimits.cleanPersonName(n) : String(n || ''))
  function nameTokens(s) {
    return String(cleanName(s) || '').toLowerCase().normalize('NFKD').replace(/[̀-ͯ]/g, '')
      .replace(/[^a-z0-9 ]+/g, ' ').split(/\s+/).filter(w => w.length > 1)
  }
  function sameNamed(groupName, partner) {
    const g = nameTokens(groupName), p = nameTokens(partner)
    if (!g.length || !p.length) return null
    const hits = g.filter(w => p.includes(w)).length
    return hits >= Math.min(2, g.length, p.length)
  }

  function parseThread(ov, partnerName) {
    const list = ov?.querySelector('.msg-s-message-list-content, .msg-s-message-list')
    if (!list) return { readable: false, messages: [], why: 'no-message-list' }
    const messages = []
    let lastName = '', lastDate = ''
    const events = [...list.querySelectorAll('li.msg-s-message-list__event')]
    for (const li of events) {
      const date = txt(li.querySelector('.msg-s-message-list__time-heading'))
      if (date) lastDate = date
      const nameEl = li.querySelector('.msg-s-message-group__name')
      if (txt(nameEl)) lastName = txt(nameEl)
      const bodies = [...li.querySelectorAll('.msg-s-event-listitem__body')]
      if (!bodies.length) continue
      const time = txt(li.querySelector('.msg-s-message-group__timestamp'))
      for (const b of bodies) {
        const text = txt(b)
        if (!text) continue
        const same = sameNamed(lastName, partnerName)
        const from = same === true ? 'them' : same === false ? 'me' : 'unknown'
        messages.push({ from, text, time: [lastDate, time].filter(Boolean).join(' ') })
      }
    }
    if (messages.some(m => m.from === 'unknown')) return { readable: false, messages, why: 'sender-unclear' }
    return { readable: true, messages }
  }

  function readThread(partnerName) {
    const partner = partnerName || titleName()
    const ov = overlay(partner)
    if (!ov) return { readable: false, messages: [], why: 'no-overlay' }
    const res = parseThread(ov, partner)
    // An empty list is only trustworthy when the list container exists, the
    // history loader is hidden and the composer is present.
    if (res.readable && !res.messages.length) {
      const loader = ov.querySelector('.msg-s-message-list__loader')
      const loading = loader && !/hidden/.test(loader.className)
      if (!composerBox(ov) || loading) return { readable: false, messages: [], why: 'composer-or-history-not-ready' }
    }
    return res
  }


  // ── Messages page (reply check; no profile is opened) ──────────────────────
  // The sender opens https://www.linkedin.com/messaging/?searchTerm=<name>, which
  // makes LinkedIn run its own inbox search (live-checked 2 Nov 2026; typing into
  // the box does nothing without Enter, the URL needs neither). The results use the
  // same row markup as the inbox, or a "We didn't find anything" message.
  // readInbox then opens the one matching conversation (this marks it read) and
  // reads it. Returns { found, thread }: found 0 = no conversation with that name,
  // found >1 = ambiguous (nothing is opened). The opened thread is only trusted
  // when its header or a message group carries the partner's name.
  const FULLNAME = (a, b) => {
    const x = nameTokens(a), y = nameTokens(b)
    if (!x.length || !y.length) return false
    const hits = x.filter(w => y.includes(w)).length
    return hits >= Math.min(2, x.length, y.length) && x[0] === y[0]
  }
  // A row whose participant line lists several people is a group chat: never ours.
  const isGroupName = n => /,|\band\b|\+\d|&/.test(n)

  function inboxRows() {
    return [...document.querySelectorAll('li.msg-conversation-listitem')].map(li => ({
      li, name: txt(li.querySelector('.msg-conversation-listitem__participant-names, .msg-conversation-card__participant-names')),
    })).filter(r => r.name)
  }

  function clickRow(li) {
    const target = li.querySelector('.msg-conversation-listitem__link, a[href*="/messaging/thread"], .msg-conversation-card__content--selectable, a, [role="button"]') || li
    target.click()
  }

  function paneHeaderName() {
    return txt(document.querySelector('.msg-entity-lockup__entity-title, .msg-thread__link-to-profile, .msg-overlay-bubble-header__title'))
  }

  async function readInbox(partnerName) {
    const w = warning(); if (w) return { found: 0, thread: { readable: false, messages: [] }, warning: w }
    const partner = norm(partnerName)
    // Wait for results: rows, or the "didn't find anything" notice.
    const state = await waitFor(() => {
      if (document.querySelector('li.msg-conversation-listitem')) return 'rows'
      if (/didn.t find anything/i.test(document.body?.innerText || '')) return 'none'
      return ''
    }, 15000, 400)
    if (!state) return { found: 0, thread: { readable: false, messages: [] }, why: 'results-did-not-load' }
    await sleep(1200)
    const rows = state === 'none' ? [] : inboxRows().filter(r => !isGroupName(r.name) && FULLNAME(r.name, partner))
    if (!rows.length) return { found: 0, rowsSeen: state === 'rows' ? inboxRows().length : 0, thread: { readable: true, messages: [] } }
    if (rows.length > 1) return { found: rows.length, thread: { readable: false, messages: [] } }

    clickRow(rows[0].li)
    const ready = await waitFor(() => {
      if (!document.querySelector('.msg-s-message-list-content')) return false
      const h = paneHeaderName()
      if (h && FULLNAME(h, partner)) return true
      return [...document.querySelectorAll('.msg-s-message-group__name')].some(n => FULLNAME(txt(n), partner))
    }, 12000, 400)
    await sleep(2200)
    if (!ready) return { found: 1, thread: { readable: false, messages: [], why: 'thread-did-not-open' } }
    const header = paneHeaderName()
    const res = parseThread(document, partner)
    const groupNames = [...document.querySelectorAll('.msg-s-message-group__name')].map(txt)
    const verified = (header && FULLNAME(header, partner)) || groupNames.some(n => FULLNAME(n, partner))
    if (!verified) return { found: 1, thread: { readable: false, messages: [], why: 'thread-owner-unverified' } }
    if (res.readable && !res.messages.length) {
      const loader = document.querySelector('.msg-s-message-list__loader')
      if (loader && !/hidden/.test(loader.className)) return { found: 1, thread: { readable: false, messages: [], why: 'history-not-ready' } }
    }
    return { found: 1, thread: res }
  }

  // Task 55: read the conversation that is ALREADY open in the Messages pane (no search, no click), to confirm a send without a second Messages page.
  // Trusted only when the pane's header or a message group names the partner.
  function readOpenPane(partnerName) {
    const partner = norm(partnerName)
    if (!document.querySelector('.msg-s-message-list-content')) return { readable: false, messages: [], why: 'no-pane' }
    const header = paneHeaderName()
    const groupNames = [...document.querySelectorAll('.msg-s-message-group__name')].map(txt)
    const verified = (header && FULLNAME(header, partner)) || groupNames.some(n => FULLNAME(n, partner))
    if (!verified) return { readable: false, messages: [], why: 'thread-owner-unverified' }
    return parseThread(document, partner)
  }

  // ── Sending (the only function that writes) ────────────────────────────────
  // The "To" field of a New message window must hold exactly one person, this one.
  // Read only the recipient names: the area also holds labels ("Enter message
  // recipients", "Show suggested recipients...") and the suggestion list, which
  // repeats the name with headline and degree. Those are not recipients.
  const LABEL = /\b(recipients?|messages?|suggested|suggestions?|search|enter|remove|type a name|connections?|degree)\b|^·|^\d/i
  function recipientCheck(ov, partner) {
    const box = ov.querySelector('.msg-connections-typeahead__added-recipients')
    if (!box) return { ok: true, names: [], why: 'existing-conversation' }   // no "To" field: an open thread with one person
    const names = new Set()
    for (const el of box.querySelectorAll('*')) {
      if (el.closest('.msg-connections-typeahead__search-results, .msg-connections-typeahead__hidden-field, label, [role="listbox"]')) continue
      if ([...el.children].some(c => txt(c))) continue          // leaves only
      const t = norm(txt(el))
      if (!t || t.length > 60 || LABEL.test(t)) continue
      const words = t.split(' ')
      if (words.length < 1 || words.length > 6) continue
      names.add(t)
    }
    const list = [...names]
    if (list.length !== 1) return { ok: false, names: list.slice(0, 5), why: list.length ? 'more-than-one-recipient' : 'recipient-not-found' }
    if (!FULLNAME(list[0], partner)) return { ok: false, names: list, why: 'recipient-is-someone-else' }
    return { ok: true, names: list }
  }

  function setComposerText(box, text) {
    box.focus()
    document.execCommand('selectAll', false, null)
    document.execCommand('delete', false, null)
    // LinkedIn's box keeps one <p> per line (an empty line is <p><br></p>) and reads the
    // message from those paragraphs. A line break inside one <p> (insertLineBreak) looks
    // right on screen but is dropped on send, which glued every sentence together
    // ("Cem.Saw ... Expo.If ..."). Typing Shift+Enter by hand makes new paragraphs, and
    // insertParagraph produces exactly the same markup.
    const lines = String(text).replace(/\r\n?/g, '\n').split('\n')
    lines.forEach((line, i) => {
      if (i > 0) document.execCommand('insertParagraph', false, null)
      if (line) document.execCommand('insertText', false, line)
    })
    box.dispatchEvent(new Event('input', { bubbles: true }))
  }

  // Enter the message the way a person types it: one character at a time, with the
  // pauses the sender planned (BLLimits.typingPlan). Falls back to the one-shot paste
  // when there is no plan or the tab is hidden (Chrome slows timers in a hidden tab,
  // which would stretch the typing out for minutes). If the tab throttles anyway, the
  // rest goes in at once. Focus is checked before every keystroke: text must never
  // land anywhere but in this box. Returns { ok, mode } or { ok: false, why }.
  const inBox = box => { const a = document.activeElement; return !!a && (a === box || box.contains(a)) }
  const caretToEnd = box => {
    const sel = window.getSelection(); const r = document.createRange()
    r.selectNodeContents(box); r.collapse(false); sel.removeAllRanges(); sel.addRange(r)
  }
  const putStep = st => { if (st.k === 'p') document.execCommand('insertParagraph', false, null); else if (st.s) document.execCommand('insertText', false, st.s) }
  async function typeInto(box, text, plan) {
    if (!plan || !plan.length) { setComposerText(box, text); return { ok: true, mode: 'at once' } }
    if (document.hidden) { setComposerText(box, text); return { ok: true, mode: 'at once (tab hidden)' } }
    box.focus()
    document.execCommand('selectAll', false, null)
    document.execCommand('delete', false, null)
    const planned = plan.reduce((a, s) => a + (s.wait || 0), 0)
    const t0 = Date.now()
    let rushed = false
    for (const st of plan) {
      if (!box.isConnected) return { ok: false, why: 'box-gone' }
      if (!inBox(box)) { box.focus(); caretToEnd(box); if (!inBox(box)) return { ok: false, why: 'focus-lost' } }
      putStep(st)
      if (!rushed && Date.now() - t0 > planned * 2.2 + 5000) rushed = true
      if (!rushed && st.wait) await sleep(st.wait)
    }
    box.dispatchEvent(new Event('input', { bubbles: true }))
    return { ok: true, mode: rushed ? 'typed, then rushed (slow tab)' : 'typed', ms: Date.now() - t0 }
  }

  // The lines of the box as LinkedIn will read them: one entry per <p>.
  const composerLines = box => [...box.children].map(p => norm(p.textContent))

  async function typeAndSend(text, partnerName, plan) {
    const partner = partnerName || titleName()
    const ov = bubbleFor(partner)
    if (!ov) return { ok: false, stage: 'no-overlay' }
    // New-message window: the recipient pill must be this person and nobody else.
    const rc = recipientCheck(ov, partner)
    if (!rc.ok) return { ok: false, stage: 'wrong-recipient', recipients: rc.names, why: rc.why }
    const box = composerBox(ov)
    if (!box) return { ok: false, stage: 'no-composer' }
    const typed = await typeInto(box, text, plan)
    if (!typed.ok) { setComposerText(box, ''); return { ok: false, stage: 'typing-aborted', why: typed.why } }
    await sleep(plan && plan.length ? 700 + Math.round(Math.random() * 900) : 600)
    // The paragraphs must match the message line for line, blank lines included, or
    // nothing is sent: a collapsed message is worse than a delayed one.
    const wantLines = String(text).replace(/\r\n?/g, '\n').split('\n').map(norm)
    const gotLines = composerLines(box)
    const sameLines = box.children.length ? JSON.stringify(gotLines) === JSON.stringify(wantLines) : norm(box.innerText) === norm(text)
    if (!sameLines) {
      setComposerText(box, '')
      return { ok: false, stage: 'text-mismatch', why: `paragraphs ${gotLines.length} of ${wantLines.length}`, got: gotLines.slice(0, 4).join(' | ').slice(0, 120) }
    }
    const btn = await waitFor(() => { const b = sendButton(ov); return b && !b.disabled ? b : null }, 4000)
    if (!btn) { setComposerText(box, ''); return { ok: false, stage: 'send-button-unavailable' } }
    const before = parseThread(ov, partner).messages.length
    btn.click()
    // Confirm: our text now appears as the last message from "me".
    // Spaces and line breaks are ignored in the comparison: the thread shows paragraphs
    // as text with or without spaces between them (same rule as BLLimits.sameStart).
    const squash = s => String(s || '').replace(/\s+/g, '')
    const want = squash(text).slice(0, 50)
    const confirmed = await waitFor(() => {
      const t = parseThread(bubbleFor(partner) || overlay(partner), partner)
      const last = t.messages[t.messages.length - 1]
      return t.messages.length > before && last && last.from === 'me' && squash(last.text).startsWith(want)
    }, 12000, 500)
    if (confirmed) return { ok: true, stage: 'sent' }
    const ov2 = bubbleFor(partner) || overlay(partner)
    const t2 = parseThread(ov2, partner)
    return {
      ok: false, stage: 'unconfirmed',
      diag: {
        before, after: t2.messages.length, readable: t2.readable, why: t2.why || '', window: !!ov2,
        tail: t2.messages.slice(-2).map(m => `${m.from}: ${String(m.text || '').slice(0, 50)}`),
        composerLeft: ov2 && composerBox(ov2) ? norm(composerBox(ov2).innerText).length : -1,
        focused: document.hasFocus(), hidden: document.hidden,
      },
    }
  }

  // Is this tab really in front and does the page have focus? LinkedIn may not open
  // or send from a window that is visible but not focused.
  function focusState() { return { hidden: document.hidden, focused: document.hasFocus() } }

  // Close chat windows left open from an earlier person, so the next one starts clean.
  // A window with unsent text in it is never closed.
  function closeBubbles() {
    let n = 0
    for (const b of [...outlet().querySelectorAll('.msg-overlay-conversation-bubble')].filter(vis)) {
      const box = composerBox(b)
      if (box && norm(box.innerText)) continue
      const btn = [...b.querySelectorAll('button')].find(x => /^close your (draft )?conversation/i.test(txt(x)) || /^close your (draft )?conversation/i.test(x.getAttribute('aria-label') || ''))
      if (btn) { btn.click(); n++ }
    }
    return n
  }

  function closeComposer() {
    const ov = overlay()
    const btn = ov && [...ov.querySelectorAll('button')].find(b => /^close your (draft )?conversation/i.test(txt(b)) || /^close your (draft )?conversation/i.test(b.getAttribute('aria-label') || ''))
    if (btn) btn.click()
    return true
  }

  // Which LinkedIn account is this browser signed in to? Read from the left card
  // on the feed, which always shows the signed-in member. Read only.
  function readMe() {
    const main = document.querySelector('main')
    if (!main) return { ok: false, why: 'no-main' }
    const a = [...main.querySelectorAll('a[href*="/in/"]')].filter(vis).find(x => txt(x).length > 3)
    if (!a) return { ok: false, why: 'no-profile-card' }
    const leaf = [...a.querySelectorAll('*')].filter(e => e.children.length === 0).map(e => norm(e.textContent)).find(t => t.length > 2)
    const name = leaf || norm(txt(a)).split('  ')[0]
    const m = (a.getAttribute('href') || '').match(/\/in\/([^/?#]+)/)
    return { ok: !!name, name, slug: m ? decodeURIComponent(m[1]) : '' }
  }


  // CDP helpers (Task 54): read-only. Every click and key is sent by the extension through the debugger.
  const rectOf = el => { if (!el) return null; const r = el.getBoundingClientRect(); return r.width && r.height ? { x: r.x, y: r.y, w: r.width, h: r.height } : null }
  function cdpMessageButton() {
    const card = topCard()
    const labels = [...(card ? card.querySelectorAll('a,button') : [])].filter(vis).map(b => norm(txt(b) || b.getAttribute('aria-label') || '')).filter(Boolean).slice(0, 12)
    const btn = messageControl(card)
    if (btn && btn.scrollIntoView) btn.scrollIntoView({ block: 'center' })
    return { labels, rect: rectOf(btn) }
  }
  function cdpThreadTarget(name) {
    const key = n => nameTokens(n).join(' ')
    const want = key(name)
    const rows = inboxRows()
    const hit = rows.filter(r => key(r.name) === want)
    const labels = rows.map(r => r.name).slice(0, 8)
    if (hit.length !== 1) return { labels, rect: null }
    const li = hit[0].li
    const target = li.querySelector('.msg-conversation-listitem__link, a[href*="/messaging/thread"], .msg-conversation-card__content--selectable, a, [role="button"]') || li
    return { labels, rect: rectOf(target) }
  }
  function cdpComposer(name) {
    const inOverlay = !!bubbleFor(name)
    const ov = bubbleFor(name) || document.querySelector('.msg-convo-wrapper, .msg-thread, .scaffold-layout__detail, main')
    const box = ov && composerBox(ov)
    if (!box) return { composer: null }
    const recipientOk = inOverlay ? recipientCheck(ov, name).ok : sameNamed(paneHeaderName(), name)
    const sb = sendButton(ov)
    const sendState = !sb ? 'not-found' : (sb.disabled || sb.getAttribute('aria-disabled') === 'true') ? 'disabled' : 'enabled'
    return { composer: rectOf(box), recipientOk, lines: [...box.children].map(p => norm(p.textContent)), sendRect: sendState === 'enabled' ? rectOf(sb) : null, sendState }
  }

  window.__blLi = { v: 17, readOpenPane, cdpMessageButton, cdpThreadTarget, cdpComposer, _typeInto: typeInto, readInbox, readExperience, readMe, readProfile, openComposer, readThread, typeAndSend, closeComposer, focusState, closeBubbles, warning }
})()
