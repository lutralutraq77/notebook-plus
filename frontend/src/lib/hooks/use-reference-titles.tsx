'use client'

import { createContext, useContext, useMemo, type ReactNode } from 'react'

/**
 * Names of the sources and notes a page shows, by "type:id" (e.g.
 * "source:abc" → "Lecture 4.pdf"), so citation reference lists can show a
 * name instead of an ID. Pages that know their items provide them.
 */
const ReferenceTitlesContext = createContext<Record<string, string>>({})

export function ReferenceTitlesProvider({
  items,
  children,
}: {
  items: { id: string; title?: string | null }[]
  children: ReactNode
}) {
  // Keyed on the names themselves, not the array: a new array with the same
  // names must not re-render every chat message that reads them.
  const key = items.map((item) => `${item.id}\u0000${item.title?.trim() ?? ''}`).join('\u0001')
  const titles = useMemo(
    () =>
      Object.fromEntries(
        key
          ? key
              .split('\u0001')
              .map((pair) => pair.split('\u0000'))
              .filter(([, title]) => title)
          : []
      ),
    [key]
  )
  return <ReferenceTitlesContext.Provider value={titles}>{children}</ReferenceTitlesContext.Provider>
}

export function useReferenceTitles(): Record<string, string> {
  return useContext(ReferenceTitlesContext)
}
