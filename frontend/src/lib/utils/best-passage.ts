/**
 * The part of a note that matches a search best.
 *
 * Notes are searched as a whole (one embedding per note), so a search result
 * carries the entire note. To show and highlight what was found, pick the
 * paragraph, list item or heading section that contains the most of the
 * search's words. Returns null when no paragraph contains any of them (a match
 * by meaning only), so nothing misleading is highlighted.
 */

const STOP_WORDS = new Set([
  'the', 'and', 'for', 'are', 'with', 'that', 'this', 'from', 'into', 'what', 'when', 'how', 'why',
  'who', 'does', 'did', 'not', 'but', 'its', 'their', 'about', 'which', 'have', 'has', 'was', 'were',
  'will', 'can', 'you', 'your', 'there', 'than', 'then', 'them', 'they', 'these', 'those',
])

const MAX_LENGTH = 700

/** A rough stem, so "sequences" finds "sequence" and "bounded" finds "bound". */
function stem(word: string): string {
  return word.length > 4 ? word.replace(/(ing|ed|es|s)$/, '') : word
}

function words(text: string): string[] {
  return text.toLowerCase().match(/[\p{L}\p{N}]+/gu) ?? []
}

function searchTerms(query: string): string[] {
  return [...new Set(words(query).filter((w) => w.length >= 3 && !STOP_WORDS.has(w)).map(stem))]
}

/** Paragraphs, and inside them each list item or heading on its own. HTML
 * comments (a slide deck's speaker notes) are never shown, so they can't be
 * highlighted: they are left out. */
function blocks(text: string): string[] {
  return text
    .split(/<!--[\s\S]*?-->/)
    .flatMap((part) => part.split(/\n\s*\n/))
    .flatMap((block) => block.split(/\n(?=\s*(?:[-*+]|\d+[.)]|#{1,6})\s)/))
    .map((block) => block.trim())
    .filter(Boolean)
}

export function bestPassage(text: string, query: string): string | null {
  const terms = searchTerms(query)
  if (!terms.length) return null
  let best: { block: string; distinct: number; hits: number } | null = null
  for (const block of blocks(text)) {
    const stems = words(block).map(stem)
    let distinct = 0
    let hits = 0
    for (const term of terms) {
      const count = stems.filter((w) => w.startsWith(term)).length
      if (count) distinct++
      hits += count
    }
    if (distinct && (!best || distinct > best.distinct || (distinct === best.distinct && hits > best.hits))) {
      best = { block, distinct, hits }
    }
  }
  if (!best) return null
  if (best.block.length <= MAX_LENGTH) return best.block
  // Long paragraph: keep its start, cut at a word boundary (still found verbatim).
  const cut = best.block.slice(0, MAX_LENGTH)
  return cut.slice(0, cut.lastIndexOf(' ') > 0 ? cut.lastIndexOf(' ') : MAX_LENGTH)
}
