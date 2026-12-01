import { fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { DropdownMenu, DropdownMenuContent, DropdownMenuTrigger } from '@/components/ui/dropdown-menu'
import { QuickAccessMenuItem } from './QuickAccessMenuItem'
import type { NotebookResponse } from '@/lib/types/api'

const mutate = vi.fn()
vi.mock('@/lib/hooks/use-notebooks', () => ({ useUpdateNotebook: () => ({ mutate }) }))

const notebook = (over: Partial<NotebookResponse> = {}): NotebookResponse => ({
  id: 'notebook:n', name: 'MATH201', description: '', archived: false, created: '', updated: '',
  source_count: 0, note_count: 0, quick_access_at: null, ...over,
})

function renderInMenu(nb: NotebookResponse) {
  render(
    <DropdownMenu open>
      <DropdownMenuTrigger>menu</DropdownMenuTrigger>
      <DropdownMenuContent>
        <QuickAccessMenuItem notebook={nb} />
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

describe('QuickAccessMenuItem', () => {
  beforeEach(() => vi.clearAllMocks())

  it('adds a notebook that is not in Quick access', () => {
    renderInMenu(notebook())
    fireEvent.click(screen.getByRole('menuitem', { name: 'notebooks.addToQuickAccess' }))
    expect(mutate).toHaveBeenCalledWith({ id: 'notebook:n', data: { quick_access: true } })
  })

  it('removes one that is', () => {
    renderInMenu(notebook({ quick_access_at: '2026-12-01T01:00:00Z' }))
    fireEvent.click(screen.getByRole('menuitem', { name: 'notebooks.removeFromQuickAccess' }))
    expect(mutate).toHaveBeenCalledWith({ id: 'notebook:n', data: { quick_access: false } })
  })

  it('is not offered for an archived notebook', () => {
    renderInMenu(notebook({ archived: true }))
    expect(screen.queryByRole('menuitem')).toBeNull()
  })
})
