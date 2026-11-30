import { render, screen } from '@testing-library/react'
import { describe, it, expect, vi, afterEach } from 'vitest'
import { usePathname } from 'next/navigation'
import { AppSidebar } from './AppSidebar'

describe('AppSidebar', () => {
  afterEach(() => {
    vi.mocked(usePathname).mockReturnValue('')
  })

  it('highlights only Models (not Settings) on the Models page', () => {
    vi.mocked(usePathname).mockReturnValue('/settings/models')

    const { container } = render(<AppSidebar />)

    const models = container.querySelector('a[href="/settings/models"]')
    const settings = container.querySelector('a[href="/settings"]')

    expect(models?.getAttribute('aria-current')).toBe('page')
    expect(settings?.getAttribute('aria-current')).toBeNull()
  })

  it('shows the app name and the navigation', () => {
    render(<AppSidebar />)

    // With mocked t() returning keys, check for translation key strings
    expect(screen.getByText('common.appName')).toBeDefined()
    expect(screen.getByText('navigation.sources')).toBeDefined()
    expect(screen.getByText('navigation.notebooks')).toBeDefined()
  })

  it('has the main menu and no other buttons (navigation only)', () => {
    render(<AppSidebar />)

    expect(screen.getByRole('button', { name: 'common.mainMenu' })).toBeDefined()
    expect(screen.getAllByRole('button')).toHaveLength(1)
    // Theme, language and sign out live inside the main menu
    expect(screen.queryByText('common.signOut')).toBeNull()
    expect(screen.queryByText('common.theme')).toBeNull()
  })
})
