'use client'

import { ReactNode, useEffect } from 'react'
import { EllipsisVertical, PanelLeft, Search } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { DropdownMenu, DropdownMenuContent, DropdownMenuTrigger } from '@/components/ui/dropdown-menu'
import { cn } from '@/lib/utils'
import { useIsMobile } from '@/lib/hooks/use-is-mobile'
import { useSidebarStore } from '@/lib/stores/sidebar-store'
import { useTranslation } from '@/lib/hooks/use-translation'

interface HeaderBarProps {
  /** Page title, centred as in GNOME header bars. */
  title: ReactNode
  /** Optional second line under the title (GNOME window title subtitle). */
  subtitle?: ReactNode
  /** Start of the bar: a back button and/or the page's one main action. */
  start?: ReactNode
  /** End of the bar: view toggles, search and the page's ⋮ menu. */
  end?: ReactNode
  className?: string
}

/**
 * GNOME HIG header bar for a page: sidebar toggle, then `start`, the title in
 * the centre, `end` on the right. Every dashboard page has exactly one.
 */
export function HeaderBar({ title, subtitle, start, end, className }: HeaderBarProps) {
  const { t } = useTranslation()
  const isMobile = useIsMobile()
  const { isCollapsed, toggleCollapse, setMobileOpen } = useSidebarStore()

  return (
    <header
      className={cn(
        'flex h-12 shrink-0 items-center gap-2 border-b border-border bg-background px-2',
        className
      )}
    >
      <div className="flex min-w-0 flex-1 basis-0 items-center gap-1">
        <Button
          variant="ghost"
          size="icon"
          className="size-8 shrink-0"
          onClick={() => (isMobile ? setMobileOpen(true) : toggleCollapse())}
          aria-label={isMobile || isCollapsed ? t('common.showSidebar') : t('common.hideSidebar')}
          title={isMobile || isCollapsed ? t('common.showSidebar') : t('common.hideSidebar')}
          data-testid="sidebar-toggle"
        >
          <PanelLeft className="h-4 w-4" />
        </Button>
        {start}
      </div>
      <div className="flex min-w-0 max-w-[60%] flex-col items-center px-1 text-center leading-tight">
        {/* A string is the page title; anything else is a view switcher. */}
        {typeof title === 'string' ? <h1 className="truncate text-[15px] font-bold">{title}</h1> : title}
        {subtitle && <p className="truncate text-xs text-muted-foreground">{subtitle}</p>}
      </div>
      <div className="flex min-w-0 flex-1 basis-0 items-center justify-end gap-1">{end}</div>
    </header>
  )
}

interface HeaderButtonProps extends React.ComponentProps<typeof Button> {
  /** Accessible name and tooltip (header bar buttons are icon-only). */
  label: string
  icon: React.ComponentType<{ className?: string }>
}

/** Flat icon button for a header bar (GNOME: icon-only, tooltip = name). */
export function HeaderButton({ label, icon: Icon, className, ...props }: HeaderButtonProps) {
  return (
    <Button
      variant="ghost"
      size="icon"
      className={cn('size-8 shrink-0', className)}
      aria-label={label}
      title={label}
      {...props}
    >
      <Icon className="h-4 w-4" />
    </Button>
  )
}

/** The page's ⋮ menu: every secondary action of the page, in one place. */
export function PageMenu({ children, label }: { children: ReactNode; label?: string }) {
  const { t } = useTranslation()
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <HeaderButton label={label ?? t('common.moreActions')} icon={EllipsisVertical} data-testid="page-menu" />
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-56">
        {children}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

interface SearchBarProps {
  value: string
  onChange: (value: string) => void
  onClose: () => void
  placeholder: string
}

/** GNOME search bar: drops below the header bar; Esc clears and closes it. */
export function SearchBar({ value, onChange, onClose, placeholder }: SearchBarProps) {
  return (
    <div className="flex shrink-0 justify-center border-b border-border bg-background px-4 py-2">
      <div className="relative w-full max-w-md">
        <Search className="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
        <Input
          autoFocus
          type="search"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Escape') {
              e.preventDefault()
              onChange('')
              onClose()
            }
          }}
          placeholder={placeholder}
          aria-label={placeholder}
          autoComplete="off"
          className="pl-8"
        />
      </div>
    </div>
  )
}

/** Ctrl+F (⌘F) opens the page's search bar. */
export function useSearchShortcut(open: () => void) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && !e.altKey && e.key.toLowerCase() === 'f') {
        e.preventDefault()
        open()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open])
}
