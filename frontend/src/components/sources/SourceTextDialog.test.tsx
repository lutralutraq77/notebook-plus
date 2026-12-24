import { render, screen } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'
import { useSource } from '@/lib/hooks/use-sources'
import { SourceTextDialog } from './SourceTextDialog'

vi.mock('@/lib/hooks/use-sources', () => ({ useSource: vi.fn() }))

const source = { id: 'source:a', title: 'Lecture 4', asset: null, full_text: 'Cells divide in two ways.' }
const result = (value: object) => value as unknown as ReturnType<typeof useSource>

beforeEach(() => {
  vi.mocked(useSource).mockReturnValue(result({ data: source, isPending: false, error: null }))
})

it('shows only the text and the cited passage', () => {
  render(<SourceTextDialog open onOpenChange={vi.fn()} sourceId="a" highlightQuote="divide in two" />)

  expect(useSource).toHaveBeenCalledWith('source:a')
  expect(screen.getByRole('heading', { name: 'Lecture 4' })).toBeInTheDocument()
  expect(screen.getByText('Cells divide in two ways.')).toBeInTheDocument()
  expect(screen.getByRole('status')).toHaveTextContent('divide in two')
  expect(screen.queryByRole('tab')).not.toBeInTheDocument()
  expect(screen.getAllByRole('button')).toHaveLength(1) // close
})

it('says a deleted source is gone, even with its text still cached', () => {
  const error = Object.assign(new Error('gone'), { isAxiosError: true, response: { status: 404 } })
  vi.mocked(useSource).mockReturnValue(result({ data: source, isPending: false, error }))
  render(<SourceTextDialog open onOpenChange={vi.fn()} sourceId="source:a" />)

  expect(screen.getByText('common.contentUnavailable.notFoundTitle')).toBeInTheDocument()
  expect(screen.queryByText('Cells divide in two ways.')).not.toBeInTheDocument()
})
