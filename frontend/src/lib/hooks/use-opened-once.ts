import { useState } from 'react'

/**
 * True from the first time `open` is true. Dialogs loaded on demand render
 * from then on, so they download when first needed and still animate closed.
 */
export function useOpenedOnce(open: boolean): boolean {
  const [opened, setOpened] = useState(open)
  if (open && !opened) setOpened(true)
  return open || opened
}
