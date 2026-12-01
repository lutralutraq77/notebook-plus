'use client'

import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { useTranslation } from '@/lib/hooks/use-translation'

const isMac = typeof navigator !== 'undefined' && /mac/i.test(navigator.platform)
const mod = isMac ? '⌘' : 'Ctrl'

/** GNOME-style shortcuts window: every keyboard shortcut in the app, grouped. */
export function KeyboardShortcutsDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const { t } = useTranslation()
  const groups: { title: string; rows: [string[], string][] }[] = [
    {
      title: t('common.shortcutsGeneral'),
      rows: [
        [[mod, 'D'], t('common.quickActions')],
        [[mod, 'F'], t('common.search')],
        [['Esc'], t('common.shortcutCloseDialog')],
      ],
    },
    {
      title: t('common.chat'),
      rows: [
        [[mod, 'Enter'], t('common.shortcutSend')],
        [[mod, 'Shift', 'Enter'], t('chat.findPassages')],
      ],
    },
    {
      title: t('common.shortcutsStudy'),
      rows: [
        [['Space'], t('common.shortcutFlipCard')],
        [['←', '→'], t('common.shortcutPreviousNext')],
      ],
    },
  ]
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{t('common.keyboardShortcuts')}</DialogTitle>
          <DialogDescription className="sr-only">{t('common.keyboardShortcuts')}</DialogDescription>
        </DialogHeader>
        <div className="space-y-5">
          {groups.map(group => (
            <section key={group.title}>
              <h3 className="mb-2 text-sm font-semibold">{group.title}</h3>
              <ul className="divide-y rounded-lg border">
                {group.rows.map(([keys, label]) => (
                  <li key={label} className="flex items-center justify-between gap-4 px-3 py-2.5 text-sm">
                    <span>{label}</span>
                    <span className="flex shrink-0 gap-1">
                      {keys.map(key => (
                        <kbd key={key} className="rounded border bg-muted px-1.5 py-0.5 font-mono text-xs text-muted-foreground">
                          {key}
                        </kbd>
                      ))}
                    </span>
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </div>
      </DialogContent>
    </Dialog>
  )
}
