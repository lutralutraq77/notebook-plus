'use client'

import { useCallback } from 'react'
import { useSearchParams } from 'next/navigation'

export type ModalType = 'source' | 'note' | 'insight'

/**
 * Put the modal state in the address with the browser's own history, which
 * Next.js keeps in sync with useSearchParams: no router navigation, so no
 * server round trip and no transition. Reads the current address when called,
 * so the functions below never change identity.
 */
function pushModalParams(update: (params: URLSearchParams) => void) {
  const params = new URLSearchParams(window.location.search)
  update(params)
  const query = params.toString()
  window.history.pushState(null, '', `${window.location.pathname}${query ? `?${query}` : ''}`)
}

export function useModalManager() {
  const searchParams = useSearchParams()

  // Read current modal state from URL params
  const modalType = searchParams?.get('modal') as ModalType | null
  const modalId = searchParams?.get('id')
  // A citation's or search result's passage to highlight in the opened item.
  const modalQuote = searchParams?.get('q') ?? null

  /**
   * Open a modal (source, note, insight), optionally at a passage.
   *
   * Stable on purpose: chat messages receive handlers built on it, and a new
   * function on every address change made opening or closing any dialog
   * redraw the whole conversation (Markdown and maths) - seconds on a long one.
   */
  const openModal = useCallback((type: ModalType, id: string, options?: { quote?: string }) => {
    pushModalParams((params) => {
      params.set('modal', type)
      params.set('id', id)
      if (options?.quote) params.set('q', options.quote)
      else params.delete('q')
    })
  }, [])

  /** Close the currently open modal by removing its params from the address. */
  const closeModal = useCallback(() => {
    pushModalParams((params) => {
      params.delete('modal')
      params.delete('id')
      params.delete('q')
    })
  }, [])

  return {
    modalType,
    modalId,
    modalQuote,
    openModal,
    closeModal,
    isOpen: !!modalType && !!modalId
  }
}
