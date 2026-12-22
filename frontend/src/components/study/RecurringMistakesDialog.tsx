'use client'

import { Check, ChevronRight, Repeat, X } from 'lucide-react'
import { Dialog, DialogContent, DialogDescription, DialogTitle } from '@/components/ui/dialog'
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from '@/components/ui/collapsible'
import { ContentUnavailable } from '@/components/common/ContentUnavailable'
import { EmptyState } from '@/components/common/EmptyState'
import { LoadingSpinner } from '@/components/common/LoadingSpinner'
import { useNotebookMistakes } from '@/lib/hooks/use-study'
import { useTranslation } from '@/lib/hooks/use-translation'
import type { NotebookMistake } from '@/lib/types/study'
import { StudyMarkdown } from './StudyMarkdown'

interface RecurringMistakesDialogProps {
  notebookId: string
  onClose: () => void
  onOpenQuiz: (noteId: string) => void
}

/** The mistakes made in a notebook's quizzes, the ones to work on first. */
export function RecurringMistakesDialog({ notebookId, onClose, onOpenQuiz }: RecurringMistakesDialogProps) {
  const { t } = useTranslation()
  const { data: mistakes, isError } = useNotebookMistakes(notebookId)

  const section = (status: NotebookMistake['status'], title: string, hint?: string) => {
    const items = mistakes?.filter((m) => m.status === status) ?? []
    if (items.length === 0) return null
    return (
      <section className="space-y-2">
        <h3 className="text-sm font-semibold">{title}</h3>
        {hint && <p className="text-xs text-muted-foreground">{hint}</p>}
        <ul className="space-y-2">
          {items.map((mistake) => (
            <MistakeItem key={mistake.key} mistake={mistake} onOpenQuiz={onOpenQuiz} />
          ))}
        </ul>
      </section>
    )
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="w-full max-h-[92vh] overflow-hidden p-0 flex flex-col gap-0 sm:max-w-3xl">
        <div className="border-b px-4 sm:px-6 py-4 pr-12 space-y-1">
          <DialogTitle className="text-lg font-semibold">{t('study.recurringMistakes')}</DialogTitle>
          <DialogDescription>{t('study.mistakesDescription')}</DialogDescription>
        </div>
        <div className="flex-1 min-h-0 overflow-y-auto px-4 sm:px-6 py-4 space-y-6">
          {isError ? (
            <ContentUnavailable variant="error" />
          ) : !mistakes ? (
            <div className="flex justify-center py-10">
              <LoadingSpinner />
            </div>
          ) : mistakes.length === 0 ? (
            <EmptyState icon={Repeat} title={t('study.mistakesEmpty')} description={t('study.mistakesEmptyHint')} />
          ) : (
            <>
              {section('recurring', t('study.mistakesRecurring'))}
              {section('once', t('study.mistakesOnce'))}
              {section('resolved', t('study.mistakesResolved'), t('study.mistakesResolvedHint'))}
            </>
          )}
        </div>
      </DialogContent>
    </Dialog>
  )
}

function MistakeItem({ mistake, onOpenQuiz }: { mistake: NotebookMistake; onOpenQuiz: (noteId: string) => void }) {
  const { t } = useTranslation()
  return (
    <li>
      <Collapsible className="rounded-md border text-sm">
        <CollapsibleTrigger className="group flex w-full items-start gap-2 rounded-md p-3 text-left outline-none hover:bg-accent/50 focus-visible:ring-2 focus-visible:ring-ring/60">
          <ChevronRight
            className="mt-0.5 h-4 w-4 shrink-0 text-muted-foreground transition-transform group-data-[state=open]:rotate-90"
            aria-hidden
          />
          <span className="min-w-0 flex-1 space-y-1">
            <span className="block font-medium break-words">{mistake.label ?? t('study.missedQuestion')}</span>
            {!mistake.label && <StudyMarkdown content={mistake.questions[0].question} compact />}
            <span className="block text-xs text-muted-foreground">
              {t('study.timesMade', { number: mistake.times })}
              {mistake.certain > 0 && ` · ${t('study.timesCertain', { number: mistake.certain })}`}
            </span>
          </span>
        </CollapsibleTrigger>
        <CollapsibleContent>
          <ul className="divide-y border-t">
            {mistake.questions.map((q, i) => (
              <li key={i} className="space-y-1 px-3 py-3 pl-9">
                {mistake.label && <StudyMarkdown content={q.question} compact />}
                <div className="flex items-start gap-2">
                  <X className="mt-0.5 h-4 w-4 shrink-0 text-warn" aria-label={t('study.yourAnswer')} />
                  <StudyMarkdown content={q.chosen} compact />
                </div>
                <div className="flex items-start gap-2">
                  <Check className="mt-0.5 h-4 w-4 shrink-0 text-fern" aria-label={t('study.correct')} />
                  <StudyMarkdown content={q.answer} compact />
                </div>
                <button
                  type="button"
                  onClick={() => onOpenQuiz(q.note_id)}
                  className="text-left text-xs text-cite-source hover:underline"
                >
                  {q.note_title || t('study.kinds.quiz')}
                </button>
              </li>
            ))}
          </ul>
        </CollapsibleContent>
      </Collapsible>
    </li>
  )
}
