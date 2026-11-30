import apiClient from './client'
import { NoteResponse } from '@/lib/types/api'
import { GenerateStudyOutputRequest, StudyKindInfo } from '@/lib/types/study'

export const studyApi = {
  kinds: async () => {
    const response = await apiClient.get<StudyKindInfo[]>('/study-outputs/kinds')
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
