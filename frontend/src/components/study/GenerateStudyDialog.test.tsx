import { fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { GenerateStudyDialog } from './GenerateStudyDialog'
import { useTransformations } from '@/lib/hooks/use-transformations'

const push = vi.fn()
const mutate = vi.fn()
vi.mock('next/navigation', () => ({ useRouter: () => ({ push }) }))
vi.mock('@/lib/hooks/use-study', () => ({ useGenerateStudyOutput: () => ({ mutate, isPending: false }) }))
vi.mock('@/components/sources/SourceDetailContent', () => ({
  SourceDetailContent: ({ sourceId, inStudyMenu, onChatClick }: { sourceId: string; inStudyMenu?: boolean; onChatClick: () => void }) => (
    <div data-testid="source-detail" data-in-study-menu={String(inStudyMenu)}>
      {sourceId}
      <button onClick={onChatClick}>chat</button>
    </div>
  ),
}))
vi.mock('@/lib/hooks/use-transformations', () => ({ useTransformations: vi.fn() }))

const transformation = (id: string, title: string, output_kind: string | null = null) => ({
  id, name: title.toLowerCase(), title, description: `${title} description`, prompt: 'p',
  apply_default: false, model_id: null, output_kind, created: '', updated: '',
})
const sources = [
  { id: 'source:a', title: 'Lecture 4', status: 'completed' },
  { id: 'source:b', title: 'Lecture 5', status: 'completed' },
] as unknown as Parameters<typeof GenerateStudyDialog>[0]['sources']

function renderDialog(onOpenChange = vi.fn(), list = sources) {
  render(<GenerateStudyDialog open onOpenChange={onOpenChange} notebookId="notebook:n" sources={list} onCreated={vi.fn()} />)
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

  it("shows a source's details in the dialog, and goes back to the same choices", () => {
    renderDialog()
    fireEvent.click(screen.getByRole('radio', { name: /study.kinds.quiz/ }))
    fireEvent.click(screen.getByRole('checkbox', { name: 'Lecture 4' }))
    fireEvent.click(screen.getByRole('button', { name: 'sources.details: Lecture 5' }))

    expect(screen.getByTestId('source-detail')).toHaveTextContent('source:b')
    expect(screen.getByTestId('source-detail')).toHaveAttribute('data-in-study-menu', 'true')
    expect(screen.queryByRole('radio')).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'common.back' }))
    expect(screen.getByRole('button', { name: 'sources.details: Lecture 5' })).toHaveFocus()
    fireEvent.click(screen.getByRole('button', { name: /study.generate$/ }))
    expect(mutate).toHaveBeenCalledWith({ kind: 'quiz', source_ids: ['source:b'] }, expect.anything())
  })

  it("opens the source's own page to chat with it", () => {
    const onOpenChange = renderDialog()
    fireEvent.click(screen.getByRole('button', { name: 'sources.details: Lecture 4' }))
    fireEvent.click(screen.getByRole('button', { name: 'chat' }))
    expect(onOpenChange).toHaveBeenCalledWith(false)
    expect(push).toHaveBeenCalledWith('/sources/source:a')
  })

  it('lists sources that are not processed: they open, but cannot be used', () => {
    renderDialog(vi.fn(), [{ ...sources[0], status: 'failed' }])
    expect(screen.getByText('study.noReadySources')).toBeInTheDocument()
    expect(screen.getByRole('checkbox', { name: 'Lecture 4' })).toBeDisabled()
    expect(screen.getByRole('checkbox', { name: 'Lecture 4' })).not.toBeChecked()
    expect(screen.getByRole('button', { name: /study.generate$/ })).toBeDisabled()
    fireEvent.click(screen.getByRole('button', { name: 'sources.details: Lecture 4' }))
    expect(screen.getByTestId('source-detail')).toHaveTextContent('source:a')
  })

  // No layout in jsdom, so this checks the classes that keep it from being cut off.
  it('lets long source titles shorten, and keeps Generate out of the part that scrolls', () => {
    renderDialog(vi.fn(), [{ ...sources[0], title: 'From the implicit function theorem to differential manifolds '.repeat(4) }])
    const groups = [...screen.getByRole('dialog').querySelectorAll('fieldset')]
    expect(groups).toHaveLength(2)
    groups.forEach((group) => expect(group).toHaveClass('min-w-0'))

    const scroller = groups[0].closest('.overflow-y-auto')
    expect(scroller).toContainElement(groups[1])
    expect(scroller).not.toContainElement(screen.getByRole('button', { name: /study.generate$/ }))
  })
})
