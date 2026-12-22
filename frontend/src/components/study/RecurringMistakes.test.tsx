import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { studyApi } from '@/lib/api/study'
import type { NotebookMistake, QuizQuestion } from '@/lib/types/study'
import { QuizPlayer } from './QuizPlayer'
import { RecurringMistakesDialog } from './RecurringMistakesDialog'

vi.mock('@/lib/api/study', () => ({ studyApi: { mistakes: vi.fn() } }))
vi.mock('./StudyMarkdown', () => ({ StudyMarkdown: ({ content }: { content: string }) => <span>{content}</span> }))

const questions: QuizQuestion[] = [
  {
    question: 'Which one is the verb?',
    options: ['affect', 'effect', 'effects', 'affection'],
    answer: 0,
    mistakes: [null, { key: 'confusion:affect/effect', label: 'You mix up affect and effect' }, null, null],
  },
  { question: 'Which one is the noun?', options: ['a', 'b', 'c', 'd'], answer: 2 },
]

function show(ui: React.ReactNode) {
  return render(<QueryClientProvider client={new QueryClient()}>{ui}</QueryClientProvider>)
}

const click = (name: string) => fireEvent.click(screen.getByRole('button', { name }))

describe('QuizPlayer', () => {
  it('shows the answer only after the confidence rating, and reports every answer', () => {
    const onAnswer = vi.fn()
    show(<QuizPlayer questions={questions} title="Quiz" onAnswer={onAnswer} />)
    expect(screen.queryByText('study.howSure')).not.toBeInTheDocument()

    fireEvent.click(screen.getByText('affection'))
    fireEvent.click(screen.getByText('effect'))
    expect(screen.queryByText('study.incorrect')).not.toBeInTheDocument()
    click('study.confidenceCertain')
    expect(screen.getByText('study.incorrect')).toBeInTheDocument()
    expect(screen.getByText('You mix up affect and effect')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'study.nextQuestion' })).toHaveFocus()

    click('study.nextQuestion')
    fireEvent.click(screen.getByText('c'))
    click('study.confidenceGuess')
    click('study.seeScore')

    const first = { choice: 1, confidence: 'certain' }
    expect(onAnswer.mock.calls.map(([, answers]) => answers)).toEqual([
      [first, null],
      [first, { choice: 2, confidence: 'guess' }],
    ])
    expect(onAnswer.mock.calls[0][0]).toBe(onAnswer.mock.calls[1][0])
    // The lucky guess is up for review too.
    expect(screen.getByText('study.reviewMissed')).toBeInTheDocument()
    expect(screen.getByText('study.reviewGuessed')).toBeInTheDocument()

    click('study.retake')
    fireEvent.click(screen.getByText('affect'))
    click('study.confidenceFairly')
    expect(onAnswer.mock.calls[2][0]).not.toBe(onAnswer.mock.calls[0][0])
  })

  it('lists earlier scores without runs left halfway', () => {
    const at = '2026-01-01T00:00:00Z'
    show(
      <QuizPlayer
        questions={[questions[1]]}
        title="Quiz"
        attempts={[
          { score: 7, total: 10, at },
          { id: 'half', score: 1, total: 2, at, answers: [{ choice: 0, confidence: 'fairly' }, null] },
        ]}
      />
    )
    fireEvent.click(screen.getByText('c'))
    click('study.confidenceCertain')
    click('study.seeScore')
    expect(screen.getByText(/7\/10/)).toBeInTheDocument()
    expect(screen.queryByText(/1\/2/)).not.toBeInTheDocument()
  })
})

describe('RecurringMistakesDialog', () => {
  beforeEach(() => vi.clearAllMocks())

  const mistake = (over: Partial<NotebookMistake>): NotebookMistake => ({
    key: 'gap:x',
    label: 'You miss x',
    status: 'recurring',
    times: 2,
    certain: 0,
    last_at: '',
    questions: [{ note_id: 'note:a', note_title: 'Quiz A', question: 'Q1', chosen: 'wrong', answer: 'right' }],
    ...over,
  })

  it('groups mistakes and opens the quiz one came from', async () => {
    vi.mocked(studyApi.mistakes).mockResolvedValue([
      mistake({}),
      mistake({ key: 'question:note:a/1', label: null, status: 'once', times: 1 }),
    ])
    const onOpenQuiz = vi.fn()
    show(<RecurringMistakesDialog notebookId="notebook:n" onClose={vi.fn()} onOpenQuiz={onOpenQuiz} />)
    fireEvent.click(await screen.findByText('You miss x'))
    expect(screen.getByText('study.mistakesRecurring')).toBeInTheDocument()
    expect(screen.getByText('study.missedQuestion')).toBeInTheDocument()
    expect(screen.queryByText('study.mistakesResolved')).not.toBeInTheDocument()
    click('Quiz A')
    expect(onOpenQuiz).toHaveBeenCalledWith('note:a')
  })

  it('says where mistakes come from when there are none', async () => {
    vi.mocked(studyApi.mistakes).mockResolvedValue([])
    show(<RecurringMistakesDialog notebookId="notebook:n" onClose={vi.fn()} onOpenQuiz={vi.fn()} />)
    await waitFor(() => expect(screen.getByText('study.mistakesEmpty')).toBeInTheDocument())
  })
})
