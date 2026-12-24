'use client'

import React, { useEffect, useState } from 'react'
import { i18nReady } from '@/lib/i18n'
import { LanguageLoadingOverlay } from '@/components/common/LanguageLoadingOverlay'

export function I18nProvider({ children }: { children: React.ReactNode }) {
  const [ready, setReady] = useState(false)

  useEffect(() => {
    let active = true
    // English if a language can't be loaded: never leave the page hidden.
    const show = () => {
      if (active) setReady(true)
    }
    i18nReady.then(show, show)
    return () => {
      active = false
    }
  }, [])

  // Avoid a hydration mismatch, and a flash of English in other languages, by
  // waiting for the texts
  if (!ready) {
    return <div style={{ visibility: 'hidden' }}>{children}</div>
  }

  return (
    <>
      <LanguageLoadingOverlay />
      {children}
    </>
  )
}
