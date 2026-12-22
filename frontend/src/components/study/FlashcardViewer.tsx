'use client'

import { useCallback, useEffect, useMemo, useState } from 'react'
import { ChevronLeft, ChevronRight, Download, RotateCcw, Shuffle } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { useTranslation } from '@/lib/hooks/use-translation'
import type { Flashcard } from '@/lib/types/study'
import { buildAnkiFile, downloadTextFile, safeFileName } from '@/lib/study/anki'
import { useQuizAiDownload } from './QuizAiDownload'
import { StudyMarkdown } from './StudyMarkdown'
import { SourceLink } from './SourceLink'

function shuffled(length: number): number[] {
  const order = Array.from({ length }, (_, i) => i)
  for (let i = order.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1))
    ;[order[i], order[j]] = [order[j], order[i]]
  }
  return order
}

interface FlashcardViewerProps {
  cards: Flashcard[]
  title: string
  notebookName?: string
}

export function FlashcardViewer({ cards, title, notebookName }: FlashcardViewerProps) {
  const { t } = useTranslation()
  const [order, setOrder] = useState<number[]>(() => cards.map((_, i) => i))
  const [position, setPosition] = useState(0)
  const [flipped, setFlipped] = useState(false)
  const [isShuffled, setIsShuffled] = useState(false)

  const card = cards[order[position] ?? 0]
  const atStart = position === 0
  const atEnd = position === cards.length - 1

  const go = useCallback(
    (step: number) => {
      setPosition(p => Math.min(Math.max(p + step, 0), cards.length - 1))
      setFlipped(false)
    },
    [cards.length]
  )

  const toggleShuffle = () => {
    setOrder(isShuffled ? cards.map((_, i) => i) : shuffled(cards.length))
    setIsShuffled(!isShuffled)
    setPosition(0)
    setFlipped(false)
  }

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null
      if (target && ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName)) return
      if (e.key === 'ArrowRight') go(1)
      else if (e.key === 'ArrowLeft') go(-1)
      else if ((e.key === ' ' || e.key === 'Enter') && target?.tagName !== 'BUTTON') {
        e.preventDefault()
        setFlipped(f => !f)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [go])

  const quizAi = useQuizAiDownload({ cards }, title, notebookName)
  const ankiFile = useMemo(() => buildAnkiFile(cards, title), [cards, title])

  if (!card) return null

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-sm text-muted-foreground" aria-live="polite">
          {t('study.cardOf', { current: position + 1, total: cards.length })}
        </span>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant={isShuffled ? 'secondary' : 'outline'}
            size="sm"
            onClick={toggleShuffle}
            aria-pressed={isShuffled}
          >
            <Shuffle className="h-4 w-4 mr-1" />
            {t('study.shuffle')}
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() => downloadTextFile(safeFileName(title, 'txt'), ankiFile)}
          >
            <Download className="h-4 w-4 mr-1" />
            {t('study.downloadAnki')}
          </Button>
          {quizAi.button}
        </div>
      </div>
      {quizAi.hint}

      <div
        role="button"
        tabIndex={0}
        onClick={() => setFlipped(f => !f)}
        aria-label={flipped ? t('study.showFront') : t('study.showBack')}
        className={cn(
          'min-h-[240px] w-full cursor-pointer rounded-lg border p-5 sm:p-8 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
          'flex flex-col justify-center gap-3',
          flipped ? 'bg-fern-tint border-fern' : 'bg-card hover:bg-accent/40'
        )}
      >
        <span className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
          {flipped ? t('study.answer') : t('study.question')}
        </span>
        <div className="text-base">
          <StudyMarkdown content={flipped ? card.back : card.front} compact />
        </div>
        {flipped && card.extra && (
          <div className="text-sm text-muted-foreground border-t pt-3">
            <StudyMarkdown content={card.extra} compact />
          </div>
        )}
        {!flipped && (
          <span className="text-xs text-muted-foreground">{t('study.tapToFlip')}</span>
        )}
      </div>

      <div className="flex items-center justify-between gap-2">
        <Button variant="outline" onClick={() => go(-1)} disabled={atStart}>
          <ChevronLeft className="h-4 w-4 mr-1" />
          {t('study.previous')}
        </Button>
        <div className="flex items-center gap-3">
          <SourceLink sourceId={card.source} quote={card.quote} verified={card.quote_verified} />
          {atEnd && (
            <Button
              variant="ghost"
              size="sm"
              onClick={() => {
                setPosition(0)
                setFlipped(false)
              }}
            >
              <RotateCcw className="h-4 w-4 mr-1" />
              {t('study.startOver')}
            </Button>
          )}
        </div>
        <Button onClick={() => go(1)} disabled={atEnd}>
          {t('study.next')}
          <ChevronRight className="h-4 w-4 ml-1" />
        </Button>
      </div>
    </div>
  )
}
