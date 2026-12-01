import type { StudyKind } from '@/lib/types/study'

/** A category of the Notes column: a study output kind, a transformation's output, or plain notes by author. */
export type NoteGroupKey = StudyKind | 'transformation' | 'mine' | 'ai'

/** Order of the categories in the Notes column. */
export const NOTE_GROUP_ORDER: NoteGroupKey[] = [
  'study_guide',
  'briefing',
  'faq',
  'flashcards',
  'quiz',
  'mindmap',
  'slides',
  'transformation',
  'mine',
  'ai',
]

/** i18n keys of the category headers (literal, so unused-key detection sees them). */
export const NOTE_GROUP_LABEL_KEYS: Record<NoteGroupKey, string> = {
  study_guide: 'study.groupStudyGuides',
  briefing: 'study.groupBriefings',
  faq: 'study.groupFaqs',
  flashcards: 'study.groupFlashcards',
  quiz: 'study.groupQuizzes',
  mindmap: 'study.groupMindMaps',
  slides: 'study.groupSlides',
  transformation: 'study.groupTransformations',
  mine: 'study.groupMyNotes',
  ai: 'study.groupAiNotes',
}

interface GroupableNote {
  kind?: string | null
  note_type?: string | null
}

export function noteGroupKey(note: GroupableNote): NoteGroupKey {
  if (note.kind && note.kind in NOTE_GROUP_LABEL_KEYS && note.kind !== 'mine' && note.kind !== 'ai') {
    return note.kind as NoteGroupKey
  }
  return note.note_type === 'ai' ? 'ai' : 'mine'
}

/** Notes split into categories (in NOTE_GROUP_ORDER), keeping their order inside each. */
export function groupNotes<T extends GroupableNote>(notes: T[]): { key: NoteGroupKey; notes: T[] }[] {
  const byKey = new Map<NoteGroupKey, T[]>()
  for (const note of notes) {
    const key = noteGroupKey(note)
    byKey.set(key, [...(byKey.get(key) ?? []), note])
  }
  return NOTE_GROUP_ORDER.filter((key) => byKey.has(key)).map((key) => ({ key, notes: byKey.get(key)! }))
}
