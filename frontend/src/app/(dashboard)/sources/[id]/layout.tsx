import type { ReactNode } from 'react'
import { RemountOnNavigate } from '@/components/common/RemountOnNavigate'

// One page file serves every id: api/web_ui.py answers /<page>/<any id> with it.
export function generateStaticParams() {
  return [{ id: '_' }]
}

export default function Layout({ children }: { children: ReactNode }) {
  return <RemountOnNavigate>{children}</RemountOnNavigate>
}
