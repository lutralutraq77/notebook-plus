import { describe, expect, it } from 'vitest'
import { ankiField, buildAnkiFile, escapeHtml, safeFileName, toMathJax } from './anki'

describe('toMathJax', () => {
  it('converts inline and display maths', () => {
    expect(toMathJax('If $a_n \\to L$ then')).toBe('If \\(a_n \\to L\\) then')
    expect(toMathJax('$$\\sum_{n=1}^\\infty 1/n^2$$')).toBe('\\[\\sum_{n=1}^\\infty 1/n^2\\]')
  })

  it('leaves prices and escaped dollars alone', () => {
    expect(toMathJax('costs $5 and $10')).toBe('costs $5 and $10')
    expect(toMathJax('a \\$ sign')).toBe('a \\$ sign')
  })
})

describe('ankiField', () => {
  it('escapes HTML and keeps one physical line', () => {
    expect(ankiField('a < b & c\nnext\tcol')).toBe('a &lt; b &amp; c<br>next col')
    expect(escapeHtml('"x"')).toBe('&quot;x&quot;')
  })
})

describe('buildAnkiFile', () => {
  const file = buildAnkiFile(
    [
      { front: 'What is $\\lim 1/n$?', back: '$0$', extra: 'By the Archimedean property.' },
      { front: 'Bounded?', back: 'One $M$ for all $n$' },
      { front: ' ', back: 'skipped' },
    ],
    'MATH201\tLecture 4'
  )
  const lines = file.trimEnd().split('\n')

  it('starts with the Anki header lines', () => {
    expect(lines.slice(0, 4)).toEqual([
      '#separator:tab',
      '#html:true',
      '#notetype:Basic',
      '#deck:MATH201 Lecture 4',
    ])
  })

  it('writes one card per line with exactly one tab', () => {
    const cards = lines.slice(4)
    expect(cards).toHaveLength(2)
    for (const card of cards) {
      expect(card.split('\t')).toHaveLength(2)
    }
    expect(cards[0]).toBe(
      'What is \\(\\lim 1/n\\)?\t\\(0\\)<br><br><small>By the Archimedean property.</small>'
    )
  })
})

describe('safeFileName', () => {
  it('removes characters file systems reject', () => {
    expect(safeFileName('Flashcards: MATH201/lecture?', 'txt')).toBe('Flashcards MATH201 lecture.txt')
  })
})
