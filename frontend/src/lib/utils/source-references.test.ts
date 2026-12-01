import { describe, expect, it } from 'vitest'
import {
  citationCarriesSentence,
  convertReferencesToCompactMarkdown,
  convertReferencesToMarkdownLinks,
  parseSourceReferences,
} from './source-references'

describe('parseSourceReferences', () => {
  it('reads plain and bracketed references', () => {
    const refs = parseSourceReferences('See [source:abc] and note:xyz.')
    expect(refs.map((r) => `${r.type}:${r.id}`)).toEqual(['source:abc', 'note:xyz'])
  })

  it('skips a repeated prefix', () => {
    const refs = parseSourceReferences('As shown in [source:source:abc] and [note:note:note:xyz]')
    expect(refs.map((r) => `${r.type}:${r.id}`)).toEqual(['source:abc', 'note:xyz'])
  })

  it('keeps the insight alias', () => {
    expect(parseSourceReferences('[insight:insight:q1]')[0]).toMatchObject({ type: 'source_insight', id: 'q1' })
  })
})

describe('convertReferencesToMarkdownLinks', () => {
  it('links a repeated prefix to the real id', () => {
    const out = convertReferencesToMarkdownLinks('As shown in [source:source:abc].')
    expect(out).toContain('#ref-source-abc')
    expect(out).not.toContain('source:source')
  })
})

describe('quoted citations that carry their sentence', () => {
  const cite = (quote: string) => `[source:abc "${quote}" verified]`

  it.each([
    ['- **Uniqueness:** ', true],
    ['The lecture notes say so directly: ', true],
    ['Definition 4.1 says that $(a_n)$ converges to $L$ if ', true],
    ['the notes warn against ', true],
    ['The idea is to suppose there are two different limits and then ', true],
    ['which ends up ', true],
    ['By the Monotone Convergence Theorem, ', true],
    ['- ', true],
    ['', true],
    ['Limits respect sums and products ', false],
    ['Every convergent sequence is bounded. ', false],
  ])('%j → %s', (before, expected) => {
    expect(citationCarriesSentence(before)).toBe(expected)
  })

  it('shows the quote where the sentence needs it, and only the number elsewhere', () => {
    const text = [
      `- **Uniqueness:** ${cite('A convergent sequence has exactly one limit.')}`,
      `Limits respect sums and products ${cite('If a_n → A and b_n → B then a_n + b_n → A + B.')}.`,
    ].join('\n')
    const [first, second] = convertReferencesToCompactMarkdown(text).split('\n')
    expect(first).toMatch(/^- \*\*Uniqueness:\*\* “A convergent sequence has exactly one limit\.” \[1\]\(#ref-source-abc\?/)
    // Not repeated where the sentence already says it; markdown in a shown quote is escaped.
    expect(second).toMatch(/^Limits respect sums and products \[1\]\(#ref-source-abc\?/)
    expect(convertReferencesToCompactMarkdown(`It says: ${cite('a_n * b_n')}`)).toContain('“a\\_n \\* b\\_n” [1]')
  })

  it('does the same in Ask answers', () => {
    expect(convertReferencesToMarkdownLinks(`converges if ${cite('for every ε > 0 there is N')} |a_n - L| < ε`)).toMatch(
      /converges if “for every ε \\> 0 there is N” \[source:abc\]\(#ref-source-abc\?/
    )
  })

  it('names sources in the References list when their titles are known', () => {
    const text = `See ${cite('quote')} and [note:n1].`
    const withTitles = convertReferencesToCompactMarkdown(text, 'References', { 'source:abc': 'Lecture 4.pdf' })
    expect(withTitles).toContain('[1] - [Lecture 4.pdf](#ref-source-abc)')
    expect(withTitles).toContain('[2] - [note:n1](#ref-note-n1)')
  })
})

