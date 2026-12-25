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

const order = () => screen.getAllByTestId('pane').map((pane) => pane.textContent)

describe('NotebookPage pane order', () => {
  beforeEach(() => {
    useNotebookColumnsStore.setState({ notesCollapsed: false, sourcesCollapsed: false })
  })

  it.each([
    { open: 'both', notesCollapsed: false, sourcesCollapsed: false, expected: ['notes', 'sources', 'chat'] },
    { open: 'only Sources', notesCollapsed: true, sourcesCollapsed: false, expected: ['sources', 'notes', 'chat'] },
    { open: 'only Notes', notesCollapsed: false, sourcesCollapsed: true, expected: ['notes', 'sources', 'chat'] },
    { open: 'neither', notesCollapsed: true, sourcesCollapsed: true, expected: ['notes', 'sources', 'chat'] },
  ])('open: $open', ({ notesCollapsed, sourcesCollapsed, expected }) => {
    useNotebookColumnsStore.setState({ notesCollapsed, sourcesCollapsed })
    render(<NotebookPage />)
    expect(order()).toEqual(expected)
  })

  it('moves Sources left without rebuilding it, and back when Notes reopens', () => {
    render(<NotebookPage />)
    const sources = screen.getByText('sources')

    act(() => useNotebookColumnsStore.getState().toggleNotes())
    expect(order()).toEqual(['sources', 'notes', 'chat'])
    expect(screen.getByText('sources')).toBe(sources)

    act(() => useNotebookColumnsStore.getState().toggleNotes())
    expect(order()).toEqual(['notes', 'sources', 'chat'])
  })
})
