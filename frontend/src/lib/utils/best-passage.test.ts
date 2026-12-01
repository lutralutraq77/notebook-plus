import { describe, expect, it } from 'vitest'
import { bestPassage } from './best-passage'

const note = `# Sequences and Convergence

## Sequences and basic terms
- Sequence: function from N to R
- Bounded: one $M > 0$ with $|a_n| \\le M$ for all $n$
- Increasing, decreasing, monotone

## Key theorems
- Theorem 4.5: every convergent sequence is bounded
- Monotone Convergence Theorem: bounded monotone sequences converge`

describe('bestPassage', () => {
  it('picks the item with the most search words, matching word forms', () => {
    expect(bestPassage(note, 'bounded sequence')).toBe('- Theorem 4.5: every convergent sequence is bounded')
    expect(bestPassage(note, 'monotone sequences converging')).toBe(
      '- Monotone Convergence Theorem: bounded monotone sequences converge'
    )
  })

  it('returns the passage verbatim, so it can be found in the note', () => {
    const passage = bestPassage(note, 'Bounded M')
    expect(passage).not.toBeNull()
    expect(note.includes(passage as string)).toBe(true)
  })

  it('returns null when no paragraph has the words (a match by meaning only)', () => {
    expect(bestPassage(note, 'integrals of polynomials')).toBeNull()
    expect(bestPassage(note, 'the and of')).toBeNull()
  })

  it('shortens a very long paragraph at a word boundary', () => {
    const long = `Limits ${'word '.repeat(300)}end`
    const passage = bestPassage(long, 'limits') as string
    expect(passage.length).toBeLessThanOrEqual(700)
    expect(long.startsWith(passage)).toBe(true)
  })

  it('skips HTML comments (speaker notes), which are never shown', () => {
    const slides = '# Limits\n\n<!-- A bounded sequence need not converge: say this slowly. -->\n\n- Bounded monotone sequences converge'
    expect(bestPassage(slides, 'bounded sequence')).toBe('- Bounded monotone sequences converge')
  })
})

