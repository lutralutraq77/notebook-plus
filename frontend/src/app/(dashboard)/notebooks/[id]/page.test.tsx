import { act, render, screen } from '@testing-library/react'
import type { ReactNode } from 'react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { useNotebookColumnsStore } from '@/lib/stores/notebook-columns-store'
import NotebookPage from './page'

vi.mock('next/navigation', () => ({ useRouter: () => ({ push: vi.fn() }) }))
vi.mock('@/lib/hooks/use-route-id', () => ({ useRouteId: () => 'notebook:1' }))
vi.mock('@/lib/hooks/use-media-query', () => ({ useIsDesktop: () => true }))
vi.mock('@/lib/hooks/use-notebooks', () => ({
  useNotebook: () => ({ data: { id: 'notebook:1', name: 'Biology', description: '' }, isLoading: false }),
}))
vi.mock('@/lib/hooks/use-sources', () => ({ useNotebookSources: () => ({ sources: [], isLoading: false }) }))
vi.mock('@/lib/hooks/use-notes', () => ({ useNotes: () => ({ data: [], isLoading: false }) }))
vi.mock('@/components/layout/AppShell', () => ({
  AppShell: ({ children }: { children: ReactNode }) => <div>{children}</div>,
}))
vi.mock('../components/NotebookHeader', () => ({ NotebookMenu: () => null }))
vi.mock('../components/NotesColumn', () => ({ NotesColumn: () => <div data-testid="pane">notes</div> }))
vi.mock('../components/SourcesColumn', () => ({ SourcesColumn: () => <div data-testid="pane">sources</div> }))
vi.mock('../components/ChatColumn', () => ({ ChatColumn: () => <div data-testid="pane">chat</div> }))

// Left to right on screen: a pane whose wrapper is order-first comes before the rest.
const order = () => {
  const panes = screen.getAllByTestId('pane')
  const isFirst = (pane: HTMLElement) => pane.parentElement!.classList.contains('order-first')
  return [...panes.filter(isFirst), ...panes.filter((pane) => !isFirst(pane))].map((pane) => pane.textContent)
}

describe('NotebookPage pane order', () => {
  beforeEach(() => {
    useNotebookColumnsStore.setState({ notesCollapsed: false, sourcesCollapsed: false })
  })

  it.each([
    { open: 'both', notesCollapsed: false, sourcesCollapsed: false, expected: ['notes', 'sources', 'chat'] },
    { open: 'only Sources', notesCollapsed: true, sourcesCollapsed: false, expected: ['notes', 'sources', 'chat'] },
    { open: 'only Notes', notesCollapsed: false, sourcesCollapsed: true, expected: ['sources', 'notes', 'chat'] },
    { open: 'neither', notesCollapsed: true, sourcesCollapsed: true, expected: ['notes', 'sources', 'chat'] },
  ])('open: $open', ({ notesCollapsed, sourcesCollapsed, expected }) => {
    useNotebookColumnsStore.setState({ notesCollapsed, sourcesCollapsed })
    render(<NotebookPage />)
    expect(order()).toEqual(expected)
  })

  it('moves collapsed Sources left of Notes without moving elements, which would reset scroll positions', () => {
    render(<NotebookPage />)
    const elements = screen.getAllByTestId('pane')

    act(() => useNotebookColumnsStore.getState().toggleSources())
    expect(order()).toEqual(['sources', 'notes', 'chat'])
    expect(screen.getAllByTestId('pane')).toEqual(elements)

    act(() => useNotebookColumnsStore.getState().toggleSources())
    expect(order()).toEqual(['notes', 'sources', 'chat'])
    expect(screen.getAllByTestId('pane')).toEqual(elements)
  })
})
