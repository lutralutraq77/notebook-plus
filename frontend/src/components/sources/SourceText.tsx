'use client'

import { useRef } from 'react'
import { ExternalLink, Link as LinkIcon } from 'lucide-react'
import { MarkdownRenderer } from '@/components/ui/markdown-renderer'
import { QuoteFinder } from '@/components/sources/QuoteFinder'
import { useTranslation } from '@/lib/hooks/use-translation'
import type { SourceDetailResponse } from '@/lib/types/api'

export const safeExternalHref = (url: string | null | undefined): string | null => {
  if (!url) return null

  try {
    const parsedUrl = new URL(url)
    return ['http:', 'https:'].includes(parsedUrl.protocol) ? parsedUrl.href : null
  } catch {
    return null
  }
}

const getYouTubeVideoId = (url: string): string | null => {
  const patterns = [
    /(?:youtube\.com\/watch\?v=|youtu\.be\/|youtube\.com\/embed\/)([^&\n?#]+)/,
    /youtube\.com\/watch\?.*v=([^&\n?#]+)/
  ]

  for (const pattern of patterns) {
    const match = url.match(pattern)
    if (match) return match[1]
  }
  return null
}

/** A source's text, with its link or video above it. */
export function SourceText({
  source,
  highlightQuote,
}: {
  source: SourceDetailResponse
  /** A cited passage to highlight and scroll to (quoted citations). */
  highlightQuote?: string | null
}) {
  const { t } = useTranslation()
  const contentRef = useRef<HTMLDivElement>(null)
  const externalHref = safeExternalHref(source.asset?.url)
  const youTubeVideoId = externalHref ? getYouTubeVideoId(externalHref) : null

  return (
    <section>
      {externalHref && !youTubeVideoId && (
        <p className="mb-4 flex items-center gap-2 text-xs text-muted-foreground">
          <LinkIcon className="h-3.5 w-3.5 shrink-0" />
          <a
            href={externalHref}
            target="_blank"
            rel="noopener noreferrer"
            className="truncate font-mono hover:underline"
          >
            {source.asset?.url}
          </a>
        </p>
      )}
      {externalHref && youTubeVideoId && (
        <div className="mb-6">
          <div className="aspect-video rounded-md overflow-hidden bg-black">
            <iframe
              src={`https://www.youtube.com/embed/${youTubeVideoId}`}
              title={t('common.accessibility.ytVideo')}
              className="w-full h-full"
              allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
              allowFullScreen
            />
          </div>
          <div className="mt-2">
            <a
              href={externalHref}
              target="_blank"
              rel="noopener noreferrer"
              className="text-sm text-muted-foreground hover:underline inline-flex items-center gap-1"
            >
              <ExternalLink className="h-3 w-3" />
              {t('sources.openOnYoutube')}
            </a>
          </div>
        </div>
      )}
      {highlightQuote && (
        <QuoteFinder quote={highlightQuote} containerRef={contentRef} text={source.full_text} />
      )}
      <div ref={contentRef}>
        <MarkdownRenderer>
          {source.full_text || t('sources.noContent')}
        </MarkdownRenderer>
      </div>
    </section>
  )
}
