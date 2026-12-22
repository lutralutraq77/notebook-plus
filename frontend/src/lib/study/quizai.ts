import type { Flashcard, QuizMistake, QuizQuestion } from '@/lib/types/study'

/**
 * Quizzes and flashcards as a `quizai/1` file, which the Quiz.ai app imports.
 *
 * Quiz.ai takes a file whole or not at all, so everything here keeps to its
 * rules (see QUIZAI_LIMITS and docs/3-USER-GUIDE/study-outputs.md): optional
 * fields are left out rather than null, and a question that can't be made
 * valid is skipped and counted. The output has no dates or random IDs,
 * because Quiz.ai recognises a file it already has by its content.
 */

export const QUIZAI_LIMITS = { questions: 100, minOptions: 3, maxOptions: 5, concepts: 3 } as const

export interface QuizAiOption {
  text: string
  correct?: true
  mistake?: QuizMistake
}

export interface QuizAiQuestion {
  id: string
  type: 'multiple_choice' | 'short_answer'
  prompt: string
  options?: QuizAiOption[]
  answer?: string
  explanation: string
  concepts: string[]
  source?: { file: string; quote?: string }
}

export interface QuizAiFile {
  format: 'quizai/1'
  topic: string
  title: string
  sourceMode: 'context_only' | 'manual'
  questions: QuizAiQuestion[]
}

export interface QuizAiExport {
  file: QuizAiFile
  /** Some text has LaTeX, which Quiz.ai shows as it is written. */
  hasFormulas: boolean
  /** Questions left out because Quiz.ai would reject them. */
  skipped: number
}

export interface QuizAiContext {
  /** The note's title. */
  title: string
  /** The notebook's name; the note's title is used without one. */
  topic?: string | null
  /** Source titles by source ID. */
  sourceTitles: Record<string, string>
}

// ---------------------------------------------------------------------------
// Markdown to plain text
// ---------------------------------------------------------------------------

const CITATION = /\s*\[(?:source|note|insight|source_insight):[^\]]*\]/g

