'use client'

import { Fragment, type ReactNode } from 'react'
import { useRouteId } from '@/lib/hooks/use-route-id'

/**
 * Starts a page afresh for each id. Next.js sees /notebooks/a and /notebooks/b
 * as the same page in the production build, and would carry state such as an
 * unsent chat message from one notebook to the other.
 */
export function RemountOnNavigate({ children }: { children: ReactNode }) {
  return <Fragment key={useRouteId()}>{children}</Fragment>
}
