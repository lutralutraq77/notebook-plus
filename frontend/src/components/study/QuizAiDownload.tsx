'use client'

import { useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { Download } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { sourcesApi } from '@/lib/api/sources'
import { QUERY_KEYS } from '@/lib/api/query-client'
import { useReferenceTitles } from '@/lib/hooks/use-reference-titles'
import { useTranslation } from '@/lib/hooks/use-translation'
import { downloadTextFile, safeFileName } from '@/lib/study/anki'
import { flashcardsToQuizAi, quizAiFileText, quizToQuizAi, type QuizAiContext } from '@/lib/study/quizai'
import type { Flashcard, QuizQuestion } from '@/lib/types/study'

type StudySet = { questions: QuizQuestion[] } | { cards: Flashcard[] }

function convert(set: StudySet, context: QuizAiContext) {
  return 'questions' in set ? quizToQuizAi(set.questions, context) : flashcardsToQuizAi(set.cards, context)
}

/**
 * "Download for Quiz.ai" for a quiz or flashcard set, and what to know about
 * the file: formulas shown as raw text, questions that had to be left out.
 */
export function useQuizAiDownload(set: StudySet, title: string, notebookName?: string) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const knownTitles = useReferenceTitles()
  const [isPreparing, setIsPreparing] = useState(false)

  const preview = convert(set, { title, topic: notebookName, sourceTitles: knownTitles })

  const download = async () => {
    setIsPreparing(true)
    // The notebook page loads its sources a page at a time, so a long
    // notebook may not have listed them all yet. A deleted source has no name.
    const items = 'questions' in set ? set.questions : set.cards
    const missing = [...new Set(items.map(item => item.source))].filter(
      (id): id is string => !!id && !knownTitles[id]
    )
    const fetched = await Promise.all(
      missing.map(id =>
        queryClient
          .fetchQuery({ queryKey: QUERY_KEYS.source(id), queryFn: () => sourcesApi.get(id), retry: false })
          .then(source => [id, source.title ?? ''] as const)
          .catch(() => [id, ''] as const)
      )
    )
    const sourceTitles = { ...knownTitles, ...Object.fromEntries(fetched) }
    const { file } = convert(set, { title, topic: notebookName, sourceTitles })
    downloadTextFile(safeFileName(title, 'json'), quizAiFileText(file), 'application/json')
    setIsPreparing(false)
  }

  const button = (
    <Button
      variant="outline"
      size="sm"
      onClick={download}
      disabled={isPreparing || preview.file.questions.length === 0}
    >
      <Download className="h-4 w-4 mr-1" />
      {t('study.downloadQuizAi')}
    </Button>
  )
  const notes = [
    preview.hasFormulas && t('study.quizAiFormulas'),
    preview.skipped > 0 && t('study.quizAiSkipped', { number: preview.skipped }),
  ].filter(Boolean)
  const hint = notes.length > 0 && <p className="text-xs text-muted-foreground">{notes.join(' ')}</p>

  return { button, hint }
}
