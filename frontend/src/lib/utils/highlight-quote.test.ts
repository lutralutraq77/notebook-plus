import { afterEach, describe, expect, it, vi } from 'vitest'
import { findQuoteOffsets, highlightQuote } from './highlight-quote'

describe('highlightQuote', () => {
  afterEach(() => {
    document.body.innerHTML = ''
    vi.restoreAllMocks()
  })

  it('scrolls the start of a found passage near the top of its scrolling view', () => {
    document.body.innerHTML =
      '<div id="scroller" style="overflow-y: auto"><div id="text"><p>Intro.</p><p>A long paragraph. Theorem 4.5: every convergent sequence is bounded. More text.</p></div></div>'
    const scroller = document.getElementById('scroller') as HTMLElement
    Object.defineProperty(scroller, 'scrollHeight', { configurable: true, value: 3000 })
    Object.defineProperty(scroller, 'clientHeight', { configurable: true, value: 400 })
    const scrollTo = vi.fn()
    scroller.scrollTo = scrollTo as unknown as typeof scroller.scrollTo
    scroller.getBoundingClientRect = () => ({ top: 100, height: 400 }) as DOMRect
    // Layout is faked: the passage's first line is 700px down the page.
    Range.prototype.getClientRects = () => [{ top: 700 }] as unknown as DOMRectList

    const found = highlightQuote(
      document.getElementById('text') as HTMLElement,
      'Theorem 4.5: every convergent sequence is bounded.'
    )

    expect(found).toBe(true)
    // 700 - 100 (view top) - 400 / 4 (a quarter down the view)
    expect(scrollTo).toHaveBeenCalledWith({ top: 500, behavior: 'smooth' })
  })

  it('reports a passage that is not in the text', () => {
    document.body.innerHTML = '<div id="text"><p>Nothing relevant.</p></div>'
    expect(highlightQuote(document.getElementById('text') as HTMLElement, 'Theorem 4.5')).toBe(false)
  })
})


describe('findQuoteOffsets with maths', () => {
  // What the preview shows: KaTeX symbols, with each glyph in its own text node.
  const shown =
    'Key terms. Bounded sequence : A sequence for which there is a single M > 0 with ∣ a n ∣ ≤ M for every n . The order of quantifiers matters. Monotone sequence : increasing.'

  it('matches the text around formulas and covers the formulas between', () => {
    const quote =
      '- **Bounded sequence**: A sequence for which there is a single $M > 0$ with $|a_n| \\le M$ for every $n$. The order of quantifiers matters.'
    const offsets = findQuoteOffsets(shown, quote)
    expect(offsets).not.toBeNull()
    const [start, end] = offsets as [number, number]
    expect(shown.slice(start, end)).toBe(
      'Bounded sequence : A sequence for which there is a single M > 0 with ∣ a n ∣ ≤ M for every n . The order of quantifiers matters'
    )
  })

  it('does not stitch together pieces that are far apart', () => {
    const far = `A sequence for which ${'filler '.repeat(40)}for every n.`
    expect(findQuoteOffsets(far, 'A sequence for which $x$ for every $n$.')).toBeNull()
  })
})
