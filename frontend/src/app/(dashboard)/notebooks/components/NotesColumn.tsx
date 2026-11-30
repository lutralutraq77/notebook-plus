'use client'

import { useState } from 'react'
import { NoteResponse, SourceListResponse } from '@/lib/types/api'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Plus, StickyNote, Bot, User, EllipsisVertical, Trash2, Brain, PenLine, PanelLeftClose } from 'lucide-react'
import { HeaderButton } from '@/components/layout/HeaderBar'
import { useIsDesktop } from '@/lib/hooks/use-media-query'
import { GenerateStudyDialog, STUDY_KIND_ICONS } from '@/components/study/GenerateStudyDialog'
import { StudyNoteDialog } from '@/components/study/StudyNoteDialog'
import { studyKindLabelKey } from '@/lib/study/labels'
import { LoadingSpinner } from '@/components/common/LoadingSpinner'
import { EmptyState } from '@/components/common/EmptyState'
import { NoteEditorDialog } from './NoteEditorDialog'
import { getDateLocale } from '@/lib/utils/date-locale'
import { cn } from '@/lib/utils'
import { formatDistanceToNow } from 'date-fns'
import { ContextToggle } from '@/components/common/ContextToggle'
import type { NoteContextMode } from '../[id]/page'
import type { NoteContextDefault } from '@/lib/utils/source-context'
import { useDeleteNote } from '@/lib/hooks/use-notes'
import { ConfirmDialog } from '@/components/common/ConfirmDialog'
import { CollapsibleColumn, PaneHeader } from '@/components/notebooks/CollapsibleColumn'
import { useNotebookColumnsStore } from '@/lib/stores/notebook-columns-store'
import { useTranslation } from '@/lib/hooks/use-translation'

interface NotesColumnProps {
  notes?: NoteResponse[]
  isLoading: boolean
  notebookId: string
  sources?: SourceListResponse[]
  contextSelections?: Record<string, NoteContextMode>
  onContextModeChange?: (noteId: string, mode: NoteContextMode) => void
  onBulkContextModeChange?: (action: NoteContextDefault) => void
}

