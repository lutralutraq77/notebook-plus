import apiClient from './client'
import { getAuthToken } from '@/lib/auth-token'
import {
  NotebookChatSession,
  NotebookChatSessionWithMessages,
  CreateNotebookChatSessionRequest,
  UpdateNotebookChatSessionRequest,
  SendNotebookChatMessageRequest,
  NotebookChatMessage,
  BuildContextRequest,
  BuildContextResponse,
} from '@/lib/types/api'

export const chatApi = {
  // Session management
  listSessions: async (notebookId: string) => {
    const response = await apiClient.get<NotebookChatSession[]>(
      `/chat/sessions`,
      { params: { notebook_id: notebookId } }
    )
    return response.data
  },

  createSession: async (data: CreateNotebookChatSessionRequest) => {
    const response = await apiClient.post<NotebookChatSession>(
      `/chat/sessions`,
      data
    )
    return response.data
  },

  getSession: async (sessionId: string) => {
    const response = await apiClient.get<NotebookChatSessionWithMessages>(
      `/chat/sessions/${sessionId}`
    )
    return response.data
  },

  updateSession: async (sessionId: string, data: UpdateNotebookChatSessionRequest) => {
    const response = await apiClient.put<NotebookChatSession>(
      `/chat/sessions/${sessionId}`,
      data
    )
    return response.data
  },

  deleteSession: async (sessionId: string) => {
    await apiClient.delete(`/chat/sessions/${sessionId}`)
  },

  // Messaging (synchronous, no streaming)
  sendMessage: async (data: SendNotebookChatMessageRequest) => {
    const response = await apiClient.post<{
      session_id: string
      messages: NotebookChatMessage[]
    }>(
      `/chat/execute`,
      data
    )
    return response.data
  },

  /**
   * Send a message and stream the reply (Server-Sent Events). Calls onToken
   * with each piece of text as it arrives and resolves with the saved
   * conversation, whose last message is the final reply (citations checked).
   * Rejects with an Error whose `status` is set for server-side errors.
   */
  sendMessageStream: async (
    data: SendNotebookChatMessageRequest,
    onToken: (text: string) => void
  ): Promise<{ session_id: string; messages: NotebookChatMessage[] }> => {
    const token = getAuthToken()
    // Relative URL: goes through the Next.js /api rewrite, like source chat.
    const response = await fetch('/api/chat/execute/stream', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(token && { Authorization: `Bearer ${token}` }),
      },
      body: JSON.stringify(data),
    })
    if (!response.ok || !response.body) {
      const error = new Error(`HTTP error! status: ${response.status}`) as Error & { status?: number }
      error.status = response.status
      throw error
    }
    const reader = response.body.getReader()
    const decoder = new TextDecoder()
    let buffer = ''
    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split('\n')
      // Keep the last, possibly incomplete, line for the next read.
      buffer = lines.pop() || ''
      for (const line of lines) {
        if (!line.startsWith('data: ')) continue
        let event: { type: string; text?: string; message?: string; status?: number; session_id?: string; messages?: NotebookChatMessage[] }
        try {
          event = JSON.parse(line.slice(6))
        } catch {
          continue
        }
        if (event.type === 'token' && event.text) onToken(event.text)
        else if (event.type === 'done') return { session_id: event.session_id ?? data.session_id, messages: event.messages ?? [] }
        else if (event.type === 'error') {
          const error = new Error(event.message || 'Chat failed') as Error & { status?: number; streamed?: boolean }
          error.status = event.status
          error.streamed = true
          throw error
        }
      }
    }
    throw new Error('The reply stream ended unexpectedly')
  },

  buildContext: async (data: BuildContextRequest) => {
    const response = await apiClient.post<BuildContextResponse>(
      `/chat/context`,
      data
    )
    return response.data
  },
}

export default chatApi
