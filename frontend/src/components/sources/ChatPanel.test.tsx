import { render, screen, fireEvent, waitFor, act } from '@testing-library/react'
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { ChatPanel } from './ChatPanel'

// useTranslation is mocked globally in setup.ts (t returns the key string)

vi.mock('@/lib/hooks/use-modal-manager', () => ({
  useModalManager: () => ({ openModal: vi.fn() }),
}))

const modelDefaults = vi.hoisted(() => ({
  current: { default_chat_model: 'model:chat' } as { default_chat_model: string | null } | undefined,
}))

vi.mock('@/lib/hooks/use-models', () => ({
  useModelDefaults: () => ({ data: modelDefaults.current }),
}))

// Keep the message-content deps light for this composer-focused test.
vi.mock('@/components/sources/MessageActions', () => ({
  MessageActions: () => null,
}))

const search = vi.hoisted(() => ({ mutate: vi.fn(), reset: vi.fn(), data: undefined as unknown, isPending: false }))
vi.mock('@/lib/hooks/use-search', () => ({ useSearch: () => search }))
vi.mock('@/components/search/SearchResults', () => ({
  SearchResults: ({ query }: { query: string }) => <div data-testid="results">{query}</div>,
}))

describe('ChatPanel composer', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    // jsdom does not implement scrollIntoView (used by the auto-scroll effect).
    window.HTMLElement.prototype.scrollIntoView = vi.fn()
  })

  const getTextarea = () => screen.getByRole('textbox') as HTMLTextAreaElement

  // Sending without any chat model can only fail (#1403).
  it('does not send when no chat model is configured', () => {
    modelDefaults.current = { default_chat_model: null }
    const onSendMessage = vi.fn().mockResolvedValue(true)
    try {
      const { rerender } = render(
        <ChatPanel messages={[]} isStreaming={false} contextIndicators={null} onSendMessage={onSendMessage} />
      )
      fireEvent.change(getTextarea(), { target: { value: 'hello' } })

      const sendButton = screen.getByRole('button', { name: 'chat.send' })
      expect(sendButton).toBeDisabled()
      expect(screen.getByText('chat.noChatModel')).toBeInTheDocument()
      fireEvent.keyDown(getTextarea(), { key: 'Enter', ctrlKey: true, metaKey: true })
      expect(onSendMessage).not.toHaveBeenCalled()

      // A per-session override is enough
      rerender(
        <ChatPanel
          messages={[]}
          isStreaming={false}
          contextIndicators={null}
          onSendMessage={onSendMessage}
          modelOverride="model:override"
        />
      )
      expect(screen.getByRole('button', { name: 'chat.send' })).toBeEnabled()
    } finally {
      modelDefaults.current = { default_chat_model: 'model:chat' }
    }
  })

  it('sends the typed message and clears the input on send-button click', () => {
    const onSendMessage = vi.fn().mockResolvedValue(true)
    render(
      <ChatPanel
        messages={[]}
        isStreaming={false}
        contextIndicators={null}
        onSendMessage={onSendMessage}
      />
    )

    const textarea = getTextarea()
    fireEvent.change(textarea, { target: { value: '  hello world  ' } })

    const sendButton = screen.getByRole('button')
    fireEvent.click(sendButton)

    expect(onSendMessage).toHaveBeenCalledTimes(1)
    expect(onSendMessage).toHaveBeenCalledWith('hello world', undefined)
    expect(textarea.value).toBe('')
  })

  // The input used to be cleared before the send finished, so a failed send
  // lost the typed text (#1391).
  it('puts the message back in the input when sending fails', async () => {
    const onSendMessage = vi.fn().mockResolvedValue(false)
    render(
      <ChatPanel
        messages={[]}
        isStreaming={false}
        contextIndicators={null}
        onSendMessage={onSendMessage}
      />
    )

    const textarea = getTextarea()
    fireEvent.change(textarea, { target: { value: 'hello world' } })
    fireEvent.click(screen.getByRole('button'))

    expect(textarea.value).toBe('')
    await waitFor(() => expect(textarea.value).toBe('hello world'))
  })

  // The first send of a new chat leaves the input enabled while the session is
  // created, and a failure used to overwrite anything typed meanwhile (#1391).
  it('keeps text typed while a failed send was pending', async () => {
    let finishSend!: (sent: boolean) => void
    const onSendMessage = vi.fn(() => new Promise<boolean>(resolve => { finishSend = resolve }))
    render(
      <ChatPanel
        messages={[]}
        isStreaming={false}
        contextIndicators={null}
        onSendMessage={onSendMessage}
      />
    )

    const textarea = getTextarea()
    fireEvent.change(textarea, { target: { value: 'first message' } })
    fireEvent.click(screen.getByRole('button'))
    fireEvent.change(textarea, { target: { value: 'typed while pending' } })
    await act(async () => finishSend(false))

    expect(textarea.value).toBe('typed while pending')
  })

  it('sends on Cmd+Enter on macOS', () => {
    const uaSpy = vi.spyOn(navigator, 'userAgent', 'get').mockReturnValue(
      'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)'
    )
    const onSendMessage = vi.fn().mockResolvedValue(true)
    render(
      <ChatPanel
        messages={[]}
        isStreaming={false}
        contextIndicators={null}
        onSendMessage={onSendMessage}
      />
    )

    const textarea = getTextarea()
    fireEvent.change(textarea, { target: { value: 'via cmd' } })
    fireEvent.keyDown(textarea, { key: 'Enter', metaKey: true, ctrlKey: false })

    expect(onSendMessage).toHaveBeenCalledWith('via cmd', undefined)
    expect(textarea.value).toBe('')
    uaSpy.mockRestore()
  })

  it('sends on Ctrl+Enter on non-macOS', () => {
    const uaSpy = vi.spyOn(navigator, 'userAgent', 'get').mockReturnValue(
      'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'
    )
    const onSendMessage = vi.fn().mockResolvedValue(true)
    render(
      <ChatPanel
        messages={[]}
        isStreaming={false}
        contextIndicators={null}
        onSendMessage={onSendMessage}
      />
    )

    const textarea = getTextarea()
    fireEvent.change(textarea, { target: { value: 'via ctrl' } })
    fireEvent.keyDown(textarea, { key: 'Enter', ctrlKey: true, metaKey: false })

    expect(onSendMessage).toHaveBeenCalledWith('via ctrl', undefined)
    expect(textarea.value).toBe('')
    uaSpy.mockRestore()
  })

  it('does not send while streaming', () => {
    const onSendMessage = vi.fn()
    render(
      <ChatPanel
        messages={[]}
        isStreaming={true}
        contextIndicators={null}
        onSendMessage={onSendMessage}
      />
    )

    const textarea = getTextarea()
    // Textarea is disabled while streaming, but the guard must also hold.
    fireEvent.keyDown(textarea, { key: 'Enter', ctrlKey: true })

    expect(onSendMessage).not.toHaveBeenCalled()
  })
})