export function NotesColumn({
  notes,
  isLoading,
  notebookId,
  sources = [],
  contextSelections,
  onContextModeChange,
  onBulkContextModeChange
}: NotesColumnProps) {
  const { t, language } = useTranslation()
  const [editorOpen, setEditorOpen] = useState(false)
  const [editingNote, setEditingNote] = useState<NoteResponse | undefined>()
  const [deleteDialogOpen, setDeleteDialogOpen] = useState(false)
  const [noteToDelete, setNoteToDelete] = useState<string | null>(null)
  const [generateOpen, setGenerateOpen] = useState(false)
  const [studyNoteId, setStudyNoteId] = useState<string | null>(null)

  const deleteNote = useDeleteNote()

  // Collapsible column state
  const { notesCollapsed, toggleNotes } = useNotebookColumnsStore()
  const notesLabel = t('common.notes')
  const isDesktop = useIsDesktop()
  const hasNotes = !!notes && notes.length > 0

  const handleDeleteClick = (noteId: string) => {
    setNoteToDelete(noteId)
    setDeleteDialogOpen(true)
  }

  const handleOpenEditor = (note?: NoteResponse) => {
    setEditingNote(note)
    setEditorOpen(true)
  }

  const handleOpenNote = (note: NoteResponse) => {
    if (note.kind) setStudyNoteId(note.id)
    else handleOpenEditor(note)
  }

  const handleDeleteConfirm = async () => {
    if (!noteToDelete) return

    try {
      await deleteNote.mutateAsync(noteToDelete)
      setDeleteDialogOpen(false)
      setNoteToDelete(null)
    } catch (error) {
      console.error('Failed to delete note:', error)
    }
  }

  return (
    <>
      <CollapsibleColumn
        isCollapsed={notesCollapsed}
        onToggle={toggleNotes}
        collapsedIcon={StickyNote}
        collapsedLabel={notesLabel}
      >
        <Card className="h-full flex flex-col flex-1 gap-0 overflow-hidden py-0">
          <PaneHeader title={notesLabel} markerClass="bg-gold">
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <HeaderButton label={t('notebooks.addNote')} icon={Plus} />
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="w-56">
                <DropdownMenuItem onSelect={() => handleOpenEditor()} className="gap-2">
                  <PenLine className="h-4 w-4" />
                  {t('common.writeNote')}
                </DropdownMenuItem>
                <DropdownMenuItem onSelect={() => setGenerateOpen(true)} className="gap-2">
                  <Brain className="h-4 w-4" />
                  {t('study.generateTitle')}
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
            {(isDesktop || (hasNotes && onBulkContextModeChange)) && (
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <HeaderButton label={t('common.moreActions')} icon={EllipsisVertical} />
                </DropdownMenuTrigger>
                <DropdownMenuContent align="end" className="w-60">
                  {hasNotes && onBulkContextModeChange && (
                    <>
                      <DropdownMenuItem onSelect={() => onBulkContextModeChange('include')}>
                        {t('sources.includeAllInContext')}
                      </DropdownMenuItem>
                      <DropdownMenuItem onSelect={() => onBulkContextModeChange('exclude')}>
                        {t('sources.excludeAllFromContext')}
                      </DropdownMenuItem>
                    </>
                  )}
                  {isDesktop && (
                    <>
                      {hasNotes && onBulkContextModeChange && <DropdownMenuSeparator />}
                      <DropdownMenuItem onSelect={toggleNotes} className="gap-2">
                        <PanelLeftClose className="h-4 w-4" />
                        {t('notebooks.collapseColumn')}
                      </DropdownMenuItem>
                    </>
                  )}
                </DropdownMenuContent>
              </DropdownMenu>
            )}
          </PaneHeader>

          <CardContent className="flex-1 overflow-y-auto min-h-0 p-3">
            {isLoading ? (
              <div className="flex items-center justify-center py-8">
                <LoadingSpinner />
              </div>
            ) : !notes || notes.length === 0 ? (
              <EmptyState
                icon={StickyNote}
                title={t('notebooks.noNotesYet')}
                description={t('sources.createFirstNote')}
              />
            ) : (
              <div className="space-y-2">
                {notes.map((note) => (
                  <div
                    key={note.id}
                    className="group flex cursor-pointer gap-3 rounded-md border bg-card p-3 card-hover"
                    onClick={() => handleOpenNote(note)}
                  >
                    {(() => {
                      const KindIcon = note.kind ? STUDY_KIND_ICONS[note.kind] : undefined
                      if (KindIcon) return <KindIcon className="mt-0.5 h-4 w-4 shrink-0 text-teal" />
                      return note.note_type === 'ai' ? (
                        <Bot className="mt-0.5 h-4 w-4 shrink-0 text-teal" />
                      ) : (
                        <User className="mt-0.5 h-4 w-4 shrink-0 text-muted-foreground" />
                      )
                    })()}
                    <div className="min-w-0 flex-1">
                      <h4 className={cn('text-sm font-medium break-words', !note.title && 'text-muted-foreground')}>
                        {note.title || t('sources.untitledNote')}
                      </h4>
                      <p className="mt-0.5 truncate text-xs text-muted-foreground">
                        {studyKindLabelKey(note.kind)
                          ? t(studyKindLabelKey(note.kind) as string)
                          : note.note_type === 'ai' ? t('common.aiGenerated') : t('common.human')}
                        {' · '}
                        {formatDistanceToNow(new Date(note.updated), { addSuffix: true, locale: getDateLocale(language) })}
                      </p>
                      {note.content && !note.kind && (
                        <p className="mt-1.5 line-clamp-2 text-sm text-muted-foreground break-words">{note.content}</p>
                      )}
                    </div>
                    <div className="flex shrink-0 items-start gap-0.5" onClick={(event) => event.stopPropagation()}>
                      {onContextModeChange && contextSelections?.[note.id] && (
                        <ContextToggle
                          mode={contextSelections[note.id]}
                          hasInsights={false}
                          onChange={(mode) => onContextModeChange(note.id, mode)}
                        />
                      )}
                      <DropdownMenu>
                        <DropdownMenuTrigger asChild>
                          <Button
                            variant="ghost"
                            size="sm"
                            className="h-8 w-8 p-0 text-muted-foreground"
                            aria-label={t('common.actions')}
                          >
                            <EllipsisVertical className="h-4 w-4" />
                          </Button>
                        </DropdownMenuTrigger>
                        <DropdownMenuContent align="end" className="w-48">
                          <DropdownMenuItem
                            onSelect={() => handleDeleteClick(note.id)}
                            className="text-destructive focus:text-destructive"
                          >
                            <Trash2 className="h-4 w-4 mr-2" />
                            {t('notebooks.deleteNote')}
                          </DropdownMenuItem>
                        </DropdownMenuContent>
                      </DropdownMenu>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </CollapsibleColumn>

      <NoteEditorDialog
        open={editorOpen}
        onOpenChange={(open) => {
          setEditorOpen(open)
          if (!open) {
            setEditingNote(undefined)
          }
        }}
        notebookId={notebookId}
        note={editingNote}
      />

      {generateOpen && (
        <GenerateStudyDialog
          open={generateOpen}
          onOpenChange={setGenerateOpen}
          notebookId={notebookId}
          sources={sources}
          onCreated={(note) => setStudyNoteId(note.id)}
        />
      )}

      {studyNoteId && (
        <StudyNoteDialog
          noteId={studyNoteId}
          onOpenChange={(open) => {
            if (!open) setStudyNoteId(null)
          }}
          onEdit={(note) => {
            setStudyNoteId(null)
            handleOpenEditor(note)
          }}
        />
      )}

      <ConfirmDialog
        open={deleteDialogOpen}
        onOpenChange={setDeleteDialogOpen}
        title={t('notebooks.deleteNote')}
        description={t('notebooks.deleteNoteConfirm')}
        confirmText={t('common.delete')}
        onConfirm={handleDeleteConfirm}
        isLoading={deleteNote.isPending}
        confirmVariant="destructive"
      />
    </>
  )
}
