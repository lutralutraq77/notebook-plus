import { afterEach, describe, expect, it, vi } from 'vitest'
import apiClient from './client'
import { studyApi } from './study'

describe('studyApi.generate', () => {
  afterEach(() => vi.restoreAllMocks())

  it('waits as long as reading a long source takes', async () => {
    const post = vi.spyOn(apiClient, 'post').mockResolvedValue({ data: { id: 'note:1' } })
    const request = { kind: 'quiz' as const, source_ids: ['source:a'] }
    expect(await studyApi.generate('notebook:a', request)).toEqual({ id: 'note:1' })
    expect(post).toHaveBeenCalledWith('/notebooks/notebook%3Aa/study-outputs', request, { timeout: 0 })
  })
})
