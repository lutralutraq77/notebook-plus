'use client'

import { useState } from 'react'
import { Keyboard, Languages, LogOut, Menu, Monitor, Moon, Sun } from 'lucide-react'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
  DropdownMenuSub,
  DropdownMenuSubContent,
  DropdownMenuSubTrigger,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { useAuth } from '@/lib/hooks/use-auth'
import { useTranslation } from '@/lib/hooks/use-translation'
import { languages, type LanguageCode } from '@/lib/locales'
import { useTheme, type Theme } from '@/lib/stores/theme-store'
import { KeyboardShortcutsDialog } from './KeyboardShortcutsDialog'

// Every language registered in lib/locales is listed, so a new locale can't be
// left out of the menu. Browser-detected codes ("pt", "zh-Hant") match by prefix.
export function isActiveLanguage(code: LanguageCode, current: string): boolean {
  if (code === 'zh-CN') return current === 'zh-CN' || current === 'zh' || current.startsWith('zh-Hans')
  if (code === 'zh-TW') return current === 'zh-TW' || current.startsWith('zh-Hant')
  return current === code || current.startsWith(code.split('-')[0])
}

/** GNOME main menu (top of the sidebar): theme, language, keyboard shortcuts, sign out. */
export function MainMenu() {
  const { t, language, setLanguage } = useTranslation()
  const { theme, setTheme } = useTheme()
  const { logout } = useAuth()
  const [shortcutsOpen, setShortcutsOpen] = useState(false)

  const current = language || 'en-US'
  const activeLanguage = languages.find(({ code }) => isActiveLanguage(code, current))
  const themes: { value: Theme; label: string; Icon: typeof Sun }[] = [
    { value: 'light', label: t('common.light'), Icon: Sun },
    { value: 'dark', label: t('common.dark'), Icon: Moon },
    { value: 'system', label: t('common.system'), Icon: Monitor },
  ]
  const activeTheme = themes.find(({ value }) => value === theme)

  return (
    <>
    <DropdownMenu>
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
        <DropdownMenuSub>
          <DropdownMenuSubTrigger className="gap-2">
            <span className="relative size-4" aria-hidden="true">
              <Sun className="absolute inset-0 size-4 rotate-0 scale-100 transition-all dark:-rotate-90 dark:scale-0" />
              <Moon className="absolute inset-0 size-4 rotate-90 scale-0 transition-all dark:rotate-0 dark:scale-100" />
            </span>
            <span>{t('common.theme')}</span>
            <span className="ml-auto text-xs text-muted-foreground">{activeTheme?.label}</span>
          </DropdownMenuSubTrigger>
          <DropdownMenuSubContent>
            <DropdownMenuRadioGroup value={theme} onValueChange={(value) => setTheme(value as Theme)}>
              {themes.map(({ value, label, Icon }) => (
                <DropdownMenuRadioItem key={value} value={value}>
                  <Icon className="h-4 w-4" />
                  {label}
                </DropdownMenuRadioItem>
              ))}
            </DropdownMenuRadioGroup>
          </DropdownMenuSubContent>
        </DropdownMenuSub>

        <DropdownMenuSub>
          <DropdownMenuSubTrigger className="gap-2">
            <Languages className="h-4 w-4" />
            <span>{t('common.language')}</span>
            <span className="ml-auto truncate text-xs text-muted-foreground">{activeLanguage?.label}</span>
          </DropdownMenuSubTrigger>
          <DropdownMenuSubContent className="max-h-[70vh] overflow-y-auto">
            <DropdownMenuRadioGroup
              value={activeLanguage?.code ?? ''}
              onValueChange={(code) => setLanguage(code as LanguageCode)}
            >
              {languages.map(({ code, label }) => (
                <DropdownMenuRadioItem key={code} value={code}>
                  {label}
                </DropdownMenuRadioItem>
              ))}
            </DropdownMenuRadioGroup>
          </DropdownMenuSubContent>
        </DropdownMenuSub>

        <DropdownMenuItem onSelect={() => setShortcutsOpen(true)} className="gap-2">
          <Keyboard className="h-4 w-4" />
          {t('common.keyboardShortcuts')}
        </DropdownMenuItem>
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={logout} className="gap-2">
          <LogOut className="h-4 w-4" />
          {t('common.signOut')}
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
    <KeyboardShortcutsDialog open={shortcutsOpen} onOpenChange={setShortcutsOpen} />
    </>
  )
}