// Text that Markdown rules must not touch, first match wins: fenced code,
// code spans, formulas ($5 and $10 are prices, as in toMathJax), escapes.
// Their groups are numbered as they are joined below: \2 is CODE_SPAN's first.
const FENCE = /```[^\n`]*\n([\s\S]*?)\n?```/
const CODE_SPAN = /(?<!`)(`+)(?!`)([\s\S]*?[^`])\2(?!`)/
const FORMULA =
  /(?<!\\)\$\$[\s\S]+?\$\$|\\\([\s\S]+?\\\)|\\\[[\s\S]+?\\\]|(?<![\\$])\$(?!\s)[^$\n]+?(?<!\s)\$(?!\d)/
const ESCAPE = /\\([!-/:-@[-`{-~])/
const PROTECTED = new RegExp(
  [FENCE, CODE_SPAN, `(${FORMULA.source})`, ESCAPE].map(p => (typeof p === 'string' ? p : p.source)).join('|'),
  'g'
)

const ENTITIES: Record<string, string> = {
  '&nbsp;': ' ',
  '&lt;': '<',
  '&gt;': '>',
  '&quot;': '"',
  '&#39;': "'",
  '&amp;': '&',
}

/** Markdown as plain text, with formulas left as LaTeX. Never blank unless the text is. */
export function toPlainText(markdown: string): { text: string; hasFormulas: boolean } {
  const kept: string[] = []
  let hasFormulas = false
  const keep = (literal: string) => `\uE000${kept.push(literal) - 1}\uE001`

  const text = markdown
    .replace(CITATION, '')
    .replace(PROTECTED, (_, fenced?: string, _ticks?: string, code?: string, formula?: string, escaped?: string) => {
      if (formula !== undefined) {
        hasFormulas = true
        return keep(formula)
      }
      return keep(fenced ?? code?.trim() ?? escaped ?? '')
    })
    .replace(/ {2,}\n|<br\s*\/?>[ \t]*\n?/gi, '\n')
    .replace(/<sup>([^<]*)<\/sup>/gi, '^$1')
    .replace(/<\/?(?:sub|strong|em|b|i|u)>/gi, '')
    .replace(/!?\[([^\]]*)\]\((?:[^()\s]|\([^()\s]*\))+(?:\s+(?:"[^"]*"|'[^']*'))?\)/g, '$1')
    .replace(/<((?:https?:\/\/|mailto:)[^<>\s]+)>/g, '$1')
    .replace(/^ {0,3}#{1,6} +/gm, '')
    .replace(/\*\*(?=[^\s])([\s\S]+?)(?<=[^\s])\*\*(?!\*)/g, '$1')
    .replace(/(?<![\p{L}\p{N}_])__(?=[^\s_])([\s\S]+?)(?<=[^\s_])__(?![\p{L}\p{N}_])/gu, '$1')
    // Not between letters or digits: 2*3*4 and snake_case_names are no emphasis.
    .replace(/(?<![A-Za-z0-9)\]*])\*(?=[^\s*])([^*]+?)(?<=[^\s*])\*(?![A-Za-z0-9(*])/g, '$1')
    .replace(/(?<![\p{L}\p{N}_])_(?=[^\s_])([^_]+?)(?<=[^\s_])_(?![\p{L}\p{N}_])/gu, '$1')
    .replace(/~~(?=\S)([\s\S]+?)(?<=\S)~~/g, '$1')
    .replace(/&(?:nbsp|lt|gt|quot|#39|amp);/g, entity => ENTITIES[entity])
    .replace(/\uE000(\d+)\uE001/g, (_, i: string) => kept[Number(i)])
    .replace(/[ \t]+$/gm, '')
    .replace(/\n{3,}/g, '\n\n')
    .trim()

  return { text: text || markdown.trim(), hasFormulas }
}

// ---------------------------------------------------------------------------
// Conversion
// ---------------------------------------------------------------------------

// A key as the server writes it (clean_mistake_key in study/outputs.py).
const SUBJECT = '[\\p{L}\\p{M}\\p{N}]+(?:-[\\p{L}\\p{M}\\p{N}]+)*'
const MISTAKE_KEY = new RegExp(
  `^(?:misread|(?:gap|partial|misconception|overgen|slip):${SUBJECT}|confusion:(${SUBJECT})/(?!\\1$)${SUBJECT})$`,
  'u'
)

const comparable = (text: string) => text.toLowerCase().replace(/\s+/g, ' ').trim()

type Item = Pick<QuizQuestion, 'source' | 'quote' | 'quote_verified'>
type Converted = Omit<QuizAiQuestion, 'id' | 'source'> | null

function build<T extends Item>(
  items: T[],
  context: QuizAiContext,
  convert: (item: T, plain: (markdown?: string | null) => string, topic: string) => Converted
): QuizAiExport {
  const title = context.title.trim()
  const topic = context.topic?.trim() || title
  let hasFormulas = false

  const questions: QuizAiQuestion[] = []
  let everyQuoteVerified = true
  for (const item of items) {
    if (questions.length === QUIZAI_LIMITS.questions) break
    let itemHasFormulas = false
    const plain = (markdown?: string | null) => {
      const result = toPlainText(markdown ?? '')
      itemHasFormulas ||= result.hasFormulas
      return result.text
    }
    const converted = convert(item, plain, topic)
    if (!converted) continue

    const quote = item.quote_verified === true ? plain(item.quote) : ''
    const file = item.source ? context.sourceTitles[item.source]?.trim() : ''
    if (!quote) everyQuoteVerified = false
    hasFormulas ||= itemHasFormulas
    questions.push({
      id: `q${questions.length + 1}`,
      ...converted,
      // A quote whose source has no known title (deleted since) names the note.
      ...((quote || file) && { source: { file: file || title, ...(quote && { quote }) } }),
    })
  }

  return {
    file: {
      format: 'quizai/1',
      topic,
      title,
      sourceMode: everyQuoteVerified ? 'context_only' : 'manual',
      questions,
    },
    hasFormulas,
    skipped: items.length - questions.length,
  }
}

const rightAnswer = (answer: string) => `The right answer is ${answer}${/[.!?]$/.test(answer) ? '' : '.'}`

/**
 * Options that are all different. Ones that only differed in Markdown keep
 * it, as that is what the question is about; any still the same are dropped,
 * never the right one.
 */
function convertOptions(question: QuizQuestion, plain: (markdown: string) => string): QuizAiOption[] {
  const texts = question.options.map(plain)
  const count = (text: string) => texts.filter(other => comparable(other) === comparable(text)).length
  const distinct = texts.map((text, i) => (count(text) > 1 ? question.options[i].trim() : text))
  const right = comparable(distinct[question.answer] ?? '')

  const seen = new Set<string>()
  return distinct.flatMap((text, i): QuizAiOption[] => {
    const key = comparable(text)
    if (i === question.answer) return [{ text, correct: true }]
    if (!key || key === right || seen.has(key)) return []
    seen.add(key)
    const mistake = question.mistakes?.length === question.options.length ? question.mistakes[i] : null
    const label = plain(mistake?.label ?? '')
    return [
      {
        text,
        ...(mistake && label && MISTAKE_KEY.test(mistake.key) && { mistake: { key: mistake.key, label } }),
      },
    ]
  })
}

export function quizToQuizAi(questions: QuizQuestion[], context: QuizAiContext): QuizAiExport {
  return build(questions, context, (question, plain, topic) => {
    const prompt = plain(question.question)
    const options = convertOptions(question, plain)
    const answer = options.find(option => option.correct)?.text
    if (!prompt || !answer) return null
    if (options.length < QUIZAI_LIMITS.minOptions || options.length > QUIZAI_LIMITS.maxOptions) return null
    const concepts = (question.concepts ?? []).map(plain).filter(Boolean)
    return {
      type: 'multiple_choice',
      prompt,
      options,
      explanation: plain(question.explanation) || rightAnswer(answer),
      concepts: concepts.length ? concepts.slice(0, QUIZAI_LIMITS.concepts) : [topic],
    }
  })
}

export function flashcardsToQuizAi(cards: Flashcard[], context: QuizAiContext): QuizAiExport {
  return build(cards, context, (card, plain, topic) => {
    const prompt = plain(card.front)
    const answer = plain(card.back)
    if (!prompt || !answer) return null
    return {
      type: 'short_answer',
      prompt,
      answer,
      explanation: plain(card.extra) || rightAnswer(answer),
      concepts: [topic],
    }
  })
}

export function quizAiFileText(file: QuizAiFile): string {
  return JSON.stringify(file, null, 2) + '\n'
}
