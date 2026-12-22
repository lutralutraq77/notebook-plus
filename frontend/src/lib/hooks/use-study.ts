import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { studyApi } from '@/lib/api/study'
import { QUERY_KEYS } from '@/lib/api/query-client'
import { useToast } from '@/lib/hooks/use-toast'
import { useTranslation } from '@/lib/hooks/use-translation'
import { getApiErrorKey } from '@/lib/utils/error-handler'
import type { NoteResponse } from '@/lib/types/api'
import type { GenerateStudyOutputRequest, QuizAnswer } from '@/lib/types/study'

export function useStudyKinds() {
  return useQuery({
    queryKey: ['study-kinds'],
    queryFn: studyApi.kinds,
    staleTime: 5 * 60 * 1000,
  })
}

export function useGenerateStudyOutput(notebookId: string) {
  const queryClient = useQueryClient()
  const { toast } = useToast()
  const { t } = useTranslation()

  return useMutation({
    mutationFn: (data: GenerateStudyOutputRequest) => studyApi.generate(notebookId, data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: QUERY_KEYS.notes(notebookId) })
    },
    onError: (error: unknown) => {
      toast({
        title: t('study.generateFailed'),
        description: getApiErrorKey(error, t('study.generateFailed')),
        variant: 'destructive',
      })
    },
  })
}

/**
 * Save a quiz run after each answer, one request at a time so that an older
 * save can't land after a newer one. Quiet unless it fails.
 */
export function useSaveQuizAttempt(noteId: string) {
  const queryClient = useQueryClient()
  const { toast } = useToast()
  const { t } = useTranslation()

  return useMutation({
    scope: { id: `quiz-attempt-${noteId}` },
    mutationFn: ({ attemptId, answers }: { attemptId: string; answers: (QuizAnswer | null)[] }) =>
      studyApi.saveQuizAttempt(noteId, attemptId, answers),
    onSuccess: (attempts) => {
      queryClient.setQueryData<NoteResponse>(
        QUERY_KEYS.note(noteId),
        (note) => note && { ...note, study_data: { ...note.study_data, attempts } }
      )
      queryClient.invalidateQueries({ queryKey: ['mistakes'] })
    },
    onError: (error: unknown) => {
      toast({
        title: t('study.saveAnswerFailed'),
        description: getApiErrorKey(error, t('study.saveAnswerFailed')),
        variant: 'destructive',
      })
    },
  })
}

/** Mistakes made in the notebook's quizzes, counted afresh each time it opens. */
export function useNotebookMistakes(notebookId: string) {
  return useQuery({
    queryKey: ['mistakes', notebookId],
    queryFn: () => studyApi.mistakes(notebookId),
    staleTime: 0,
  })
}
