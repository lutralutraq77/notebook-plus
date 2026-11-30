import type { Flashcard } from '@/lib/types/study'

/**
 * Flashcards as a plain-text file Anki imports directly (File → Import):
 * one card per line, front and back separated by a tab, HTML-escaped, with
 * header lines that tell Anki the separator, that fields are HTML, the note
 * type (the built-in "Basic") and the deck.
 *
 * Maths written as $...$ / $$...$$ becomes \(...\) / \[...\], which Anki
 * renders with its built-in MathJax. Line breaks become <br>; the optional
 * explanation goes on the back under the answer, in a smaller line.
 */

export function escapeHtml(text: string): string {
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
}

/** Convert $$...$$ and $...$ to MathJax delimiters, leaving \$ alone. */
export function toMathJax(text: string): string {
  return text
    .replace(/\$\$([\s\S]+?)\$\$/g, (_, tex: string) => `\\[${tex.trim()}\\]`)
    .replace(/(^|[^\\$])\$(?!\s)([^$\n]+?)(?<!\s)\$(?!\d)/g, (_, before: string, tex: string) => `${before}\\(${tex}\\)`)
}

/** One Anki field: maths converted, HTML escaped, single physical line. */
export function ankiField(text: string): string {
  return escapeHtml(toMathJax(text.trim()))
    .replace(/\t/g, ' ')
    .replace(/\r?\n/g, '<br>')
}

export function buildAnkiFile(cards: Flashcard[], deck: string): string {
  const deckName = deck.replace(/[\t\r\n]+/g, ' ').trim() || 'Open Notebook'
  const header = ['#separator:tab', '#html:true', '#notetype:Basic', `#deck:${deckName}`]
  const lines = cards
    .filter(card => card.front.trim() && card.back.trim())
    .map(card => {
      const back = card.extra?.trim()
        ? `${ankiField(card.back)}<br><br><small>${ankiField(card.extra)}</small>`
        : ankiField(card.back)
      return `${ankiField(card.front)}\t${back}`
    })
  return [...header, ...lines].join('\n') + '\n'
}

/** A file name that works on every OS, from a note title. */
export function safeFileName(title: string, extension: string): string {
  const base = title.replace(/[\\/:*?"<>|\t\r\n]+/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 80)
  return `${base || 'flashcards'}.${extension}`
}

export function downloadTextFile(fileName: string, text: string, type = 'text/plain'): void {
  const blob = new Blob([text], { type: `${type};charset=utf-8` })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = fileName
  document.body.appendChild(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
