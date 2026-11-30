import { describe, expect, it } from 'vitest'
import {
  convertReferencesToCompactMarkdown,
  convertReferencesToMarkdownLinks,
  parseReferenceHref,
} from './source-references'
import { findQuoteOffsets } from './highlight-quote'

const ANSWER =
  'N may depend on epsilon [source:abc "N is allowed to depend on epsilon" verified]. ' +
  'Bounded implies convergent [source:abc "every bounded sequence converges" unverified]. ' +
  'See the notes [note:n1 unverified] and [source:xyz].'

describe('quoted citations in compact markdown', () => {
  const out = convertReferencesToCompactMarkdown(ANSWER, 'References')

  it('numbers by source and carries quote and status in the link', () => {
    const links = [...out.matchAll(/\[(\d+)\]\((#ref-[^)]+)\)/g)].map(m => [m[1], parseReferenceHref(m[2])])
    expect(links[0]).toEqual(['1', { type: 'source', id: 'abc', quote: 'N is allowed to depend on epsilon', status: 'verified' }])
    expect(links[1]).toEqual(['1', { type: 'source', id: 'abc', quote: 'every bounded sequence converges', status: 'unverified' }])
    expect(links[2]).toEqual(['2', { type: 'note', id: 'n1', quote: undefined, status: 'unverified' }])
  })

  it('flags citations without a check result once quotes are checked', () => {
    expect(out).toMatch(/\[3\]\(#ref-source-xyz\?v=unverified\)/)
  })

  it('leaves no marker text behind', () => {
    expect(out).not.toMatch(/verified\]|QCITE|"N is allowed/)
    expect(out).toContain('References:\n[1] - [source:abc](#ref-source-abc)')
  })

  it('does not change answers without quoted citations', () => {
    const plain = convertReferencesToCompactMarkdown('A [source:abc] and B [note:n1].', 'References')
    expect(plain).toBe('A [1](#ref-source-abc) and B [2](#ref-note-n1).\n\nReferences:\n[1] - [source:abc](#ref-source-abc)\n[2] - [note:n1](#ref-note-n1)')
  })
})

describe('quoted citations in Ask links', () => {
  it('turns markers into links with quote and status', () => {
    const out = convertReferencesToMarkdownLinks('Claim [source:abc "some exact words here" verified] and [source:def].')
    expect(out).toContain('[source:abc](#ref-source-abc?q=some+exact+words+here&v=verified)')
    expect(out).toContain('[[source:def]](#ref-source-def?v=unverified)')
  })
})

describe('findQuoteOffsets', () => {
  const text = 'Definition 4.1. A sequence  converges to a limit L if for every\nepsilon > 0 there exists N.'

  it('ignores case, whitespace and quote styles', () => {
    const offsets = findQuoteOffsets(text, 'A SEQUENCE converges to a limit L')
    expect(offsets && text.slice(...offsets)).toBe('A sequence  converges to a limit L')
  })

  it('falls back to ignoring punctuation', () => {
    const offsets = findQuoteOffsets(text, 'Definition 4.1: A sequence')
    expect(offsets).not.toBeNull()
  })

  it('returns null when the passage is absent', () => {
    expect(findQuoteOffsets(text, 'every bounded sequence converges')).toBeNull()
  })
})
