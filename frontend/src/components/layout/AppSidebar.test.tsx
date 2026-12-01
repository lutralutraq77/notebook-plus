import { render, screen } from '@testing-library/react'
import { describe, it, expect, vi, afterEach } from 'vitest'
import { usePathname } from 'next/navigation'
import { AppSidebar } from './AppSidebar'
import { useNotebooks } from '@/lib/hooks/use-notebooks'

vi.mock('@/lib/hooks/use-notebooks', () => ({ useNotebooks: vi.fn(() => ({ data: [] })) }))

const notebook = (id: string, name: string, quick_access_at: string | null = null) => ({
  id, name, description: '', archived: false, created: '', updated: '', source_count: 0, note_count: 0, quick_access_at,
})

describe('AppSidebar', () => {
  afterEach(() => {
    vi.mocked(usePathname).mockReturnValue('')
  })

  it('lists only your content: notebooks, sources and podcasts', () => {
    const { container } = render(<AppSidebar />)

    expect([...container.querySelectorAll('nav a')].map((a) => a.getAttribute('href'))).toEqual([
      '/notebooks',
      '/sources',
      '/podcasts',
    ])
  })

  it('highlights the section of the current page', () => {
    vi.mocked(usePathname).mockReturnValue('/notebooks/notebook:abc')

    const { container } = render(<AppSidebar />)

    expect(container.querySelector('a[href="/notebooks"]')?.getAttribute('aria-current')).toBe('page')
    expect(container.querySelector('a[href="/sources"]')?.getAttribute('aria-current')).toBeNull()
  })

  it('shows the app name and the navigation', () => {
    render(<AppSidebar />)

    // With mocked t() returning keys, check for translation key strings
    expect(screen.getByText('common.appName')).toBeDefined()
    expect(screen.getByText('navigation.sources')).toBeDefined()
    expect(screen.getByText('navigation.notebooks')).toBeDefined()
  })

  it('Quick access lists only the notebooks you added, in the order added', () => {
    vi.mocked(useNotebooks).mockReturnValue({
      data: [
        notebook('notebook:new', 'Newest, not added'),
        notebook('notebook:b', 'Added second', '2026-12-01T02:00:00Z'),
        notebook('notebook:a', 'Added first', '2026-12-01T01:00:00Z'),
      ],
    } as unknown as ReturnType<typeof useNotebooks>)

    const { container } = render(<AppSidebar />)

    expect([...container.querySelectorAll('nav section a')].map((a) => a.textContent)).toEqual([
      'Added first',
      'Added second',
    ])
    expect(screen.getByText('navigation.quickAccess')).toBeDefined()
    vi.mocked(useNotebooks).mockReturnValue({ data: [] } as unknown as ReturnType<typeof useNotebooks>)
  })

  it('hides Quick access when nothing was added', () => {
    vi.mocked(useNotebooks).mockReturnValue({
      data: [notebook('notebook:abc', 'MATH201 Real Analysis')],
    } as unknown as ReturnType<typeof useNotebooks>)
    render(<AppSidebar />)
    expect(screen.queryByText('navigation.quickAccess')).toBeNull()
    expect(screen.queryByRole('link', { name: 'MATH201 Real Analysis' })).toBeNull()
    vi.mocked(useNotebooks).mockReturnValue({ data: [] } as unknown as ReturnType<typeof useNotebooks>)
  })

  it('highlights an open notebook in Quick access instead of "Notebooks"', () => {
    vi.mocked(useNotebooks).mockReturnValue({
      data: [
        notebook('notebook:abc', 'MATH201 Real Analysis', '2026-12-01T01:00:00Z'),
        notebook('notebook:def', 'Physics', '2026-12-01T02:00:00Z'),
      ],
    } as unknown as ReturnType<typeof useNotebooks>)
    vi.mocked(usePathname).mockReturnValue('/notebooks/notebook%3Aabc')

    const { container } = render(<AppSidebar />)

    const open = screen.getByRole('link', { name: 'MATH201 Real Analysis' })
    expect(open.getAttribute('href')).toBe('/notebooks/notebook%3Aabc')
    expect(open.getAttribute('aria-current')).toBe('page')
    expect(screen.getByRole('link', { name: 'Physics' }).getAttribute('aria-current')).toBeNull()
    expect(container.querySelector('a[href="/notebooks"]')?.getAttribute('aria-current')).toBeNull()
    vi.mocked(useNotebooks).mockReturnValue({ data: [] } as unknown as ReturnType<typeof useNotebooks>)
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
