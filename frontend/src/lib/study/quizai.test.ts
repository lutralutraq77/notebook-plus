import { describe, expect, it } from 'vitest'
import type { Flashcard, QuizQuestion } from '@/lib/types/study'
import { flashcardsToQuizAi, quizAiFileText, quizToQuizAi, toPlainText } from './quizai'

const context = {
  title: 'Quiz: Lecture 4',
  topic: 'Cell biology',
  sourceTitles: { 'source:a': 'Lecture 4' },
}

const question = (change: Partial<QuizQuestion> = {}): QuizQuestion => ({
  question: 'Which process produces four haploid cells?',
  options: ['Mitosis', 'Meiosis', 'Binary fission', 'Budding'],
  answer: 1,
  explanation: 'Meiosis divides twice.',
  source: 'source:a',
  ...change,
})

const MISTAKE_KEY =
  /^(misread|confusion:[^\s/:A-Z]+\/[^\s/:A-Z]+|(gap|partial|misconception|overgen|slip):[^\s/:A-Z]+)$/

/** Every rule Quiz.ai enforces, written from its format table, on the file's text. */
function problems(text: string): string[] {
  const found: string[] = []
  const check = (ok: unknown, problem: string) => void (ok || found.push(problem))
  const filled = (value: unknown) => typeof value === 'string' && value.trim() !== ''
  check(new Blob([text]).size <= 1_000_000, 'over 1 MB')
  const file = JSON.parse(text, (key, value) => {
    check(value !== null, `${key} is null`)
    return value
  })
  check(file.format === 'quizai/1', 'format')
  check(filled(file.topic), 'topic')
  check(['context_only', 'style', 'manual'].includes(file.sourceMode), 'sourceMode')
  check(file.questions.length >= 1 && file.questions.length <= 100, 'question count')
  check(new Set(file.questions.map((q: { id: string }) => q.id)).size === file.questions.length, 'ids')
  for (const q of file.questions) {
    check(filled(q.id) && filled(q.prompt) && filled(q.explanation), `${q.id} text`)
    check(q.concepts.length >= 1 && q.concepts.length <= 3 && q.concepts.every(filled), `${q.id} concepts`)
    if (file.sourceMode === 'context_only') check(filled(q.source?.quote), `${q.id} quote`)
    if (q.type === 'multiple_choice') {
      const texts = q.options.map((o: { text: string }) => o.text)
      check(texts.length >= 3 && texts.length <= 5 && texts.every(filled), `${q.id} options`)
      check(new Set(texts.map((t: string) => t.trim().toLowerCase())).size === texts.length, `${q.id} same options`)
      check(q.options.filter((o: { correct?: boolean }) => o.correct === true).length === 1, `${q.id} correct`)
      for (const { mistake } of q.options) {
        if (!mistake) continue
        check(MISTAKE_KEY.test(mistake.key) && filled(mistake.label), `${q.id} mistake`)
      }
    } else {
      check(q.type === 'short_answer' && filled(q.answer), `${q.id} answer`)
    }
  }
  return found
}

function quiz(...questions: QuizQuestion[]) {
  const result = quizToQuizAi(questions, context)
  expect(problems(quizAiFileText(result.file))).toEqual([])
  return result
}

function flashcards(cards: Flashcard[]) {
  const result = flashcardsToQuizAi(cards, context)
  expect(problems(quizAiFileText(result.file))).toEqual([])
  return result
}

