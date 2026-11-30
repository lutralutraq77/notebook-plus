'use client'

import { useCallback } from 'react'
import { MarkdownRenderer } from '@/components/ui/markdown-renderer'
import { useModalManager } from '@/lib/hooks/use-modal-manager'
import { useTranslation } from '@/lib/hooks/use-translation'
import {
  convertReferencesToCompactMarkdown,
  createCompactReferenceLinkComponent,
  type CitationDetails,
} from '@/lib/utils/source-references'

/** Markdown with [source:id] citations turned into numbered, clickable references. */
export function StudyMarkdown({ content, compact = false }: { content: string; compact?: boolean }) {
  const { t } = useTranslation()
  const { openModal } = useModalManager()

  const handleReferenceClick = useCallback(
    (type: string, id: string, details?: CitationDetails) => {
      const modalType = type === 'source_insight' ? 'insight' : (type as 'source' | 'note' | 'insight')
      openModal(modalType, id, { quote: details?.status === 'verified' ? details.quote : undefined })
    },
    [openModal]
  )

  const markdown = compact
    ? content.replace(/\s*\[(?:source|note|insight|source_insight):[^\]]*\]/g, '')
    : convertReferencesToCompactMarkdown(content, t('common.references'))

  return (
    <MarkdownRenderer components={{ a: createCompactReferenceLinkComponent(handleReferenceClick) }}>
      {markdown}
    </MarkdownRenderer>
  )
}
