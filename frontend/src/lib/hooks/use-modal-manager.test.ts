/* eslint-disable @typescript-eslint/no-explicit-any */
import { renderHook, act } from '@testing-library/react'
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { useModalManager } from './use-modal-manager'
import { useSearchParams } from 'next/navigation'

// Mock next/navigation
vi.mock('next/navigation', () => ({
  useSearchParams: vi.fn(),
}))

describe('useModalManager', () => {
  beforeEach(() => {
    window.history.replaceState(null, '', '/test-path')
  })

  it('should return null modal state when no params present', () => {
    vi.mocked(useSearchParams).mockReturnValue(new URLSearchParams() as any)
    const { result } = renderHook(() => useModalManager())

    expect(result.current.modalType).toBeNull()
    expect(result.current.modalId).toBeNull()
    expect(result.current.isOpen).toBe(false)
  })

  it('should read modal state from URL params', () => {
    vi.mocked(useSearchParams).mockReturnValue(new URLSearchParams('modal=note&id=123') as any)
    const { result } = renderHook(() => useModalManager())

    expect(result.current.modalType).toBe('note')
    expect(result.current.modalId).toBe('123')
    expect(result.current.isOpen).toBe(true)
  })

  // The browser's own history (which Next.js syncs with useSearchParams):
  // no router navigation, so no server round trip.
  it('should push the modal params onto the address when opening a modal', () => {
    vi.mocked(useSearchParams).mockReturnValue(new URLSearchParams() as any)
    window.history.replaceState(null, '', '/test-path?tab=chat')
    const pushState = vi.spyOn(window.history, 'pushState')
    const { result } = renderHook(() => useModalManager())

    act(() => {
      result.current.openModal('source', 'abc', { quote: 'a passage' })
    })

    expect(pushState).toHaveBeenLastCalledWith(null, '', '/test-path?tab=chat&modal=source&id=abc&q=a+passage')
  })

  it('should remove the modal params from the address when closing a modal', () => {
    vi.mocked(useSearchParams).mockReturnValue(new URLSearchParams('modal=note&id=123') as any)
    window.history.replaceState(null, '', '/test-path?modal=note&id=123&q=x')
    const pushState = vi.spyOn(window.history, 'pushState')
    const { result } = renderHook(() => useModalManager())

    act(() => {
      result.current.closeModal()
    })

    expect(pushState).toHaveBeenLastCalledWith(null, '', '/test-path')
  })

  it('keeps the same functions when the address changes, so chat messages are not redrawn', () => {
    vi.mocked(useSearchParams).mockReturnValue(new URLSearchParams() as any)
    const { result, rerender } = renderHook(() => useModalManager())
    const { openModal, closeModal } = result.current

    vi.mocked(useSearchParams).mockReturnValue(new URLSearchParams('modal=note&id=faq') as any)
    rerender()

    expect(result.current.openModal).toBe(openModal)
    expect(result.current.closeModal).toBe(closeModal)
    expect(result.current.modalType).toBe('note')
  })
})
