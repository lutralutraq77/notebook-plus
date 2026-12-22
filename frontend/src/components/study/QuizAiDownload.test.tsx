import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ReferenceTitlesProvider } from '@/lib/hooks/use-reference-titles'
import { sourcesApi } from '@/lib/api/sources'
import { downloadTextFile } from '@/lib/study/anki'
import type { QuizQuestion } from '@/lib/types/study'
import { FlashcardViewer } from './FlashcardViewer'
import { QuizPlayer } from './QuizPlayer'

vi.mock('@/lib/api/sources', () => ({ sourcesApi: { get: vi.fn() } }))
vi.mock('@/lib/study/anki', async (original) => ({
  ...(await original<typeof import('@/lib/study/anki')>()),
  downloadTextFile: vi.fn(),
}))
vi.mock('./StudyMarkdown', () => ({ StudyMarkdown: ({ content }: { content: string }) => <span>{content}</span> }))

const question: QuizQuestion = {
  question: 'Which process produces four haploid cells?',
  options: ['Mitosis', 'Meiosis', 'Binary fission', 'Budding'],
  answer: 1,
  source: 'source:a',
}

function show(ui: React.ReactNode) {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ReferenceTitlesProvider items={[{ id: 'source:a', title: 'Lecture 4' }]}>{ui}</ReferenceTitlesProvider>
    </QueryClientProvider>
  )
}

async function download() {
  fireEvent.click(screen.getByRole('button', { name: 'study.downloadQuizAi' }))
  await waitFor(() => expect(downloadTextFile).toHaveBeenCalledTimes(1))
  const [name, text, type] = vi.mocked(downloadTextFile).mock.calls[0]
  return { name, file: JSON.parse(text), type }
}

describe('Download for Quiz.ai', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('saves a quiz from the question view, with the notebook as topic', async () => {
    show(<QuizPlayer questions={[question]} title="Quiz: Lecture 4" notebookName="Cell biology" />)
    const { name, file, type } = await download()
    expect(name).toBe('Quiz Lecture 4.json')
    expect(type).toBe('application/json')
    expect(file).toMatchObject({ topic: 'Cell biology', questions: [{ source: { file: 'Lecture 4' } }] })
    expect(sourcesApi.get).not.toHaveBeenCalled()
  })

  it('is on the score view too', async () => {
    show(<QuizPlayer questions={[question]} title="Quiz: Lecture 4" />)
    fireEvent.click(screen.getByText('Meiosis'))
    fireEvent.click(screen.getByRole('button', { name: 'study.confidenceCertain' }))
    fireEvent.click(screen.getByRole('button', { name: 'study.seeScore' }))
    expect(screen.getByText('study.yourScore')).toBeInTheDocument()
    expect((await download()).file.topic).toBe('Quiz: Lecture 4')
  })

  it('looks up sources the page has not listed, and copes with deleted ones', async () => {
    vi.mocked(sourcesApi.get).mockImplementation(async (id) => {
      if (id === 'source:gone') throw new Error('404')
      return { id, title: 'Lecture 9' } as Awaited<ReturnType<typeof sourcesApi.get>>
    })
    const cards = ['source:b', 'source:gone'].map((source) => ({ front: 'f', back: '$x$', source }))
    show(<FlashcardViewer cards={cards} title="Flashcards" />)
    expect(screen.getByText('study.quizAiFormulas')).toBeInTheDocument()
    const { file } = await download()
    expect(file.questions[0].source).toEqual({ file: 'Lecture 9' })
    expect(file.questions[1].source).toBeUndefined()
  })
})
