import { describe, it, expect, vi } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { CommandPalette } from './CommandPalette'

// useTranslation is mocked globally in setup.ts (t returns the key string)

vi.mock('next/navigation', () => ({ useRouter: () => ({ push: vi.fn() }) }))
vi.mock('@/lib/hooks/use-create-dialogs', () => ({
  useCreateDialogs: () => ({ openSourceDialog: vi.fn(), openNotebookDialog: vi.fn(), openPodcastDialog: vi.fn() }),
}))
vi.mock('@/lib/hooks/use-notebooks', () => ({ useNotebooks: () => ({ data: [], isLoading: false }) }))
vi.mock('@/lib/stores/theme-store', () => ({ useTheme: () => ({ setTheme: vi.fn() }) }))
vi.mock('@/lib/api/notebooks', () => ({ notebooksApi: { recentlyViewed: vi.fn().mockResolvedValue([]) } }))

// cmdk measures its list; jsdom has no ResizeObserver or scrollIntoView.
globalThis.ResizeObserver ??= class {
  observe() {}
  unobserve() {}
  disconnect() {}
} as unknown as typeof ResizeObserver
Element.prototype.scrollIntoView ??= () => {}

function renderPalette() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <CommandPalette />
    </QueryClientProvider>
  )
}

describe('CommandPalette shortcut', () => {
  it('opens with Ctrl+D', () => {
    renderPalette()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    fireEvent.keyDown(document.body, { key: 'd', ctrlKey: true })
    expect(screen.getByRole('dialog')).toBeInTheDocument()
  })

  it('no longer opens with Ctrl+K, nor with Ctrl+D while typing in a text box', () => {
    renderPalette()
    fireEvent.keyDown(document.body, { key: 'k', ctrlKey: true })
    const input = document.createElement('textarea')
    document.body.appendChild(input)
    fireEvent.keyDown(input, { key: 'd', ctrlKey: true })
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    input.remove()
  })
})
