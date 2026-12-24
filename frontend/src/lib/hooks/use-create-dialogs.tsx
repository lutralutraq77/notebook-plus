'use client'

import { createContext, useContext, useState, useCallback, ReactNode } from 'react'
import dynamic from 'next/dynamic'
import { useOpenedOnce } from '@/lib/hooks/use-opened-once'

// Loaded when first opened, so pages don't carry their forms.
const AddSourceDialog = dynamic(() =>
  import('@/components/sources/AddSourceDialog').then((m) => m.AddSourceDialog)
)
const CreateNotebookDialog = dynamic(() =>
  import('@/components/notebooks/CreateNotebookDialog').then((m) => m.CreateNotebookDialog)
)
const GeneratePodcastDialog = dynamic(() =>
  import('@/components/podcasts/GeneratePodcastDialog').then((m) => m.GeneratePodcastDialog)
)

interface CreateDialogsContextType {
  openSourceDialog: () => void
  openNotebookDialog: () => void
  openPodcastDialog: () => void
}

const CreateDialogsContext = createContext<CreateDialogsContextType | null>(null)

export function CreateDialogsProvider({ children }: { children: ReactNode }) {
  const [sourceDialogOpen, setSourceDialogOpen] = useState(false)
  const [notebookDialogOpen, setNotebookDialogOpen] = useState(false)
  const [podcastDialogOpen, setPodcastDialogOpen] = useState(false)

  const showSource = useOpenedOnce(sourceDialogOpen)
  const showNotebook = useOpenedOnce(notebookDialogOpen)
  const showPodcast = useOpenedOnce(podcastDialogOpen)

  const openSourceDialog = useCallback(() => setSourceDialogOpen(true), [])
  const openNotebookDialog = useCallback(() => setNotebookDialogOpen(true), [])
  const openPodcastDialog = useCallback(() => setPodcastDialogOpen(true), [])

  return (
    <CreateDialogsContext.Provider
      value={{
        openSourceDialog,
        openNotebookDialog,
        openPodcastDialog,
      }}
    >
      {children}
      {showSource && <AddSourceDialog open={sourceDialogOpen} onOpenChange={setSourceDialogOpen} />}
      {showNotebook && <CreateNotebookDialog open={notebookDialogOpen} onOpenChange={setNotebookDialogOpen} />}
      {showPodcast && <GeneratePodcastDialog open={podcastDialogOpen} onOpenChange={setPodcastDialogOpen} />}
    </CreateDialogsContext.Provider>
  )
}

export function useCreateDialogs() {
  const context = useContext(CreateDialogsContext)
  if (!context) {
    throw new Error('useCreateDialogs must be used within a CreateDialogsProvider')
  }
  return context
}
