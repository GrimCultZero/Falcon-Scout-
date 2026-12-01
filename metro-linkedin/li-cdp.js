// li-cdp.js - sending through the Chrome debugger (Task 54, 30 Nov 2026).
// Works in a background tab, with no window focus. All commands go through an injected
// `api` shaped like chrome.debugger, so tests run against a fake. A plain Enter is NEVER
// dispatched: in LinkedIn it sends the message. Paragraph breaks are Shift+Enter only.
(function (root) {
  const SHIFT = 8
  let attached = null // only one tab at a time

  function create(api) {
    const send = (tabId, method, params) => api.sendCommand({ tabId }, method, params || {})
    const key = async (tabId, k) => {
      await send(tabId, 'Input.dispatchKeyEvent', { ...k, type: 'keyDown' })
      await send(tabId, 'Input.dispatchKeyEvent', { ...k, type: 'keyUp' })
    }
    return {
      async attach(tabId) {
        if (attached != null && attached !== tabId) throw new Error('another tab is already attached')
        await api.attach({ tabId }, '1.3'); attached = tabId
        await send(tabId, 'Emulation.setFocusEmulationEnabled', { enabled: true })
        await send(tabId, 'Page.setWebLifecycleState', { state: 'active' })
      },
      async detach(tabId) {
        if (attached !== tabId) return
        attached = null
        try { await api.detach({ tabId }) } catch (_) { /* already detached */ }
      },
      async evaluate(tabId, expression) {
        const r = await send(tabId, 'Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true })
        if (r && r.exceptionDetails) throw new Error('page error: ' + (r.exceptionDetails.text || 'exception'))
        return r && r.result ? r.result.value : undefined
      },
      async click(tabId, x, y) {
        const p = { x, y, button: 'left', clickCount: 1 }
        await send(tabId, 'Input.dispatchMouseEvent', { ...p, type: 'mouseMoved', clickCount: 0 })
        await send(tabId, 'Input.dispatchMouseEvent', { ...p, type: 'mousePressed' })
        await send(tabId, 'Input.dispatchMouseEvent', { ...p, type: 'mouseReleased' })
      },
      insertText: (tabId, text) => send(tabId, 'Input.insertText', { text }),
      newParagraph: tabId => key(tabId, { key: 'Enter', code: 'Enter', windowsVirtualKeyCode: 13, modifiers: SHIFT }),
      backspace: tabId => key(tabId, { key: 'Backspace', code: 'Backspace', windowsVirtualKeyCode: 8 }),
      async selectAllDelete(tabId) {
        await key(tabId, { key: 'a', code: 'KeyA', windowsVirtualKeyCode: 65, modifiers: 2 })
        await key(tabId, { key: 'Delete', code: 'Delete', windowsVirtualKeyCode: 46 })
      },
    }
  }

  const center = r => ({ x: Math.round(r.x + r.w / 2), y: Math.round(r.y + r.h / 2) })
  const norm = s => String(s || '').replace(/\s+/g, ' ').trim()

  // Whole send on one tab; always detaches. o = { path: 'thread'|'profile-button', name, text, wait, polls }.
  // The page side (window.__blLi.cdp*) only reads boxes; every click and key is a CDP command.
  async function sendViaCdp(cdp, tabId, o) {
    const out = { ok: false, stage: 'attach', path: o.path, seen: {} }
    // The page helpers (window.__blLi) live in the content-script (isolated) world. Runtime.evaluate runs in the
    // page's main world, where they do not exist (30 Nov 2026 live: "page error: Uncaught"). So the reads go
    // through o.call (chrome.scripting.executeScript in the isolated world); clicks and keys stay CDP.
    const ev = (fn, ...args) => (o.call ? o.call(fn, args) : cdp.evaluate(tabId, 'window.__blLi.' + fn + '(' + args.map(a => JSON.stringify(a)).join(',') + ')'))
    try {
      await cdp.attach(tabId)
      out.stage = 'open'
      const t = o.path === 'thread' ? await ev('cdpThreadTarget', o.name) : await ev('cdpMessageButton')
      out.seen = { buttons: t && t.labels, target: !!(t && t.rect) }
      if (!t || !t.rect) { out.stage = o.path === 'thread' ? 'no-thread-row' : 'no-message-button'; return out }
      const c = center(t.rect); await cdp.click(tabId, c.x, c.y)
      out.stage = 'composer'
      let st = null
      for (let i = 0; i < (o.polls || 20); i++) {
        if (o.wait) await o.wait(500)
        st = await ev('cdpComposer', o.name)
        if (st && st.composer) break
      }
      out.seen.composerFound = !!(st && st.composer)
      if (!st || !st.composer) return out
      if (st.recipientOk === false) { out.stage = 'wrong-recipient'; return out }
      out.stage = 'typing'
      const cc = center(st.composer); await cdp.click(tabId, cc.x, cc.y)
      await cdp.selectAllDelete(tabId)
      const lines = String(o.text).replace(/\r\n?/g, '\n').split('\n')
      for (let i = 0; i < lines.length; i++) {
        if (i > 0) await cdp.newParagraph(tabId)
        if (lines[i]) await cdp.insertText(tabId, lines[i])
      }
      out.stage = 'check'
      st = await ev('cdpComposer', o.name)
      const want = lines.map(norm), got = (st && st.lines) || []
      out.seen.paragraphs = got.length
      if (JSON.stringify(want) !== JSON.stringify(got)) {
        await cdp.selectAllDelete(tabId)
        out.stage = 'text-mismatch'; out.why = 'paragraphs ' + got.length + ' of ' + want.length; return out
      }
      // LinkedIn enables Send a moment after the text changes. Wait for it; if it stays disabled, nudge the
      // editor with a space + Backspace (a real key pair), then re-check the lines before clicking.
      for (let i = 0; !st.sendRect && i < 10; i++) {
        if (i === 4) { await cdp.insertText(tabId, ' '); await cdp.backspace(tabId) }
        if (o.wait) await o.wait(500)
        st = await ev('cdpComposer', o.name)
      }
      out.seen.sendState = st && st.sendState
      if (!st || JSON.stringify(want) !== JSON.stringify(st.lines || [])) { await cdp.selectAllDelete(tabId); out.stage = 'text-mismatch'; out.why = 'changed while waiting for Send'; return out }
      if (!st.sendRect) { await cdp.selectAllDelete(tabId); out.stage = 'send-button-unavailable'; out.why = 'Send button ' + (st.sendState || 'unknown'); return out }
      out.stage = 'send-click'
      const sc = center(st.sendRect); await cdp.click(tabId, sc.x, sc.y)
      out.ok = true; out.stage = 'clicked'
      return out
    } catch (e) {
      out.why = e.message; return out
    } finally {
      await cdp.detach(tabId)
    }
  }

  const STAGE_TEXT = {
    attach: 'Chrome would not let the extension attach to the tab', open: 'the message opening step failed',
    'no-thread-row': 'the conversation was not found in Messages', 'no-message-button': 'the profile shows no Message button',
    composer: 'the message box did not appear after the click', 'wrong-recipient': 'the message window was for another person',
    typing: 'typing the text failed', check: 'the check of the typed text failed',
    'text-mismatch': 'the typed text did not match line for line (box cleared, nothing sent)',
    'send-button-unavailable': 'the Send button was not available (box cleared, nothing sent)', clicked: 'Send was clicked',
  }
  const api = { create, sendViaCdp, STAGE_TEXT }
  root.BLCdp = api
  if (typeof module !== 'undefined') module.exports = api
})(typeof globalThis !== 'undefined' ? globalThis : this)
