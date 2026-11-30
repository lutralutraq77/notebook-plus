'use client'

import { FileText } from 'lucide-react'
import { useModalManager } from '@/lib/hooks/use-modal-manager'
import { useTranslation } from '@/lib/hooks/use-translation'

/** A small "Source" link that opens the cited source. */
export function SourceLink({ sourceId }: { sourceId?: string | null }) {
  const { t } = useTranslation()
  const { openModal } = useModalManager()
  if (!sourceId) return null
  return (
    <button
      type="button"
      onClick={(e) => {
        e.stopPropagation()
        openModal('source', sourceId)
      }}
      className="inline-flex items-center gap-1 text-xs text-cite-source hover:underline"
    >
      <FileText className="h-3 w-3" />
      {t('study.openSource')}
    </button>
  )
}
