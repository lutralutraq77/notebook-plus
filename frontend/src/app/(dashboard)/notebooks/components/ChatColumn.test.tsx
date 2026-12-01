import { render, screen } from '@testing-library/react'
import { describe, it, expect, vi } from 'vitest'
import { ChatColumn } from './ChatColumn'
import { useNotes } from '@/lib/hooks/use-notes'
import { useNotebookChat } from '@/lib/hooks/use-notebook-chat'

// Mock the hooks
vi.mock('@/lib/hooks/use-notes')
vi.mock('@/lib/hooks/use-notebook-chat')
const panelProps = vi.hoisted(() => ({ current: {} as Record<string, unknown> }))
vi.mock('@/components/sources/ChatPanel', () => ({
  ChatPanel: (props: Record<string, unknown>) => {
    panelProps.current = props
    return <div data-testid="chat-panel" />
  }
}))

// Type-safe mock factory for useNotes hook
function createNotesMock(overrides: { isLoading?: boolean } = {}) {
  return {
    data: [],
    isLoading: overrides.isLoading ?? false,
  } as unknown as ReturnType<typeof useNotes>
}

// Type-safe mock factory for useNotebookChat hook
function createChatMock() {
  return {
    messages: [],
    isSending: false,
    tokenCount: 0,
    charCount: 0,
    sessions: [],
    currentSessionId: null,
    sendMessage: vi.fn().mockResolvedValue(true),
  } as unknown as ReturnType<typeof useNotebookChat>
}

describe('ChatColumn', () => {
  const baseProps = {
    notebookId: 'test-notebook',
    contextSelections: {
      sources: {},
      notes: {}
    },
    sources: [],
  }

  it('keeps the chat card while sources and notes load, showing it is loading and not sending yet', async () => {
    vi.mocked(useNotes).mockReturnValue(createNotesMock({ isLoading: true }))
    const chat = createChatMock()
    vi.mocked(useNotebookChat).mockReturnValue(chat)

    render(<ChatColumn {...baseProps} sourcesLoading={true} />)

    expect(screen.getByTestId('chat-panel')).toBeInTheDocument()
    expect(panelProps.current.loadingMessages).toBe(true)
    const send = panelProps.current.onSendMessage as (message: string) => Promise<boolean>
    await expect(send('hello')).resolves.toBe(false)
    expect(chat.sendMessage).not.toHaveBeenCalled()
  })

  it('renders chat panel when data is loaded', () => {
    vi.mocked(useNotes).mockReturnValue(createNotesMock({ isLoading: false }))
    vi.mocked(useNotebookChat).mockReturnValue(createChatMock())

    render(<ChatColumn {...baseProps} sourcesLoading={false} />)

    // Should show chat panel
    expect(screen.getByTestId('chat-panel')).toBeInTheDocument()
  })

})
