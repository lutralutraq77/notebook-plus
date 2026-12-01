import { describe, it, expect } from 'vitest'
import { keepUnchangedMessages } from './chat-messages'

const m = (id: string, content: string, type = 'ai') => ({ id, type, content })

describe('keepUnchangedMessages', () => {
  it('reuses unchanged messages and takes new or edited ones', () => {
    const a = m('1', 'question', 'human')
    const b = m('2', 'answer')
    const prev = [a, b, m('temp-3', 'next', 'human')]
    const next = [m('1', 'question', 'human'), m('2', 'answer'), m('3', 'next', 'human'), m('4', 'reply')]

    const merged = keepUnchangedMessages(prev, next)

    expect(merged[0]).toBe(a)
    expect(merged[1]).toBe(b)
    expect(merged[2]).toBe(next[2]) // a new id (the saved copy of a temporary message)
    expect(merged.map((x) => x.id)).toEqual(['1', '2', '3', '4'])
  })

  it('returns the same array when nothing changed, and a new one when content did', () => {
    const prev = [m('1', 'q', 'human'), m('2', 'a')]
    expect(keepUnchangedMessages(prev, [m('1', 'q', 'human'), m('2', 'a')])).toBe(prev)
    const edited = keepUnchangedMessages(prev, [m('1', 'q', 'human'), m('2', 'a, revised')])
    expect(edited).not.toBe(prev)
    expect(edited[0]).toBe(prev[0])
    expect(edited[1].content).toBe('a, revised')
  })
})
