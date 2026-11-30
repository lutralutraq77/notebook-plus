'use client'

import { ReactNode } from 'react'
import { AppSidebar } from './AppSidebar'
import { HeaderBar } from './HeaderBar'
import { SetupBanner } from './SetupBanner'
import { useIsMobile } from '@/lib/hooks/use-is-mobile'
import { useSidebarStore } from '@/lib/stores/sidebar-store'
import { useTranslation } from '@/lib/hooks/use-translation'

interface AppShellProps {
  children: ReactNode
  /** Header bar title; defaults to the app name. */
  title?: ReactNode
  /** Header bar subtitle (second, dimmer line). */
  subtitle?: ReactNode
  /** Header bar start: back button and/or the page's one main action. */
  start?: ReactNode
  /** Header bar end: view switches, search, the page's ⋮ menu. */
  end?: ReactNode
}

/**
 * GNOME split view: sidebar on the left (a drawer on phones), and the page
 * with its header bar on the right.
 */
export function AppShell({ children, title, subtitle, start, end }: AppShellProps) {
  const { t } = useTranslation()
  const isMobile = useIsMobile()
  const { isCollapsed, mobileOpen, setMobileOpen } = useSidebarStore()

  return (
    <div className="flex h-dvh overflow-hidden">
      {!isMobile && !isCollapsed && <AppSidebar />}
      {isMobile && mobileOpen && (
        <div className="fixed inset-0 z-50" role="dialog" aria-modal="true" aria-label={t('common.menu')}>
          <div className="absolute inset-0 bg-black/40" onClick={() => setMobileOpen(false)} />
          <div
            className="absolute inset-y-0 left-0 shadow-xl"
            // Close the drawer when a navigation link is followed.
            onClick={(e) => {
              if ((e.target as HTMLElement).closest('a')) setMobileOpen(false)
            }}
          >
            <AppSidebar />
          </div>
        </div>
      )}
      <main className="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden">
        <HeaderBar title={title ?? t('common.appName')} subtitle={subtitle} start={start} end={end} />
        <SetupBanner />
        {children}
      </main>
    </div>
  )
}