describe('toPlainText', () => {
  it.each([
    ['**Bold**, *italic*, __bold__, _italic_ and ~~gone~~', 'Bold, italic, bold, italic and gone'],
    ['***both*** and **a *nested* one**', 'both and a nested one'],
    ['Call `np.dot(a, *b)` or ``a`b``', 'Call np.dot(a, *b) or a`b'],
    ['```python\nx = 1 * 2\n```', 'x = 1 * 2'],
    ['See [the guide](https://example.com/a_(b)) and ![a cell](cell.png "x")', 'See the guide and a cell'],
    ['One  \ntwo<br>three', 'One\ntwo\nthree'],
    ['## Heading\n\n\n\ntext', 'Heading\n\ntext'],
    ['10<sup>3</sup> H<sub>2</sub>O &amp; more', '10^3 H2O & more'],
    ['A fact. [source:abc "a quote" verified]', 'A fact.'],
    ['\\*not italic\\*', '*not italic*'],
  ])('converts %j', (markdown, text) => {
    expect(toPlainText(markdown)).toEqual({ text, hasFormulas: false })
  })

  it.each([
    '2*3*4 = 24',
    'a * b * c',
    'snake_case_name and __x',
    'The ____ is a type of ____.',
    '> 5',
    '- 5',
    '1945.',
    'x < 3 and y > 4',
    'It costs $5 and $10',
    'array[0] (first)',
  ])('leaves %j alone', text => {
    expect(toPlainText(text)).toEqual({ text, hasFormulas: false })
  })

  it.each(['If $a_n * b_n * c$ then', '$$\\sum_{i=1}^n x_i$$', 'so \\(x^*\\) and \\[y_*\\]'])(
    'keeps the LaTeX of %j and reports it',
    text => {
      expect(toPlainText(text)).toEqual({ text, hasFormulas: true })
    }
  )

  it('strips bold around a formula, not inside it', () => {
    expect(toPlainText('**the limit $a_*b_*$ is**').text).toBe('the limit $a_*b_*$ is')
  })

  it('never makes text blank', () => {
    expect(toPlainText('``` ```').text).not.toBe('')
    expect(toPlainText('<b></b>').text).toBe('<b></b>')
  })
})

