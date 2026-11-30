import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { studyApi } from '@/lib/api/study'
import { notesApi } from '@/lib/api/notes'
import { QUERY_KEYS } from '@/lib/api/query-client'
import { useToast } from '@/lib/hooks/use-toast'
import { useTranslation } from '@/lib/hooks/use-translation'
import { getApiErrorKey } from '@/lib/utils/error-handler'
import { GenerateStudyOutputRequest, StudyData } from '@/lib/types/study'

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

/** Save study data (quiz attempts) quietly: no toast, it's not a user edit. */
export function useSaveStudyData() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: StudyData }) =>
      notesApi.update(id, { study_data: data }),
    onSuccess: (note) => {
      queryClient.setQueryData(QUERY_KEYS.note(note.id), note)
    },
  })
}
