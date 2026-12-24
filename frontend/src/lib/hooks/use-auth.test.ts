import { act, renderHook, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import apiClient from '@/lib/api/client'
import { useAuthStore } from '@/lib/stores/auth-store'

vi.unmock('@/lib/hooks/use-auth')
vi.mock('@/lib/api/client', () => ({ default: { get: vi.fn() } }))

const { useAuth } = await vi.importActual<typeof import('./use-auth')>('./use-auth')

/** What each render would do with the dashboard: wait, show it, or go to sign-in. */
async function screensOnFirstVisit() {
  const screens: string[] = []
  renderHook(() => {
    const { isLoading, isAuthenticated } = useAuth()
    screens.push(isLoading ? 'wait' : isAuthenticated ? 'app' : 'sign-in')
  })
  await waitFor(() => expect(screens.at(-1)).not.toBe('wait'))
  return [...new Set(screens)]
}

describe('useAuth on a first visit', () => {
  beforeEach(() => {
    vi.mocked(apiClient.get).mockReset()
    act(() =>
      useAuthStore.setState({
        isAuthenticated: false, token: null, authRequired: null, error: null, hasHydrated: true, isLoading: false,
      })
    )
  })

  it('never passes the sign-in page when no password is set', async () => {
    vi.mocked(apiClient.get).mockResolvedValue({ data: { auth_enabled: false } })
    expect(await screensOnFirstVisit()).toEqual(['wait', 'app'])
  })

  it('goes to the sign-in page when a password is needed', async () => {
    vi.mocked(apiClient.get).mockResolvedValue({ data: { auth_enabled: true } })
    expect(await screensOnFirstVisit()).toEqual(['wait', 'sign-in'])
  })
})
