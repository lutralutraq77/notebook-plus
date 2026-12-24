import { fireEvent, render, screen } from '@testing-library/react'
import { usePathname } from 'next/navigation'
import { describe, expect, it, vi } from 'vitest'
import { useRouteId } from '@/lib/hooks/use-route-id'
import { RemountOnNavigate } from './RemountOnNavigate'

function Page() {
  return (
    <>
      <output>{useRouteId()}</output>
      <input aria-label="draft" />
    </>
  )
}
const tree = (
  <RemountOnNavigate>
    <Page />
  </RemountOnNavigate>
)

describe('pages with an id in the address', () => {
  it('read the id from the address, and keep no draft from the previous id', () => {
    vi.mocked(usePathname).mockReturnValue('/notebooks/notebook%3Aone')
    const { rerender } = render(tree)
    expect(screen.getByRole('status').textContent).toBe('notebook:one')
    fireEvent.change(screen.getByLabelText('draft'), { target: { value: 'unsent' } })

    // The same notebook in its other spelling is not a new page.
    vi.mocked(usePathname).mockReturnValue('/notebooks/notebook:one')
    rerender(<RemountOnNavigate><Page /></RemountOnNavigate>)
    expect(screen.getByLabelText<HTMLInputElement>('draft').value).toBe('unsent')

    vi.mocked(usePathname).mockReturnValue('/notebooks/notebook%3Atwo')
    rerender(<RemountOnNavigate><Page /></RemountOnNavigate>)
    expect(screen.getByRole('status').textContent).toBe('notebook:two')
    expect(screen.getByLabelText<HTMLInputElement>('draft').value).toBe('')
  })
})