describe('ChatPanel sessions button', () => {
  beforeEach(() => {
    window.HTMLElement.prototype.scrollIntoView = vi.fn()
  })

  // Switching sessions mid-reply showed the old session's messages under the
  // new one (#1391), so the button waits until the reply is done.
  it('is disabled while a reply is streaming', () => {
    const props = {
      messages: [],
      contextIndicators: null,
      onSendMessage: vi.fn(),
      sessions: [],
      onSelectSession: vi.fn(),
      onCreateSession: vi.fn(),
      onDeleteSession: vi.fn(),
    }
    const { rerender } = render(<ChatPanel {...props} isStreaming={false} />)
    const sessionsButton = screen.getByRole('button', { name: /chat.sessions/ })
    expect(sessionsButton).toBeEnabled()

    rerender(<ChatPanel {...props} isStreaming={true} />)
    expect(sessionsButton).toBeDisabled()
  })
})

describe('ChatPanel passages search', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    window.HTMLElement.prototype.scrollIntoView = vi.fn()
    modelDefaults.current = { default_chat_model: 'model:chat' }
    search.data = { results: [], total_count: 0, search_type: 'vector' }
  })

  const renderNotebookChat = (onSendMessage = vi.fn().mockResolvedValue(true)) =>
    render(
      <ChatPanel
        messages={[]}
        isStreaming={false}
        contextIndicators={null}
        onSendMessage={onSendMessage}
        contextType="notebook"
        notebookId="notebook:abc"
      />
    )

  it('finds passages in this notebook from the chat box, keeping the text there', () => {
    renderNotebookChat()
    const box = screen.getByRole('textbox') as HTMLTextAreaElement
    fireEvent.change(box, { target: { value: 'cauchy sequences' } })
    fireEvent.click(screen.getByRole('button', { name: 'chat.findPassages' }))

    expect(search.mutate).toHaveBeenCalledWith(
      expect.objectContaining({ query: 'cauchy sequences', notebook_ids: ['notebook:abc'] })
    )
    expect(screen.getByTestId('chat-passages')).toHaveTextContent('chat.passagesFor')
    expect(box.value).toBe('cauchy sequences')

    fireEvent.click(screen.getByRole('button', { name: 'common.close' }))
    expect(screen.queryByTestId('chat-passages')).not.toBeInTheDocument()
    expect(search.reset).toHaveBeenCalled()
  })

  it('Ctrl+Shift+Enter finds passages; it does not send the message', () => {
    const onSendMessage = vi.fn().mockResolvedValue(true)
    renderNotebookChat(onSendMessage)
    const box = screen.getByRole('textbox')
    fireEvent.change(box, { target: { value: 'limits' } })
    fireEvent.keyDown(box, { key: 'Enter', ctrlKey: true, shiftKey: true })
    expect(onSendMessage).not.toHaveBeenCalled()
    expect(search.mutate).toHaveBeenCalledWith(expect.objectContaining({ query: 'limits' }))
    expect(screen.getByTestId('results')).toHaveTextContent('limits')
  })

  it('is only offered in notebook chats', () => {
    render(<ChatPanel messages={[]} isStreaming={false} contextIndicators={null} onSendMessage={vi.fn()} />)
    expect(screen.queryByRole('button', { name: 'chat.findPassages' })).not.toBeInTheDocument()
  })
})

