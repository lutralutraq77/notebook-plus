'use client'

import { useState } from 'react'
import Link from 'next/link'
import { Check, ChevronLeft, ChevronRight, Menu } from 'lucide-react'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { useAuth } from '@/lib/hooks/use-auth'
import { useTranslation } from '@/lib/hooks/use-translation'
import { languages, type LanguageCode } from '@/lib/locales'
import { useTheme, type Theme } from '@/lib/stores/theme-store'
import { cn } from '@/lib/utils'
import { KeyboardShortcutsDialog } from './KeyboardShortcutsDialog'

// Every language registered in lib/locales is listed, so a new locale can't be
// left out of the menu. Browser-detected codes ("pt", "zh-Hant") match by prefix.
export function isActiveLanguage(code: LanguageCode, current: string): boolean {
  if (code === 'zh-CN') return current === 'zh-CN' || current === 'zh' || current.startsWith('zh-Hans')
  if (code === 'zh-TW') return current === 'zh-TW' || current.startsWith('zh-Hant')
  return current === code || current.startsWith(code.split('-')[0])
}

// Swatches of GNOME's style switcher: follow the system, light, dark.
const SWATCH: Record<Theme, string> = {
  system: 'bg-[linear-gradient(135deg,#fafaf7_50%,#1f2024_50%)]',
  light: 'bg-[#fafaf7]',
  dark: 'bg-[#1f2024]',
}

/**
 * GNOME main menu (top of the sidebar): the style switcher, the app's
 * preferences pages (Models, Settings, Advanced), Language (slides to its list
 * inside the same menu), Keyboard Shortcuts and Sign Out.
 */
export function MainMenu() {
  const { t, language, setLanguage } = useTranslation()
  const { theme, setTheme } = useTheme()
  const { logout } = useAuth()
  const [shortcutsOpen, setShortcutsOpen] = useState(false)
  const [view, setView] = useState<'main' | 'language'>('main')

  const current = language || 'en-US'
  const activeLanguage = languages.find(({ code }) => isActiveLanguage(code, current))
  const themes: { value: Theme; label: string }[] = [
    { value: 'system', label: t('common.system') },
    { value: 'light', label: t('common.light') },
    { value: 'dark', label: t('common.dark') },
  ]

  return (
    <>
      <DropdownMenu onOpenChange={(open) => !open && setView('main')}>
        <DropdownMenuTrigger asChild>
          <Button
            variant="ghost"
            size="icon"
            className="h-8 w-8 shrink-0 text-sidebar-foreground/70 hover:text-sidebar-foreground hover:bg-sidebar-accent"
            aria-label={t('common.mainMenu')}
            title={t('common.mainMenu')}
            data-testid="main-menu"
          >
            <Menu className="h-4 w-4" />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent side="bottom" align="end" className="w-60">
          {view === 'main' ? (
            <>
              <div className="flex justify-center gap-4 px-2 pt-1.5 pb-2" role="group" aria-label={t('common.theme')}>
                {themes.map(({ value, label }) => (
                  <DropdownMenuItem
                    key={value}
                    role="menuitemradio"
                    aria-checked={theme === value}
                    aria-label={label}
                    title={label}
                    // Stay open, as GNOME's style switcher does, so the change is visible.
                    onSelect={(e) => {
                      e.preventDefault()
                      setTheme(value)
                    }}
                    className={cn(
                      'relative size-10 justify-center rounded-full p-0 ring-1 ring-border focus:bg-transparent',
                      SWATCH[value],
                      theme === value && 'ring-2 ring-primary'
                    )}
                  >
                    {theme === value && (
                      <span className="absolute -right-0.5 -bottom-0.5 flex size-4 items-center justify-center rounded-full bg-primary text-primary-foreground">
                        <Check className="!block size-3" strokeWidth={3} />
                      </span>
                    )}
                  </DropdownMenuItem>
                ))}
              </div>
              <DropdownMenuSeparator />
              <DropdownMenuItem asChild>
                <Link href="/settings/models">{t('navigation.models')}</Link>
              </DropdownMenuItem>
              <DropdownMenuItem asChild>
                <Link href="/settings">{t('navigation.settings')}</Link>
              </DropdownMenuItem>
              <DropdownMenuItem asChild>
                <Link href="/advanced">{t('navigation.advanced')}</Link>
              </DropdownMenuItem>
              <DropdownMenuSeparator />
              <DropdownMenuItem
                onSelect={(e) => {
                  e.preventDefault()
                  setView('language')
                }}
              >
                {t('common.language')}
                <span className="ml-auto truncate text-xs text-muted-foreground">{activeLanguage?.label}</span>
                <ChevronRight className="!block size-4 text-muted-foreground" />
              </DropdownMenuItem>
              <DropdownMenuItem onSelect={() => setShortcutsOpen(true)}>
                {t('common.keyboardShortcuts')}
              </DropdownMenuItem>
              <DropdownMenuSeparator />
              <DropdownMenuItem onSelect={logout}>{t('common.signOut')}</DropdownMenuItem>
            </>
          ) : (
            <>
              <DropdownMenuItem
                onSelect={(e) => {
                  e.preventDefault()
                  setView('main')
                }}
                className="font-semibold"
              >
                <ChevronLeft className="!block size-4 text-muted-foreground" />
                {t('common.language')}
              </DropdownMenuItem>
              <DropdownMenuSeparator />
              <div className="max-h-[min(60vh,26rem)] overflow-y-auto">
                {languages.map(({ code, label }) => (
                  <DropdownMenuItem
                    key={code}
                    role="menuitemradio"
                    aria-checked={activeLanguage?.code === code}
                    onSelect={() => setLanguage(code as LanguageCode)}
                  >
                    {label}
                    {activeLanguage?.code === code && <Check className="!block ml-auto size-4 text-primary" />}
                  </DropdownMenuItem>
                ))}
              </div>
            </>
          )}
        </DropdownMenuContent>
      </DropdownMenu>
      <KeyboardShortcutsDialog open={shortcutsOpen} onOpenChange={setShortcutsOpen} />
    </>
  )
}
