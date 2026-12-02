// Desktop notifications (copied from DevScout src/utils/desktopNotify.js): a Windows pop-up through the browser's Notification
// API while Metro is open in a background tab. Needs one click on "Turn on desktop alerts" the first time (the browser asks);
// after that it works on its own while the tab is open. Never throws, never blocks.
export const notifySupported = () => typeof Notification !== 'undefined'
export const notifyPermission = () => (notifySupported() ? Notification.permission : 'unsupported')

export async function enableDesktopAlerts() {
  if (!notifySupported()) return 'unsupported'
  try { return await Notification.requestPermission() } catch { return Notification.permission }
}

// onlyWhenAway (default true): no pop-up while you are looking at the Metro tab (the CRM dot says it there).
export function desktopNotify(title, body = '', { tag = '', onlyWhenAway = true } = {}) {
  try {
    if (!notifySupported() || Notification.permission !== 'granted') return false
    if (onlyWhenAway && typeof document !== 'undefined' && document.hasFocus() && !document.hidden) return false
    const n = new Notification(title, { body: String(body).slice(0, 240), tag: tag || undefined })
    n.onclick = () => { try { window.focus(); n.close() } catch { /* ignore */ } }
    return true
  } catch { return false }
}
