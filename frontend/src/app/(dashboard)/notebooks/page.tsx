'use client'

import { useCallback, useMemo, useState } from 'react'
import { LayoutGrid, List, Plus, Search } from 'lucide-react'

import { AppShell } from '@/components/layout/AppShell'
import { HeaderButton, SearchBar, useSearchShortcut } from '@/components/layout/HeaderBar'
import { NotebookList } from './components/NotebookList'
import { useNotebooks } from '@/lib/hooks/use-notebooks'
import { CreateNotebookDialog } from '@/components/notebooks/CreateNotebookDialog'
import { useTranslation } from '@/lib/hooks/use-translation'
import { useNotebookViewStore } from '@/lib/stores/notebook-view-store'

export default function NotebooksPage() {
  const { t } = useTranslation()
  const [createDialogOpen, setCreateDialogOpen] = useState(false)
  const [searchOpen, setSearchOpen] = useState(false)
  const [searchTerm, setSearchTerm] = useState('')
  const viewMode = useNotebookViewStore((state) => state.viewMode)
  const setViewMode = useNotebookViewStore((state) => state.setViewMode)
  const { data: notebooks, isLoading } = useNotebooks(false)
  const { data: archivedNotebooks } = useNotebooks(true)
  useSearchShortcut(useCallback(() => setSearchOpen(true), []))

  const normalizedQuery = searchTerm.trim().toLowerCase()
  const matches = useCallback(
    (list?: typeof notebooks) =>
      !list || !normalizedQuery ? list : list.filter((nb) => nb.name.toLowerCase().includes(normalizedQuery)),
    [normalizedQuery]
  )
  const filteredActive = useMemo(() => matches(notebooks), [matches, notebooks])
  const filteredArchived = useMemo(() => matches(archivedNotebooks), [matches, archivedNotebooks])

  const hasArchived = (archivedNotebooks?.length ?? 0) > 0
  const isSearching = normalizedQuery.length > 0

  return (
    <AppShell
      title={t('notebooks.title')}
      start={
        <HeaderButton label={t('notebooks.newNotebook')} icon={Plus} onClick={() => setCreateDialogOpen(true)} />
      }
      end={
        <>
          {/* One toggle: shows the view it switches to. */}
          <HeaderButton
            label={viewMode === 'tile' ? t('notebooks.listView') : t('notebooks.tileView')}
            icon={viewMode === 'tile' ? List : LayoutGrid}
            onClick={() => setViewMode(viewMode === 'tile' ? 'list' : 'tile')}
          />
          <HeaderButton
            label={t('common.search')}
            icon={Search}
            aria-pressed={searchOpen}
            className={searchOpen ? 'bg-foreground/[0.1]' : undefined}
            onClick={() => {
              setSearchOpen(!searchOpen)
              if (searchOpen) setSearchTerm('')
            }}
          />
        </>
      }
    >
      {searchOpen && (
        <SearchBar
          value={searchTerm}
          onChange={setSearchTerm}
          onClose={() => setSearchOpen(false)}
          placeholder={t('notebooks.searchPlaceholder')}
        />
      )}
      <div className="flex-1 overflow-y-auto">
        <div className="mx-auto max-w-6xl space-y-8 p-4 sm:p-6">
          <NotebookList
            notebooks={filteredActive}
            isLoading={isLoading}
            emptyTitle={isSearching ? t('common.noMatches') : t('notebooks.noNotebooks')}
            emptyDescription={isSearching ? t('common.tryDifferentSearch') : t('notebooks.emptyHint')}
          />

          {hasArchived && (
            <NotebookList
              notebooks={filteredArchived}
              isLoading={false}
              title={t('notebooks.archivedNotebooks')}
              collapsible
              emptyTitle={t('common.noMatches')}
              emptyDescription={t('common.tryDifferentSearch')}
            />
          )}
        </div>
      </div>

      <CreateNotebookDialog open={createDialogOpen} onOpenChange={setCreateDialogOpen} />
    </AppShell>
  )
}
