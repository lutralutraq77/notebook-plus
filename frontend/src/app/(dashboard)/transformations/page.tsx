'use client'

import { useState } from 'react'
import { AppShell } from '@/components/layout/AppShell'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { DefaultPromptEditor } from './components/DefaultPromptEditor'
import { TransformationsList } from './components/TransformationsList'
import { TransformationPlayground } from './components/TransformationPlayground'
import { useTransformations } from '@/lib/hooks/use-transformations'
import { Transformation } from '@/lib/types/transformations'
import { Wand2, Play } from 'lucide-react'
import { useTranslation } from '@/lib/hooks/use-translation'

export default function TransformationsPage() {
  const { t } = useTranslation()
  const [activeTab, setActiveTab] = useState('transformations')
  const [selectedTransformation, setSelectedTransformation] = useState<Transformation | undefined>()
  const { data: transformations, isLoading } = useTransformations()

  const handlePlayground = (transformation: Transformation) => {
    setSelectedTransformation(transformation)
    setActiveTab('playground')
  }

  return (
    <Tabs value={activeTab} onValueChange={setActiveTab} className="gap-0">
      <AppShell
        title={
          <TabsList aria-label={t('common.accessibility.transformationViews')} className="w-72 max-w-full">
            <TabsTrigger value="transformations" className="flex items-center gap-2">
              <Wand2 className="h-4 w-4" />
              {t('transformations.title')}
            </TabsTrigger>
            <TabsTrigger value="playground" className="flex items-center gap-2">
              <Play className="h-4 w-4" />
              {t('transformations.playground')}
            </TabsTrigger>
          </TabsList>
        }
      >
        <div className="flex-1 overflow-y-auto">
          <div className="mx-auto w-full max-w-5xl p-4 md:p-6">
            <TabsContent value="transformations" className="space-y-6">
              <p className="text-sm text-muted-foreground">{t('transformations.desc')}</p>
              <DefaultPromptEditor />
              <TransformationsList
                transformations={transformations}
                isLoading={isLoading}
                onPlayground={handlePlayground}
              />
            </TabsContent>

            <TabsContent value="playground">
              <TransformationPlayground
                transformations={transformations}
                selectedTransformation={selectedTransformation}
              />
            </TabsContent>
          </div>
        </div>
      </AppShell>
    </Tabs>
  )
}
