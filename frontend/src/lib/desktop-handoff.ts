/**
 * Hand a browser on this computer over to the desktop app (opt-in).
 *
 * With OPEN_NOTEBOOK_DESKTOP_APP=true, opening Open Notebook in a browser on
 * the machine it runs on shows a short page that opens the same page in the
 * desktop app (an `open-notebook:` link its launcher handles) instead of the
 * app itself. The desktop window identifies itself with APP_MARKER in its user
 * agent. Visits from other devices (a phone through Tailscale or a reverse
 * proxy) are untouched.
 */

export const APP_MARKER = 'EmberOpenNotebook/'
export const SCHEME = 'open-notebook'

const LOOPBACK_HOST = /^(?:localhost|127(?:\.\d{1,3}){3}|\[::1\])(?::\d+)?$/i
const LOOPBACK_ADDRESS = /^(?:127(?:\.\d{1,3}){3}|::1|::ffff:127(?:\.\d{1,3}){3})$/i

interface HandoffRequest {
  enabled: boolean
  /** Request headers (lower-case names). */
  header: (name: string) => string | null
  /** Path and query of the page asked for, e.g. "/notebooks/x?y=1". */
  path: string
}

/**
 * A page load, not a script, data request or Next.js navigation data. A page
 * load re-sent by the installed service worker (public/sw.js) loses
 * `Sec-Fetch-Dest: document`, so an HTML Accept header counts too.
 */
function isPageLoad(header: (name: string) => string | null): boolean {
  const dest = header('sec-fetch-dest')
  if (dest === 'document' || header('sec-fetch-mode') === 'navigate') return true
  if (dest && dest !== 'empty') return false // script, style, image, serviceworker…
  if (header('rsc') || header('next-router-prefetch') || header('next-router-state-tree')) return false
  return (header('accept') ?? '').includes('text/html')
}

/** The open-notebook: link to hand the request to, or null to serve the app. */
export function handoffLink({ enabled, header, path }: HandoffRequest): string | null {
  if (!enabled) return null
  if (!isPageLoad(header)) return null
  if ((header('user-agent') ?? '').includes(APP_MARKER)) return null
  const host = header('host') ?? ''
  if (!LOOPBACK_HOST.test(host)) return null
  // Proxied visits (Tailscale serve, a reverse proxy) come from another device.
  // Next.js itself fills x-forwarded-host/-for with the request's own host and
  // socket address, so only values pointing elsewhere count.
  const forwardedHost = header('x-forwarded-host')
  if (forwardedHost && forwardedHost.toLowerCase() !== host.toLowerCase()) return null
  const forwardedFor = (header('x-forwarded-for') ?? '').split(',')[0].trim()
  if (forwardedFor && !LOOPBACK_ADDRESS.test(forwardedFor)) return null
  if (header('forwarded') || header('tailscale-user-login')) return null
  const safePath = path.startsWith('/') && !path.startsWith('//') ? path : '/notebooks'
  return `${SCHEME}://${safePath}`
}

const escapeHtml = (text: string) =>
  text.replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]!)

/** The small page a browser shows instead of the app; it opens the desktop app at once. */
export function handoffPage(link: string): string {
  const href = escapeHtml(link)
  return `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Open Notebook</title>
<style>
  :root { color-scheme: light dark; --bg: #f4f4f0; --fg: #23252a; --muted: #6b6d72; --fern: #2f6b4f; }
  @media (prefers-color-scheme: dark) { :root { --bg: #17181b; --fg: #ececea; --muted: #a0a2a6; --fern: #5fa883; } }
  body { margin: 0; min-height: 100vh; display: grid; place-items: center; background: var(--bg); color: var(--fg);
         font: 15px/1.5 system-ui, "Adwaita Sans", Cantarell, sans-serif; }
  main { max-width: 26rem; padding: 24px; text-align: center; }
  .mark { display: inline-flex; gap: 3px; margin-bottom: 18px; }
  .mark span { width: 10px; height: 10px; border-radius: 3px; }
  h1 { font-size: 20px; margin: 0 0 8px; }
  p { color: var(--muted); margin: 0 0 22px; }
  a { display: inline-block; padding: 8px 16px; border-radius: 6px; background: var(--fern); color: #fff;
      text-decoration: none; font-weight: 600; }
</style>
</head>
<body>
<main>
  <div class="mark" aria-hidden="true"><span style="background:#2f6b4f"></span><span style="background:#b8892c"></span><span style="background:#2b7a78"></span></div>
  <h1>Open Notebook opens in its own window</h1>
  <p>This page is now open in the Open Notebook app. You can close this tab.</p>
  <a href="${href}">Open in the app</a>
</main>
<script>location.href = ${JSON.stringify(link).replace(/</g, '\\u003c')};</script>
</body>
</html>`
}
