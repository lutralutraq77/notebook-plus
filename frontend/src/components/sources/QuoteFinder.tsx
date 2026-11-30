'use client'

import { useEffect, useState, type RefObject } from 'react'
import { Quote } from 'lucide-react'
import { useTranslation } from '@/lib/hooks/use-translation'
import { clearQuoteHighlight, highlightQuote } from '@/lib/utils/highlight-quote'

/**
 * Highlights a cited quote in the rendered source text and scrolls to it.
 * The source viewer only has the extracted text (no page layout or page
 * numbers), so the passage is located there.
 */
export function QuoteFinder({
  quote,
  containerRef,
  text,
}: {
  quote: string
  containerRef: RefObject<HTMLDivElement | null>
  text?: string | null
}) {
  const { t } = useTranslation()
  const [found, setFound] = useState<boolean | null>(null)

  useEffect(() => {
    const container = containerRef.current
    if (!container || !text) return
    // Wait a frame so the Markdown (and its maths) has rendered.
    const frame = requestAnimationFrame(() => setFound(highlightQuote(container, quote)))
    return () => {
      cancelAnimationFrame(frame)
      clearQuoteHighlight()
    }
  }, [quote, containerRef, text])

  return (
    <div className="mb-4 rounded-md border-l-4 border-gold bg-gold-tint/60 px-3 py-2 text-sm" role="status">
      <p className="flex items-center gap-1 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
        <Quote className="h-3 w-3" />
        {t('citations.citedPassage')}
      </p>
      <p className="italic mt-1">&ldquo;{quote}&rdquo;</p>
      {found === false && <p className="mt-1 text-xs text-muted-foreground">{t('citations.passageNotFound')}</p>}
    </div>
  )
}
