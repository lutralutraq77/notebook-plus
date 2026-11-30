import { fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { NoteResponse } from '@/lib/types/api'
import { NotesColumn } from './NotesColumn'

interface MockNoteEditorDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  notebookId: string
  note?: NoteResponse
}

vi.mock('./NoteEditorDialog', () => ({
  NoteEditorDialog: ({
    open,
    onOpenChange,
    notebookId,
    note,
  }: MockNoteEditorDialogProps) => (
    <div
      data-testid="note-editor-dialog"
      data-open={String(open)}
      data-notebook-id={notebookId}
      data-note-id={note?.id ?? ''}
    >
      <button onClick={() => onOpenChange(false)}>close editor</button>
    </div>
  ),
}))

vi.mock('@/lib/hooks/use-notes', () => ({
  useDeleteNote: () => ({ isPending: false, mutateAsync: vi.fn() }),
}))

const columns = vi.hoisted(() => ({
  collapsedNoteGroups: [] as string[],
  setNoteGroupOpen: (() => {}) as (key: string, open: boolean) => void,
}))

vi.mock('@/lib/stores/notebook-columns-store', () => ({
  useNotebookColumnsStore: () => ({
    notesCollapsed: false,
    toggleNotes: vi.fn(),
    collapsedNoteGroups: columns.collapsedNoteGroups,
    setNoteGroupOpen: columns.setNoteGroupOpen,
  }),
}))

const notebookId = 'notebook:123'
const existingNote: NoteResponse = {
  id: 'note:456',
  title: 'Existing note',
  content: 'Existing note content',
  note_type: 'human',
  created: '2026-01-01T00:00:00Z',
  updated: '2026-01-01T00:00:00Z',
}

function renderNotes(notes: NoteResponse[]) {
  render(
    <NotesColumn
      notes={notes}
      isLoading={false}
      notebookId={notebookId}
    />
  )
  return screen.getByTestId('note-editor-dialog')
}

// "Write Note" is the Notes pane's + button.
function writeNote() {
  fireEvent.click(screen.getByRole('button', { name: 'common.writeNote' }))
}

describe('NotesColumn', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('opens, closes, and reopens the editor in create mode with loaded notes', () => {
    const editor = renderNotes([existingNote])

    writeNote()

    expect(editor).toHaveAttribute('data-open', 'true')
    expect(editor).toHaveAttribute('data-notebook-id', notebookId)
    expect(editor).toHaveAttribute('data-note-id', '')

    fireEvent.click(screen.getByText('close editor'))
    expect(editor).toHaveAttribute('data-open', 'false')

    writeNote()
    expect(editor).toHaveAttribute('data-open', 'true')
    expect(editor).toHaveAttribute('data-note-id', '')
  })

  it('opens the editor in create mode when the notes list is empty', () => {
    const editor = renderNotes([])

    writeNote()

    expect(editor).toHaveAttribute('data-open', 'true')
    expect(editor).toHaveAttribute('data-notebook-id', notebookId)
    expect(editor).toHaveAttribute('data-note-id', '')
  })

  it('clears the selected note before opening the editor in create mode', () => {
    const editor = renderNotes([existingNote])

    fireEvent.click(screen.getByText(existingNote.title!))
    expect(editor).toHaveAttribute('data-open', 'true')
    expect(editor).toHaveAttribute('data-note-id', existingNote.id)

    fireEvent.click(screen.getByText('close editor'))
    writeNote()

    expect(editor).toHaveAttribute('data-open', 'true')
    expect(editor).toHaveAttribute('data-note-id', '')
  })

  it('moves between notes with the arrow keys', () => {
    const second: NoteResponse = { ...existingNote, id: 'note:789', title: 'Second note' }
    renderNotes([existingNote, second])

    const rows = screen.getAllByRole('button').filter((b) => b.hasAttribute('data-note-row'))
    expect(rows).toHaveLength(2)
    rows[0].focus()
    fireEvent.keyDown(rows[0], { key: 'ArrowDown' })
    expect(document.activeElement).toBe(rows[1])
    fireEvent.keyDown(rows[1], { key: 'ArrowDown' })
    expect(document.activeElement).toBe(rows[1])
    fireEvent.keyDown(rows[1], { key: 'ArrowUp' })
    expect(document.activeElement).toBe(rows[0])
  })

  it('names an untitled note by its first line', () => {
    renderNotes([{ ...existingNote, title: '', content: '\nFirst line\nSecond line' }])
    expect(screen.getByText('First line')).toBeInTheDocument()
  })

  describe('categories', () => {
    const quiz: NoteResponse = { ...existingNote, id: 'note:q', title: 'Quiz one', note_type: 'ai', kind: 'quiz' }
    const mine: NoteResponse = { ...existingNote, id: 'note:m', title: 'My own note' }

    beforeEach(() => {
      columns.collapsedNoteGroups = []
      columns.setNoteGroupOpen = vi.fn()
    })

    it('shows one header per category, in study order', () => {
      renderNotes([mine, quiz])
      const headers = screen.getAllByRole('button').filter((b) => b.hasAttribute('data-note-group'))
      expect(headers.map((h) => h.textContent)).toEqual(['study.groupQuizzes1', 'study.groupMyNotes1'])
      expect(headers[0]).toHaveAttribute('aria-expanded', 'true')
    })

    it('opens and closes a category from its header and the arrow keys', () => {
      renderNotes([mine, quiz])
      const header = screen.getByRole('button', { name: /study\.groupQuizzes/ })
      fireEvent.click(header)
      expect(columns.setNoteGroupOpen).toHaveBeenCalledWith('quiz', false)
      header.focus()
      fireEvent.keyDown(header, { key: 'ArrowRight' })
      expect(columns.setNoteGroupOpen).toHaveBeenCalledWith('quiz', true)
    })

    it('makes the notes of a closed category unreachable', () => {
      columns.collapsedNoteGroups = ['quiz']
      renderNotes([mine, quiz])
      expect(screen.getByRole('button', { name: /study\.groupQuizzes/ })).toHaveAttribute('aria-expanded', 'false')
      expect(screen.getByText('Quiz one').closest('[inert]')).not.toBeNull()
      expect(screen.getByText('My own note').closest('[inert]')).toBeNull()
    })

    it('stays a flat list when every note is of one kind', () => {
      renderNotes([mine, { ...mine, id: 'note:m2', title: 'Another' }])
      expect(screen.getAllByRole('button').some((b) => b.hasAttribute('data-note-group'))).toBe(false)
    })
  })
})
