'use client'

import React from 'react'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { useTranslation } from '@/lib/hooks/use-translation'
import type { CitationStatus } from '@/lib/utils/source-references'

/** Hover card for a checked citation: its quote and whether it was found. */
export function CitationTooltip({
  quote,
  status,
  children,
}: {
  quote?: string
  status: CitationStatus
  children: React.ReactElement
}) {
  const { t } = useTranslation()
  return (
    <Tooltip delayDuration={100}>
      <TooltipTrigger asChild>{children}</TooltipTrigger>
      <TooltipContent side="top" className="max-w-sm text-left">
        {quote ? <p className="italic">&ldquo;{quote}&rdquo;</p> : null}
        <p className={quote ? 'mt-1 text-xs opacity-80' : 'text-xs'}>
          {status === 'verified'
            ? t('citations.verified')
            : quote
              ? t('citations.unverifiedQuote')
              : t('citations.unverifiedNoQuote')}
        </p>
      </TooltipContent>
    </Tooltip>
  )
}
