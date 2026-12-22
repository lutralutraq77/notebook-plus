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

/** How sure the student was before seeing the answer, least sure first. */
export const CONFIDENCES = ['guess', 'fairly', 'certain'] as const

export type Confidence = (typeof CONFIDENCES)[number]

export interface QuizAnswer {
  /** 0-based index of the option chosen. */
  choice: number
  confidence: Confidence
}

/** One run through a quiz. Runs saved by older versions have only a score. */
export interface QuizAttempt {
  id?: string | null
  score: number
  total: number
  at: string
  /** One per question, null where not answered. */
  answers?: (QuizAnswer | null)[] | null
}

/** A mistake counted over all quizzes of a notebook. */
export interface NotebookMistake {
  key: string
  /** Null when the quiz doesn't name the mistake: a question that was missed. */
  label: string | null
  status: 'recurring' | 'once' | 'resolved'
  times: number
  /** How many of those times the student was certain. */
  certain: number
  last_at: string
  questions: {
    note_id: string
    note_title: string | null
    question: string
    chosen: string
    answer: string
  }[]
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
