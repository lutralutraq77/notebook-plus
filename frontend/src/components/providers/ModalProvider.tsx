'use client'

import dynamic from 'next/dynamic'
import { useModalManager } from '@/lib/hooks/use-modal-manager'
import { useOpenedOnce } from '@/lib/hooks/use-opened-once'

// Loaded when first opened: they bring the Markdown and maths renderers, which
// pages without them don't need.
const NoteEditorDialog = dynamic(() =>
  import('@/app/(dashboard)/notebooks/components/NoteEditorDialog').then((m) => m.NoteEditorDialog)
)
const SourceInsightDialog = dynamic(() =>
  import('@/components/sources/SourceInsightDialog').then((m) => m.SourceInsightDialog)
)
const SourceTextDialog = dynamic(() =>
  import('@/components/sources/SourceTextDialog').then((m) => m.SourceTextDialog)
)

/**
 * Modal Provider Component
 *
 * Renders modals based on URL query parameters (?modal=type&id=xxx)
 * Manages modal state through the useModalManager hook
 *
 * Supported modal types:
 * - source: A source's text, at the cited passage
 * - note: Note editor modal
 * - insight: Source insight modal
 */
export function ModalProvider() {
  const { modalType, modalId, modalQuote, closeModal } = useModalManager()
  const showSource = useOpenedOnce(modalType === 'source')
  const showNote = useOpenedOnce(modalType === 'note')
  const showInsight = useOpenedOnce(modalType === 'insight')

  return (
    <>
      {/* Source Modal */}
      {showSource && <SourceTextDialog
        open={modalType === 'source'}
        onOpenChange={(open) => {
          if (!open) closeModal()
        }}
        sourceId={modalId}
        highlightQuote={modalQuote}
      />}

      {/* Note Modal */}
      {showNote && <NoteEditorDialog
        open={modalType === 'note'}
        onOpenChange={(open) => {
          if (!open) closeModal()
        }}
        notebookId="" // Will need to be fetched or handled in Phase 9
        note={modalId ? { id: modalId, title: null, content: null } : undefined}
        highlightQuote={modalQuote}
      />}

      {/* Source Insight Modal */}
      {showInsight && <SourceInsightDialog
        open={modalType === 'insight'}
        onOpenChange={(open) => {
          if (!open) closeModal()
        }}
        insight={modalId ? { id: modalId, insight_type: '', content: '' } : undefined}
      />}
    </>
  )
}
