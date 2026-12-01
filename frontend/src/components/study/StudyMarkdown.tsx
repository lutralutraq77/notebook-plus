'use client'

import { useCallback, useMemo } from 'react'
import { MarkdownRenderer } from '@/components/ui/markdown-renderer'
import { useModalManager } from '@/lib/hooks/use-modal-manager'
import { useTranslation } from '@/lib/hooks/use-translation'
import { useReferenceTitles } from '@/lib/hooks/use-reference-titles'
import {
  convertReferencesToCompactMarkdown,
  createCompactReferenceLinkComponent,
  type CitationDetails,
} from '@/lib/utils/source-references'

/** Markdown with [source:id] citations turned into numbered, clickable references. */
export function StudyMarkdown({ content, compact = false }: { content: string; compact?: boolean }) {
  const { t } = useTranslation()
  const titles = useReferenceTitles()
  const { openModal } = useModalManager()

  const handleReferenceClick = useCallback(
    (type: string, id: string, details?: CitationDetails) => {
      const modalType = type === 'source_insight' ? 'insight' : (type as 'source' | 'note' | 'insight')
      openModal(modalType, id, { quote: details?.status === 'verified' ? details.quote : undefined })
    },
    [openModal]
  )

  const referencesLabel = t('common.references')
  const markdown = useMemo(
    () =>
      compact
        ? content.replace(/\s*\[(?:source|note|insight|source_insight):[^\]]*\]/g, '')
        : convertReferencesToCompactMarkdown(content, referencesLabel, titles),
    [compact, content, referencesLabel, titles]
  )
  const components = useMemo(() => ({ a: createCompactReferenceLinkComponent(handleReferenceClick) }), [handleReferenceClick])

  return (
    <MarkdownRenderer components={components}>
      {markdown}
    </MarkdownRenderer>
  )
}
