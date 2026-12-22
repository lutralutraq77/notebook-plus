'use client'

import { useEffect } from 'react'
import { ChevronDown, ChevronUp, Pencil } from 'lucide-react'
import { Dialog, DialogContent, DialogDescription, DialogTitle } from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { LoadingSpinner } from '@/components/common/LoadingSpinner'
import { ContentUnavailable } from '@/components/common/ContentUnavailable'
import { useNote } from '@/lib/hooks/use-notes'
import { useSaveStudyData } from '@/lib/hooks/use-study'
import { useTranslation } from '@/lib/hooks/use-translation'
import { isNotFoundError } from '@/lib/utils/error-handler'
import type { NoteResponse } from '@/lib/types/api'
import type { QuizAttempt } from '@/lib/types/study'
import { STUDY_KIND_LABEL_KEYS, studyKindLabelKey } from '@/lib/study/labels'
import { FlashcardViewer } from './FlashcardViewer'
import { QuizPlayer } from './QuizPlayer'
import { StudyMarkdown } from './StudyMarkdown'
import { MindMapView } from './MindMapView'
import { SlidesView } from './SlidesView'

interface StudyNoteDialogProps {
  noteId: string | null
  /** The note as the list already has it: shown at once, no spinner. */
  initialNote?: NoteResponse
  /** The open notebook, named as the topic of a Quiz.ai file. */
  notebookName?: string
  /** Step to the previous/next note of the list without closing (Alt+↑/↓). */
  onPrevious?: () => void
  onNext?: () => void
  /** e.g. "3 / 7" */
  position?: string
  onOpenChange: (open: boolean) => void
  /** Open the plain text editor (Markdown kinds only). */
  onEdit?: (note: NoteResponse) => void
}

export function StudyNoteDialog({ noteId, initialNote, notebookName, onPrevious, onNext, position, onOpenChange, onEdit }: StudyNoteDialogProps) {
  const { t } = useTranslation()
  const { data: note, isLoading, isError, error } = useNote(noteId ?? '', {
    enabled: !!noteId,
    placeholder: initialNote?.id === noteId ? initialNote : undefined,
  })

  useEffect(() => {
    if (!noteId) return
    const onKey = (e: KeyboardEvent) => {
      if (!e.altKey || e.ctrlKey || e.metaKey) return
      if (e.key === 'ArrowUp' && onPrevious) {
        e.preventDefault()
        onPrevious()
      } else if (e.key === 'ArrowDown' && onNext) {
        e.preventDefault()
        onNext()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [noteId, onPrevious, onNext])
  const saveStudyData = useSaveStudyData()

  const kind = note?.kind ?? null
  const data = note?.study_data ?? {}

  const handleQuizFinish = (attempt: QuizAttempt) => {
    if (!note) return
    const attempts = [...(data.attempts ?? []), attempt].slice(-20)
    saveStudyData.mutate({ id: note.id, data: { ...data, attempts } })
  }

  const body = () => {
    if (!note) return null
    if (kind === 'flashcards' && data.cards?.length) {
      return (
        <FlashcardViewer
          cards={data.cards}
          title={note.title || t(STUDY_KIND_LABEL_KEYS.flashcards)}
          notebookName={notebookName}
        />
      )
    }
    if (kind === 'quiz' && data.questions?.length) {
      return (
        <QuizPlayer
          key={note.id}
          questions={data.questions}
          title={note.title || t(STUDY_KIND_LABEL_KEYS.quiz)}
          notebookName={notebookName}
          attempts={data.attempts}
          onFinish={handleQuizFinish}
        />
      )
    }
    if (kind === 'mindmap' && note.content) {
      return <MindMapView markdown={note.content} title={note.title ?? t(STUDY_KIND_LABEL_KEYS.mindmap)} />
    }
    if (kind === 'slides' && note.content) {
      return <SlidesView markdown={note.content} noteId={note.id} title={note.title ?? t(STUDY_KIND_LABEL_KEYS.slides)} />
    }
    return <StudyMarkdown content={note.content ?? ''} />
  }

  const editable = note && kind !== 'flashcards' && kind !== 'quiz' && onEdit

  return (
    <Dialog open={!!noteId} onOpenChange={onOpenChange}>
      <DialogContent
        className={cn(
          'w-full max-h-[92vh] overflow-hidden p-0 flex flex-col',
          kind === 'mindmap' || kind === 'slides' ? 'sm:max-w-5xl' : 'sm:max-w-3xl'
        )}
      >
        {isError ? (
          <ContentUnavailable
            variant={isNotFoundError(error) ? 'not-found' : 'error'}
            onClose={() => onOpenChange(false)}
          />
        ) : (
          <>
            <div className="flex items-start gap-3 border-b px-4 sm:px-6 py-4 pr-12">
              <div className="min-w-0 flex-1 space-y-1">
                {studyKindLabelKey(kind) && (
                  <p className="text-xs font-semibold text-muted-foreground">{t(studyKindLabelKey(kind) as string)}</p>
                )}
                <DialogTitle className="text-lg font-semibold break-words">
                  {note?.title || t('sources.untitledNote')}
                </DialogTitle>
              </div>
              {(onPrevious || onNext) && (
                <div className="flex shrink-0 items-center gap-0.5 pt-0.5">
                  <Button
                    variant="ghost"
                    size="icon"
                    className="size-8"
                    onClick={onPrevious}
                    disabled={!onPrevious}
                    aria-label={t('study.previousNote')}
                    title={`${t('study.previousNote')} (Alt+↑)`}
                  >
                    <ChevronUp className="h-4 w-4" />
                  </Button>
                  {position && <span className="min-w-10 text-center text-xs tabular-nums text-muted-foreground">{position}</span>}
                  <Button
                    variant="ghost"
                    size="icon"
                    className="size-8"
                    onClick={onNext}
                    disabled={!onNext}
                    aria-label={t('study.nextNote')}
                    title={`${t('study.nextNote')} (Alt+↓)`}
                  >
                    <ChevronDown className="h-4 w-4" />
                  </Button>
                </div>
              )}
              <DialogDescription className="sr-only">{t('study.dialogDescription')}</DialogDescription>
            </div>
            <div className="flex-1 min-h-0 overflow-y-auto px-4 sm:px-6 py-4">
              {isLoading || !note ? (
                <div className="flex justify-center py-10">
                  <LoadingSpinner />
                </div>
              ) : (
                body()
              )}
            </div>
            {editable && (
              <div className="border-t px-4 sm:px-6 py-3 flex justify-end">
                <Button variant="outline" size="sm" onClick={() => onEdit(note)}>
                  <Pencil className="h-4 w-4 mr-1" />
                  {t('common.edit')}
                </Button>
              </div>
            )}
          </>
        )}
      </DialogContent>
    </Dialog>
  )
}
