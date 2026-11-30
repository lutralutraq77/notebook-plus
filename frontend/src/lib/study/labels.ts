import type { StudyKind } from '@/lib/types/study'

/** i18n keys per study output kind (literal, so unused-key detection sees them). */
export const STUDY_KIND_LABEL_KEYS: Record<StudyKind, string> = {
  study_guide: 'study.kinds.study_guide',
  faq: 'study.kinds.faq',
  briefing: 'study.kinds.briefing',
  flashcards: 'study.kinds.flashcards',
  quiz: 'study.kinds.quiz',
}

export const STUDY_KIND_DESCRIPTION_KEYS: Record<StudyKind, string> = {
  study_guide: 'study.kindDescriptions.study_guide',
  faq: 'study.kindDescriptions.faq',
  briefing: 'study.kindDescriptions.briefing',
  flashcards: 'study.kindDescriptions.flashcards',
  quiz: 'study.kindDescriptions.quiz',
}

export function studyKindLabelKey(kind: string | null | undefined): string | null {
  return kind && kind in STUDY_KIND_LABEL_KEYS ? STUDY_KIND_LABEL_KEYS[kind as StudyKind] : null
}
