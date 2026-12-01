'use client'

import { useRouter, useParams } from 'next/navigation'
import { useCallback } from 'react'
import { ArrowLeft } from 'lucide-react'
import { AppShell } from '@/components/layout/AppShell'
import { HeaderButton } from '@/components/layout/HeaderBar'
import { useSourceChat } from '@/lib/hooks/use-source-chat'
import { ChatPanel } from '@/components/sources/ChatPanel'
import { useNavigation } from '@/lib/hooks/use-navigation'
import { SourceDetailContent } from '@/components/sources/SourceDetailContent'
import { useSource } from '@/lib/hooks/use-sources'
import { ReferenceTitlesProvider } from '@/lib/hooks/use-reference-titles'

export default function SourceDetailPage() {
  const router = useRouter()
  const params = useParams()
  const sourceId = params?.id ? decodeURIComponent(params.id as string) : ''
  const navigation = useNavigation()

  // Initialize source chat
  const chat = useSourceChat(sourceId)
  // Same query as the source detail below (shared cache): names this source in citation lists.
  const { data: source } = useSource(sourceId)

  const handleBack = useCallback(() => {
    const returnPath = navigation.getReturnPath()
    router.push(returnPath)
    navigation.clearReturnTo()
  }, [navigation, router])

  return (
    // The source title (editable) and its menu sit at the top of the content.
    <ReferenceTitlesProvider items={source ? [{ id: source.id, title: source.title }] : []}>
      <AppShell
        title=""
        start={<HeaderButton label={navigation.getReturnLabel()} icon={ArrowLeft} onClick={handleBack} />}
      >
        {/* Main content: Source detail + Chat */}
        <div className="flex-1 grid min-h-0 gap-4 lg:grid-cols-[2fr_1fr] overflow-hidden p-3 sm:p-4">
          {/* Left column - Source detail */}
          <div className="overflow-y-auto min-h-0 px-2 sm:px-4">
            <SourceDetailContent
              sourceId={sourceId}
              showChatButton={false}
              onClose={handleBack}
            />
          </div>

          {/* Right column - Chat */}
          <div className="min-h-0">
            <ChatPanel
              messages={chat.messages}
              isStreaming={chat.isStreaming}
              contextIndicators={chat.contextIndicators}
              onSendMessage={(message, model) => chat.sendMessage(message, model)}
              modelOverride={chat.currentSession?.model_override}
              onModelChange={(model) => {
                if (chat.currentSessionId) {
                  chat.updateSession(chat.currentSessionId, { model_override: model })
                }
              }}
              sessions={chat.sessions}
              currentSessionId={chat.currentSessionId}
              onCreateSession={(title) => chat.createSession({ title })}
              onSelectSession={chat.switchSession}
              onUpdateSession={(sessionId, title) => chat.updateSession(sessionId, { title })}
              onDeleteSession={chat.deleteSession}
              loadingSessions={chat.loadingSessions}
            />
          </div>
        </div>
      </AppShell>
    </ReferenceTitlesProvider>
  )
}
