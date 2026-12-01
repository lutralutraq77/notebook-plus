import { describe, it, expect, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { RebuildEmbeddings } from './RebuildEmbeddings'
import { embeddingApi } from '@/lib/api/embedding'

// useTranslation is mocked globally in setup.ts (t returns the key string)

vi.mock('@/lib/api/embedding', () => ({
  embeddingApi: {
    rebuildEmbeddings: vi.fn().mockResolvedValue({ command_id: 'command:r', total_items: 9, message: '' }),
    // The first status is slow to arrive, as on a busy server.
    getRebuildStatus: vi.fn(() => new Promise(() => {})),
  },
}))

describe('RebuildEmbeddings', () => {
  it('cannot be started twice: the button stays disabled until the rebuild ends', async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(
      <QueryClientProvider client={client}>
        <RebuildEmbeddings />
      </QueryClientProvider>
    )

    const button = screen.getByRole('button', { name: 'advanced.rebuild.startBtn' })
    fireEvent.click(button)
    await waitFor(() => expect(embeddingApi.getRebuildStatus).toHaveBeenCalledWith('command:r'))

    expect(button).toBeDisabled()
    fireEvent.click(button)
    expect(embeddingApi.rebuildEmbeddings).toHaveBeenCalledTimes(1)
  })
})
