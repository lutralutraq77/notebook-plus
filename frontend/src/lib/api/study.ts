import apiClient from './client'
import { NoteResponse } from '@/lib/types/api'
import { GenerateStudyOutputRequest, StudyKindInfo } from '@/lib/types/study'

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

  exportSlides: async (noteId: string, format: 'pdf' | 'pptx') => {
    const response = await apiClient.get<Blob>(`/notes/${encodeURIComponent(noteId)}/slides/export`, {
      params: { format },
      responseType: 'blob',
    })
    return response.data
  },

  generate: async (notebookId: string, data: GenerateStudyOutputRequest) => {
    const response = await apiClient.post<NoteResponse>(
      `/notebooks/${encodeURIComponent(notebookId)}/study-outputs`,
      data
    )
    return response.data
  },
}
