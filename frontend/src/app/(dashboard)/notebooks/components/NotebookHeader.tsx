'use client'

import { useState } from 'react'
import { formatDistanceToNow } from 'date-fns'
import { Archive, ArchiveRestore, Pencil, Trash2 } from 'lucide-react'

import { NotebookResponse } from '@/lib/types/api'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { DropdownMenuItem, DropdownMenuSeparator } from '@/components/ui/dropdown-menu'
import { PageMenu } from '@/components/layout/HeaderBar'
import { useUpdateNotebook } from '@/lib/hooks/use-notebooks'
import { getDateLocale } from '@/lib/utils/date-locale'
import { useTranslation } from '@/lib/hooks/use-translation'
import { NotebookDeleteDialog } from './NotebookDeleteDialog'
import { QuickAccessMenuItem } from './QuickAccessMenuItem'

interface NotebookDetailsDialogProps {
  notebook: NotebookResponse
  open: boolean
  onOpenChange: (open: boolean) => void
}

/**
 * Name and description of a notebook, plus when it was made and changed.
 * Mount it only while open, so each opening starts from the saved values.
 */
export function NotebookDetailsDialog({ notebook, open, onOpenChange }: NotebookDetailsDialogProps) {
  const { t, language } = useTranslation()
  const locale = getDateLocale(language)
  const updateNotebook = useUpdateNotebook()
  const [name, setName] = useState(notebook.name)
  const [description, setDescription] = useState(notebook.description ?? '')

  const save = async () => {
    const data: { name?: string; description?: string } = {}
    if (name.trim() && name.trim() !== notebook.name) data.name = name.trim()
    // An empty description is sent as '' so clearing it sticks (#1396).
    if (description !== (notebook.description ?? '')) data.description = description
    if (Object.keys(data).length > 0) await updateNotebook.mutateAsync({ id: notebook.id, data })
    onOpenChange(false)
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{t('notebooks.editDetails')}</DialogTitle>
          <DialogDescription>
            {t('common.created', { time: formatDistanceToNow(new Date(notebook.created), { addSuffix: true, locale }) })}
            {' · '}
            {t('common.updated', { time: formatDistanceToNow(new Date(notebook.updated), { addSuffix: true, locale }) })}
          </DialogDescription>
        </DialogHeader>
        <form
          id="notebook-details"
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault()
            void save()
          }}
        >
          <div className="space-y-2">
            <Label htmlFor="notebook-name">{t('common.name')}</Label>
            <Input
              id="notebook-name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder={t('notebooks.namePlaceholder')}
              autoComplete="off"
            />
          </div>
          <div className="space-y-2">
            <Label htmlFor="notebook-description">{t('common.description')}</Label>
            <Textarea
              id="notebook-description"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder={t('notebooks.addDescription')}
              rows={3}
            />
          </div>
        </form>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" form="notebook-details" disabled={!name.trim() || updateNotebook.isPending}>
            {t('common.save')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

/** The notebook page's ⋮ menu: edit details, Quick access, archive, delete. */
export function NotebookMenu({ notebook }: { notebook: NotebookResponse }) {
  const { t } = useTranslation()
  const [detailsOpen, setDetailsOpen] = useState(false)
  const [deleteOpen, setDeleteOpen] = useState(false)
  const updateNotebook = useUpdateNotebook()

  return (
    <>
      <PageMenu>
        <DropdownMenuItem onSelect={() => setDetailsOpen(true)} className="gap-2">
          <Pencil className="h-4 w-4" />
          {t('notebooks.editDetails')}
        </DropdownMenuItem>
        <QuickAccessMenuItem notebook={notebook} />
        <DropdownMenuItem
          onSelect={() => updateNotebook.mutate({ id: notebook.id, data: { archived: !notebook.archived } })}
          className="gap-2"
        >
          {notebook.archived ? <ArchiveRestore className="h-4 w-4" /> : <Archive className="h-4 w-4" />}
          {notebook.archived ? t('notebooks.unarchive') : t('notebooks.archive')}
        </DropdownMenuItem>
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={() => setDeleteOpen(true)} className="gap-2 text-destructive focus:text-destructive">
          <Trash2 className="h-4 w-4" />
          {t('notebooks.deleteNotebook')}
        </DropdownMenuItem>
      </PageMenu>

      {detailsOpen && <NotebookDetailsDialog notebook={notebook} open onOpenChange={setDetailsOpen} />}
      <NotebookDeleteDialog
        open={deleteOpen}
        onOpenChange={setDeleteOpen}
        notebookId={notebook.id}
        notebookName={notebook.name}
        redirectAfterDelete
      />
    </>
  )
}
