import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { useAuth } from '@/lib/hooks/use-auth'
import { isActiveLanguage, SettingsMenu } from './SettingsMenu'

function open() {
  const trigger = screen.getByRole('button', { name: 'common.settingsMenu' })
  trigger.focus()
  fireEvent.keyDown(trigger, { key: 'Enter' })
}

describe('SettingsMenu', () => {
  it('opens a menu with theme, language and sign out', () => {
    render(<SettingsMenu />)
    open()
    const items = screen.getAllByRole('menuitem').map(item => item.textContent)
    expect(items.some(text => text?.includes('common.theme'))).toBe(true)
    expect(items.some(text => text?.includes('common.language'))).toBe(true)
    expect(items.some(text => text?.includes('common.signOut'))).toBe(true)
  })

  it('signs out from the menu', () => {
    const logout = vi.fn()
    vi.mocked(useAuth).mockReturnValue({ logout } as unknown as ReturnType<typeof useAuth>)
    render(<SettingsMenu />)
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
