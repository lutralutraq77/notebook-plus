'use client'

import { FileText } from 'lucide-react'
import { CitationTooltip } from '@/components/common/CitationTooltip'
import { useModalManager } from '@/lib/hooks/use-modal-manager'
import { useTranslation } from '@/lib/hooks/use-translation'
import { cn } from '@/lib/utils'

/**
 * A small "Source" link that opens the cited source. With quoted citations
 * on, it shows the quote on hover, opens a verified quote at its passage and
 * marks an unverified one.
 */
export function SourceLink({
  sourceId,
  quote,
  verified,
}: {
  sourceId?: string | null
  quote?: string | null
  verified?: boolean | null
}) {
  const { t } = useTranslation()
  const { openModal } = useModalManager()
  if (!sourceId) return null
  const checked = verified === true || verified === false
  const link = (
    <button
      type="button"
      onClick={(e) => {
        e.stopPropagation()
        openModal('source', sourceId, { quote: verified ? quote ?? undefined : undefined })
      }}
      className={cn(
        'inline-flex items-center gap-1 text-xs hover:underline',
        checked && !verified ? 'text-cite-warn underline decoration-dotted' : 'text-cite-source'
      )}
      data-citation-status={checked ? (verified ? 'verified' : 'unverified') : undefined}
    >
      <FileText className="h-3 w-3" />
      {t('study.openSource')}
      {checked && !verified && <span aria-hidden="true">{'⚠'}</span>}
    </button>
  )
  if (!checked) return link
  return (
    <CitationTooltip quote={quote ?? undefined} status={verified ? 'verified' : 'unverified'}>
      {link}
    </CitationTooltip>
  )
}
