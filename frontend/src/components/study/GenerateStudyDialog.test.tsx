import { fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { GenerateStudyDialog } from './GenerateStudyDialog'
import { useTransformations } from '@/lib/hooks/use-transformations'

const push = vi.fn()
const mutate = vi.fn()
vi.mock('next/navigation', () => ({ useRouter: () => ({ push }) }))
vi.mock('@/lib/hooks/use-study', () => ({ useGenerateStudyOutput: () => ({ mutate, isPending: false }) }))
vi.mock('@/lib/hooks/use-transformations', () => ({ useTransformations: vi.fn() }))

const transformation = (id: string, title: string, output_kind: string | null = null) => ({
  id, name: title.toLowerCase(), title, description: `${title} description`, prompt: 'p',
  apply_default: false, model_id: null, output_kind, created: '', updated: '',
})
const sources = [
  { id: 'source:a', title: 'Lecture 4', status: 'completed' },
  { id: 'source:b', title: 'Lecture 5', status: 'completed' },
] as unknown as Parameters<typeof GenerateStudyDialog>[0]['sources']

function renderDialog(onOpenChange = vi.fn()) {
  render(<GenerateStudyDialog open onOpenChange={onOpenChange} notebookId="notebook:n" sources={sources} onCreated={vi.fn()} />)
  return onOpenChange
}

describe('GenerateStudyDialog', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(useTransformations).mockReturnValue({
      data: [
        transformation('transformation:keys', 'Key points'),
        transformation('transformation:faq', 'FAQ', 'faq'),
        transformation('transformation:dense', 'Dense summary'),
      ],
    } as unknown as ReturnType<typeof useTransformations>)
  })

  it("lists the user's own transformations after the study outputs, not the built-in ones twice", () => {
    renderDialog()
    const radios = screen.getAllByRole('radio').map((r) => r.textContent)
    expect(radios).toHaveLength(7 + 2)
    expect(radios.slice(-2)).toEqual(['Key pointsKey points description', 'Dense summaryDense summary description'])
    expect(radios.filter((r) => r?.startsWith('FAQ'))).toEqual([])
  })

  it('runs a chosen transformation over the selected sources', () => {
    renderDialog()
    fireEvent.click(screen.getByRole('radio', { name: /Key points/ }))
    fireEvent.click(screen.getByRole('button', { name: /study.generate$/ }))
    expect(mutate).toHaveBeenCalledWith(
      { transformation_id: 'transformation:keys', source_ids: ['source:a', 'source:b'] },
      expect.anything()
    )
  })

  it('still makes study outputs by kind', () => {
    renderDialog()
    fireEvent.click(screen.getByRole('radio', { name: /study.kinds.quiz/ }))
    fireEvent.click(screen.getByRole('button', { name: /study.generate$/ }))
    expect(mutate).toHaveBeenCalledWith({ kind: 'quiz', source_ids: ['source:a', 'source:b'] }, expect.anything())
  })

  it('links to the Transformations page, and says where new ones appear', () => {
    vi.mocked(useTransformations).mockReturnValue({ data: [] } as unknown as ReturnType<typeof useTransformations>)
    const onOpenChange = renderDialog()
    expect(screen.getByText('study.noTransformationsHint')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'study.manageTransformations' }))
    expect(onOpenChange).toHaveBeenCalledWith(false)
    expect(push).toHaveBeenCalledWith('/transformations')
  })
})
