'use client'

import { AppShell } from '@/components/layout/AppShell'
import { SettingsForm } from './components/SettingsForm'
import { useTranslation } from '@/lib/hooks/use-translation'

export default function SettingsPage() {
  const { t } = useTranslation()

  return (
    <AppShell title={t('navigation.settings')}>
      <div className="flex-1 overflow-y-auto">
        <div className="mx-auto w-full max-w-3xl p-4 md:p-6">
          <SettingsForm />
        </div>
      </div>
    </AppShell>
  )
}
