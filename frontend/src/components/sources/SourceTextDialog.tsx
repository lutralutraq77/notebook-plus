'use client'

import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { ContentUnavailable } from '@/components/common/ContentUnavailable'
import { LoadingSpinner } from '@/components/common/LoadingSpinner'
import { SourceText } from '@/components/sources/SourceText'
import { useSource } from '@/lib/hooks/use-sources'
import { useTranslation } from '@/lib/hooks/use-translation'
import { isNotFoundError } from '@/lib/utils/error-handler'

interface SourceTextDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  sourceId: string | null
  /** A cited passage to highlight and scroll to. */
  highlightQuote?: string | null
}

/**
 * The text behind a citation or search result, to read and close again.
 * Everything you can do with a source is in Generate study material, on its
 * card and on its own page.
 */
export function SourceTextDialog({ open, onOpenChange, sourceId, highlightQuote }: SourceTextDialogProps) {
  const { t } = useTranslation()
  // Ensure source ID has 'source:' prefix for API calls
  const id = sourceId ? (sourceId.includes(':') ? sourceId : `source:${sourceId}`) : ''
  const { data: source, isPending, error } = useSource(id)

  if (!id) return null

  // A definitive 404 wins over text still cached from before the source was deleted.
  const notFound = !!error && isNotFoundError(error)

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-4xl max-h-[90vh] flex flex-col" aria-describedby={undefined}>
        <DialogHeader>
          <DialogTitle className="pr-8 leading-snug break-words">
            {source && !notFound ? source.title || t('sources.untitledSource') : t('sources.content')}
          </DialogTitle>
        </DialogHeader>
        <div className="flex-1 min-h-0 overflow-y-auto">
          {isPending ? (
            <div className="flex justify-center p-8">
              <LoadingSpinner />
            </div>
          ) : notFound || !source ? (
            <ContentUnavailable
              variant={notFound ? 'not-found' : 'error'}
              onClose={() => onOpenChange(false)}
            />
          ) : (
            <SourceText key={source.id} source={source} highlightQuote={highlightQuote} />
          )}
        </div>
      </DialogContent>
    </Dialog>
  )
}
