'use client'

import { memo, startTransition, useCallback, useMemo, useState, useRef, useEffect, useId, useLayoutEffect } from 'react'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { ScrollArea } from '@/components/ui/scroll-area'
import { Card, CardContent } from '@/components/ui/card'
import { PaneHeader } from '@/components/notebooks/CollapsibleColumn'
import { HeaderButton } from '@/components/layout/HeaderBar'
import { Badge } from '@/components/ui/badge'
import { Dialog, DialogContent, DialogTitle } from '@/components/ui/dialog'
import { ArrowDown, Bot, User, Send, Loader2, FileText, Lightbulb, StickyNote, Clock, Search, X } from 'lucide-react'
import { cn } from '@/lib/utils'
import { MarkdownRenderer } from '@/components/ui/markdown-renderer'
import {
  SourceChatMessage,
  SourceChatContextIndicator,
  BaseChatSession
} from '@/lib/types/api'
import { ModelSelector } from './ModelSelector'
import { ContextIndicator } from '@/components/common/ContextIndicator'
import { SessionManager } from '@/components/sources/SessionManager'
import { MessageActions } from '@/components/sources/MessageActions'
import { convertReferencesToCompactMarkdown, createCompactReferenceLinkComponent, type CitationDetails } from '@/lib/utils/source-references'
import { useModalManager } from '@/lib/hooks/use-modal-manager'
import { toast } from 'sonner'
import { useTranslation } from '@/lib/hooks/use-translation'
import { useReferenceTitles } from '@/lib/hooks/use-reference-titles'
import { useModelDefaults } from '@/lib/hooks/use-models'
import { useSearch } from '@/lib/hooks/use-search'
import { SearchResults } from '@/components/search/SearchResults'

interface NotebookContextStats {
  sourcesInsights: number
  sourcesFull: number
  notesCount: number
  tokenCount?: number
  charCount?: number
}

// A long conversation full of maths takes a second or more to draw. The newest
// messages are drawn at once and older ones a few at a time after that, so the
// page never freezes while a notebook opens.
const FIRST_MESSAGES = 4
const MORE_MESSAGES = 2
// Within this distance of the end, the conversation follows new text.
const FOLLOW_DISTANCE = 80
// How long "Jump to the latest message" glides.
const JUMP_MS = 320

/** Bottom of the last line of text in `el`: the rectangle of its last text
 * node only, so it stays cheap on a long answer or a full passages card. */
function lastLineBottom(el: Element): number {
  let end: Node = el
  while (end.lastChild) end = end.lastChild
  const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT)
  walker.currentNode = end
  let text: Node | null = end.nodeType === Node.TEXT_NODE ? end : walker.previousNode()
  while (text && !text.textContent?.trim()) text = walker.previousNode()
  if (!text) return el.getBoundingClientRect().bottom
  const range = document.createRange()
  range.selectNodeContents(text)
  const lines = typeof range.getClientRects === 'function' ? Array.from(range.getClientRects()) : []
  return lines.length ? Math.max(...lines.map((line) => line.bottom)) : el.getBoundingClientRect().bottom
}

interface ChatPanelProps {
  messages: SourceChatMessage[]
  isStreaming: boolean
  contextIndicators: SourceChatContextIndicator | null
  // Resolves to false when the send failed
  onSendMessage: (message: string, modelOverride?: string) => Promise<boolean>
  modelOverride?: string
  onModelChange?: (model?: string) => void
  // Session management props
  sessions?: BaseChatSession[]
  currentSessionId?: string | null
  onCreateSession?: (title: string) => void
  onSelectSession?: (sessionId: string) => void
  onDeleteSession?: (sessionId: string) => void
  onUpdateSession?: (sessionId: string, title: string) => void
  loadingSessions?: boolean
  // The open conversation is still loading: show neither it nor the empty state.
  loadingMessages?: boolean
  // Generic props for reusability
  title?: string
  contextType?: 'source' | 'notebook'
  // Notebook context stats (for notebook chat)
  notebookContextStats?: NotebookContextStats
  // Notebook ID for saving notes
  notebookId?: string
}

