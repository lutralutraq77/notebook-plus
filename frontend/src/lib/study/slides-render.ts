/** Renders a Marp deck to HTML and CSS, for the preview and for printing. */

export interface RenderedDeck {
  html: string
  css: string
  notes: string[]
}

/**
 * For print, slides are plain sections instead of scaled SVGs: WebKit, which
 * the Linux desktop window uses, doesn't break pages between those.
 */
export async function renderDeck(markdown: string, theme: string, { forPrint = false } = {}): Promise<RenderedDeck> {
  const { Marp } = await import('@marp-team/marp-core')
  // html: false escapes any raw HTML in the (model-written) deck.
  const marp = new Marp({ html: false, math: 'mathjax', script: false, inlineSVG: !forPrint })
  marp.themeSet.add(theme)
  const { html, css, comments } = marp.render(markdown)
  return { html, css, notes: comments.map(c => c.join('\n\n')) }
}