describe('ChatPanel long conversations', () => {
  const conversation = Array.from({ length: 12 }, (_, i) => ({
    id: `m${i}`,
    type: (i % 2 ? 'ai' : 'human') as 'ai' | 'human',
    content: `message ${i}`,
  }))

  it('draws the newest messages first and the older ones right after', async () => {
    render(<ChatPanel messages={conversation} isStreaming={false} contextIndicators={null} onSendMessage={vi.fn()} />)

    expect(screen.getByText('message 11')).toBeInTheDocument()
    expect(screen.queryByText('message 0')).not.toBeInTheDocument()
    // Older messages arrive a few at a time (slower under coverage).
    expect(await screen.findByText('message 0', {}, { timeout: 5000 })).toBeInTheDocument()
  })

  it('shows a loading state, not the empty state, while the conversation loads', () => {
    render(<ChatPanel messages={[]} isStreaming={false} contextIndicators={null} onSendMessage={vi.fn()} loadingMessages />)

    expect(screen.getByRole('status', { name: 'common.loading' })).toBeInTheDocument()
    expect(screen.queryByText('chat.startConversationSource')).not.toBeInTheDocument()
  })
})

describe('ChatPanel jump to the latest message', () => {
  const conversation = [
    { id: 'q', type: 'human' as const, content: 'question' },
    { id: 'a', type: 'ai' as const, content: 'a long answer' },
  ]
  const rect = (bottom: number) => ({ bottom, top: 0, left: 0, right: 0, width: 0, height: bottom, x: 0, y: 0, toJSON() {} })

  it('appears only once the end of the last message is out of view, and goes to the end', async () => {
    const { container } = render(
      <ChatPanel messages={conversation} isStreaming={false} contextIndicators={null} onSendMessage={vi.fn()} />
    )
    const viewport = container.querySelector('[data-radix-scroll-area-viewport]') as HTMLElement
    const texts = container.querySelectorAll('[data-chat-text]')
    const lastText = texts[texts.length - 1] as HTMLElement
    let top = 0
    Object.defineProperty(viewport, 'scrollTop', { configurable: true, get: () => top, set: (v) => { top = v } })
    Object.defineProperty(viewport, 'scrollHeight', { configurable: true, value: 2000 })
    Object.defineProperty(viewport, 'clientHeight', { configurable: true, value: 500 })
    viewport.getBoundingClientRect = () => rect(500)

    // The last message ends inside the view: no button.
    lastText.getBoundingClientRect = () => rect(480)
    fireEvent.scroll(viewport)
    await new Promise((resolve) => setTimeout(resolve, 50))
    expect(screen.queryByRole('button', { name: 'chat.jumpToLatest' })).not.toBeInTheDocument()

    // Scrolled up so its end is below the view: the button shows.
    lastText.getBoundingClientRect = () => rect(900)
    fireEvent.scroll(viewport)
    fireEvent.click(await screen.findByRole('button', { name: 'chat.jumpToLatest' }))

    // It glides to the end, then follows new text again.
    await waitFor(() => expect(top).toBe(2000))
    expect(screen.queryByRole('button', { name: 'chat.jumpToLatest' })).not.toBeInTheDocument()
  })
})

