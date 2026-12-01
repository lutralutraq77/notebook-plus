interface ChatMessageLike {
  id: string
  type: string
  content: string
}

/**
 * The server sends the whole conversation back after each reply and on every
 * reload. Keep the message objects that did not change, so their (memoized)
 * rendering — Markdown and maths, the expensive part — is reused instead of
 * redone for the entire conversation. Returns `prev` itself when nothing changed.
 */
export function keepUnchangedMessages<T extends ChatMessageLike>(prev: T[], next: T[]): T[] {
  const byId = new Map(prev.map((message) => [message.id, message]))
  let changed = prev.length !== next.length
  const merged = next.map((message, index) => {
    const old = byId.get(message.id)
    const kept = old && old.type === message.type && old.content === message.content ? old : message
    if (kept !== prev[index]) changed = true
    return kept
  })
  return changed ? merged : prev
}