export function ChatPanel({
  messages,
  isStreaming,
  contextIndicators,
  onSendMessage,
  modelOverride,
  onModelChange,
  sessions = [],
  currentSessionId,
  onCreateSession,
  onSelectSession,
  onDeleteSession,
  onUpdateSession,
  loadingSessions = false,
  loadingMessages = false,
  title,
  contextType = 'source',
  notebookContextStats,
  notebookId
}: ChatPanelProps) {
  const { t } = useTranslation()
  const [sessionManagerOpen, setSessionManagerOpen] = useState(false)
  const scrollAreaRef = useRef<HTMLDivElement>(null)
  const contentRef = useRef<HTMLDivElement>(null)
  const passagesRef = useRef<HTMLDivElement>(null)
  const { openModal } = useModalManager()

  // Stable reference-click handler so memoized messages don't re-render on
  // composer keystrokes (which no longer re-render this component at all, since
  // the input state lives in the ChatComposer child).
  const handleReferenceClick = useCallback((type: string, id: string, details?: CitationDetails) => {
    const modalType = type === 'source_insight' ? 'insight' : type as 'source' | 'note' | 'insight'

    try {
      // A verified quote opens the source at that passage.
      openModal(modalType, id, { quote: details?.status === 'verified' ? details.quote : undefined })
      // Note: The modal system uses URL parameters and doesn't throw errors for missing items.
      // The modal component itself will handle displaying "not found" states.
      // This try-catch is here for future enhancements or unexpected errors.
    } catch {
      toast.error(t('common.noResults'))
    }
  }, [openModal, t])

  // Which messages are drawn: from `from` to the end (see FIRST_MESSAGES).
  const firstMessageId = messages[0]?.id
  const [shown, setShown] = useState({ firstMessageId, from: Math.max(0, messages.length - FIRST_MESSAGES) })
  if (shown.firstMessageId !== firstMessageId) {
    // Another conversation (or the first load): start with the newest messages.
    setShown({ firstMessageId, from: Math.max(0, messages.length - FIRST_MESSAGES) })
  }
  const from = shown.firstMessageId === firstMessageId
    ? Math.min(shown.from, messages.length)
    : Math.max(0, messages.length - FIRST_MESSAGES)
  useEffect(() => {
    if (from === 0) return
    const timer = setTimeout(() => {
      startTransition(() => setShown(s => ({ ...s, from: Math.max(0, s.from - MORE_MESSAGES) })))
    }, 30)
    return () => clearTimeout(timer)
  }, [from])

  // Scrolling: the conversation opens at its end without an animation, and
  // follows new text only while the reader is at the end.
  const followRef = useRef(true)
  const fromBottomRef = useRef(0)
  // "Jump to the latest message" shows once the end of the last message (or
  // of the passages card) is out of view.
  const [showJump, setShowJump] = useState(false)
  // Whether the found-passages card is open (read by the scroll handlers).
  const passagesOpenRef = useRef(false)
  // The jump's glide: its animation frame, and whether it is running.
  const jumpFrameRef = useRef(0)
  const jumpingRef = useRef(false)
  const viewport = useCallback(
    () => scrollAreaRef.current?.querySelector<HTMLDivElement>('[data-radix-scroll-area-viewport]') ?? null,
    []
  )
  useEffect(() => {
    const el = viewport()
    const content = contentRef.current
    if (!el || !content) return
    // Whether the last line of the last message (or passages card) is cut off.
    const lastTextHidden = () => {
      if (el.scrollHeight - el.scrollTop - el.clientHeight < 8) return false // at the end
      const texts = content.querySelectorAll('[data-chat-text]')
      const last = texts[texts.length - 1]
      if (!last) return false
      return lastLineBottom(last) > el.getBoundingClientRect().bottom + 2
    }
    const remember = () => {
      fromBottomRef.current = el.scrollHeight - el.scrollTop
      if (jumpingRef.current) return // the glide to the end decides when it is done
      // Not while found passages are open: opening their lists grows the card,
      // which must not pull the view down past what is being read.
      followRef.current =
        !passagesOpenRef.current && el.scrollHeight - el.scrollTop - el.clientHeight < FOLLOW_DISTANCE
      setShowJump(lastTextHidden())
    }
    // At most once per frame: scroll events can come several times a frame.
    let frame = 0
    const onScroll = () => {
      if (!frame) frame = requestAnimationFrame(() => { frame = 0; remember() })
    }
    // Scrolling by hand stops a glide to the end.
    const stopJump = () => {
      if (!jumpingRef.current) return
      cancelAnimationFrame(jumpFrameRef.current)
      jumpingRef.current = false
      remember()
    }
    el.addEventListener('scroll', onScroll, { passive: true })
    el.addEventListener('wheel', stopJump, { passive: true })
    el.addEventListener('touchstart', stopJump, { passive: true })
    el.addEventListener('pointerdown', stopJump, { passive: true })
    // Content grows as replies stream in, maths fonts load and older messages
    // are drawn: keep the end in view while following.
    const observer = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(() => {
      if (followRef.current) el.scrollTop = el.scrollHeight
      fromBottomRef.current = el.scrollHeight - el.scrollTop
      setShowJump(lastTextHidden())
    })
    observer?.observe(content)
    return () => {
      cancelAnimationFrame(frame)
      el.removeEventListener('scroll', onScroll)
      el.removeEventListener('wheel', stopJump)
      el.removeEventListener('touchstart', stopJump)
      el.removeEventListener('pointerdown', stopJump)
      observer?.disconnect()
    }
  }, [viewport])
  // A short glide to the end (about a third of a second, easing out). From far
  // up it starts two screens above the end, so it never crawls through a long
  // conversation; with reduced motion it jumps.
  const jumpToLatest = useCallback(() => {
    const el = viewport()
    if (!el) return
    setShowJump(false)
    cancelAnimationFrame(jumpFrameRef.current)
    const end = () => el.scrollHeight - el.clientHeight
    const finish = () => {
      jumpingRef.current = false
      followRef.current = true
      el.scrollTop = el.scrollHeight
    }
    if (typeof window.matchMedia === 'function' && window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      finish()
      return
    }
    if (end() - el.scrollTop > el.clientHeight * 2) el.scrollTop = end() - el.clientHeight * 2
    const from = el.scrollTop
    const started = performance.now()
    jumpingRef.current = true
    const step = () => {
      const t = Math.min(1, Math.max(0, (performance.now() - started) / JUMP_MS))
      el.scrollTop = from + (end() - from) * (1 - (1 - t) ** 3)
      if (t < 1 && jumpingRef.current) jumpFrameRef.current = requestAnimationFrame(step)
      else if (jumpingRef.current) finish()
    }
    jumpFrameRef.current = requestAnimationFrame(step)
  }, [viewport])
  // A newly opened conversation starts at its end.
  useLayoutEffect(() => {
    followRef.current = true
    const el = viewport()
    if (el) el.scrollTop = el.scrollHeight
  }, [firstMessageId, viewport])
  // Sending a message brings the end back into view.
  const lastMessage = messages[messages.length - 1]
  useLayoutEffect(() => {
    if (lastMessage?.type !== 'human') return
    followRef.current = true
    const el = viewport()
    if (el) el.scrollTop = el.scrollHeight
  }, [lastMessage?.id, lastMessage?.type, viewport])
  // Older messages drawn above keep what the reader is looking at in place.
  useLayoutEffect(() => {
    const el = viewport()
    if (!el) return
    el.scrollTop = followRef.current ? el.scrollHeight : el.scrollHeight - fromBottomRef.current
  }, [from, viewport])

  // A notebook chat also finds passages (the magnifier or Ctrl+Shift+Enter in
  // the composer): they show as a card at the end of the conversation and are
  // never saved to it.
  const canSearch = contextType === 'notebook' && !!notebookId
  const { mutate: runSearch, reset: resetSearch, data: searchData, isPending: searching } = useSearch()
  const { data: modelDefaults } = useModelDefaults()
  const searchByMeaning = !!modelDefaults?.default_embedding_model
  const [passagesQuery, setPassagesQuery] = useState<string | null>(null)
  useEffect(() => {
    passagesOpenRef.current = passagesQuery !== null
  }, [passagesQuery])
  const handleSearch = useCallback(
    (query: string) => {
      if (!notebookId) return
      setPassagesQuery(query)
      runSearch({
        query,
        type: searchByMeaning ? 'vector' : 'text',
        limit: 50,
        search_sources: true,
        search_notes: true,
        minimum_score: 0.2,
        notebook_ids: [notebookId],
      })
    },
    [notebookId, runSearch, searchByMeaning]
  )
  // Found passages: show the top of the card.
  useEffect(() => {
    const el = viewport()
    const card = passagesRef.current
    if (!passagesQuery || !el || !card) return
    followRef.current = false
    const top = el.scrollTop + card.getBoundingClientRect().top - el.getBoundingClientRect().top - 8
    el.scrollTo?.({ top, behavior: 'smooth' })
  }, [passagesQuery, searchData, viewport])

  return (
    <>
    <Card className="flex flex-col h-full flex-1 gap-0 overflow-hidden py-0">
      <PaneHeader
        title={title || (contextType === 'source' ? t('chat.chatWith', { name: t('navigation.sources') }) : t('chat.chatWith', { name: t('common.notebook') }))}
        markerClass="bg-teal"
      >
        {onSelectSession && onCreateSession && onDeleteSession && (
          <Dialog open={sessionManagerOpen} onOpenChange={setSessionManagerOpen}>
            <HeaderButton
              label={t('chat.sessions')}
              icon={Clock}
              onClick={() => setSessionManagerOpen(true)}
              // Switching mid-reply would show the old session's messages (#1391)
              disabled={loadingSessions || isStreaming}
            />
            <DialogContent className="sm:max-w-[420px] p-0 overflow-hidden">
              <DialogTitle className="sr-only">{t('chat.sessionsTitle')}</DialogTitle>
              <SessionManager
                sessions={sessions}
                currentSessionId={currentSessionId ?? null}
                onCreateSession={(title) => onCreateSession?.(title)}
                onSelectSession={(sessionId) => {
                  onSelectSession(sessionId)
                  setSessionManagerOpen(false)
                }}
                onUpdateSession={(sessionId, title) => onUpdateSession?.(sessionId, title)}
                onDeleteSession={(sessionId) => onDeleteSession?.(sessionId)}
                loadingSessions={loadingSessions}
              />
            </DialogContent>
          </Dialog>
        )}
      </PaneHeader>
      <CardContent className="flex-1 flex flex-col min-h-0 p-0">
        {/* Radix wraps content in a display:table div that grows to the widest
            line; block keeps messages within the panel on narrow screens. */}
        <div className="relative flex min-h-0 flex-1 flex-col">
        <ScrollArea className="flex-1 min-h-0 px-4 [&_[data-radix-scroll-area-viewport]]:overscroll-contain [&_[data-radix-scroll-area-viewport]>div]:!block" ref={scrollAreaRef}>
          <div ref={contentRef} className="space-y-4 py-4">
            {messages.length === 0 && loadingMessages ? (
              <div className="flex justify-center py-8 text-muted-foreground" role="status" aria-label={t('common.loading')}>
                <Loader2 className="h-5 w-5 animate-spin" />
              </div>
            ) : messages.length === 0 ? (
              <div className="text-center text-muted-foreground py-8">
                <Bot className="h-12 w-12 mx-auto mb-4 opacity-50" />
                <p className="text-sm">
                  {contextType === 'source' ? t('chat.startConversationSource') : t('chat.startConversationNotebook')}
                </p>
                <p className="text-xs mt-2">{t('chat.askQuestions')}</p>
              </div>
            ) : (
              messages.slice(from).map((message) => (
                <ChatMessage
                  key={message.id}
                  message={message}
                  notebookId={notebookId}
                  onReferenceClick={handleReferenceClick}
                />
              ))
            )}
            {/* Once the reply itself is streaming in, it shows the progress. */}
            {isStreaming && messages[messages.length - 1]?.type !== 'ai' && (
              <div className="flex gap-3 justify-start">
                <div className="flex-shrink-0">
                  <div className="h-8 w-8 rounded-full bg-teal-tint flex items-center justify-center">
                    <Bot className="h-4 w-4 text-teal" />
                  </div>
                </div>
                <div className="rounded-lg px-4 py-2 bg-card border">
                  <Loader2 className="h-4 w-4 animate-spin" />
                </div>
              </div>
            )}
            {passagesQuery && (
              <div ref={passagesRef} data-testid="chat-passages" data-chat-text className="rounded-lg border bg-card p-3">
                <div className="mb-2 flex items-center justify-between gap-2">
                  <span className="truncate text-sm font-medium">{t('chat.passagesFor', { query: passagesQuery })}</span>
                  <Button
                    variant="ghost"
                    size="icon"
                    className="size-7 shrink-0"
                    aria-label={t('common.close')}
                    title={t('common.close')}
                    onClick={() => {
                      setPassagesQuery(null)
                      resetSearch()
                    }}
                  >
                    <X className="h-4 w-4" />
                  </Button>
                </div>
                {searching || !searchData ? (
                  <Loader2 className="h-4 w-4 animate-spin text-muted-foreground" />
                ) : (
                  <SearchResults data={searchData} query={passagesQuery} />
                )}
              </div>
            )}
          </div>
        </ScrollArea>
        <Button
          variant="outline"
          size="icon"
          onClick={jumpToLatest}
          aria-label={t('chat.jumpToLatest')}
          title={t('chat.jumpToLatest')}
          aria-hidden={!showJump}
          tabIndex={showJump ? 0 : -1}
          className={cn(
            'absolute bottom-3 right-4 size-9 rounded-full bg-card shadow-lift transition-opacity duration-150',
            showJump ? 'opacity-100' : 'pointer-events-none opacity-0'
          )}
        >
          <ArrowDown className="h-4 w-4" />
        </Button>
        </div>

        {/* Context Indicators */}
        {contextIndicators && (
          <div className="border-t px-4 py-2">
            <div className="flex flex-wrap gap-2 text-xs">
              {contextIndicators.sources?.length > 0 && (
                <Badge variant="outline" className="gap-1">
                  <FileText className="h-3 w-3" />
                  {t('chat.sourcesCount', { count: contextIndicators.sources.length })}
                </Badge>
              )}
              {contextIndicators.insights?.length > 0 && (
                <Badge variant="outline" className="gap-1">
                  <Lightbulb className="h-3 w-3" />
                  {contextIndicators.insights.length} {contextIndicators.insights.length === 1 ? t('common.insight') : t('common.insights')}
                </Badge>
              )}
              {contextIndicators.notes?.length > 0 && (
                <Badge variant="outline" className="gap-1">
                  <StickyNote className="h-3 w-3" />
                  {contextIndicators.notes.length} {contextIndicators.notes.length === 1 ? t('common.note') : t('common.notes')}
                </Badge>
              )}
            </div>
          </div>
        )}

        {/* Notebook Context Indicator */}
        {notebookContextStats && (
          <ContextIndicator
            sourcesInsights={notebookContextStats.sourcesInsights}
            sourcesFull={notebookContextStats.sourcesFull}
            notesCount={notebookContextStats.notesCount}
            tokenCount={notebookContextStats.tokenCount}
            charCount={notebookContextStats.charCount}
          />
        )}

        {/* Input Area */}
        <ChatComposer
          onSendMessage={onSendMessage}
          isStreaming={isStreaming}
          modelOverride={modelOverride}
          onModelChange={onModelChange}
          onSearch={canSearch ? handleSearch : undefined}
        />
      </CardContent>
    </Card>

    </>
  )
}

