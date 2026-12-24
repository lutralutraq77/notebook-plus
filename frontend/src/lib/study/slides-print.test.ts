import { afterEach, describe, expect, it, vi } from 'vitest'
import { printSlides } from './slides-print'

afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
})

describe('printSlides', () => {
  it('prints the deck under its own title and cleans up', async () => {
    vi.useFakeTimers()
    document.title = 'Notebook+'
    let printed: { title: string; content: string } | null = null
    window.print = vi.fn(() => {
      const host = document.getElementById('slides-print')
      printed = { title: document.title, content: host?.shadowRoot?.innerHTML ?? '' }
      window.dispatchEvent(new Event('afterprint'))
    })
    const done = printSlides('<section>One</section>', 'section{color:red}', 'Slides: Cells')
    await vi.advanceTimersByTimeAsync(200)
    await done
    expect(printed).toEqual({
      title: 'Slides: Cells',
      content: '<style>section{color:red}</style><section>One</section>',
    })
    expect(document.title).toBe('Notebook+')
    await vi.advanceTimersByTimeAsync(1000)
    expect(document.getElementById('slides-print')).toBeNull()
  })

  it('cleans up when the browser refuses to print', async () => {
    document.title = 'Notebook+'
    window.print = () => {
      throw new Error('blocked')
    }
    await expect(printSlides('<p></p>', '', 'Deck')).rejects.toThrow('blocked')
    expect(document.getElementById('slides-print')).toBeNull()
    expect(document.title).toBe('Notebook+')
  })
})
