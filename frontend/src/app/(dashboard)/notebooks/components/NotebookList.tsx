'use client'

import { useState } from 'react'
import { Book, ChevronRight } from 'lucide-react'
import { NotebookResponse } from '@/lib/types/api'
import { NotebookCard } from './NotebookCard'
import { NotebookRow } from './NotebookRow'
import { useNotebookViewStore } from '@/lib/stores/notebook-view-store'
import { LoadingSpinner } from '@/components/common/LoadingSpinner'
import { EmptyState } from '@/components/common/EmptyState'
import { cn } from '@/lib/utils'

interface NotebookListProps {
  notebooks?: NotebookResponse[]
  isLoading: boolean
  /** Section heading; the main list has none. */
  title?: string
  /** Starts closed and opens from its heading (used for Archived). */
  collapsible?: boolean
  emptyTitle: string
  emptyDescription: string
}

export function NotebookList({
  notebooks,
  isLoading,
  title,
  collapsible = false,
  emptyTitle,
  emptyDescription,
}: NotebookListProps) {
  const viewMode = useNotebookViewStore((state) => state.viewMode)
  const [isExpanded, setIsExpanded] = useState(!collapsible)

  if (isLoading) {
    return (
      <div className="flex items-center justify-center py-12">
        <LoadingSpinner size="lg" delayed />
      </div>
    )
  }

  if (!notebooks || notebooks.length === 0) {
    // A collapsible section with nothing in it (e.g. no archived match) is hidden.
    return collapsible ? null : <EmptyState icon={Book} title={emptyTitle} description={emptyDescription} />
  }

  return (
    <section className="space-y-3">
      {title &&
        (collapsible ? (
          <button
            type="button"
            onClick={() => setIsExpanded(!isExpanded)}
            aria-expanded={isExpanded}
            className="flex items-center gap-1.5 rounded-md px-1 py-0.5 text-sm font-semibold outline-none hover:bg-foreground/[0.06] focus-visible:ring-2 focus-visible:ring-ring/60"
          >
            <ChevronRight className={cn('h-4 w-4 transition-transform', isExpanded && 'rotate-90')} />
            {title}
            <span className="font-normal text-muted-foreground">{notebooks.length}</span>
          </button>
        ) : (
          <h2 className="px-1 text-sm font-semibold">{title}</h2>
        ))}

      {isExpanded &&
        (viewMode === 'list' ? (
          <div className="divide-y overflow-hidden rounded-lg border bg-card">
            {notebooks.map((notebook) => (
              <NotebookRow key={notebook.id} notebook={notebook} />
            ))}
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-3">
            {notebooks.map((notebook) => (
              <NotebookCard key={notebook.id} notebook={notebook} />
            ))}
          </div>
        ))}
    </section>
  )
}
