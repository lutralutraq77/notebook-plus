'use client'

import * as React from 'react'
import { cn } from '@/lib/utils'

export interface SegmentedOption {
  value: string
  label: string
  disabled?: boolean
}

interface SegmentedProps {
  id?: string
  value: string
  options: SegmentedOption[]
  onValueChange: (value: string) => void
  disabled?: boolean
  'aria-label'?: string
  'aria-labelledby'?: string
  className?: string
}

/**
 * GNOME linked toggle buttons: every choice visible, one click to pick —
 * used instead of a drop-down when there are only a few options.
 * ←/→ move between choices, as in a radio group.
 */
export function Segmented({ id, value, options, onValueChange, disabled, className, ...aria }: SegmentedProps) {
  const refs = React.useRef<(HTMLButtonElement | null)[]>([])
  const enabled = options.map((o) => !(disabled || o.disabled))

  const move = (from: number, step: number) => {
    for (let i = 1; i <= options.length; i++) {
      const next = (from + step * i + options.length) % options.length
      if (enabled[next]) {
        onValueChange(options[next].value)
        refs.current[next]?.focus()
        return
      }
    }
  }

  return (
    <div
      id={id}
      role="radiogroup"
      {...aria}
      className={cn('inline-flex max-w-full flex-wrap gap-0.5 rounded-lg bg-foreground/[0.06] p-0.5', className)}
    >
      {options.map((option, index) => {
        const checked = option.value === value
        return (
          <button
            key={option.value}
            ref={(el) => {
              refs.current[index] = el
            }}
            type="button"
            role="radio"
            aria-checked={checked}
            disabled={!enabled[index]}
            tabIndex={checked || (!value && index === 0) ? 0 : -1}
            onClick={() => onValueChange(option.value)}
            onKeyDown={(e) => {
              if (e.key === 'ArrowRight' || e.key === 'ArrowDown') {
                e.preventDefault()
                move(index, 1)
              } else if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') {
                e.preventDefault()
                move(index, -1)
              }
            }}
            className={cn(
              'h-8 rounded-md px-3 text-sm font-medium transition-colors outline-none',
              'focus-visible:ring-2 focus-visible:ring-ring/60 disabled:cursor-not-allowed disabled:opacity-45',
              checked ? 'bg-card text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground'
            )}
          >
            {option.label}
          </button>
        )
      })}
    </div>
  )
}
