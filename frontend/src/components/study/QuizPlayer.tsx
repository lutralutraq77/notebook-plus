'use client'

import { useState } from 'react'
import { Check, ChevronRight, RotateCcw, X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { useTranslation } from '@/lib/hooks/use-translation'
import type { QuizAttempt, QuizQuestion } from '@/lib/types/study'
import { useQuizAiDownload } from './QuizAiDownload'
import { StudyMarkdown } from './StudyMarkdown'
import { SourceLink } from './SourceLink'

const LETTERS = ['A', 'B', 'C', 'D']

interface QuizPlayerProps {
  questions: QuizQuestion[]
  title: string
  notebookName?: string
  attempts?: QuizAttempt[]
  onFinish?: (attempt: QuizAttempt) => void
}

export function QuizPlayer({ questions, title, notebookName, attempts = [], onFinish }: QuizPlayerProps) {
  const { t } = useTranslation()
  const quizAi = useQuizAiDownload({ questions }, title, notebookName)
  const [index, setIndex] = useState(0)
  const [answers, setAnswers] = useState<(number | null)[]>(() => questions.map(() => null))
  const [finished, setFinished] = useState(false)

  const question = questions[index]
  const chosen = answers[index]
  const revealed = chosen !== null
  const score = answers.filter((a, i) => a === questions[i].answer).length

  const choose = (option: number) => {
    if (revealed) return
    setAnswers(prev => prev.map((a, i) => (i === index ? option : a)))
  }

  const next = () => {
    if (index < questions.length - 1) {
      setIndex(index + 1)
      return
    }
    setFinished(true)
    onFinish?.({ score, total: questions.length, at: new Date().toISOString() })
  }

  const retake = () => {
    setAnswers(questions.map(() => null))
    setIndex(0)
    setFinished(false)
  }

  if (finished) {
    const missed = questions
      .map((q, i) => ({ q, i, a: answers[i] }))
      .filter(({ q, a }) => a !== q.answer)
    return (
      <div className="flex flex-col gap-4">
        <div className="rounded-lg border p-6 text-center">
          <p className="text-sm text-muted-foreground">{t('study.yourScore')}</p>
          <p className="text-4xl font-semibold mt-1">
            {score} / {questions.length}
          </p>
        </div>
        {missed.length > 0 && (
          <div className="space-y-3">
            <h3 className="text-sm font-semibold">{t('study.reviewMissed')}</h3>
            {missed.map(({ q, i }) => (
              <div key={i} className="rounded-md border p-3 text-sm space-y-1">
                <StudyMarkdown content={`**${i + 1}.** ${q.question}`} compact />
                <div className="text-fern-deep">
                  <StudyMarkdown content={`**${LETTERS[q.answer]}.** ${q.options[q.answer]}`} compact />
                </div>
                {q.explanation && (
                  <div className="text-muted-foreground">
                    <StudyMarkdown content={q.explanation} compact />
                  </div>
                )}
                <SourceLink sourceId={q.source} quote={q.quote} verified={q.quote_verified} />
              </div>
            ))}
          </div>
        )}
        {attempts.length > 0 && (
          <p className="text-xs text-muted-foreground">
            {t('study.previousScores')}{' '}
            {attempts
              .slice(-5)
              .map(a => `${a.score}/${a.total}`)
              .join(' · ')}
          </p>
        )}
        <div className="flex flex-wrap items-center justify-between gap-2">
          <Button onClick={retake}>
            <RotateCcw className="h-4 w-4 mr-1" />
            {t('study.retake')}
          </Button>
          {quizAi.button}
        </div>
        {quizAi.hint}
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between text-sm text-muted-foreground" aria-live="polite">
        <span>{t('study.questionOf', { current: index + 1, total: questions.length })}</span>
        <span>{t('study.scoreSoFar', { score })}</span>
      </div>

      <div className="text-base font-medium">
        <StudyMarkdown content={question.question} compact />
      </div>

      <div className="grid gap-2" role="list">
        {question.options.map((option, i) => {
          const isCorrect = i === question.answer
          const isChosen = i === chosen
          return (
            <button
              key={i}
              type="button"
              role="listitem"
              onClick={() => choose(i)}
              disabled={revealed}
              className={cn(
                'flex w-full items-start gap-3 rounded-md border p-3 text-left text-sm transition-colors',
                !revealed && 'hover:bg-accent/50',
                revealed && isCorrect && 'border-fern bg-fern-tint',
                revealed && isChosen && !isCorrect && 'border-warn bg-warn-tint',
                revealed && !isCorrect && !isChosen && 'opacity-60'
              )}
            >
              <span className="font-semibold w-5 shrink-0">{LETTERS[i]}</span>
              <span className="flex-1 min-w-0">
                <StudyMarkdown content={option} compact />
              </span>
              {revealed && isCorrect && <Check className="h-4 w-4 shrink-0 text-fern" aria-label={t('study.correct')} />}
              {revealed && isChosen && !isCorrect && <X className="h-4 w-4 shrink-0 text-warn" aria-label={t('study.incorrect')} />}
            </button>
          )
        })}
      </div>

      {revealed && (
        <div className="rounded-md bg-muted p-3 text-sm space-y-2">
          <p className="font-semibold">
            {chosen === question.answer ? t('study.correct') : t('study.incorrect')}
          </p>
          {question.explanation && <StudyMarkdown content={question.explanation} compact />}
          <SourceLink sourceId={question.source} quote={question.quote} verified={question.quote_verified} />
        </div>
      )}

      <div className="flex flex-wrap-reverse items-center justify-between gap-2">
        {quizAi.button}
        <Button onClick={next} className="ml-auto" disabled={!revealed}>
          {index < questions.length - 1 ? t('study.nextQuestion') : t('study.seeScore')}
          <ChevronRight className="h-4 w-4 ml-1" />
        </Button>
      </div>
      {quizAi.hint}
    </div>
  )
}
