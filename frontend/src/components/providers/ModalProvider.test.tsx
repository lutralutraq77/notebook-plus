import { render, screen } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'
import { ModalProvider } from './ModalProvider'

const modal = vi.hoisted(() => ({
  modalType: null as string | null,
  modalId: null as string | null,
  modalQuote: null,
  closeModal: vi.fn(),
}))
const loaded = vi.hoisted(() => ({ source: false }))

vi.mock('@/lib/hooks/use-modal-manager', () => ({ useModalManager: () => modal }))
vi.mock('@/components/sources/SourceTextDialog', () => {
  loaded.source = true
  return {
    SourceTextDialog: ({ open, sourceId }: { open: boolean; sourceId: string | null }) => (
      <div>{open ? `open ${sourceId}` : 'closed'}</div>
    ),
  }
})

beforeEach(() => {
  modal.modalType = null
  modal.modalId = null
})

it('loads a dialog when it is first opened and keeps it to animate closed', async () => {
  const { rerender, container } = render(<ModalProvider />)
  expect(container).toBeEmptyDOMElement()
  expect(loaded.source).toBe(false)

  modal.modalType = 'source'
  modal.modalId = 'source:1'
  rerender(<ModalProvider />)
  expect(await screen.findByText('open source:1')).toBeInTheDocument()

  modal.modalType = null
  rerender(<ModalProvider />)
  expect(screen.getByText('closed')).toBeInTheDocument()
})
