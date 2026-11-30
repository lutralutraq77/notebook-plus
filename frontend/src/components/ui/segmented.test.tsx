import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { Segmented } from './segmented'

const options = [
  { value: 'auto', label: 'Auto' },
  { value: 'docling', label: 'Docling', disabled: true },
  { value: 'simple', label: 'Simple' },
]

describe('Segmented', () => {
  it('picks a choice with one click and marks it checked', () => {
    const onValueChange = vi.fn()
    render(<Segmented aria-label="engine" value="auto" options={options} onValueChange={onValueChange} />)
    expect(screen.getByRole('radio', { name: 'Auto' })).toHaveAttribute('aria-checked', 'true')
    fireEvent.click(screen.getByRole('radio', { name: 'Simple' }))
    expect(onValueChange).toHaveBeenCalledWith('simple')
  })

  it('moves with the arrow keys and skips disabled choices', () => {
    const onValueChange = vi.fn()
    render(<Segmented aria-label="engine" value="auto" options={options} onValueChange={onValueChange} />)
    fireEvent.keyDown(screen.getByRole('radio', { name: 'Auto' }), { key: 'ArrowRight' })
    expect(onValueChange).toHaveBeenCalledWith('simple')
    expect(screen.getByRole('radio', { name: 'Docling' })).toBeDisabled()
  })
})
