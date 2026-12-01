/**
 * Find a quoted passage in rendered text and highlight it.
 *
 * Matching ignores case, whitespace and quote/dash styles, then punctuation,
 * the same way the backend verified the quote (open_notebook/utils/citations.py).
 * The highlight uses the CSS Custom Highlight API, so the rendered Markdown is
 * not modified; browsers without it just scroll to the passage.
 */

const CHAR_MAP: Record<string, string> = {
  '‘': "'", '’': "'", '‚': "'", '‛': "'", '′': "'",
  '“': '"', '”': '"', '„': '"', '″': '"',
  '‐': '-', '‑': '-', '‒': '-', '–': '-', '—': '-', '−': '-',
  ' ': ' ',
}

interface Position {
  node: Text
  offset: number
}

function normalize(text: string, dropPunctuation: boolean): { value: string; map: number[] } {
  let value = ''
  const map: number[] = []
  let pendingSpace = false
  for (let i = 0; i < text.length; i++) {
    const char = (CHAR_MAP[text[i]] ?? text[i]).normalize('NFKC').toLowerCase()
    for (const c of char) {
      const isSpace = /\s/.test(c)
      if (isSpace || (dropPunctuation && !/[\p{L}\p{N}]/u.test(c))) {
        pendingSpace = value.length > 0
        continue
      }
      if (pendingSpace) {
        value += ' '
        map.push(i)
        pendingSpace = false
      }
      value += c
      map.push(i)
    }
  }
  return { value, map }
}

// LaTeX maths in a quote: $…$, $$…$$, \(…\) and \[…\].
const MATH = /\$\$[\s\S]+?\$\$|\$[^$\n]+?\$|\\\([\s\S]+?\\\)|\\\[[\s\S]+?\\\]/g

/** Character offsets of `quote` in `text`, or null. */
export function findQuoteOffsets(text: string, quote: string): [number, number] | null {
  for (const loose of [false, true]) {
    const needle = normalize(quote, loose).value
    if (!needle) continue
    const hay = normalize(text, loose)
    const at = hay.value.indexOf(needle)
    if (at !== -1) return [hay.map[at], hay.map[at + needle.length - 1] + 1]
  }
  return findAroundMaths(text, quote)
}

/**
 * Typeset maths reads differently from its LaTeX ("$|a_n| \\le M$" shows as
 * ∣aₙ∣ ≤ M), so a quote with formulas is matched by the text around them:
 * every piece of ordinary text, in order, close together. The match runs from
 * the first piece to the last, taking in the formulas between them.
 */
function findAroundMaths(text: string, quote: string): [number, number] | null {
  if (!quote.match(MATH) && !quote.includes('$')) return null
  const pieces = quote
    .split(MATH)
    .map((piece) => piece.split('$')[0]) // a formula cut off at the end of a passage
    .map((piece) => normalize(piece, true).value)
    .filter((piece) => piece.length >= 3)
  if (!pieces.length) return null
  const hay = normalize(text, true)
  let from = 0
  let start = -1
  let end = -1
  for (const piece of pieces) {
    const at = hay.value.indexOf(piece, from)
    // Each piece must follow the previous one closely (only a formula between).
    if (at === -1 || (start !== -1 && at - end > 120)) return null
    if (start === -1) start = at
    end = at + piece.length
    from = end
  }
  return [hay.map[start], hay.map[end - 1] + 1]
}

function textPositions(container: Node): { text: string; positions: Position[] } {
  const walker = document.createTreeWalker(container, NodeFilter.SHOW_TEXT)
  let text = ''
  const positions: Position[] = []
  for (let node = walker.nextNode() as Text | null; node; node = walker.nextNode() as Text | null) {
    // Skip KaTeX's hidden MathML copy so maths isn't counted twice.
    if (node.parentElement?.closest('.katex-mathml')) continue
    const value = node.data
    for (let i = 0; i < value.length; i++) positions.push({ node, offset: i })
    text += value
    // Separate blocks so words from adjacent paragraphs don't run together.
    positions.push({ node, offset: value.length })
    text += ' '
  }
  return { text, positions }
}

const HIGHLIGHT_NAME = 'citation-quote'

/** Highlight `quote` inside `container` and (unless `scroll` is false) scroll
 * it into view. Returns whether it was found. */
export function highlightQuote(container: HTMLElement, quote: string, { scroll = true } = {}): boolean {
  const { text, positions } = textPositions(container)
  const offsets = findQuoteOffsets(text, quote)
  if (!offsets) return false
  const start = positions[offsets[0]]
  const end = positions[offsets[1] - 1]
  if (!start || !end) return false
  const range = document.createRange()
  range.setStart(start.node, start.offset)
  range.setEnd(end.node, Math.min(end.offset + 1, end.node.length))

  const css = (globalThis as { CSS?: { highlights?: Map<string, unknown> } }).CSS
  const HighlightCtor = (globalThis as { Highlight?: new (...ranges: Range[]) => unknown }).Highlight
  if (css?.highlights && HighlightCtor) {
    css.highlights.set(HIGHLIGHT_NAME, new HighlightCtor(range))
  }
  if (scroll) scrollToRange(container, range)
  return true
}

/** Bring the start of the passage near the top third of the scrolling view.
 * (Centring the element it starts in fails for a long paragraph: the passage
 * can start well above the centre of a PDF's one big paragraph.) */
function scrollToRange(container: HTMLElement, range: Range): void {
  // The nearest ancestor that really scrolls vertically (an element that only
  // scrolls sideways also reports overflow-y: auto).
  let scroller: HTMLElement | null = container
  while (
    scroller &&
    !(/(auto|scroll)/.test(getComputedStyle(scroller).overflowY) && scroller.scrollHeight > scroller.clientHeight)
  ) {
    scroller = scroller.parentElement
  }
  const first = typeof range.getClientRects === 'function' ? range.getClientRects()[0] : undefined
  if (!scroller || !first) {
    range.startContainer.parentElement?.scrollIntoView?.({ block: 'center', behavior: 'smooth' })
    return
  }
  const view = scroller.getBoundingClientRect()
  scroller.scrollTo?.({ top: scroller.scrollTop + first.top - view.top - view.height / 4, behavior: 'smooth' })
}

export function clearQuoteHighlight(): void {
  const css = (globalThis as { CSS?: { highlights?: Map<string, unknown> } }).CSS
  css?.highlights?.delete(HIGHLIGHT_NAME)
}
