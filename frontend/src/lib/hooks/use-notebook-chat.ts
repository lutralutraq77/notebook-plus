'use client'

import { useState, useCallback, useEffect, useMemo, useRef } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import { getApiErrorMessage } from '@/lib/utils/error-handler'
import { keepUnchangedMessages } from '@/lib/utils/chat-messages'
import { useTranslation } from '@/lib/hooks/use-translation'
import { chatApi } from '@/lib/api/chat'
import { QUERY_KEYS } from '@/lib/api/query-client'
import {
  NotebookChatMessage,
  CreateNotebookChatSessionRequest,
  UpdateNotebookChatSessionRequest,
  SourceListResponse,
  NoteResponse
} from '@/lib/types/api'
import { ContextSelections } from '@/app/(dashboard)/notebooks/[id]/page'

type ContextConfig = { sources: Record<string, string>; notes: Record<string, string> }

/** What the chat sends as context: each source and note with its selection mode. */
function contextConfigFor(
  sources: SourceListResponse[],
  notes: NoteResponse[],
  contextSelections: ContextSelections
): ContextConfig {
  const config: ContextConfig = { sources: {}, notes: {} }
  sources.forEach(source => {
    const mode = contextSelections.sources[source.id]
    config.sources[source.id] = mode === 'insights' ? 'insights' : mode === 'full' ? 'full content' : 'not in'
  })
  notes.forEach(note => {
    config.notes[note.id] = contextSelections.notes[note.id] === 'full' ? 'full content' : 'not in'
  })
  return config
}

interface UseNotebookChatParams {
  notebookId: string
  sources: SourceListResponse[]
  notes: NoteResponse[]
  contextSelections: ContextSelections
}

