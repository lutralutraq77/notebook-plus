'use client'

import Link from 'next/link'
import { usePathname } from 'next/navigation'
import type { TFunction } from 'i18next'
import { Book, BookOpen, FileText, Mic } from 'lucide-react'

import { cn } from '@/lib/utils'
import { useTranslation } from '@/lib/hooks/use-translation'
import { useNotebooks } from '@/lib/hooks/use-notebooks'
import { MainMenu } from './MainMenu'

// Your content only, as in a GNOME sidebar. Models, Settings and Advanced are
// in the main menu; Ask and Search is in Quick actions (Ctrl+D) and each
// notebook's search; Transformations open from Generate study material.
const getNavigation = (t: TFunction) => [
  { name: t('navigation.notebooks'), href: '/notebooks', icon: Book, iconClass: 'text-teal' },
  { name: t('navigation.sources'), href: '/sources', icon: FileText, iconClass: 'text-sage' },
  { name: t('navigation.podcasts'), href: '/podcasts', icon: Mic, iconClass: 'text-mauve' },
]

// The tri-hue mark recomposed in the owned palette: fern / gold / teal.
function LogoPebbles({ className }: { className?: string }) {
  return (
    <span className={cn('flex items-center gap-[3px]', className)} aria-hidden="true">
      <span className="size-[8px] rounded-[3px] bg-fern" />
      <span className="size-[8px] rounded-[3px] bg-gold" />
      <span className="size-[8px] rounded-[3px] bg-teal" />
    </span>
  )
}

const ITEM_CLASS =
  'sidebar-menu-item flex h-9 items-center gap-3 rounded-md px-3 text-sm text-sidebar-foreground outline-none transition-colors focus-visible:ring-2 focus-visible:ring-ring/60'

/**
 * GNOME-style sidebar: a header with the app name and the main menu, the
 * sections, then Quick access: the notebooks you added, for one-click
 * switching (as Files lists its bookmarks). Navigation only. Pages show and
 * hide it from their own header bar.
 */
export function AppSidebar() {
  const { t } = useTranslation()
  const navigation = getNavigation(t)
  const pathname = usePathname()
  const { data: notebooks = [] } = useNotebooks(false)
  // Quick access: only the notebooks the user added (from a notebook's ⋮ menu),
  // in the order they were added. Nothing is added automatically.
  const quickAccess = notebooks
    .filter((n) => n.quick_access_at)
    .sort((a, b) => String(a.quick_access_at).localeCompare(String(b.quick_access_at)))
  const path = safeDecode(pathname ?? '')
  // On a notebook's page its own row is highlighted, not "Notebooks" as well.
  const openNotebook = notebooks.find((n) => path === `/notebooks/${n.id}`)

  // The active item is the longest href that prefixes the current path.
  const activeHref = openNotebook ? null : navigation
    .filter((item) => pathname === item.href || pathname?.startsWith(`${item.href}/`))
    .sort((a, b) => b.href.length - a.href.length)[0]?.href

  return (
    <div className="app-sidebar flex h-full w-60 flex-col border-r border-sidebar-border bg-sidebar">
      <div className="flex h-12 shrink-0 items-center gap-2 pl-5 pr-2">
        <div className="flex min-w-0 flex-1 items-center gap-2">
          <LogoPebbles />
          <span className="truncate text-[15px] font-bold text-sidebar-foreground">{t('common.appName')}</span>
        </div>
        <MainMenu />
      </div>

      <nav className="flex-1 overflow-y-auto px-2 pb-3 pt-1" aria-label={t('common.appName')}>
        <ul className="space-y-0.5">
          {navigation.map((item) => {
            const isActive = item.href === activeHref
            return (
              <li key={item.href}>
                <Link
                  href={item.href}
                  aria-current={isActive ? 'page' : undefined}
                  className={cn(ITEM_CLASS, isActive ? 'bg-fern-tint font-semibold' : 'font-medium hover:bg-foreground/[0.06]')}
                >
                  <item.icon className={cn('h-4 w-4 shrink-0', item.iconClass)} />
                  <span className="truncate">{item.name}</span>
                </Link>
              </li>
            )
          })}
        </ul>

        {quickAccess.length > 0 && (
          <section className="mt-4" aria-labelledby="sidebar-notebooks">
            <h2 id="sidebar-notebooks" className="px-3 pb-1 text-xs font-semibold text-muted-foreground">
              {t('navigation.quickAccess')}
            </h2>
            <ul className="space-y-0.5">
              {quickAccess.map((notebook) => {
                const isOpen = notebook.id === openNotebook?.id
                return (
                  <li key={notebook.id}>
                    <Link
                      href={`/notebooks/${encodeURIComponent(notebook.id)}`}
                      aria-current={isOpen ? 'page' : undefined}
                      title={notebook.name}
                      className={cn(ITEM_CLASS, isOpen ? 'bg-fern-tint font-semibold' : 'hover:bg-foreground/[0.06]')}
                    >
                      <BookOpen className="h-4 w-4 shrink-0 text-teal/80" />
                      <span className="truncate">{notebook.name}</span>
                    </Link>
                  </li>
                )
              })}
            </ul>
          </section>
        )}
      </nav>
    </div>
  )
}

function safeDecode(path: string): string {
  try {
    return decodeURIComponent(path)
  } catch {
    return path
  }
}
