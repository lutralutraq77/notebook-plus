'use client'

import { useMemo } from 'react'
import { Check, ChevronDown } from 'lucide-react'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { useModelDefaults, useModels } from '@/lib/hooks/use-models'
import { useTranslation } from '@/lib/hooks/use-translation'
import { cn } from '@/lib/utils'

interface ModelSelectorProps {
  currentModel?: string
  onModelChange: (model?: string) => void
  disabled?: boolean
  className?: string
}

/**
 * The chat's model: a small button showing the model in use; picking one in
 * its menu applies it to this conversation at once (no dialog, no Save).
 */
export function ModelSelector({ currentModel, onModelChange, disabled = false, className }: ModelSelectorProps) {
  const { t } = useTranslation()
  const { data: models } = useModels()
  const { data: defaults } = useModelDefaults()

  const languageModels = useMemo(
    () => [...(models ?? [])].filter((m) => m.type === 'language').sort((a, b) => a.name.localeCompare(b.name)),
    [models]
  )
  const defaultModel = languageModels.find((m) => m.id === defaults?.default_chat_model)
  const currentName = currentModel
    ? languageModels.find((m) => m.id === currentModel)?.name || currentModel
    : defaultModel?.name || t('common.default')

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button
          variant="ghost"
          size="sm"
          disabled={disabled}
          className={cn('h-8 max-w-[8rem] gap-1 px-2 text-xs text-muted-foreground', className)}
          aria-label={`${t('chat.model')}: ${currentName}`}
          title={`${t('chat.model')}: ${currentName}`}
        >
          <span className="truncate">{currentName}</span>
          <ChevronDown className="h-3.5 w-3.5 shrink-0" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" side="top" className="w-64">
        <DropdownMenuLabel>{t('chat.model')}</DropdownMenuLabel>
        <DropdownMenuItem role="menuitemradio" aria-checked={!currentModel} onSelect={() => onModelChange(undefined)}>
          <span className="truncate">
            {defaultModel ? `${t('common.default')} (${defaultModel.name})` : t('transformations.systemDefault')}
          </span>
          {!currentModel && <Check className="!block ml-auto size-4 text-primary" />}
        </DropdownMenuItem>
        {languageModels.length > 0 && <DropdownMenuSeparator />}
        {languageModels.map((model) => (
          <DropdownMenuItem
            key={model.id}
            role="menuitemradio"
            aria-checked={currentModel === model.id}
            onSelect={() => onModelChange(model.id)}
          >
            <span className="truncate">{model.name}</span>
            <span className="ml-auto pl-2 text-xs text-muted-foreground">{model.provider}</span>
            {currentModel === model.id && <Check className="!block size-4 shrink-0 text-primary" />}
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
