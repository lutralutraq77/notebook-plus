import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { NotebookList } from '@/app/(dashboard)/notebooks/components/NotebookList'
import { LoadingSpinner } from './LoadingSpinner'

describe('LoadingSpinner', () => {
  it('shows at once unless delayed', () => {
    render(<LoadingSpinner />)
    expect(screen.getByTestId('loading-spinner').closest('.appear-delayed')).toBeNull()
  })

  it('is delayed on the main screen, so a quick start shows no spinner', () => {
    render(<NotebookList isLoading emptyTitle="" emptyDescription="" />)
    expect(screen.getByTestId('loading-spinner').closest('.appear-delayed')).not.toBeNull()
  })
})
