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
import { Plus, StickyNote, Bot, User, EllipsisVertical, Sparkles } from 'lucide-react'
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
import { formatDistanceToNowStrict } from 'date-fns'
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

  // Study notes open in the viewer, plain notes in the editor.
  const openIndex = studyNoteId && notes ? notes.findIndex((n) => n.id === studyNoteId) : -1
  const stepTo = (index: number) => {
    const target = notes?.[index]
    if (!target) return
    if (target.kind) setStudyNoteId(target.id)
    else {
      setStudyNoteId(null)
      handleOpenEditor(target)
    }
  }

  // ↑/↓ move between notes, Enter/Space opens (the rows are buttons).
  const handleListKeyDown = (event: React.KeyboardEvent<HTMLUListElement>) => {
    if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return
    const rows = Array.from(event.currentTarget.querySelectorAll<HTMLElement>('[data-note-row]'))
    const current = rows.indexOf(document.activeElement as HTMLElement)
    if (current === -1) return
    event.preventDefault()
    rows[Math.max(0, Math.min(rows.length - 1, current + (event.key === 'ArrowDown' ? 1 : -1)))]?.focus()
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
            <HeaderButton label={t('common.writeNote')} icon={Plus} onClick={() => handleOpenEditor()} />
            <HeaderButton label={t('study.generateTitle')} icon={Sparkles} onClick={() => setGenerateOpen(true)} />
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
                      <DropdownMenuItem onSelect={toggleNotes}>{t('notebooks.collapseColumn')}</DropdownMenuItem>
                    </>
                  )}
                </DropdownMenuContent>
              </DropdownMenu>
            )}
          </PaneHeader>

          <CardContent className="flex-1 overflow-y-auto min-h-0 p-2">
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
              <ul className="space-y-px" onKeyDown={handleListKeyDown} aria-label={notesLabel}>
                {notes.map((note) => {
                  const KindIcon = (note.kind && STUDY_KIND_ICONS[note.kind]) || (note.note_type === 'ai' ? Bot : User)
                  const kindLabel = studyKindLabelKey(note.kind)
                    ? t(studyKindLabelKey(note.kind) as string)
                    : note.note_type === 'ai' ? t('common.aiGenerated') : t('common.human')
                  const age = formatDistanceToNowStrict(new Date(note.updated), { locale: getDateLocale(language) })
                  // An untitled plain note is named by its first line.
                  const title = note.title || note.content?.split('\n').find((line) => line.trim())?.trim() || t('sources.untitledNote')
                  const isOpen = note.id === studyNoteId || (editorOpen && note.id === editingNote?.id)
                  return (
                    <li
                      key={note.id}
                      className={cn(
                        'group flex h-9 items-center gap-1 rounded-md pr-1 transition-colors',
                        isOpen ? 'bg-gold-tint' : 'hover:bg-foreground/[0.05] focus-within:bg-foreground/[0.05]'
                      )}
                    >
                      <button
                        type="button"
                        data-note-row
                        onClick={() => handleOpenNote(note)}
                        title={`${kindLabel} · ${age}`}
                        className="flex h-full min-w-0 flex-1 items-center gap-2.5 rounded-md pl-2.5 text-left outline-none focus-visible:ring-2 focus-visible:ring-ring/60"
                      >
                        <KindIcon
                          className={cn('h-4 w-4 shrink-0', note.kind || note.note_type === 'ai' ? 'text-teal' : 'text-muted-foreground')}
                          aria-hidden
                        />
                        <span className="sr-only">{kindLabel}: </span>
                        <span className={cn('min-w-0 flex-1 truncate text-sm', !note.title && !note.content && 'text-muted-foreground')}>
                          {title}
                        </span>
                        <span className="shrink-0 text-xs tabular-nums text-muted-foreground">{age}</span>
                      </button>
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
                            className="h-7 w-7 p-0 text-muted-foreground opacity-0 transition-opacity group-hover:opacity-100 group-focus-within:opacity-100 focus-visible:opacity-100 data-[state=open]:opacity-100 pointer-coarse:opacity-100"
                            aria-label={t('common.actions')}
                          >
                            <EllipsisVertical className="h-4 w-4" />
                          </Button>
                        </DropdownMenuTrigger>
                        <DropdownMenuContent align="end">
                          <DropdownMenuItem
                            onSelect={() => handleDeleteClick(note.id)}
                            className="text-destructive focus:text-destructive"
                          >
                            {t('notebooks.deleteNote')}
                          </DropdownMenuItem>
                        </DropdownMenuContent>
                      </DropdownMenu>
                    </li>
                  )
                })}
              </ul>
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
          initialNote={openIndex >= 0 ? notes?.[openIndex] : undefined}
          onPrevious={openIndex > 0 ? () => stepTo(openIndex - 1) : undefined}
          onNext={openIndex >= 0 && notes && openIndex < notes.length - 1 ? () => stepTo(openIndex + 1) : undefined}
          position={openIndex >= 0 && notes ? `${openIndex + 1} / ${notes.length}` : undefined}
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
