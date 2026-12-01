import { fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { useSearchParams } from 'next/navigation'
import SearchPage from './page'
import { useSearch } from '@/lib/hooks/use-search'
import { useModalManager } from '@/lib/hooks/use-modal-manager'
import { useModelDefaults } from '@/lib/hooks/use-models'
import { useAsk } from '@/lib/hooks/use-ask'

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn() }),
  usePathname: () => '/search',
  useSearchParams: vi.fn(),
}))

vi.mock('@/components/layout/AppShell', () => ({
  AppShell: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
}))

vi.mock('@/components/search/NotebookScopeSelector', () => ({
  NotebookScopeSelector: () => null,
}))

vi.mock('@/components/search/StreamingResponse', () => ({
  StreamingResponse: () => null,
}))

// Stands in for the dialog: exposes its initial values and a button that saves custom models
vi.mock('@/components/search/AdvancedModelsDialog', () => ({
  AdvancedModelsDialog: ({
    defaultModels,
    onSave,
  }: {
    defaultModels: { strategy: string; answer: string; finalAnswer: string }
    onSave: (models: { strategy: string; answer: string; finalAnswer: string }) => void
  }) => (
    <div>
      <span data-testid="advanced-defaults">{JSON.stringify(defaultModels)}</span>
      <button
        onClick={() => onSave({ strategy: 'model:custom-s', answer: 'model:custom-a', finalAnswer: 'model:custom-f' })}
      >
        save custom models
      </button>
    </div>
  ),
}))

vi.mock('@/components/search/SaveToNotebooksDialog', () => ({
  SaveToNotebooksDialog: () => null,
}))

vi.mock('@/lib/hooks/use-search', () => ({
  useSearch: vi.fn(),
}))

vi.mock('@/lib/hooks/use-ask', () => ({
  useAsk: vi.fn(),
}))

vi.mock('@/lib/hooks/use-models', () => ({
  useModelDefaults: vi.fn(),
  useModels: () => ({
    data: [
      { id: 'model:chat', name: 'chat-model' },
      { id: 'model:tools', name: 'tools-model' },
    ],
    isLoading: false,
  }),
}))

vi.mock('@/lib/hooks/use-modal-manager', () => ({
  useModalManager: vi.fn(),
}))

const mockUseSearch = vi.mocked(useSearch)
const mockUseModalManager = vi.mocked(useModalManager)
const mockUseModelDefaults = vi.mocked(useModelDefaults)
const mockUseSearchParams = vi.mocked(useSearchParams)
const mockUseAsk = vi.mocked(useAsk)
const openModal = vi.fn()
const sendAsk = vi.fn()
const reset = vi.fn()
const mutate = vi.fn()

function mockModelDefaults(defaults: {
  default_chat_model: string
  default_tools_model?: string | null
  default_embedding_model?: string | null
}) {
  mockUseModelDefaults.mockReturnValue({
    data: { default_embedding_model: 'model:embedding', ...defaults },
    isLoading: false,
  } as unknown as ReturnType<typeof useModelDefaults>)
}

function mockAnswer(finalAnswer: string | null) {
  mockUseAsk.mockReturnValue({
    sendAsk,
    isStreaming: false,
    strategy: null,
    answers: [],
    finalAnswer,
    error: null,
    reset,
  })
}

function typeQuery(value = 'What is new?') {
  const box = screen.getByRole('textbox', { name: 'common.accessibility.searchKB' })
  fireEvent.change(box, { target: { value } })
  return box
}

function askQuestion() {
  typeQuery()
  fireEvent.click(screen.getByRole('button', { name: 'searchPage.ask' }))
}

function openOptions() {
  fireEvent.click(screen.getByRole('button', { name: 'searchPage.options' }))
}

