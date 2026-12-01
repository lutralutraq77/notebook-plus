'use client'

import { Pin, PinOff } from 'lucide-react'
import { DropdownMenuItem } from '@/components/ui/dropdown-menu'
import { useUpdateNotebook } from '@/lib/hooks/use-notebooks'
import { useTranslation } from '@/lib/hooks/use-translation'
import type { NotebookResponse } from '@/lib/types/api'

/**
 * "Add to / Remove from Quick access" for a notebook's ⋮ menu. The sidebar's
 * Quick access lists only notebooks added this way. Archived notebooks are
 * not offered (the sidebar hides them).
 */
export function QuickAccessMenuItem({ notebook }: { notebook: NotebookResponse }) {
  const { t } = useTranslation()
  const updateNotebook = useUpdateNotebook()
  const inQuickAccess = !!notebook.quick_access_at
  if (notebook.archived && !inQuickAccess) return null

  return (
    <DropdownMenuItem
      className="gap-2"
      onClick={(e) => {
        e.stopPropagation()
        updateNotebook.mutate({ id: notebook.id, data: { quick_access: !inQuickAccess } })
      }}
    >
      {inQuickAccess ? <PinOff className="h-4 w-4" /> : <Pin className="h-4 w-4" />}
      {inQuickAccess ? t('notebooks.removeFromQuickAccess') : t('notebooks.addToQuickAccess')}
    </DropdownMenuItem>
  )
}
