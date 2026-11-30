'use client'

import { ReactNode } from 'react'
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from '@/components/ui/tooltip'
import { LucideIcon } from 'lucide-react'
import { cn } from '@/lib/utils'

interface CollapsibleColumnProps {
  isCollapsed: boolean
  onToggle: () => void
  collapsedIcon: LucideIcon
  collapsedLabel: string
  children: ReactNode
}

export function CollapsibleColumn({
  isCollapsed,
  onToggle,
  collapsedIcon: CollapsedIcon,
  collapsedLabel,
  children,
}: CollapsibleColumnProps) {
  const isCJK = /[\u4e00-\u9fa5\u3040-\u30ff\uac00-\ud7af]/.test(collapsedLabel);

  if (isCollapsed) {
    return (
      <TooltipProvider>
        <Tooltip>
          <TooltipTrigger asChild>
            <button
              onClick={onToggle}
              className={cn(
                'flex flex-col items-center justify-center gap-3',
                'w-12 h-full min-h-0',
                'border rounded-lg',
                'bg-card hover:bg-foreground/[0.04]',
                'transition-all duration-150',
                'cursor-pointer group',
                'py-6'
              )}
              aria-label={collapsedLabel}
            >
              <CollapsedIcon className="h-5 w-5 text-muted-foreground group-hover:text-foreground transition-colors flex-shrink-0" />
              <div
                className="text-xs font-medium text-muted-foreground group-hover:text-foreground transition-colors whitespace-nowrap"
                style={{ writingMode: 'vertical-rl', transform: isCJK ? 'none' : 'rotate(180deg)', textOrientation: 'mixed' }}
              >
                {collapsedLabel}
              </div>
            </button>
          </TooltipTrigger>
          <TooltipContent side="right">
            <p>{collapsedLabel}</p>
          </TooltipContent>
        </Tooltip>
      </TooltipProvider>
    )
  }

  return (
    <div className="h-full min-h-0 transition-all duration-150">
      {children}
    </div>
  )
}

interface PaneHeaderProps {
  title: string
  /** Colour of the small marker before the title (the pane's hue). */
  markerClass: string
  /** The pane's buttons: at most one add (+) and one ⋮ menu. */
  children?: ReactNode
}

/** Title row of a notebook pane (Sources, Notes, Chat). */
export function PaneHeader({ title, markerClass, children }: PaneHeaderProps) {
  return (
    <div className="flex h-11 shrink-0 items-center gap-1 border-b pl-4 pr-1.5">
      <h2 className="flex min-w-0 flex-1 items-center gap-2 text-sm font-semibold">
        <span aria-hidden className={cn('h-3.5 w-[3px] shrink-0 rounded-full', markerClass)} />
        <span className="truncate">{title}</span>
      </h2>
      {children}
    </div>
  )
}
