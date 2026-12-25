'use client'

import { useState, useEffect } from 'react'
import { AppShell } from '@/components/layout/AppShell'
import { NotebookMenu } from '../components/NotebookHeader'
import { HeaderButton } from '@/components/layout/HeaderBar'
import { ReferenceTitlesProvider } from '@/lib/hooks/use-reference-titles'
import { SourcesColumn } from '../components/SourcesColumn'
import { NotesColumn } from '../components/NotesColumn'
import { ChatColumn } from '../components/ChatColumn'
import { useRouteId } from '@/lib/hooks/use-route-id'
import { useNotebook } from '@/lib/hooks/use-notebooks'
import { useNotebookSources } from '@/lib/hooks/use-sources'
import { useNotes } from '@/lib/hooks/use-notes'
import { LoadingSpinner } from '@/components/common/LoadingSpinner'
import { useNotebookColumnsStore } from '@/lib/stores/notebook-columns-store'
import { useIsDesktop } from '@/lib/hooks/use-media-query'
import { useTranslation } from '@/lib/hooks/use-translation'
import { cn } from '@/lib/utils'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { ArrowLeft, Book, FileText, StickyNote, MessageSquare } from 'lucide-react'
import { useRouter } from 'next/navigation'
import { EmptyState } from '@/components/common/EmptyState'
import {
  applyBulkSourceContext,
  applyBulkNoteContext,
  computeSourceSelections,
  computeNoteSelections,
  type SourceContextDefault,
  type SourceBulkAction,
  type NoteContextDefault,
} from '@/lib/utils/source-context'

// Re-exported from the shared types module for backward compatibility; several
// components historically import these from this route file.
import type { ContextMode, ContextSelections, NoteContextMode } from '@/lib/types/notebook-context'
export type { ContextMode, ContextSelections, NoteContextMode }

