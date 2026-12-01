import { fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { SearchResults } from './SearchResults'
import { useModalManager } from '@/lib/hooks/use-modal-manager'

vi.mock('@/lib/hooks/use-modal-manager', () => ({ useModalManager: vi.fn() }))

const openModal = vi.fn()
const result = (id: string, title: string, matches?: string[]) => ({
  id, title, parent_id: '', final_score: 0.8, matches, created: '', updated: '',
})

describe('SearchResults', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(useModalManager).mockReturnValue({ openModal } as unknown as ReturnType<typeof useModalManager>)
  })

  it('opens the source at a matching passage, and items by their title', () => {
    render(
      <SearchResults
        query="limits"
        data={{
          search_type: 'vector',
          total_count: 2,
          results: [
            result('source:lecture', 'Lecture 4', ['A sequence converges when its terms settle.']),
            result('note:faq', 'FAQ', ['What does converge mean?']),
          ],
        }}
      />
    )

    fireEvent.click(screen.getByRole('button', { name: 'Lecture 4' }))
    expect(openModal).toHaveBeenLastCalledWith('source', 'lecture')

    for (const trigger of screen.getAllByRole('button', { name: /searchPage.matches/ })) fireEvent.click(trigger)
    fireEvent.click(screen.getByRole('button', { name: 'A sequence converges when its terms settle.' }))
    expect(openModal).toHaveBeenLastCalledWith('source', 'lecture', { quote: 'A sequence converges when its terms settle.' })

    // A note matching by meaning only (none of the words): plain text, not a link.
    expect(screen.queryByRole('button', { name: 'What does converge mean?' })).not.toBeInTheDocument()
    expect(screen.getByText('What does converge mean?')).toBeInTheDocument()
  })

  it("shows a note's best-matching part and opens the note at it", () => {
    const note = '# FAQ\n\nWhat is a sequence? A function from N to R.\n\nWhy are convergent sequences bounded? Take epsilon = 1.'
    render(
      <SearchResults
        query="bounded sequences"
        data={{ search_type: 'vector', total_count: 1, results: [result('note:faq', 'FAQ', [note])] }}
      />
    )
    fireEvent.click(screen.getByRole('button', { name: /searchPage.matches/ }))
    const passage = 'Why are convergent sequences bounded? Take epsilon = 1.'
    fireEvent.click(screen.getByRole('button', { name: passage }))
    expect(openModal).toHaveBeenLastCalledWith('note', 'faq', { quote: passage })
  })

  it('says when nothing matched', () => {
    render(<SearchResults query="zeta" data={{ search_type: 'text', total_count: 0, results: [] }} />)
    expect(screen.getByText('searchPage.noResultsFor')).toBeInTheDocument()
  })
})
