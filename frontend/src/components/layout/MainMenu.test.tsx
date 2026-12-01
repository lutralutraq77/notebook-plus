import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { useAuth } from '@/lib/hooks/use-auth'
import { isActiveLanguage, MainMenu } from './MainMenu'

function open() {
  const trigger = screen.getByRole('button', { name: 'common.mainMenu' })
  trigger.focus()
  fireEvent.keyDown(trigger, { key: 'Enter' })
}

describe('MainMenu', () => {
  it('shows the style switcher, language, keyboard shortcuts and sign out', () => {
    render(<MainMenu />)
    open()
    expect(screen.getAllByRole('menuitemradio').map(item => item.getAttribute('aria-label'))).toEqual([
      'common.system',
      'common.light',
      'common.dark',
    ])
    const items = screen.getAllByRole('menuitem').map(item => item.textContent)
    expect(items.some(text => text?.includes('common.language'))).toBe(true)
    expect(items.some(text => text?.includes('common.keyboardShortcuts'))).toBe(true)
    expect(items.some(text => text?.includes('common.signOut'))).toBe(true)
  })

  it('links to the preferences pages, which are not in the sidebar', () => {
    render(<MainMenu />)
    open()
    const links = screen.getAllByRole('menuitem').filter(item => item.tagName === 'A')
    expect(links.map(link => [link.textContent, link.getAttribute('href')])).toEqual([
      ['navigation.models', '/settings/models'],
      ['navigation.settings', '/settings'],
      ['navigation.advanced', '/advanced'],
    ])
  })

  it('slides to the language list inside the same menu and back', () => {
    render(<MainMenu />)
    open()
    fireEvent.click(screen.getByRole('menuitem', { name: /common\.language/ }))
    expect(screen.getAllByRole('menuitemradio').length).toBeGreaterThan(10)
    expect(screen.queryByRole('menuitem', { name: 'common.signOut' })).toBeNull()
    fireEvent.click(screen.getByRole('menuitem', { name: 'common.language' }))
    expect(screen.getByRole('menuitem', { name: 'common.signOut' })).toBeDefined()
  })

  it('signs out from the menu', () => {
    const logout = vi.fn()
    vi.mocked(useAuth).mockReturnValue({ logout } as unknown as ReturnType<typeof useAuth>)
    render(<MainMenu />)
    open()
    fireEvent.click(screen.getByRole('menuitem', { name: 'common.signOut' }))
    expect(logout).toHaveBeenCalled()
  })
})

describe('isActiveLanguage', () => {
  it('matches browser-detected codes by prefix', () => {
    expect(isActiveLanguage('pt-BR', 'pt')).toBe(true)
    expect(isActiveLanguage('zh-TW', 'zh-Hant-TW')).toBe(true)
    expect(isActiveLanguage('zh-CN', 'zh')).toBe(true)
    expect(isActiveLanguage('de-DE', 'en-US')).toBe(false)
  })
})
