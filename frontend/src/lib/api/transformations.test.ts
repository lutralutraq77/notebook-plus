import { afterEach, describe, expect, it, vi } from 'vitest'
import apiClient from './client'
import { transformationsApi } from './transformations'

describe('transformationsApi.execute', () => {
  afterEach(() => vi.restoreAllMocks())

  it('waits as long as reading a long text takes', async () => {
    const post = vi.spyOn(apiClient, 'post').mockResolvedValue({ data: { output: 'x' } })
    const request = { transformation_id: 'transformation:a', input_text: 'text', model_id: 'model:a' }
    expect(await transformationsApi.execute(request)).toEqual({ output: 'x' })
    expect(post).toHaveBeenCalledWith('/transformations/execute', request, { timeout: 0 })
  })
})