// Composer owns the input state so keystrokes (including IME composition) only
// re-render this small component instead of the whole message history.
interface ChatComposerProps {
  onSendMessage: (message: string, modelOverride?: string) => Promise<boolean>
  isStreaming: boolean
  modelOverride?: string
  onModelChange?: (model?: string) => void
  /** Find passages for the text (notebook chats); the text stays in the box. */
  onSearch?: (query: string) => void
}

function ChatComposer({
  onSendMessage,
  isStreaming,
  modelOverride,
  onModelChange,
  onSearch
}: ChatComposerProps) {
  const { t } = useTranslation()
  const chatInputId = useId()
  const [input, setInput] = useState('')

  // Without a default chat model or a per-session override the request can
  // only fail, so don't offer it (Ask does the same). Unknown while loading.
  const { data: modelDefaults } = useModelDefaults()
  const noChatModel = !modelOverride && !!modelDefaults && !modelDefaults.default_chat_model

  const handleSend = async () => {
    const message = input.trim()
    if (message && !isStreaming && !noChatModel) {
      setInput('')
      // Give the text back if the send failed, so it isn't lost (#1391),
      // unless something new was typed while it was pending
      const sent = await onSendMessage(message, modelOverride)
      if (!sent) {
        setInput(currentInput => currentInput || message)
      }
    }
  }

  const handleKeyDown = (e: React.KeyboardEvent) => {
    // Detect platform for correct modifier key
    const isMac = typeof navigator !== 'undefined' && navigator.userAgent.toUpperCase().indexOf('MAC') >= 0
    const isModifierPressed = isMac ? e.metaKey : e.ctrlKey

    // Ctrl/⌘+Shift+Enter finds passages (Alt+Enter is often taken by the
    // window manager, e.g. sway's default $mod+Return).
    if (e.key === 'Enter' && isModifierPressed && e.shiftKey && onSearch) {
      e.preventDefault()
      if (input.trim()) onSearch(input.trim())
      return
    }
    if (e.key === 'Enter' && isModifierPressed) {
      e.preventDefault()
      handleSend()
    }
  }

  // Detect platform for placeholder text
  const isMac = typeof navigator !== 'undefined' && navigator.userAgent.toUpperCase().indexOf('MAC') >= 0
  const keyHint = isMac ? '⌘+Enter' : 'Ctrl+Enter'
  const searchKeyHint = isMac ? '⌘+Shift+Enter' : 'Ctrl+Shift+Enter'

  return (
    <div className="flex-shrink-0 space-y-2 border-t p-3">
      {noChatModel && (
        <p className="text-xs text-muted-foreground" role="status">{t('chat.noChatModel')}</p>
      )}

      {/* One box: the message on top, the model and Send underneath. */}
      <div className="rounded-lg bg-foreground/[0.06] focus-within:ring-2 focus-within:ring-ring/40">
        <Textarea
          id={chatInputId}
          name="chat-message"
          autoComplete="off"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder={t('chat.sendPlaceholder')}
          aria-label={t('chat.sendPlaceholder')}
          disabled={isStreaming}
          className="min-h-[40px] max-h-[160px] w-full min-w-0 resize-none bg-transparent px-3 py-2.5 shadow-none focus-visible:ring-0"
          rows={1}
        />
        <div className="flex items-center justify-end gap-1 px-1.5 pb-1.5">
          {onModelChange && (
            <ModelSelector currentModel={modelOverride} onModelChange={onModelChange} disabled={isStreaming} />
          )}
          {onSearch && (
            <Button
              variant="ghost"
              size="icon"
              className="size-8 flex-shrink-0"
              onClick={() => input.trim() && onSearch(input.trim())}
              disabled={!input.trim()}
              aria-label={t('chat.findPassages')}
              title={`${t('chat.findPassages')} (${searchKeyHint})`}
            >
              <Search className="h-4 w-4" />
            </Button>
          )}
          <Button
            onClick={handleSend}
            disabled={!input.trim() || isStreaming || noChatModel}
            size="icon"
            className="size-8 flex-shrink-0"
            aria-label={t('chat.send')}
            title={`${t('chat.send')} (${t('chat.pressToSend', { key: keyHint })})`}
          >
            {isStreaming ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
          </Button>
        </div>
      </div>
    </div>
  )
}

// Single chat message row. Memoized so historical messages don't re-render when
// unrelated state (e.g. the composer input) changes.
interface ChatMessageProps {
  message: SourceChatMessage
  notebookId?: string
  onReferenceClick: (type: string, id: string, details?: CitationDetails) => void
}

const ChatMessage = memo(function ChatMessage({
  message,
  notebookId,
  onReferenceClick
}: ChatMessageProps) {
  return (
    <div
      className={`flex gap-3 ${
        message.type === 'human' ? 'justify-end' : 'justify-start'
      }`}
    >
      {message.type === 'ai' && (
        <div className="flex-shrink-0">
          <div className="h-8 w-8 rounded-full bg-teal-tint flex items-center justify-center">
            <Bot className="h-4 w-4 text-teal" />
          </div>
        </div>
      )}
      <div className="flex flex-col gap-2 max-w-[85%] sm:max-w-[80%] min-w-0">
        <div
          data-chat-text
          className={`rounded-lg px-3 sm:px-4 py-2 border min-w-0 overflow-hidden ${
            message.type === 'human'
              ? 'bg-muted'
              : 'bg-card'
          }`}
        >
          {message.type === 'ai' ? (
            <AIMessageContent
              content={message.content}
              onReferenceClick={onReferenceClick}
            />
          ) : (
            <p className="text-sm break-all">{message.content}</p>
          )}
        </div>
        {message.type === 'ai' && (
          <MessageActions
            content={message.content}
            notebookId={notebookId}
          />
        )}
      </div>
      {message.type === 'human' && (
        <div className="flex-shrink-0">
          <div className="h-8 w-8 rounded-full bg-muted border flex items-center justify-center">
            <User className="h-4 w-4 text-muted-foreground" />
          </div>
        </div>
      )}
    </div>
  )
})

// Helper component to render AI messages with clickable references
function AIMessageContent({
  content,
  onReferenceClick
}: {
  content: string
  onReferenceClick: (type: string, id: string, details?: CitationDetails) => void
}) {
  const { t } = useTranslation()
  const titles = useReferenceTitles()
  const referencesLabel = t('common.references')
  // Convert references to compact markdown with numbered citations (only when the text changes)
  const markdownWithCompactRefs = useMemo(
    () => convertReferencesToCompactMarkdown(content, referencesLabel, titles),
    [content, referencesLabel, titles]
  )

  // Create custom link component for compact references
  const LinkComponent = useMemo(() => createCompactReferenceLinkComponent(onReferenceClick), [onReferenceClick])
  // A stable object, so the memoized renderer skips unchanged answers.
  const components = useMemo(() => ({ a: LinkComponent }), [LinkComponent])

  return (
    <MarkdownRenderer components={components}>
      {markdownWithCompactRefs}
    </MarkdownRenderer>
  )
}
