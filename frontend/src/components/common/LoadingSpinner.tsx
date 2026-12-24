import { Loader2 } from 'lucide-react'
import { cn } from '@/lib/utils'

interface LoadingSpinnerProps {
  className?: string
  size?: 'sm' | 'md' | 'lg'
  /** Shows only after half a second, so a quick load doesn't flash a spinner. */
  delayed?: boolean
}

export function LoadingSpinner({ className, size = 'md', delayed = false }: LoadingSpinnerProps) {
  const sizeClasses = {
    sm: 'h-4 w-4',
    md: 'h-6 w-6',
    lg: 'h-8 w-8'
  }

  const spinner = (
    <Loader2 
      data-testid="loading-spinner"
      className={cn('animate-spin', sizeClasses[size], className)} 
    />
  )

  return delayed ? <span className="appear-delayed">{spinner}</span> : spinner
}