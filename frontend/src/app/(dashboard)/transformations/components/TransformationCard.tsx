'use client'

import { useState } from 'react'
import { Button } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/common/ConfirmDialog'
import { Play, Trash2 } from 'lucide-react'
import { Transformation } from '@/lib/types/transformations'
import { useDeleteTransformation } from '@/lib/hooks/use-transformations'
import { useTranslation } from '@/lib/hooks/use-translation'

interface TransformationCardProps {
  transformation: Transformation
  onPlayground?: () => void
  onEdit?: () => void
}

export function TransformationCard({ transformation, onPlayground, onEdit }: TransformationCardProps) {
  const { t } = useTranslation()
  const [showDeleteDialog, setShowDeleteDialog] = useState(false)
  const deleteTransformation = useDeleteTransformation()

  const handleDelete = () => {
    deleteTransformation.mutate(transformation.id)
    setShowDeleteDialog(false)
  }

  // One row of a boxed list: the row opens the editor (which shows the
  // prompt); Playground and Delete are the only other actions.
  return (
    <>
      <div className="group flex items-center gap-1 pr-2 transition-colors hover:bg-foreground/[0.03]">
        <button
          type="button"
          onClick={onEdit}
          className="flex min-w-0 flex-1 flex-col items-start gap-0.5 px-4 py-3 text-left outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring/60"
        >
          <span className="flex max-w-full items-center gap-2">
            <span className="truncate text-sm font-semibold">{transformation.name}</span>
            {transformation.apply_default && (
              <span className="shrink-0 text-xs text-muted-foreground">· {t('common.default')}</span>
            )}
          </span>
          {transformation.description && (
            <span className="max-w-full truncate text-sm text-muted-foreground">{transformation.description}</span>
          )}
        </button>
        {onPlayground && (
          <Button
            variant="ghost"
            size="icon"
            className="size-8 text-muted-foreground"
            onClick={onPlayground}
            aria-label={t('transformations.playground')}
            title={t('transformations.playground')}
          >
            <Play className="h-4 w-4" />
          </Button>
        )}
        <Button
          variant="ghost"
          size="icon"
          className="size-8 text-muted-foreground hover:text-destructive"
          onClick={() => setShowDeleteDialog(true)}
          aria-label={t('common.delete')}
          title={t('common.delete')}
        >
          <Trash2 className="h-4 w-4" />
        </Button>
      </div>

      <ConfirmDialog
        open={showDeleteDialog}
        onOpenChange={setShowDeleteDialog}
        title={t('common.delete')}
        description={t('transformations.deleteConfirm')}
        confirmText={t('common.delete')}
        confirmVariant="destructive"
        onConfirm={handleDelete}
        isLoading={deleteTransformation.isPending}
      />
    </>
  )
}
