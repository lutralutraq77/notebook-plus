import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { CollapsibleColumn, PaneHeader } from './CollapsibleColumn'
import { FileText } from 'lucide-react'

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

describe('CollapsibleColumn', () => {
  it('collapses to a small rail button with the item count, which opens the pane', () => {
    const onToggle = vi.fn()
    render(
      <CollapsibleColumn isCollapsed onToggle={onToggle} collapsedIcon={FileText} collapsedLabel="Sources" count="3+">
        <div>pane content</div>
      </CollapsibleColumn>
    )
    expect(screen.queryByText('pane content')).toBeNull()
    const button = screen.getByRole('button', { name: 'Sources' })
    expect(button).toHaveTextContent('3+')
    fireEvent.click(button)
    expect(onToggle).toHaveBeenCalledOnce()
  })

  it('shows the pane when open', () => {
    render(
      <CollapsibleColumn isCollapsed={false} onToggle={vi.fn()} collapsedIcon={FileText} collapsedLabel="Sources">
        <div>pane content</div>
      </CollapsibleColumn>
    )
    expect(screen.getByText('pane content')).toBeInTheDocument()
  })
})