export function useNotebookChat({ notebookId, sources, notes, contextSelections }: UseNotebookChatParams) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [currentSessionId, setCurrentSessionId] = useState<string | null>(null)
  const [messages, setMessages] = useState<NotebookChatMessage[]>([])
  const [isSending, setIsSending] = useState(false)
  // Same as isSending, but readable from the session effect without re-running it
  const sendingRef = useRef(false)
  // A failed refetch after a successful send can leave currentSession stale.
  // Keep the response messages for the effect pass that follows that send.
  const preserveMessagesAfterSendRef = useRef(false)
  const [tokenCount, setTokenCount] = useState<number>(0)
  const [charCount, setCharCount] = useState<number>(0)
  // Pending model override for when user changes model before a session exists
  const [pendingModelOverride, setPendingModelOverride] = useState<string | null>(null)

  // Fetch sessions for this notebook
  const {
    data: sessions = [],
    isLoading: loadingSessions,
    refetch: refetchSessions
  } = useQuery({
    queryKey: QUERY_KEYS.notebookChatSessions(notebookId),
    queryFn: () => chatApi.listSessions(notebookId),
    enabled: !!notebookId
  })

  // Fetch current session with messages
  const {
    data: currentSession,
    isLoading: loadingCurrentSession,
    refetch: refetchCurrentSession
  } = useQuery({
    queryKey: QUERY_KEYS.notebookChatSession(currentSessionId!),
    queryFn: () => chatApi.getSession(currentSessionId!),
    enabled: !!notebookId && !!currentSessionId
  })

  // Update messages when current session changes. Skipped while a send is in
  // flight: the session can load mid-send without the optimistic message, and
  // would hide it until the reply arrives (#1391).
  useEffect(() => {
    if (preserveMessagesAfterSendRef.current && !sendingRef.current) {
      preserveMessagesAfterSendRef.current = false
      return
    }
    if (currentSession?.messages && !sendingRef.current) {
      const loaded = currentSession.messages
      setMessages(prev => keepUnchangedMessages(prev, loaded))
    }
  }, [currentSession, isSending])

  // Auto-select most recent session when sessions are loaded
  useEffect(() => {
    if (sessions.length > 0 && !currentSessionId) {
      // Sessions are sorted by created date desc from API
      const mostRecentSession = sessions[0]
      setCurrentSessionId(mostRecentSession.id)
    }
  }, [sessions, currentSessionId])

  // Create session mutation
  const createSessionMutation = useMutation({
    mutationFn: (data: CreateNotebookChatSessionRequest) =>
      chatApi.createSession(data),
    onSuccess: (newSession) => {
      queryClient.invalidateQueries({
        queryKey: QUERY_KEYS.notebookChatSessions(notebookId)
      })
      setCurrentSessionId(newSession.id)
      toast.success(t('chat.sessionCreated'))
    },
    onError: (err: unknown) => {
      const error = err as { response?: { data?: { detail?: string } }, message?: string };
      toast.error(getApiErrorMessage(error.response?.data?.detail || error.message, (key) => t(key), 'apiErrors.failedToCreateSession'))
    }
  })

  // Update session mutation
  const updateSessionMutation = useMutation({
    mutationFn: ({ sessionId, data }: {
      sessionId: string
      data: UpdateNotebookChatSessionRequest
    }) => chatApi.updateSession(sessionId, data),
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: QUERY_KEYS.notebookChatSessions(notebookId)
      })
      queryClient.invalidateQueries({
        queryKey: QUERY_KEYS.notebookChatSession(currentSessionId!)
      })
      toast.success(t('chat.sessionUpdated'))
    },
    onError: (err: unknown) => {
      const error = err as { response?: { data?: { detail?: string } }, message?: string };
      toast.error(getApiErrorMessage(error.response?.data?.detail || error.message, (key) => t(key), 'apiErrors.failedToUpdateSession'))
    }
  })

  // Delete session mutation
  const deleteSessionMutation = useMutation({
    mutationFn: (sessionId: string) =>
      chatApi.deleteSession(sessionId),
    onSuccess: (_, deletedId) => {
      queryClient.invalidateQueries({
        queryKey: QUERY_KEYS.notebookChatSessions(notebookId)
      })
      if (currentSessionId === deletedId) {
        setCurrentSessionId(null)
        setMessages([])
      }
      toast.success(t('chat.sessionDeleted'))
    },
    onError: (err: unknown) => {
      const error = err as { response?: { data?: { detail?: string } }, message?: string };
      toast.error(getApiErrorMessage(error.response?.data?.detail || error.message, (key) => t(key), 'apiErrors.failedToDeleteSession'))
    }
  })

  // Build context from sources and notes based on user selections. The key
  // changes only when a selection really does (not on every re-render).
  const contextConfigKey = useMemo(
    () => JSON.stringify(contextConfigFor(sources, notes, contextSelections)),
    [sources, notes, contextSelections]
  )
  const buildContext = useCallback(async () => {
    // Call API to build context with actual content
    const response = await chatApi.buildContext({
      notebook_id: notebookId,
      context_config: JSON.parse(contextConfigKey) as ContextConfig
    })

    // Store token and char counts
    setTokenCount(response.token_count)
    setCharCount(response.char_count)

    return response.context
  }, [notebookId, contextConfigKey])

  // Send message (synchronous, no streaming)
  const sendMessage = useCallback(async (message: string, modelOverride?: string) => {
    // Mark sending before any await (including session creation) so the
    // composer and session switcher stay disabled for the whole send (#1597).
    sendingRef.current = true
    setIsSending(true)

    try {
      let sessionId = currentSessionId

      // Auto-create session if none exists
      if (!sessionId) {
        try {
          const defaultTitle = message.length > 30
            ? `${message.substring(0, 30)}...`
            : message
          const newSession = await chatApi.createSession({
            notebook_id: notebookId,
            title: defaultTitle,
            // Include pending model override when creating session
            model_override: pendingModelOverride ?? undefined
          })
          sessionId = newSession.id
          setCurrentSessionId(sessionId)
          // Clear pending model override now that it's applied to the session
          setPendingModelOverride(null)
          queryClient.invalidateQueries({
            queryKey: QUERY_KEYS.notebookChatSessions(notebookId)
          })
        } catch (err: unknown) {
          const error = err as { response?: { data?: { detail?: string } }, message?: string };
          toast.error(getApiErrorMessage(error.response?.data?.detail || error.message, (key) => t(key), 'apiErrors.failedToCreateSession'))
          return false
        }
      }

      // Add user message optimistically
      const userMessage: NotebookChatMessage = {
        id: `temp-${Date.now()}`,
        type: 'human',
        content: message,
        timestamp: new Date().toISOString()
      }
      setMessages(prev => [...prev, userMessage])

      // Build context and send message, streaming the reply as it's written
      const context = await buildContext()
      const request = {
        session_id: sessionId,
        message,
        context,
        model_override: modelOverride ?? (currentSession?.model_override ?? undefined)
      }
      const streamingId = `temp-stream-${Date.now()}`
      let streamed = ''
      let response: { session_id: string; messages: NotebookChatMessage[] }
      try {
        response = await chatApi.sendMessageStream(request, (text) => {
          streamed += text
          // Hide a citation that is still arriving ("[source:abc "half a quo").
          const partial = streamed.replace(/\[(?:source_insight|insight|note|source):[^\]]*$/, '')
          setMessages(prev =>
            prev.some(msg => msg.id === streamingId)
              ? prev.map(msg => (msg.id === streamingId ? { ...msg, content: partial } : msg))
              : [...prev, { id: streamingId, type: 'ai', content: partial, timestamp: new Date().toISOString() }]
          )
        })
      } catch (streamError: unknown) {
        // The server answered with an error, or the reply had started: the
        // turn really failed, so report it. Otherwise (streaming unavailable,
        // e.g. a proxy in between) fall back to the plain request once.
        const failure = streamError as { streamed?: boolean; status?: number; message?: string }
        if (failure.streamed || streamed || (failure.status && failure.status !== 404 && failure.status < 500)) {
          throw { message: failure.message }
        }
        setMessages(prev => prev.filter(msg => msg.id !== streamingId))
        response = await chatApi.sendMessage(request)
      }

      // Update messages with API response (unchanged ones keep their rendering)
      setMessages(prev => keepUnchangedMessages(prev, response.messages))
      preserveMessagesAfterSendRef.current = true

      // Refetch current session to get updated data
      await refetchCurrentSession()
      return true
    } catch (err: unknown) {
      const error = err as { response?: { data?: { detail?: string } }, message?: string };
      console.error('Error sending message:', error)
      toast.error(getApiErrorMessage(error.response?.data?.detail || error.message, (key) => t(key), 'apiErrors.failedToSendMessage'))
      // Remove optimistic message on error
      setMessages(prev => prev.filter(msg => !msg.id.startsWith('temp-')))
      return false
    } finally {
      sendingRef.current = false
      setIsSending(false)
    }
  }, [
    notebookId,
    currentSessionId,
    currentSession,
    pendingModelOverride,
    buildContext,
    refetchCurrentSession,
    queryClient,
    t
  ])

  // Switch session
  const switchSession = useCallback((sessionId: string) => {
    setCurrentSessionId(sessionId)
  }, [])

  // Create session
  const createSession = useCallback((title?: string) => {
    return createSessionMutation.mutate({
      notebook_id: notebookId,
      title
    })
  }, [createSessionMutation, notebookId])

  // Update session
  const updateSession = useCallback((sessionId: string, data: UpdateNotebookChatSessionRequest) => {
    return updateSessionMutation.mutate({
      sessionId,
      data
    })
  }, [updateSessionMutation])

  // Delete session
  const deleteSession = useCallback((sessionId: string) => {
    return deleteSessionMutation.mutate(sessionId)
  }, [deleteSessionMutation])

  // Set model override - handles both existing sessions and pending state
  const setModelOverride = useCallback((model: string | null) => {
    if (currentSessionId) {
      // Session exists - update it directly
      updateSessionMutation.mutate({
        sessionId: currentSessionId,
        data: { model_override: model }
      })
    } else {
      // No session yet - store as pending
      setPendingModelOverride(model)
    }
  }, [currentSessionId, updateSessionMutation])

  // Update token/char counts when context selections change. Opening a
  // notebook changes them several times in quick succession (sources, notes,
  // then their selections arrive), and each count builds the whole context on
  // the server, so wait until they settle.
  useEffect(() => {
    const timer = setTimeout(() => {
      buildContext().catch(error => console.error('Error updating context counts:', error))
    }, 300)
    return () => clearTimeout(timer)
  }, [buildContext])

  // Until the open conversation's messages are in, show neither the empty
  // "start a conversation" state nor an empty list.
  const loadingMessages =
    loadingSessions ||
    (sessions.length > 0 && !currentSessionId) ||
    (!!currentSessionId &&
      messages.length === 0 &&
      (loadingCurrentSession || (currentSession?.messages?.length ?? 0) > 0))

  return {
    // State
    sessions,
    currentSession: currentSession || sessions.find(s => s.id === currentSessionId),
    currentSessionId,
    messages,
    isSending,
    loadingSessions,
    loadingMessages,
    tokenCount,
    charCount,
    pendingModelOverride,

    // Actions
    createSession,
    updateSession,
    deleteSession,
    switchSession,
    sendMessage,
    setModelOverride,
    refetchSessions
  }
}
