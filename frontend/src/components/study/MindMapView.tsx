'use client'

import { useCallback, useEffect, useRef, useState } from 'react'
import { ChevronsDownUp, ChevronsUpDown, Download, Maximize2 } from 'lucide-react'
import type { Markmap } from 'markmap-view'
import { Button } from '@/components/ui/button'
import { LoadingSpinner } from '@/components/common/LoadingSpinner'
import { useTranslation } from '@/lib/hooks/use-translation'
import { safeFileName } from '@/lib/study/anki'
import {
  downloadBlob,
  mindMapMath,
  type OutlineNode,
  protectMath,
  restoreMath,
  setFolding,
  standaloneSvg,
  svgToPng,
} from '@/lib/study/mindmap'

export function MindMapView({ markdown, title }: { markdown: string; title: string }) {
  const { t } = useTranslation()
  const svgRef = useRef<SVGSVGElement>(null)
  const mapRef = useRef<Markmap | null>(null)
  const rootRef = useRef<OutlineNode | null>(null)
  const [ready, setReady] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    async function render() {
      try {
        const [{ Transformer }, { Markmap }, katex] = await Promise.all([
          import('markmap-lib/no-plugins'),
          import('markmap-view'),
          import('katex'),
        ])
        if (cancelled || !svgRef.current) return
        const { text, formulas } = protectMath(markdown)
        const { root } = new Transformer().transform(text)
        restoreMath(root as OutlineNode, formulas, (tex, display) =>
          mindMapMath(katex.default.renderToString(tex, { output: 'mathml', displayMode: display, throwOnError: false }))
        )
        rootRef.current = root as OutlineNode
        mapRef.current?.destroy()
        mapRef.current = Markmap.create(svgRef.current, { duration: 300, maxWidth: 320, autoFit: true }, root)
        setReady(true)
      } catch (e) {
        console.error('Mind map render failed', e)
        if (!cancelled) setError(t('study.mindmapFailed'))
      }
    }
    render()
    return () => {
      cancelled = true
      mapRef.current?.destroy()
      mapRef.current = null
    }
  }, [markdown, t])

  const refold = useCallback(async (depth: number) => {
    const map = mapRef.current
    const root = rootRef.current
    if (!map || !root) return
    setFolding(root, depth)
    await map.setData(root as Parameters<Markmap['setData']>[0])
    await map.fit()
  }, [])

  const exportImage = useCallback(
    async (format: 'svg' | 'png') => {
      const map = mapRef.current
      const svg = svgRef.current
      if (!map || !svg) return
      const { markup, width, height } = standaloneSvg(svg, map.getStyleContent())
      if (format === 'svg') {
        downloadBlob(safeFileName(title, 'svg'), new Blob([markup], { type: 'image/svg+xml' }))
      } else {
        try {
          downloadBlob(safeFileName(title, 'png'), await svgToPng(markup, width, height))
        } catch (e) {
          console.error(e)
          setError(t('study.mindmapExportFailed'))
        }
      }
    },
    [title, t]
  )

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="outline" size="sm" onClick={() => refold(0)} disabled={!ready}>
          <ChevronsUpDown className="h-4 w-4 mr-1" />
          {t('study.expandAll')}
        </Button>
        <Button variant="outline" size="sm" onClick={() => refold(1)} disabled={!ready}>
          <ChevronsDownUp className="h-4 w-4 mr-1" />
          {t('study.collapseAll')}
        </Button>
        <Button variant="outline" size="sm" onClick={() => mapRef.current?.fit()} disabled={!ready}>
          <Maximize2 className="h-4 w-4 mr-1" />
          {t('study.fit')}
        </Button>
        <div className="flex-1" />
        <Button variant="outline" size="sm" onClick={() => exportImage('svg')} disabled={!ready}>
          <Download className="h-4 w-4 mr-1" />
          SVG
        </Button>
        <Button variant="outline" size="sm" onClick={() => exportImage('png')} disabled={!ready}>
          <Download className="h-4 w-4 mr-1" />
          PNG
        </Button>
      </div>
      <p className="text-xs text-muted-foreground">{t('study.mindmapHint')}</p>
      {error && <p className="text-sm text-warn">{error}</p>}
      <div className="relative h-[60vh] min-h-[320px] w-full rounded-md border bg-card overflow-hidden">
        {!ready && !error && (
          <div className="absolute inset-0 flex items-center justify-center">
            <LoadingSpinner />
          </div>
        )}
        <svg ref={svgRef} className="markmap h-full w-full text-foreground" aria-label={title} role="img" />
      </div>
    </div>
  )
}
