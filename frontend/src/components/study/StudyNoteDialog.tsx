'use client'

import { Pencil } from 'lucide-react'
import { Dialog, DialogContent, DialogDescription, DialogTitle } from '@/components/ui/dialog'
import { Badge } from '@/components/ui/badge'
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
  onOpenChange: (open: boolean) => void
  /** Open the plain text editor (Markdown kinds only). */
  onEdit?: (note: NoteResponse) => void
}

export function StudyNoteDialog({ noteId, onOpenChange, onEdit }: StudyNoteDialogProps) {
  const { t } = useTranslation()
  const { data: note, isLoading, isError, error } = useNote(noteId ?? '', { enabled: !!noteId })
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
      return <FlashcardViewer cards={data.cards} title={note.title ?? t(STUDY_KIND_LABEL_KEYS.flashcards)} />
    }
    if (kind === 'quiz' && data.questions?.length) {
      return (
        <QuizPlayer
          key={note.id}
          questions={data.questions}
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
            <div className="border-b px-4 sm:px-6 py-4 pr-12 space-y-1">
              <div className="flex items-center gap-2">
                {studyKindLabelKey(kind) && (
                  <Badge variant="secondary" className="text-xs">
                    {t(studyKindLabelKey(kind) as string)}
                  </Badge>
                )}
              </div>
              <DialogTitle className="text-lg font-semibold break-words">
                {note?.title || t('sources.untitledNote')}
              </DialogTitle>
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
