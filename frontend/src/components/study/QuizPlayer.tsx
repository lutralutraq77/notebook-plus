'use client'

import { useEffect, useRef, useState } from 'react'
import { Check, ChevronRight, Repeat, RotateCcw, X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { useTranslation } from '@/lib/hooks/use-translation'
import { CONFIDENCES } from '@/lib/types/study'
import type { Confidence, QuizAnswer, QuizAttempt, QuizQuestion } from '@/lib/types/study'
import { CONFIDENCE_LABEL_KEYS } from '@/lib/study/labels'
import { useQuizAiDownload } from './QuizAiDownload'
import { StudyMarkdown } from './StudyMarkdown'
import { SourceLink } from './SourceLink'

const LETTERS = ['A', 'B', 'C', 'D']

// crypto.randomUUID needs HTTPS, which a phone on the home network doesn't have.
const newAttemptId = () => `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`

interface QuizPlayerProps {
  questions: QuizQuestion[]
  title: string
  notebookName?: string
  attempts?: QuizAttempt[]
  /** Called after every answer with the whole run so far. */
  onAnswer?: (attemptId: string, answers: (QuizAnswer | null)[]) => void
  onShowMistakes?: () => void
}

export function QuizPlayer({ questions, title, notebookName, attempts = [], onAnswer, onShowMistakes }: QuizPlayerProps) {
  const { t } = useTranslation()
  const quizAi = useQuizAiDownload({ questions }, title, notebookName)
  const [index, setIndex] = useState(0)
  const [answers, setAnswers] = useState<(QuizAnswer | null)[]>(() => questions.map(() => null))
  // The option picked, until rating it turns it into the answer.
  const [picked, setPicked] = useState<number | null>(null)
  const [attemptId, setAttemptId] = useState(newAttemptId)
  const [finished, setFinished] = useState(false)
  const nextRef = useRef<HTMLButtonElement>(null)

  const question = questions[index]
  const answer = answers[index]
  const revealed = answer !== null
  const chosen = answer?.choice ?? picked
  const mistake = answer && question.mistakes?.[answer.choice]
  const score = answers.filter((a, i) => a?.choice === questions[i].answer).length

  // The rating buttons go away with the answer; keep the keyboard in place.
  useEffect(() => {
    if (revealed) nextRef.current?.focus({ preventScroll: true })
  }, [revealed])

  // On a phone the rating can be below the fold.
  const ratingRef = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (picked !== null) ratingRef.current?.scrollIntoView?.({ block: 'nearest' })
  }, [picked])

  const rate = (confidence: Confidence) => {
    if (picked === null) return
    const updated = answers.map((a, i) => (i === index ? { choice: picked, confidence } : a))
    setAnswers(updated)
    setPicked(null)
    onAnswer?.(attemptId, updated)
  }

  const next = () => {
    if (index < questions.length - 1) setIndex(index + 1)
    else setFinished(true)
  }

  const retake = () => {
    setAnswers(questions.map(() => null))
    setAttemptId(newAttemptId())
    setIndex(0)
    setFinished(false)
  }

  if (finished) {
    const answered = questions.map((q, i) => ({ q, i, a: answers[i] }))
    const missed = answered.filter(({ q, a }) => a?.choice !== q.answer)
    const guessed = answered.filter(({ q, a }) => a?.choice === q.answer && a.confidence === 'guess')
    // Runs left halfway have no score to compare with.
    const previous = attempts.filter(a => a.id !== attemptId && !a.answers?.includes(null))
    const review = (title: string, items: typeof answered) => items.length > 0 && (
      <div className="space-y-3">
        <h3 className="text-sm font-semibold">{title}</h3>
        {items.map(({ q, i, a }) => {
          const made = a && q.mistakes?.[a.choice]
          return (
            <div key={i} className="rounded-md border p-3 text-sm space-y-1">
              <StudyMarkdown content={`**${i + 1}.** ${q.question}`} compact />
              {a && a.choice !== q.answer && (
                <div>
                  <div className="flex items-start gap-2">
                    <X className="mt-0.5 h-4 w-4 shrink-0 text-warn" aria-label={t('study.yourAnswer')} />
                    <StudyMarkdown content={`**${LETTERS[a.choice]}.** ${q.options[a.choice]}`} compact />
                  </div>
                  <p className="pl-6 text-xs text-muted-foreground">
                    {t(CONFIDENCE_LABEL_KEYS[a.confidence])}
                    {made && ` · ${made.label}`}
                  </p>
                </div>
              )}
              <div className="flex items-start gap-2">
                <Check className="mt-0.5 h-4 w-4 shrink-0 text-fern" aria-label={t('study.correct')} />
                <StudyMarkdown content={`**${LETTERS[q.answer]}.** ${q.options[q.answer]}`} compact />
              </div>
              {q.explanation && (
                <div className="text-muted-foreground">
                  <StudyMarkdown content={q.explanation} compact />
                </div>
              )}
              <SourceLink sourceId={q.source} quote={q.quote} verified={q.quote_verified} />
            </div>
          )
        })}
      </div>
    )
    return (
      <div className="flex flex-col gap-4">
        <div className="rounded-lg border p-6 text-center">
          <p className="text-sm text-muted-foreground">{t('study.yourScore')}</p>
          <p className="text-4xl font-semibold mt-1">
            {score} / {questions.length}
          </p>
        </div>
        {review(t('study.reviewMissed'), missed)}
        {review(t('study.reviewGuessed'), guessed)}
        {previous.length > 0 && (
          <p className="text-xs text-muted-foreground">
            {t('study.previousScores')}{' '}
            {previous
              .slice(-5)
              .map(a => `${a.score}/${a.total}`)
              .join(' · ')}
          </p>
        )}
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap gap-2">
            <Button onClick={retake}>
              <RotateCcw className="h-4 w-4 mr-1" />
              {t('study.retake')}
            </Button>
            {onShowMistakes && (
              <Button variant="outline" onClick={onShowMistakes}>
                <Repeat className="h-4 w-4 mr-1" />
                {t('study.recurringMistakes')}
              </Button>
            )}
          </div>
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

      <div className="grid gap-2">
        {question.options.map((option, i) => {
          const isCorrect = i === question.answer
          const isChosen = i === chosen
          return (
            <button
              key={i}
              type="button"
              aria-pressed={isChosen}
              onClick={() => setPicked(i)}
              disabled={revealed}
              className={cn(
                'flex w-full items-start gap-3 rounded-md border p-3 text-left text-sm transition-colors',
                !revealed && (isChosen ? 'border-primary bg-accent' : 'hover:bg-accent/50'),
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

      {!revealed && picked !== null && (
        <div ref={ratingRef} className="space-y-2" role="group" aria-labelledby="quiz-confidence">
          <p id="quiz-confidence" className="text-sm font-medium">{t('study.howSure')}</p>
          <div className="grid grid-cols-3 gap-2">
            {CONFIDENCES.map((confidence) => (
              <Button
                key={confidence}
                variant="outline"
                className="h-auto min-h-9 whitespace-normal"
                onClick={() => rate(confidence)}
              >
                {t(CONFIDENCE_LABEL_KEYS[confidence])}
              </Button>
            ))}
          </div>
        </div>
      )}

      {revealed && (
        <div className="rounded-md bg-muted p-3 text-sm space-y-2">
          <p className="font-semibold">
            {chosen === question.answer ? t('study.correct') : t('study.incorrect')}
          </p>
          {mistake && <p>{mistake.label}</p>}
          {question.explanation && <StudyMarkdown content={question.explanation} compact />}
          <SourceLink sourceId={question.source} quote={question.quote} verified={question.quote_verified} />
        </div>
      )}

      <div className="flex flex-wrap-reverse items-center justify-between gap-2">
        {quizAi.button}
        <Button ref={nextRef} onClick={next} className="ml-auto" disabled={!revealed}>
          {index < questions.length - 1 ? t('study.nextQuestion') : t('study.seeScore')}
          <ChevronRight className="h-4 w-4 ml-1" />
        </Button>
      </div>
      {quizAi.hint}
    </div>
  )
}
