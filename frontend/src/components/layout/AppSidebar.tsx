'use client'

import Link from 'next/link'
import { usePathname } from 'next/navigation'
import type { TFunction } from 'i18next'
import { Book, Bot, FileText, Mic, Search, Settings, Shuffle, Wrench } from 'lucide-react'

import { cn } from '@/lib/utils'
import { useTranslation } from '@/lib/hooks/use-translation'
import { MainMenu } from './MainMenu'

// Two groups, as in a GNOME sidebar: the work, then the configuration.
const getNavigation = (t: TFunction) => [
  [
    { name: t('navigation.notebooks'), href: '/notebooks', icon: Book, iconClass: 'text-teal' },
    { name: t('navigation.sources'), href: '/sources', icon: FileText, iconClass: 'text-sage' },
    { name: t('navigation.askAndSearch'), href: '/search', icon: Search, iconClass: undefined },
    { name: t('navigation.podcasts'), href: '/podcasts', icon: Mic, iconClass: 'text-mauve' },
  ],
  [
    { name: t('navigation.models'), href: '/settings/models', icon: Bot, iconClass: undefined },
    { name: t('navigation.transformations'), href: '/transformations', icon: Shuffle, iconClass: undefined },
    { name: t('navigation.settings'), href: '/settings', icon: Settings, iconClass: undefined },
    { name: t('navigation.advanced'), href: '/advanced', icon: Wrench, iconClass: undefined },
  ],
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

/**
 * GNOME-style sidebar: a header with the app name and the main menu, then
 * navigation only. Pages show and hide it from their own header bar.
 */
export function AppSidebar() {
  const { t } = useTranslation()
  const navigation = getNavigation(t)
  const pathname = usePathname()

  // The active item is the longest href that prefixes the current path.
  // Longest-wins keeps `/settings` from also highlighting on `/settings/models`
  // (the Models page is a URL child of the Settings page but a distinct item).
  const activeHref = navigation
    .flat()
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
        {navigation.map((group, index) => (
          <ul key={index} className={cn('space-y-0.5', index > 0 && 'mt-2 border-t border-sidebar-border pt-2')}>
            {group.map((item) => {
              const isActive = item.href === activeHref
              return (
                <li key={item.href}>
                  <Link
                    href={item.href}
                    aria-current={isActive ? 'page' : undefined}
                    className={cn(
                      'sidebar-menu-item flex h-9 items-center gap-3 rounded-md px-3 text-sm text-sidebar-foreground outline-none transition-colors focus-visible:ring-2 focus-visible:ring-ring/60',
                      isActive ? 'bg-fern-tint font-semibold' : 'font-medium hover:bg-foreground/[0.06]'
                    )}
                  >
                    <item.icon className={cn('h-4 w-4 shrink-0', item.iconClass)} />
                    <span className="truncate">{item.name}</span>
                  </Link>
                </li>
              )
            })}
          </ul>
        ))}
      </nav>
    </div>
  )
}