describe('quizToQuizAi', () => {
  it('converts a quiz made before concepts, mistakes and quotes existed', () => {
    const { file, hasFormulas, skipped } = quiz(question())
    expect(file).toEqual({
      format: 'quizai/1',
      topic: 'Cell biology',
      title: 'Quiz: Lecture 4',
      sourceMode: 'manual',
      questions: [
        {
          id: 'q1',
          type: 'multiple_choice',
          prompt: 'Which process produces four haploid cells?',
          options: [{ text: 'Mitosis' }, { text: 'Meiosis', correct: true }, { text: 'Binary fission' }, { text: 'Budding' }],
          explanation: 'Meiosis divides twice.',
          concepts: ['Cell biology'],
          source: { file: 'Lecture 4' },
        },
      ],
    })
    expect(hasFormulas).toBe(false)
    expect(skipped).toBe(0)
  })

  it('carries concepts and valid mistakes', () => {
    const mixUp = { key: 'confusion:meiosis/mitosis', label: 'You mix up mitosis and meiosis' }
    const { file } = quiz(
      question({
        concepts: ['Meiosis', ' ', 'Mitosis', 'Cells', 'Four'],
        mistakes: [mixUp, { key: 'gap:right', label: 'Not for the right one' }, { key: 'misread', label: ' ' }, null],
      })
    )
    expect(file.questions[0].concepts).toEqual(['Meiosis', 'Mitosis', 'Cells'])
    expect(file.questions[0].options?.map(o => o.mistake)).toEqual([mixUp, undefined, undefined, undefined])
  })

  it.each(['confusion:a/a', 'confusion:a', 'gap:', 'gap:Two Words', 'other:x', 'misread:x', 'gap:a/b'])(
    'drops the mistake key %j',
    key => {
      const { file } = quiz(question({ mistakes: [{ key, label: 'x' }, null, null, null] }))
      expect(file.questions[0].options?.[0]).toEqual({ text: 'Mitosis' })
    }
  )

  it('ignores mistakes that do not line up with the options', () => {
    const { file } = quiz(question({ mistakes: [{ key: 'misread', label: 'x' }] }))
    expect(JSON.stringify(file)).not.toContain('mistake')
  })

  it('uses context_only only when every quote was found in its source', () => {
    const verified = question({ quote: 'four **haploid** cells', quote_verified: true })
    const unverified = question({ quote: 'made up', quote_verified: false })
    const strict = quiz(verified, verified).file
    expect(strict.sourceMode).toBe('context_only')
    expect(strict.questions[0].source).toEqual({ file: 'Lecture 4', quote: 'four haploid cells' })

    const mixed = quiz(verified, unverified).file
    expect(mixed.sourceMode).toBe('manual')
    expect(mixed.questions[0].source?.quote).toBe('four haploid cells')
    expect(mixed.questions[1].source).toEqual({ file: 'Lecture 4' })
  })

  it('copes with a source it has no title for', () => {
    const deleted = { source: 'source:deleted' }
    expect(quiz(question(deleted)).file.questions[0].source).toBeUndefined()
    expect(quiz(question({ ...deleted, quote: 'a quote', quote_verified: true })).file.questions[0].source).toEqual({
      file: 'Quiz: Lecture 4',
      quote: 'a quote',
    })
  })

  it('writes an explanation when there is none', () => {
    expect(quiz(question({ explanation: ' ' })).file.questions[0].explanation).toBe('The right answer is Meiosis.')
  })

  it('keeps the Markdown of options that are the same without it', () => {
    const { file } = quiz(question({ options: ['**x**', '`x`', '*y*', 'z'] }))
    expect(file.questions[0].options?.map(o => o.text)).toEqual(['**x**', '`x`', 'y', 'z'])
  })

  it('drops repeated wrong options, and skips a question left with too few', () => {
    const { file } = quiz(question({ options: ['Meiosis', 'meiosis', 'a', 'b'] }))
    expect(file.questions[0].options).toEqual([{ text: 'meiosis', correct: true }, { text: 'a' }, { text: 'b' }])

    const result = quiz(question(), question({ options: ['a', 'b', 'a', 'a'] }))
    expect(result.file.questions).toHaveLength(1)
    expect(result.skipped).toBe(1)
  })

  it('reports formulas wherever they are', () => {
    expect(quiz(question(), question({ options: ['$x^2$', 'b', 'c', 'd'] })).hasFormulas).toBe(true)
  })

  it('uses the title as topic without a notebook, and stops at 100 questions', () => {
    const result = quizToQuizAi(Array.from({ length: 101 }, () => question()), { ...context, topic: ' ' })
    expect(problems(quizAiFileText(result.file))).toEqual([])
    expect(result.file.topic).toBe('Quiz: Lecture 4')
    expect(result.skipped).toBe(1)
  })
})

describe('flashcardsToQuizAi', () => {
  it('converts 40 cards, with and without extra', () => {
    const cards = Array.from({ length: 40 }, (_, i) => ({
      front: `What is **term ${i}**?`,
      back: `Meaning ${i}`,
      extra: i % 2 ? `Because \`${i}\`` : '',
      source: 'source:a',
    }))
    const { file, skipped } = flashcards(cards)
    expect(file.questions).toHaveLength(40)
    expect(skipped).toBe(0)
    expect(file.questions[1]).toEqual({
      id: 'q2',
      type: 'short_answer',
      prompt: 'What is term 1?',
      answer: 'Meaning 1',
      explanation: 'Because 1',
      concepts: ['Cell biology'],
      source: { file: 'Lecture 4' },
    })
    expect(file.questions[0].explanation).toBe('The right answer is Meaning 0.')
  })

  it('gives the same file every time and leaves out blank cards', () => {
    const cards = [{ front: 'a', back: 'b' }, { front: ' ', back: 'c' }]
    expect(quizAiFileText(flashcards(cards).file)).toBe(quizAiFileText(flashcards(cards).file))
    expect(flashcards(cards).skipped).toBe(1)
  })
})
