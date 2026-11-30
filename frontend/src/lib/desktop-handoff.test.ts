import { describe, expect, it } from 'vitest'
import { handoffLink, handoffPage } from './desktop-handoff'

const BRAVE = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0 Safari/537.36'
const APP = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15 EmberOpenNotebook/1'

function req(headers: Record<string, string>, path = '/notebooks/notebook%3Aabc', enabled = true) {
  const all: Record<string, string> = { host: 'localhost:8502', 'sec-fetch-dest': 'document', 'user-agent': BRAVE, ...headers }
  return handoffLink({ enabled, header: (name) => all[name] ?? null, path })
}

describe('desktop hand-off', () => {
  it('sends a page load from a browser on this computer to the app, same page', () => {
    expect(req({})).toBe('open-notebook:///notebooks/notebook%3Aabc')
    expect(req({ host: '127.0.0.1:8502' })).toBe('open-notebook:///notebooks/notebook%3Aabc')
    // Next.js adds these itself, pointing at the request's own host and socket.
    expect(req({ 'x-forwarded-host': 'localhost:8502', 'x-forwarded-for': '::ffff:127.0.0.1' })).toBe(
      'open-notebook:///notebooks/notebook%3Aabc'
    )
  })

  it('serves the app to the desktop window, other devices, non-page requests, and when off', () => {
    expect(req({ 'user-agent': APP })).toBeNull()
    expect(req({ host: 'studio.tail1234.ts.net' })).toBeNull()
    expect(req({ 'x-forwarded-host': 'studio.tail1234.ts.net' })).toBeNull()
    expect(req({ 'x-forwarded-for': '100.101.102.103' })).toBeNull()
    expect(req({ 'tailscale-user-login': 'me@example.com' })).toBeNull()
    expect(req({ 'sec-fetch-dest': 'script' })).toBeNull()
    expect(req({}, '/notebooks', false)).toBeNull()
  })

  it('also catches a page load re-sent by the service worker', () => {
    const viaWorker = { 'sec-fetch-dest': 'empty', 'sec-fetch-mode': 'same-origin', accept: 'text/html,application/xhtml+xml' }
    expect(req(viaWorker)).toBe('open-notebook:///notebooks/notebook%3Aabc')
    // Next.js navigation data and API-style fetches are not page loads.
    expect(req({ ...viaWorker, rsc: '1' })).toBeNull()
    expect(req({ 'sec-fetch-dest': 'empty', accept: 'application/json' })).toBeNull()
    expect(req({ 'sec-fetch-dest': 'serviceworker', accept: '*/*' })).toBeNull()
  })

  it('never builds a link to another site', () => {
    expect(req({}, '//evil.example/x')).toBe('open-notebook:///notebooks')
  })

  it('escapes the link in the page', () => {
    const page = handoffPage('open-notebook:///a"<b>')
    expect(page).toContain('href="open-notebook:///a&quot;&lt;b&gt;"')
    expect(page).not.toContain('"<b>')
  })
})
