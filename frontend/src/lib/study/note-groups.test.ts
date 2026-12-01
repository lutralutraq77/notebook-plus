import { describe, expect, it } from 'vitest'
import { groupNotes, noteGroupKey } from './note-groups'
import { studyKindLabelKey } from './labels'

describe('note groups', () => {
  it('files study outputs by kind and plain notes by author', () => {
    expect(noteGroupKey({ kind: 'quiz', note_type: 'ai' })).toBe('quiz')
    expect(noteGroupKey({ kind: null, note_type: 'human' })).toBe('mine')
    expect(noteGroupKey({ kind: null, note_type: 'ai' })).toBe('ai')
    expect(noteGroupKey({ kind: 'unknown', note_type: 'human' })).toBe('mine')
  })

  it('orders the categories and keeps note order inside each', () => {
    const notes = [
      { id: 'a', kind: 'quiz', note_type: 'ai' },
      { id: 'b', kind: null, note_type: 'human' },
      { id: 'c', kind: 'study_guide', note_type: 'ai' },
      { id: 'd', kind: 'quiz', note_type: 'ai' },
    ]
    expect(groupNotes(notes).map((g) => [g.key, g.notes.map((n) => n.id)])).toEqual([
      ['study_guide', ['c']],
      ['quiz', ['a', 'd']],
      ['mine', ['b']],
    ])
  })

  it("puts notes from the user's transformations in their own group, after slides", () => {
    const notes = [
      { id: 't', kind: 'transformation', note_type: 'ai' },
      { id: 's', kind: 'slides', note_type: 'ai' },
      { id: 'm', kind: null, note_type: 'human' },
    ]
    expect(groupNotes(notes).map((g) => g.key)).toEqual(['slides', 'transformation', 'mine'])
    expect(studyKindLabelKey('transformation')).toBe('study.kindTransformation')
  })
})
