'use client'

import { useMemo, useState } from 'react'
import { ArrowLeft, BookOpen, Brain, FileText, HelpCircle, Layers, ListChecks, Loader2, Network, Presentation, Shuffle, type LucideIcon } from 'lucide-react'
import { useRouter } from 'next/navigation'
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
import { SourceDetailContent } from '@/components/sources/SourceDetailContent'
import { cn } from '@/lib/utils'
import { useTranslation } from '@/lib/hooks/use-translation'
import { useGenerateStudyOutput } from '@/lib/hooks/use-study'
import { useTransformations } from '@/lib/hooks/use-transformations'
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

export const STUDY_KIND_ICONS: Partial<Record<string, LucideIcon>> = { ...ICONS, transformation: Shuffle }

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
  const router = useRouter()
  const generate = useGenerateStudyOutput(notebookId)
  // A study kind, or the id of one of the user's transformations ("transformation:…")
  const [choice, setChoice] = useState<string>('study_guide')
  const { data: transformations = [] } = useTransformations()
  // The built-in study transformations are the kinds above; list only the user's own.
  const ownTransformations = useMemo(() => transformations.filter(tr => !tr.output_kind), [transformations])
  const ready = useMemo(
    () => sources.filter(s => !s.status || s.status === 'completed'),
    [sources]
  )
  // The parent mounts this dialog only while it is open, so every opening
  // starts with all processed sources selected.
  const [selected, setSelected] = useState<Set<string>>(() => new Set(ready.map(s => s.id)))

  const selectedCount = ready.filter(s => selected.has(s.id)).length
  // The source whose text, insights and details are shown in place of the form,
  // and the last one shown, whose button gets the focus back.
  const [viewing, setViewing] = useState<string | null>(null)
  const [lastViewed, setLastViewed] = useState<string | null>(null)

  const viewSource = (id: string) => {
    setViewing(id)
    setLastViewed(id)
  }

  const toggle = (id: string) => {
    setSelected(prev => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  const submit = () => {
    const source_ids = ready.filter(s => selected.has(s.id)).map(s => s.id)
    const isKind = (STUDY_KINDS as readonly string[]).includes(choice)
    generate.mutate(
      isKind ? { kind: choice as StudyKind, source_ids } : { transformation_id: choice, source_ids },
      {
        onSuccess: note => {
          onOpenChange(false)
          onCreated(note)
        },
      }
    )
  }

  if (viewing) {
    return (
      <Dialog open={open} onOpenChange={onOpenChange}>
        <DialogContent className="sm:max-w-4xl h-[90vh] flex flex-col">
          <DialogHeader>
            <DialogTitle className="sr-only">{t('sources.detailsTitle')}</DialogTitle>
            <DialogDescription className="sr-only">{t('study.generateTitle')}</DialogDescription>
            <Button autoFocus variant="ghost" size="sm" className="self-start -ml-2" onClick={() => setViewing(null)}>
              <ArrowLeft className="h-4 w-4 mr-2" />
              {t('common.back')}
            </Button>
          </DialogHeader>
          <div className="flex-1 min-h-0 overflow-y-auto">
            <SourceDetailContent
              sourceId={viewing}
              inStudyMenu
              showChatButton
              onChatClick={() => {
                onOpenChange(false)
                router.push(`/sources/${viewing}`)
              }}
              onClose={() => setViewing(null)}
            />
          </div>
        </DialogContent>
      </Dialog>
    )
  }

  return (
    <Dialog open={open} onOpenChange={o => !generate.isPending && onOpenChange(o)}>
      <DialogContent className="sm:max-w-2xl max-h-[92vh] flex flex-col">
        <DialogHeader>
          <DialogTitle>{t('study.generateTitle')}</DialogTitle>
          <DialogDescription>{t('study.generateDescription')}</DialogDescription>
        </DialogHeader>

        {/* Only the choices scroll, so Generate stays in view. A fieldset is never
            narrower than its longest line unless told so (min-w-0): long source
            titles made it wider than the dialog. The padding leaves room for focus rings. */}
        <div className="-mx-1 min-h-0 flex-1 space-y-5 overflow-y-auto px-1 pb-1">
          <fieldset className="min-w-0 space-y-2" disabled={generate.isPending}>
            <legend className="text-sm font-medium mb-2">{t('study.whatToMake')}</legend>
            {/* One choice across both lists: a study output or one of the user's transformations */}
            <div className="space-y-3" role="radiogroup" aria-label={t('study.whatToMake')}>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                {STUDY_KINDS.map(k => (
                  <ChoiceButton
                    key={k}
                    icon={ICONS[k]}
                    label={t(STUDY_KIND_LABEL_KEYS[k])}
                    description={t(STUDY_KIND_DESCRIPTION_KEYS[k])}
                    active={choice === k}
                    onSelect={() => setChoice(k)}
                  />
                ))}
              </div>
              <div className="flex items-center justify-between pt-1">
                <span className="text-sm font-medium">{t('study.yourTransformations')}</span>
                <button
                  type="button"
                  className="text-xs text-primary hover:underline"
                  onClick={() => {
                    onOpenChange(false)
                    router.push('/transformations')
                  }}
                >
                  {t('study.manageTransformations')}
                </button>
              </div>
              {ownTransformations.length === 0 ? (
                <p className="text-xs text-muted-foreground">{t('study.noTransformationsHint')}</p>
              ) : (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  {ownTransformations.map(tr => (
                    <ChoiceButton
                      key={tr.id}
                      icon={Shuffle}
                      label={tr.title || tr.name}
                      description={tr.description}
                      active={choice === tr.id}
                      onSelect={() => setChoice(tr.id)}
                    />
                  ))}
                </div>
              )}
            </div>
          </fieldset>

          <fieldset className="min-w-0 space-y-2" disabled={generate.isPending}>
            <div className="flex items-center justify-between">
              <legend className="text-sm font-medium">{t('study.fromSources')}</legend>
              <div className="flex items-center gap-3 text-xs">
                <span className="text-muted-foreground">
                  {t('study.selectedCount', { selected: selectedCount, total: ready.length })}
                </span>
                <button type="button" className="text-primary hover:underline" onClick={() => setSelected(new Set(ready.map(s => s.id)))}>
                  {t('study.selectAll')}
                </button>
                <button type="button" className="text-primary hover:underline" onClick={() => setSelected(new Set())}>
                  {t('study.selectNone')}
                </button>
              </div>
            </div>
            {ready.length === 0 && (
              <p className="text-sm text-muted-foreground">{t('study.noReadySources')}</p>
            )}
            {/* Sources that aren't processed can't be used yet, but can be opened */}
            {sources.length > 0 && (
              <ul className="max-h-56 overflow-y-auto rounded-md border divide-y">
                {sources.map(source => {
                  const title = source.title || t('sources.untitledSource')
                  const usable = ready.includes(source)
                  return (
                    <li key={source.id} className="flex items-center gap-2 pr-2 hover:bg-accent/40">
                      <label
                        className={cn(
                          'flex min-w-0 flex-1 items-center gap-3 px-3 py-2 text-sm',
                          usable ? 'cursor-pointer' : 'text-muted-foreground'
                        )}
                      >
                        <Checkbox
                          checked={usable && selected.has(source.id)}
                          disabled={!usable}
                          onCheckedChange={() => toggle(source.id)}
                        />
                        <span className="truncate">{title}</span>
                      </label>
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        className="h-7 shrink-0 text-xs"
                        autoFocus={source.id === lastViewed}
                        aria-label={`${t('sources.details')}: ${title}`}
                        onClick={() => viewSource(source.id)}
                      >
                        {t('sources.details')}
                      </Button>
                    </li>
                  )
                })}
              </ul>
            )}
          </fieldset>
        </div>

        <DialogFooter className="gap-2 sm:items-center">
          {generate.isPending && (
            <p className="text-xs text-muted-foreground sm:mr-auto">{t('study.generatingHint')}</p>
          )}
          <Button variant="outline" onClick={() => onOpenChange(false)} disabled={generate.isPending}>
            {t('common.cancel')}
          </Button>
          <Button onClick={submit} disabled={generate.isPending || selectedCount === 0}>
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

function ChoiceButton({
  icon: Icon,
  label,
  description,
  active,
  onSelect,
}: {
  icon: LucideIcon
  label: string
  description?: string
  active: boolean
  onSelect: () => void
}) {
  return (
    <button
      type="button"
      role="radio"
      aria-checked={active}
      onClick={onSelect}
      className={cn(
        'flex items-start gap-3 rounded-md border p-3 text-left transition-colors',
        active ? 'border-fern bg-fern-tint' : 'hover:bg-accent/50'
      )}
    >
      <Icon className={cn('h-5 w-5 mt-0.5 shrink-0', active ? 'text-fern' : 'text-muted-foreground')} />
      <span className="min-w-0">
        <span className="block text-sm font-medium">{label}</span>
        {description && <span className="block text-xs text-muted-foreground line-clamp-2">{description}</span>}
      </span>
    </button>
  )
}