export default function NotebookPage() {
  const { t } = useTranslation()
  const router = useRouter()
  const notebookId = useRouteId()

  const { data: notebook, isLoading: notebookLoading } = useNotebook(notebookId)
  const {
    sources,
    isLoading: sourcesLoading,
    refetch: refetchSources,
    hasNextPage,
    isFetchingNextPage,
    fetchNextPage,
  } = useNotebookSources(notebookId)
  const { data: notes, isLoading: notesLoading } = useNotes(notebookId)

  // Get collapse states for dynamic layout
  const { sourcesCollapsed, notesCollapsed } = useNotebookColumnsStore()

  // Detect desktop to avoid double-mounting ChatColumn
  const isDesktop = useIsDesktop()

  // Mobile tab state (Sources, Notes, or Chat)
  const [mobileActiveTab, setMobileActiveTab] = useState<'notes' | 'sources' | 'chat'>('chat')

  // Context selection state
  const [contextSelections, setContextSelections] = useState<ContextSelections>({
    sources: {},
    notes: {}
  })

  // The default context mode applied to sources as they load. A bulk
  // include/exclude updates this so sources loaded later via pagination follow
  // the same intent instead of reverting to "included" (#223/#915).
  const [sourceContextDefault, setSourceContextDefault] = useState<SourceContextDefault>('include')

  // Same idea for notes loaded later (notes are binary: included/off).
  const [noteContextDefault, setNoteContextDefault] = useState<NoteContextDefault>('include')

  // Initialize and update selections when sources load or change
  useEffect(() => {
    if (sources && sources.length > 0) {
      setContextSelections(prev => ({
        ...prev,
        sources: computeSourceSelections(prev.sources, sources, sourceContextDefault),
      }))
    }
  }, [sources, sourceContextDefault])

  useEffect(() => {
    if (notes && notes.length > 0) {
      setContextSelections(prev => ({
        ...prev,
        notes: computeNoteSelections(prev.notes, notes, noteContextDefault),
      }))
    }
  }, [notes, noteContextDefault])

  const handleSourceContextModeChange = (sourceId: string, mode: ContextMode) => {
    setContextSelections(prev => ({
      ...prev,
      sources: {
        ...prev.sources,
        [sourceId]: mode
      }
    }))
  }

  const handleNoteContextModeChange = (noteId: string, mode: NoteContextMode) => {
    setContextSelections(prev => ({
      ...prev,
      notes: {
        ...prev.notes,
        [noteId]: mode
      }
    }))
  }

  // Bulk-apply a context action (insights-only / full / exclude) to every
  // source at once (#223). Also records the action as the default for sources
  // loaded later (#915).
  const handleBulkSourceContext = (action: SourceBulkAction) => {
    setSourceContextDefault(action)
    setContextSelections(prev => ({
      ...prev,
      sources: applyBulkSourceContext(prev.sources, sources ?? [], action),
    }))
  }

  // Bulk include/exclude every note from the chat context at once (#223).
  const handleBulkNoteContext = (action: NoteContextDefault) => {
    setNoteContextDefault(action)
    setContextSelections(prev => ({
      ...prev,
      notes: applyBulkNoteContext(prev.notes, notes ?? [], action),
    }))
  }

  const back = (
    <HeaderButton label={t('navigation.notebooks')} icon={ArrowLeft} onClick={() => router.push('/notebooks')} />
  )

  if (notebookLoading) {
    return (
      <AppShell title="" start={back}>
        <div className="flex flex-1 items-center justify-center">
          <LoadingSpinner size="lg" />
        </div>
      </AppShell>
    )
  }

  if (!notebook) {
    return (
      <AppShell title={t('notebooks.notFound')} start={back}>
        <EmptyState icon={Book} title={t('notebooks.notFound')} description={t('notebooks.notFoundDesc')} />
      </AppShell>
    )
  }

  // The desktop columns (the phone tabs build their own).
  const sourcesPane = (
    <SourcesColumn
      sources={sources}
      isLoading={sourcesLoading}
      notebookId={notebookId}
      notebookName={notebook?.name}
      onRefresh={refetchSources}
      contextSelections={contextSelections.sources}
      onContextModeChange={handleSourceContextModeChange}
      onBulkContextModeChange={handleBulkSourceContext}
      hasNextPage={hasNextPage}
      isFetchingNextPage={isFetchingNextPage}
      fetchNextPage={fetchNextPage}
    />
  )
  const notesPane = (
    <NotesColumn
      notes={notes}
      isLoading={notesLoading}
      notebookId={notebookId}
      notebookName={notebook?.name}
      sources={sources}
      contextSelections={contextSelections.notes}
      onContextModeChange={handleNoteContextModeChange}
      onBulkContextModeChange={handleBulkNoteContext}
    />
  )

  const subtitle = [notebook.archived ? t('notebooks.archived') : '', notebook.description ?? '']
    .filter(Boolean)
    .join(' · ')

  return (
    // Citation reference lists name this notebook's sources and notes.
    <ReferenceTitlesProvider items={[...(sources ?? []), ...(notes ?? [])]}>
      <AppShell
        title={notebook.name}
        subtitle={subtitle || undefined}
        start={back}
        end={<NotebookMenu notebook={notebook} />}
      >
        <div className="flex flex-col flex-1 min-h-0">
          <div className="flex-1 p-3 sm:p-4 overflow-x-auto flex flex-col">
            {/* Mobile: Tabbed interface (Notes, Sources, Chat) - only render on mobile to avoid double-mounting */}
            {!isDesktop && (
              <>
                <div className="lg:hidden mb-3">
                  <Tabs value={mobileActiveTab} onValueChange={(value) => setMobileActiveTab(value as 'notes' | 'sources' | 'chat')}>
                    <TabsList className="grid w-full grid-cols-3">
                      <TabsTrigger value="notes" className="gap-2">
                        <StickyNote className="h-4 w-4" />
                        {t('common.notes')}
                      </TabsTrigger>
                      <TabsTrigger value="sources" className="gap-2">
                        <FileText className="h-4 w-4" />
                        {t('navigation.sources')}
                      </TabsTrigger>
                      <TabsTrigger value="chat" className="gap-2">
                        <MessageSquare className="h-4 w-4" />
                        {t('common.chat')}
                      </TabsTrigger>
                    </TabsList>
                  </Tabs>
                </div>

                {/* Mobile: Show only active tab */}
                <div className="flex-1 overflow-hidden lg:hidden">
                  {mobileActiveTab === 'sources' && (
                    <SourcesColumn
                      sources={sources}
                      isLoading={sourcesLoading}
                      notebookId={notebookId}
                      notebookName={notebook?.name}
                      onRefresh={refetchSources}
                      contextSelections={contextSelections.sources}
                      onContextModeChange={handleSourceContextModeChange}
                      onBulkContextModeChange={handleBulkSourceContext}
                      hasNextPage={hasNextPage}
                      isFetchingNextPage={isFetchingNextPage}
                      fetchNextPage={fetchNextPage}
                    />
                  )}
                  {mobileActiveTab === 'notes' && (
                    <NotesColumn
                      notes={notes}
                      isLoading={notesLoading}
                      notebookId={notebookId}
                      notebookName={notebook?.name}
                      sources={sources}
                      contextSelections={contextSelections.notes}
                      onContextModeChange={handleNoteContextModeChange}
                      onBulkContextModeChange={handleBulkNoteContext}
                    />
                  )}
                  {mobileActiveTab === 'chat' && (
                    <ChatColumn
                      notebookId={notebookId}
                      contextSelections={contextSelections}
                      sources={sources}
                      sourcesLoading={sourcesLoading}
                    />
                  )}
                </div>
              </>
            )}

            {/* Desktop: Collapsible columns layout */}
            <div className={cn(
              'hidden lg:flex h-full min-h-0 gap-4 transition-all duration-150',
              'flex-row'
            )}>
              {/* Notes, then Sources; when only one is open, it comes first. A
                  collapsed pane is a small button in a slim rail; when both are
                  collapsed they share one rail. */}
              {sourcesCollapsed && notesCollapsed ? (
                <div className="flex w-10 flex-none flex-col gap-1">
                  {notesPane}
                  {sourcesPane}
                </div>
              ) : (
                // The keys let a pane change places without losing its state.
                (notesCollapsed ? ['sources', 'notes'] : ['notes', 'sources']).map((pane) => {
                  const collapsed = pane === 'notes' ? notesCollapsed : sourcesCollapsed
                  return (
                    <div
                      key={pane}
                      className={cn('transition-all duration-150', collapsed ? 'w-10 flex-none' : 'flex-none basis-1/3')}
                    >
                      {pane === 'notes' ? notesPane : sourcesPane}
                    </div>
                  )
                })
              )}

              {/* Chat Column - always expanded, takes remaining space */}
              <div className="transition-all duration-150 flex-1 min-w-0">
                <ChatColumn
                  notebookId={notebookId}
                  contextSelections={contextSelections}
                  sources={sources}
                  sourcesLoading={sourcesLoading}
                />
              </div>
            </div>
          </div>
        </div>
      </AppShell>
    </ReferenceTitlesProvider>
  )
}
