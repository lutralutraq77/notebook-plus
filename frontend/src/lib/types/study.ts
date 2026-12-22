/** Study outputs generated from sources and saved as notes. */

export const STUDY_KINDS = ['study_guide', 'faq', 'briefing', 'flashcards', 'quiz', 'mindmap', 'slides'] as const

export type StudyKind = (typeof STUDY_KINDS)[number]

export interface Flashcard {
  front: string
  back: string
  extra?: string
  source?: string | null
  quote?: string | null
  quote_verified?: boolean | null
}

/** The mistake behind a wrong option, e.g. key "confusion:meiosis/mitosis". */
export interface QuizMistake {
  key: string
  label: string
}

export interface QuizQuestion {
  question: string
  options: string[]
  /** 0-based index of the correct option. */
  answer: number
  explanation?: string
  /** What it tests, most important first. Missing on older quizzes. */
  concepts?: string[]
  /** One per option, null where none applies; empty or missing when unknown. */
  mistakes?: (QuizMistake | null)[]
  source?: string | null
  quote?: string | null
  quote_verified?: boolean | null
}

export interface QuizAttempt {
  score: number
  total: number
  at: string
}

export interface StudyData {
  cards?: Flashcard[]
  questions?: QuizQuestion[]
  attempts?: QuizAttempt[]
}

export interface StudyKindInfo {
  kind: StudyKind
  label: string
  structured: boolean
  transformation_id?: string | null
}

/** Kind of a note made by one of the user's own transformations. */
export const TRANSFORMATION_NOTE_KIND = 'transformation'

/** Either a study kind, or one of the user's transformations to run. */
export interface GenerateStudyOutputRequest {
  kind?: StudyKind
  transformation_id?: string
  source_ids: string[]
  model_id?: string
}

export function isStudyKind(value: unknown): value is StudyKind {
  return typeof value === 'string' && (STUDY_KINDS as readonly string[]).includes(value)
}
