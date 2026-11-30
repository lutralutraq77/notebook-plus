import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { PaneHeader } from './CollapsibleColumn'

describe('PaneHeader', () => {
  it('collapses the pane when its coloured marker is clicked', () => {
    const onCollapse = vi.fn()
    render(<PaneHeader title="Notes" markerClass="bg-gold" onCollapse={onCollapse} collapseLabel="Collapse Column" />)
    fireEvent.click(screen.getByRole('button', { name: 'Collapse Column: Notes' }))
    expect(onCollapse).toHaveBeenCalledOnce()
  })

  it('shows a plain marker when the pane cannot collapse', () => {
    render(<PaneHeader title="Chat" markerClass="bg-teal" />)
    expect(screen.queryByTestId('pane-collapse')).toBeNull()
  })
})
