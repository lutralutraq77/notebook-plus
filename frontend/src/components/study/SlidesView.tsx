'use client'

import { useCallback, useEffect, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ChevronLeft, ChevronRight, Download, Loader2 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { LoadingSpinner } from '@/components/common/LoadingSpinner'
import { useTranslation } from '@/lib/hooks/use-translation'
import { studyApi } from '@/lib/api/study'
import { downloadBlob } from '@/lib/study/mindmap'
import { safeFileName } from '@/lib/study/anki'
import { renderDeck, type RenderedDeck } from '@/lib/study/slides-render'
import { printSlides } from '@/lib/study/slides-print'
import { StudyMarkdown } from './StudyMarkdown'

/** Preview of a Marp deck, one slide at a time, with speaker notes and exports. */
export function SlidesView({ markdown, noteId, title }: { markdown: string; noteId: string; title: string }) {
  const { t } = useTranslation()
  const hostRef = useRef<HTMLDivElement>(null)
  const [rendered, setRendered] = useState<RenderedDeck | null>(null)
  const [index, setIndex] = useState(0)
  const [error, setError] = useState<string | null>(null)
  const [exporting, setExporting] = useState<'pdf' | 'pptx' | null>(null)

  const theme = useQuery({ queryKey: ['slides-theme'], queryFn: studyApi.slidesTheme, staleTime: Infinity })

  useEffect(() => {
    if (!theme.data) return
    let cancelled = false
    renderDeck(markdown, theme.data)
      .then(deck => {
        if (!cancelled) setRendered(deck)
      })
      .catch(e => {
        console.error('Slide render failed', e)
        if (!cancelled) setError(t('study.slidesFailed'))
      })
    return () => {
      cancelled = true
    }
  }, [markdown, theme.data, t])

  const count = rendered ? (rendered.html.match(/data-marpit-svg/g) ?? []).length : 0
  const current = Math.min(index, Math.max(count - 1, 0))

  // Render into a shadow root so the deck's CSS can't touch the app.
  useEffect(() => {
    const host = hostRef.current
    if (!host || !rendered) return
    const root = host.shadowRoot ?? host.attachShadow({ mode: 'open' })
    root.innerHTML = `<style>${rendered.css}
:host{display:block}
div.marpit>svg{display:none;width:100%;height:auto}
div.marpit>svg.active{display:block}
</style>${rendered.html}`
  }, [rendered])

  useEffect(() => {
    const slides = hostRef.current?.shadowRoot?.querySelectorAll('div.marpit > svg')
    slides?.forEach((slide, i) => slide.classList.toggle('active', i === current))
  }, [current, rendered])

  const go = useCallback((step: number) => setIndex(i => Math.min(Math.max(i + step, 0), Math.max(count - 1, 0))), [count])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null
      if (target && ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName)) return
      if (e.key === 'ArrowRight' || e.key === 'PageDown') go(1)
      else if (e.key === 'ArrowLeft' || e.key === 'PageUp') go(-1)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [go])

  const exportDeck = async (format: 'pdf' | 'pptx') => {
    setExporting(format)
    setError(null)
    try {
      if (format === 'pdf') {
        if (!theme.data) return
        const deck = await renderDeck(markdown, theme.data, { forPrint: true })
        await printSlides(deck.html, deck.css, safeFileName(title, 'pdf').replace(/\.pdf$/, ''))
      } else {
        downloadBlob(safeFileName(title, 'pptx'), await studyApi.exportSlides(noteId))
      }
    } catch (e) {
      console.error(e)
      setError(t('study.slidesExportFailed'))
    } finally {
      setExporting(null)
    }
  }

  const notes = rendered?.notes[current]?.trim()

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-sm text-muted-foreground" aria-live="polite">
          {count > 0 && t('study.slideOf', { current: current + 1, total: count })}
        </span>
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="outline" size="sm" title={t('study.slidesPdfHint')} onClick={() => exportDeck('pdf')} disabled={!!exporting || !rendered}>
            {exporting === 'pdf' ? <Loader2 className="h-4 w-4 mr-1 animate-spin" /> : <Download className="h-4 w-4 mr-1" />}
            PDF
          </Button>
          <Button variant="outline" size="sm" onClick={() => exportDeck('pptx')} disabled={!!exporting}>
            {exporting === 'pptx' ? <Loader2 className="h-4 w-4 mr-1 animate-spin" /> : <Download className="h-4 w-4 mr-1" />}
            PowerPoint
          </Button>
        </div>
      </div>
      {error && <p className="text-sm text-warn">{error}</p>}
      <div className="rounded-md border overflow-hidden bg-card">
        {!rendered && !error && (
          <div className="flex aspect-video items-center justify-center">
            <LoadingSpinner />
          </div>
        )}
        <div ref={hostRef} />
      </div>
      <div className="flex items-center justify-between gap-2">
        <Button variant="outline" onClick={() => go(-1)} disabled={current === 0}>
          <ChevronLeft className="h-4 w-4 mr-1" />
          {t('study.previous')}
        </Button>
        <Button onClick={() => go(1)} disabled={current >= count - 1}>
          {t('study.next')}
          <ChevronRight className="h-4 w-4 ml-1" />
        </Button>
      </div>
      {notes && (
        <div className="rounded-md bg-muted p-3 text-sm">
          <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground mb-1">
            {t('study.speakerNotes')}
          </p>
          <StudyMarkdown content={notes} />
        </div>
      )}
    </div>
  )
}
