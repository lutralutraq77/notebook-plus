import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { InternalAxiosRequestConfig } from 'axios'
import apiClient from './client'
import { resolvePodcastAssetUrl } from './podcasts'
import { getApiUrl } from '@/lib/config'

vi.mock('@/lib/config', () => ({ getApiUrl: vi.fn() }))

const AUDIO_PATH = '/api/podcasts/episodes/episode:1/audio'

/** The address the browser ends up asking for, as EpisodeCard requests it. */
async function requestedUrl(path: string): Promise<string> {
  const send = vi.fn(async (config: InternalAxiosRequestConfig) => ({
    data: null,
    status: 200,
    statusText: 'OK',
    headers: {},
    config,
  }))
  await apiClient.get((await resolvePodcastAssetUrl(path))!, { adapter: send })
  return new URL(apiClient.getUri(send.mock.calls[0][0]), window.location.origin).href
}

describe('resolvePodcastAssetUrl', () => {
  beforeEach(() => {
    vi.mocked(getApiUrl).mockResolvedValue('')
  })

  afterEach(() => {
    vi.mocked(getApiUrl).mockReset()
  })

  it('asks for the audio once under /api when the API serves the page', async () => {
    expect(await requestedUrl(AUDIO_PATH)).toBe(`${window.location.origin}${AUDIO_PATH}`)
  })

  it('asks the API at its own address when one is set', async () => {
    vi.mocked(getApiUrl).mockResolvedValue('https://api.example.com')
    expect(await requestedUrl(AUDIO_PATH)).toBe(`https://api.example.com${AUDIO_PATH}`)
  })

  it('keeps full addresses and skips missing ones', async () => {
    expect(await resolvePodcastAssetUrl('https://cdn.example.com/a.mp3')).toBe(
      'https://cdn.example.com/a.mp3'
    )
    expect(await resolvePodcastAssetUrl(null)).toBeUndefined()
  })
})
