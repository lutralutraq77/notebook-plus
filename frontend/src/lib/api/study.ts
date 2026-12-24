import apiClient from './client'
import { NoteResponse } from '@/lib/types/api'
import { GenerateStudyOutputRequest, NotebookMistake, QuizAnswer, QuizAttempt, StudyKindInfo } from '@/lib/types/study'

export const studyApi = {
  kinds: async () => {
    const response = await apiClient.get<StudyKindInfo[]>('/study-outputs/kinds')
    return response.data
  },

  slidesTheme: async () => {
    const response = await apiClient.get<string>('/study-outputs/slides/theme.css', {
      responseType: 'text',
    })
    return response.data
  },

  /** The deck as a PowerPoint file. The PDF is printed in the browser instead. */
  exportSlides: async (noteId: string) => {
    const response = await apiClient.get<Blob>(`/notes/${encodeURIComponent(noteId)}/slides/export`, {
      params: { format: 'pptx' },
      responseType: 'blob',
    })
    return response.data
  },

  /** Save the answers given so far in one run; returns all runs of the quiz. */
  saveQuizAttempt: async (noteId: string, attemptId: string, answers: (QuizAnswer | null)[]) => {
    const response = await apiClient.put<QuizAttempt[]>(
      `/notes/${encodeURIComponent(noteId)}/quiz-attempts/${encodeURIComponent(attemptId)}`,
      { answers }
    )
    return response.data
  },

  mistakes: async (notebookId: string) => {
    const response = await apiClient.get<NotebookMistake[]>(`/notebooks/${encodeURIComponent(notebookId)}/mistakes`)
    return response.data
  },

  generate: async (notebookId: string, data: GenerateStudyOutputRequest) => {
    const response = await apiClient.post<NoteResponse>(
      `/notebooks/${encodeURIComponent(notebookId)}/study-outputs`,
      data,
      // Long sources are read in parts first, which can take longer than the
      // usual limit.
      { timeout: 0 }
    )
    return response.data
  },
}
