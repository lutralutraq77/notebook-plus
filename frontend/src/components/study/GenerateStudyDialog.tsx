'use client'

import { useMemo, useState } from 'react'
import { BookOpen, Brain, FileText, HelpCircle, Layers, ListChecks, Loader2, Network, Presentation, type LucideIcon } from 'lucide-react'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { cn } from '@/lib/utils'
import { useTranslation } from '@/lib/hooks/use-translation'
import { useGenerateStudyOutput } from '@/lib/hooks/use-study'
import type { NoteResponse, SourceListResponse } from '@/lib/types/api'
import { STUDY_KINDS, type StudyKind } from '@/lib/types/study'
import { STUDY_KIND_DESCRIPTION_KEYS, STUDY_KIND_LABEL_KEYS } from '@/lib/study/labels'

const ICONS: Record<StudyKind, LucideIcon> = {
  study_guide: BookOpen,
  faq: HelpCircle,
  briefing: FileText,
  flashcards: Layers,
  quiz: ListChecks,
  mindmap: Network,
  slides: Presentation,
}

export const STUDY_KIND_ICONS: Partial<Record<string, LucideIcon>> = ICONS

interface GenerateStudyDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  notebookId: string
  sources: SourceListResponse[]
  onCreated: (note: NoteResponse) => void
}

export function GenerateStudyDialog({
  open,
  onOpenChange,
  notebookId,
  sources,
  onCreated,
}: GenerateStudyDialogProps) {
  const { t } = useTranslation()
  const generate = useGenerateStudyOutput(notebookId)
  const [kind, setKind] = useState<StudyKind>('study_guide')
  const ready = useMemo(
    () => sources.filter(s => !s.status || s.status === 'completed'),
    [sources]
  )
  // The parent mounts this dialog only while it is open, so every opening
  // starts with all processed sources selected.
  const [selected, setSelected] = useState<Set<string>>(() => new Set(ready.map(s => s.id)))

  const toggle = (id: string) => {
    setSelected(prev => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  const submit = () => {
    generate.mutate(
      { kind, source_ids: ready.filter(s => selected.has(s.id)).map(s => s.id) },
      {
        onSuccess: note => {
          onOpenChange(false)
          onCreated(note)
        },
      }
    )
  }

  return (
    <Dialog open={open} onOpenChange={o => !generate.isPending && onOpenChange(o)}>
      <DialogContent className="sm:max-w-2xl max-h-[92vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{t('study.generateTitle')}</DialogTitle>
          <DialogDescription>{t('study.generateDescription')}</DialogDescription>
        </DialogHeader>

        <fieldset className="space-y-2" disabled={generate.isPending}>
          <legend className="text-sm font-medium mb-2">{t('study.whatToMake')}</legend>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2" role="radiogroup">
            {STUDY_KINDS.map(k => {
              const Icon = ICONS[k]
              const active = kind === k
              return (
                <button
                  key={k}
                  type="button"
                  role="radio"
                  aria-checked={active}
                  onClick={() => setKind(k)}
                  className={cn(
                    'flex items-start gap-3 rounded-md border p-3 text-left transition-colors',
                    active ? 'border-fern bg-fern-tint' : 'hover:bg-accent/50'
                  )}
                >
                  <Icon className={cn('h-5 w-5 mt-0.5 shrink-0', active ? 'text-fern' : 'text-muted-foreground')} />
                  <span>
                    <span className="block text-sm font-medium">{t(STUDY_KIND_LABEL_KEYS[k])}</span>
                    <span className="block text-xs text-muted-foreground">{t(STUDY_KIND_DESCRIPTION_KEYS[k])}</span>
                  </span>
                </button>
              )
            })}
          </div>
        </fieldset>

        <fieldset className="space-y-2" disabled={generate.isPending}>
          <div className="flex items-center justify-between">
            <legend className="text-sm font-medium">{t('study.fromSources')}</legend>
            <div className="flex items-center gap-3 text-xs">
              <span className="text-muted-foreground">
                {t('study.selectedCount', { selected: selected.size, total: ready.length })}
              </span>
              <button type="button" className="text-primary hover:underline" onClick={() => setSelected(new Set(ready.map(s => s.id)))}>
                {t('study.selectAll')}
              </button>
              <button type="button" className="text-primary hover:underline" onClick={() => setSelected(new Set())}>
                {t('study.selectNone')}
              </button>
            </div>
          </div>
          {ready.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t('study.noReadySources')}</p>
          ) : (
            <div className="max-h-56 overflow-y-auto rounded-md border divide-y">
              {ready.map(source => (
                <label key={source.id} className="flex items-center gap-3 px-3 py-2 text-sm cursor-pointer hover:bg-accent/40">
                  <Checkbox checked={selected.has(source.id)} onCheckedChange={() => toggle(source.id)} />
                  <span className="truncate">{source.title || t('sources.untitledSource')}</span>
                </label>
              ))}
            </div>
          )}
        </fieldset>

        <DialogFooter className="gap-2 sm:items-center">
          {generate.isPending && (
            <p className="text-xs text-muted-foreground sm:mr-auto">{t('study.generatingHint')}</p>
          )}
          <Button variant="outline" onClick={() => onOpenChange(false)} disabled={generate.isPending}>
            {t('common.cancel')}
          </Button>
          <Button onClick={submit} disabled={generate.isPending || selected.size === 0}>
            {generate.isPending ? (
              <>
                <Loader2 className="h-4 w-4 mr-2 animate-spin" />
                {t('study.generating')}
              </>
            ) : (
              <>
                <Brain className="h-4 w-4 mr-2" />
                {t('study.generate')}
              </>
            )}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
