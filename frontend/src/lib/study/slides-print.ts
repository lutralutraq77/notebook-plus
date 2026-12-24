/**
 * PDF export of a slide deck: the browser prints the rendered deck, one slide
 * per page, with the rest of the app hidden. Marp's CSS sets the page breaks,
 * so the PDF matches the preview and its text stays text.
 *
 * The deck is printed from the page itself, not from a frame: the Linux
 * desktop window saves the PDF without a dialog, and WebKit then always prints
 * the top page.
 */

const HOST_ID = 'slides-print'

// Page size and visibility only work from the document, not from a shadow root.
const PAGE_CSS = `
@media screen { #${HOST_ID} { display: none } }
@media print {
  @page { size: 1280px 720px; margin: 0 }
  html, body { margin: 0 !important; padding: 0 !important; height: auto !important; overflow: visible !important; position: static !important }
  body > *:not(#${HOST_ID}) { display: none !important }
  #${HOST_ID} { display: block !important }
}`

let clear: (() => void) | null = null

/**
 * Print the deck. Browsers suggest the page title as the PDF's file name, so
 * it is the deck's title until printing is done.
 */
export async function printSlides(html: string, css: string, title: string): Promise<void> {
  clear?.()
  const pageTitle = document.title
  const host = document.createElement('div')
  host.id = HOST_ID
  host.setAttribute('aria-hidden', 'true')
  // A shadow root keeps the app's styles and the deck's apart, as in the preview.
  host.attachShadow({ mode: 'open' }).innerHTML = `<style>${css}</style>${html}`
  const style = document.createElement('style')
  style.textContent = PAGE_CSS
  document.head.appendChild(style)
  document.body.appendChild(host)
  document.title = title
  const remove = () => {
    host.remove()
    style.remove()
    clear = null
  }
  clear = remove
  try {
    await document.fonts?.ready
    // The desktop window learns about the new title a moment later.
    await new Promise(resolve => setTimeout(resolve, 150))
    await new Promise<void>(resolve => {
      window.addEventListener('afterprint', () => resolve(), { once: true })
      window.print()
    })
  } catch (e) {
    remove()
    throw e
  } finally {
    document.title = pageTitle
  }
  // The desktop window still draws the pages after it reports the end.
  const isDesktop = navigator.userAgent.includes('EmberOpenNotebook')
  setTimeout(() => clear === remove && remove(), isDesktop ? 60_000 : 1000)
}