describe('SearchPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockUseSearchParams.mockReturnValue(
      new URLSearchParams('mode=search') as ReturnType<typeof useSearchParams>,
    )
    mockUseModelDefaults.mockReturnValue({
      data: undefined,
      isLoading: false,
    } as ReturnType<typeof useModelDefaults>)
    mockAnswer(null)
    mockUseSearch.mockReturnValue({
      data: {
        results: [{
          id: 'source_insight:matched-insight',
          parent_id: 'source:parent-source',
          title: 'Matched insight',
          final_score: 0.9,
          created: '2026-01-01T00:00:00Z',
          updated: '2026-01-01T00:00:00Z',
        }],
        total_count: 1,
        search_type: 'text',
      },
      isPending: false,
      mutate,
    } as unknown as ReturnType<typeof useSearch>)
    mockUseModalManager.mockReturnValue({ openModal } as unknown as ReturnType<typeof useModalManager>)
  })

  it('opens the record that matched instead of its parent source', () => {
    render(<SearchPage />)

    fireEvent.click(screen.getByRole('button', { name: 'Matched insight' }))

    expect(openModal).toHaveBeenCalledWith('insight', 'matched-insight')
  })

  it('has one box for both, with no Ask/Search tabs', () => {
    mockModelDefaults({ default_chat_model: 'model:chat' })
    render(<SearchPage />)

    expect(screen.getAllByRole('textbox')).toHaveLength(1)
    expect(screen.queryByRole('tab')).not.toBeInTheDocument()
    expect(screen.getByText('searchPage.keysHint')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'searchPage.ask' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'common.accessibility.searchKBBtn' })).toBeInTheDocument()
  })

  it.each([undefined, null, 'model:embedding'])(
    'says Ask and search match words when there is no embedding model (%s)',
    (embeddingModel) => {
      mockModelDefaults({ default_chat_model: 'model:chat', default_embedding_model: embeddingModel })
      render(<SearchPage />)

      if (embeddingModel) {
        expect(screen.queryByText('searchPage.noEmbeddingModel')).not.toBeInTheDocument()
        expect(screen.getByRole('radiogroup', { name: 'searchPage.searchMode' })).toBeInTheDocument()
      } else {
        expect(screen.getByText('searchPage.noEmbeddingModel')).toBeInTheDocument()
        expect(screen.queryByRole('radiogroup')).not.toBeInTheDocument()
      }
    },
  )

  it('Enter searches by meaning when an embedding model is set, without asking', () => {
    mockModelDefaults({ default_chat_model: 'model:chat' })
    render(<SearchPage />)

    fireEvent.keyDown(typeQuery('limits of sequences'), { key: 'Enter' })

    expect(mutate).toHaveBeenCalledTimes(1)
    expect(mutate).toHaveBeenCalledWith(expect.objectContaining({ query: 'limits of sequences', type: 'vector' }))
    expect(sendAsk).not.toHaveBeenCalled()
  })

  it('searches exact words when chosen, or when there is no embedding model', () => {
    mockModelDefaults({ default_chat_model: 'model:chat' })
    const { unmount } = render(<SearchPage />)
    fireEvent.click(screen.getByRole('radio', { name: 'searchPage.exactWords' }))
    fireEvent.keyDown(typeQuery(), { key: 'Enter' })
    expect(mutate).toHaveBeenLastCalledWith(expect.objectContaining({ type: 'text' }))
    unmount()

    mockModelDefaults({ default_chat_model: 'model:chat', default_embedding_model: null })
    render(<SearchPage />)
    fireEvent.keyDown(typeQuery(), { key: 'Enter' })
    expect(mutate).toHaveBeenLastCalledWith(expect.objectContaining({ type: 'text' }))
  })

  it('Shift+Enter adds a line instead of searching or asking', () => {
    mockModelDefaults({ default_chat_model: 'model:chat' })
    render(<SearchPage />)

    fireEvent.keyDown(typeQuery(), { key: 'Enter', shiftKey: true })

    expect(mutate).not.toHaveBeenCalled()
    expect(sendAsk).not.toHaveBeenCalled()
  })

  it('a new search clears the answer to an earlier question', () => {
    mockModelDefaults({ default_chat_model: 'model:chat' })
    mockAnswer('An earlier answer')
    render(<SearchPage />)

    fireEvent.keyDown(typeQuery('something else'), { key: 'Enter' })

    expect(reset).toHaveBeenCalledTimes(1)
    expect(mutate).toHaveBeenCalledTimes(1)
  })

  it.each([
    ['search', 1, 0],
    ['ask', 1, 1],
  ])('opening with ?mode=%s runs it (search calls %i, ask calls %i)', (mode, searches, asks) => {
    mockUseSearchParams.mockReturnValue(
      new URLSearchParams(`q=limits&mode=${mode}`) as ReturnType<typeof useSearchParams>,
    )
    mockModelDefaults({ default_chat_model: 'model:chat' })
    render(<SearchPage />)

    expect(screen.getByRole('textbox')).toHaveValue('limits')
    expect(mutate).toHaveBeenCalledTimes(searches)
    expect(sendAsk).toHaveBeenCalledTimes(asks)
  })

  describe.each([
    { name: 'Ctrl+Enter', modifiers: { ctrlKey: true } },
    { name: 'Cmd+Enter', modifiers: { metaKey: true } },
  ])('$name', ({ modifiers }) => {
    it.each([undefined, null, '', 'model:embedding'])(
      'asks, and searches for the passages below the answer (%s)',
      (embeddingModel) => {
        mockModelDefaults({ default_chat_model: 'model:chat', default_embedding_model: embeddingModel })
        render(<SearchPage />)

        const question = 'What is in this notebook?'
        fireEvent.keyDown(typeQuery(question), { key: 'Enter', ...modifiers })

        expect(sendAsk).toHaveBeenCalledTimes(1)
        expect(sendAsk).toHaveBeenCalledWith(
          question,
          { strategy: 'model:chat', answer: 'model:chat', finalAnswer: 'model:chat' },
          { notebookIds: [] },
        )
        expect(mutate).toHaveBeenCalledWith(expect.objectContaining({
          query: question,
          type: embeddingModel ? 'vector' : 'text',
        }))
      },
    )
  })

  describe('Ask default models', () => {
    it('uses the tools model for every stage when one is set', () => {
      mockModelDefaults({ default_chat_model: 'model:chat', default_tools_model: 'model:tools' })
      render(<SearchPage />)

      askQuestion()
      openOptions()

      expect(sendAsk).toHaveBeenCalledWith(
        'What is new?',
        { strategy: 'model:tools', answer: 'model:tools', finalAnswer: 'model:tools' },
        { notebookIds: [] }
      )
      expect(screen.getByText('searchPage.strategy: tools-model')).toBeInTheDocument()
      expect(screen.getByText('searchPage.answer: tools-model')).toBeInTheDocument()
      expect(screen.getByText('searchPage.final: tools-model')).toBeInTheDocument()
      expect(JSON.parse(screen.getByTestId('advanced-defaults').textContent ?? '')).toEqual({
        strategy: 'model:tools',
        answer: 'model:tools',
        finalAnswer: 'model:tools',
      })
    })

    it('falls back to the chat model when no tools model is set', () => {
      mockModelDefaults({ default_chat_model: 'model:chat', default_tools_model: null })
      render(<SearchPage />)

      askQuestion()
      openOptions()

      expect(sendAsk).toHaveBeenCalledWith(
        'What is new?',
        { strategy: 'model:chat', answer: 'model:chat', finalAnswer: 'model:chat' },
        { notebookIds: [] }
      )
      expect(screen.getByText('searchPage.strategy: chat-model')).toBeInTheDocument()
    })

    it('runs on the tools model even when no chat model is set', () => {
      mockModelDefaults({ default_chat_model: '', default_tools_model: 'model:tools' })
      render(<SearchPage />)

      askQuestion()

      expect(sendAsk).toHaveBeenCalledWith(
        'What is new?',
        { strategy: 'model:tools', answer: 'model:tools', finalAnswer: 'model:tools' },
        { notebookIds: [] }
      )
    })

    it('lets models picked in Advanced override the defaults', () => {
      mockModelDefaults({ default_chat_model: 'model:chat', default_tools_model: 'model:tools' })
      render(<SearchPage />)

      fireEvent.click(screen.getByRole('button', { name: 'save custom models' }))
      askQuestion()

      expect(sendAsk).toHaveBeenCalledWith(
        'What is new?',
        { strategy: 'model:custom-s', answer: 'model:custom-a', finalAnswer: 'model:custom-f' },
        { notebookIds: [] }
      )
    })
  })
})
