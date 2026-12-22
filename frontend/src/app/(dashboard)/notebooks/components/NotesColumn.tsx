'use client'

import { useMemo, useState } from 'react'
import { NoteResponse, SourceListResponse } from '@/lib/types/api'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Plus, StickyNote, Bot, User, EllipsisVertical, Sparkles, ChevronRight } from 'lucide-react'
import { HeaderButton } from '@/components/layout/HeaderBar'
import { useIsDesktop } from '@/lib/hooks/use-media-query'
import { GenerateStudyDialog, STUDY_KIND_ICONS } from '@/components/study/GenerateStudyDialog'
import { StudyNoteDialog } from '@/components/study/StudyNoteDialog'
import { RecurringMistakesDialog } from '@/components/study/RecurringMistakesDialog'
import { studyKindLabelKey } from '@/lib/study/labels'
import { groupNotes, NOTE_GROUP_LABEL_KEYS } from '@/lib/study/note-groups'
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
  notebookName?: string
  sources?: SourceListResponse[]
  contextSelections?: Record<string, NoteContextMode>
  onContextModeChange?: (noteId: string, mode: NoteContextMode) => void
  onBulkContextModeChange?: (action: NoteContextDefault) => void
}

export function NotesColumn({
  notes,
  isLoading,
  notebookId,
  notebookName,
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
  const [mistakesOpen, setMistakesOpen] = useState(false)
  const [studyNoteId, setStudyNoteId] = useState<string | null>(null)

  const deleteNote = useDeleteNote()

  // Collapsible column state
  const { notesCollapsed, toggleNotes, collapsedNoteGroups = [], setNoteGroupOpen } = useNotebookColumnsStore()
  const notesLabel = t('common.notes')
  const isDesktop = useIsDesktop()
  const hasNotes = !!notes && notes.length > 0
  const hasQuiz = !!notes?.some((note) => note.kind === 'quiz')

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

  // Categories (by kind, then plain notes by author); one category shows as a flat list.
  const groups = useMemo(() => groupNotes(notes ?? []), [notes])
  const showGroups = groups.length > 1
  const ordered = useMemo(() => groups.flatMap((group) => group.notes), [groups])
  const isGroupOpen = (key: string) => !collapsedNoteGroups.includes(key)

  // Study notes open in the viewer, plain notes in the editor; previous/next
  // follow the order on screen.
  const openIndex = studyNoteId ? ordered.findIndex((n) => n.id === studyNoteId) : -1
  const stepTo = (index: number) => {
    const target = ordered[index]
    if (!target) return
    if (target.kind) setStudyNoteId(target.id)
    else {
      setStudyNoteId(null)
      handleOpenEditor(target)
    }
  }

  // ↑/↓ move between category headers and notes, Enter/Space opens or toggles,
  // ←/→ on a header close/open its category (as in a tree).
  const handleListKeyDown = (event: React.KeyboardEvent<HTMLUListElement>) => {
    const active = document.activeElement as HTMLElement | null
    const groupKey = active?.dataset.noteGroup
    if (groupKey && (event.key === 'ArrowLeft' || event.key === 'ArrowRight')) {
      event.preventDefault()
      setNoteGroupOpen(groupKey, event.key === 'ArrowRight')
      return
    }
    if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return
    const items = Array.from(
      event.currentTarget.querySelectorAll<HTMLElement>('[data-note-row], [data-note-group]')
    ).filter((el) => !el.closest('[inert]'))
    const current = items.indexOf(active as HTMLElement)
    if (current === -1) return
    event.preventDefault()
    items[Math.max(0, Math.min(items.length - 1, current + (event.key === 'ArrowDown' ? 1 : -1)))]?.focus()
  }

  const renderNote = (note: NoteResponse) => {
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
  }

  return (
    <>
      <CollapsibleColumn
        isCollapsed={notesCollapsed}
        onToggle={toggleNotes}
        collapsedIcon={StickyNote}
        collapsedLabel={notesLabel}
        markerClass="bg-gold"
        count={notes?.length}
      >
        <Card className="h-full flex flex-col flex-1 gap-0 overflow-hidden py-0">
          <PaneHeader
            title={notesLabel}
            markerClass="bg-gold"
            onCollapse={isDesktop ? toggleNotes : undefined}
            collapseLabel={t('notebooks.collapseColumn')}
          >
            <HeaderButton label={t('common.writeNote')} icon={Plus} onClick={() => handleOpenEditor()} />
            <HeaderButton label={t('study.generateTitle')} icon={Sparkles} onClick={() => setGenerateOpen(true)} />
            {hasNotes && (hasQuiz || onBulkContextModeChange) && (
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <HeaderButton label={t('common.moreActions')} icon={EllipsisVertical} />
                </DropdownMenuTrigger>
                <DropdownMenuContent align="end" className="w-60">
                  {hasQuiz && (
                    <DropdownMenuItem onSelect={() => setMistakesOpen(true)}>
                      {t('study.recurringMistakes')}
                    </DropdownMenuItem>
                  )}
                  {onBulkContextModeChange && (
                    <>
                      <DropdownMenuItem onSelect={() => onBulkContextModeChange('include')}>
                        {t('sources.includeAllInContext')}
                      </DropdownMenuItem>
                      <DropdownMenuItem onSelect={() => onBulkContextModeChange('exclude')}>
                        {t('sources.excludeAllFromContext')}
                      </DropdownMenuItem>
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
                {showGroups
                  ? groups.map((group) => {
                      const open = isGroupOpen(group.key)
                      return (
                        <li key={group.key} className="pt-0.5 first:pt-0">
                          <button
                            type="button"
                            data-note-group={group.key}
                            aria-expanded={open}
                            onClick={() => setNoteGroupOpen(group.key, !open)}
                            className="flex h-8 w-full items-center gap-1.5 rounded-md px-1.5 text-xs font-semibold text-muted-foreground outline-none transition-colors hover:bg-foreground/[0.05] hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/60"
                          >
                            <ChevronRight
                              className={cn('h-3.5 w-3.5 shrink-0 transition-transform duration-150', open && 'rotate-90')}
                              aria-hidden
                            />
                            <span className="min-w-0 flex-1 truncate text-left">{t(NOTE_GROUP_LABEL_KEYS[group.key])}</span>
                            <span className="tabular-nums">{group.notes.length}</span>
                          </button>
                          {/* Height animates between 0 and auto; closed rows are inert (not focusable). */}
                          <div
                            className={cn(
                              'grid transition-[grid-template-rows] duration-150 ease-out',
                              open ? 'grid-rows-[1fr]' : 'grid-rows-[0fr]'
                            )}
                            inert={!open}
                          >
                            <ul className="min-h-0 space-y-px overflow-hidden">{group.notes.map(renderNote)}</ul>
                          </div>
                        </li>
                      )
                    })
                  : ordered.map(renderNote)}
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
          notebookName={notebookName}
          initialNote={openIndex >= 0 ? ordered[openIndex] : undefined}
          onPrevious={openIndex > 0 ? () => stepTo(openIndex - 1) : undefined}
          onNext={openIndex >= 0 && openIndex < ordered.length - 1 ? () => stepTo(openIndex + 1) : undefined}
          position={openIndex >= 0 ? `${openIndex + 1} / ${ordered.length}` : undefined}
          onOpenChange={(open) => {
            if (!open) setStudyNoteId(null)
          }}
          onEdit={(note) => {
            setStudyNoteId(null)
            handleOpenEditor(note)
          }}
          onShowMistakes={() => {
            setStudyNoteId(null)
            setMistakesOpen(true)
          }}
        />
      )}

      {mistakesOpen && (
        <RecurringMistakesDialog
          notebookId={notebookId}
          onClose={() => setMistakesOpen(false)}
          onOpenQuiz={(noteId) => {
            setMistakesOpen(false)
            setStudyNoteId(noteId)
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
