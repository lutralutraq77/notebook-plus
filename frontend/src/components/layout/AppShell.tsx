'use client'

import { Menu } from 'lucide-react'
import { AppSidebar } from './AppSidebar'
import { SetupBanner } from './SetupBanner'
import { Button } from '@/components/ui/button'
import { useIsMobile } from '@/lib/hooks/use-is-mobile'
import { useSidebarStore } from '@/lib/stores/sidebar-store'
import { useTranslation } from '@/lib/hooks/use-translation'

interface AppShellProps {
  children: React.ReactNode
}

export function AppShell({ children }: AppShellProps) {
  const { t } = useTranslation()
  const isMobile = useIsMobile()
  const { mobileOpen, setMobileOpen } = useSidebarStore()

  return (
    <div className="flex h-dvh overflow-hidden">
      {!isMobile && <AppSidebar />}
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
            <AppSidebar mobile />
          </div>
        </div>
      )}
      <main className="flex-1 flex flex-col min-h-0 min-w-0 overflow-hidden">
        {isMobile && (
          <div className="flex h-12 shrink-0 items-center gap-2 border-b bg-sidebar px-2">
            <Button
              variant="ghost"
              size="sm"
              onClick={() => setMobileOpen(true)}
              aria-label={t('common.menu')}
            >
              <Menu className="h-5 w-5" />
            </Button>
            <span className="font-display text-[15px] font-bold tracking-tight">{t('common.appName')}</span>
          </div>
        )}
        <SetupBanner />
        {children}
      </main>
    </div>
  )
}
