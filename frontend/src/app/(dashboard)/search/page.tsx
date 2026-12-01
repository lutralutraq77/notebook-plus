'use client'

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'next/navigation'
import { useTranslation } from '@/lib/hooks/use-translation'
import { AppShell } from '@/components/layout/AppShell'
import { Textarea } from '@/components/ui/textarea'
import { Button } from '@/components/ui/button'
import { Label } from '@/components/ui/label'
import { Checkbox } from '@/components/ui/checkbox'
import { Badge } from '@/components/ui/badge'
import { Segmented } from '@/components/ui/segmented'
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from '@/components/ui/collapsible'
import { Search, ChevronDown, Info, Settings, Save, MessageCircleQuestion } from 'lucide-react'
import { useSearch } from '@/lib/hooks/use-search'
import { useAsk } from '@/lib/hooks/use-ask'
import { useModelDefaults, useModels } from '@/lib/hooks/use-models'
import { LoadingSpinner } from '@/components/common/LoadingSpinner'
import { StreamingResponse } from '@/components/search/StreamingResponse'
import { AdvancedModelsDialog } from '@/components/search/AdvancedModelsDialog'
import { SaveToNotebooksDialog } from '@/components/search/SaveToNotebooksDialog'
import { NotebookScopeSelector } from '@/components/search/NotebookScopeSelector'
import { SearchResults } from '@/components/search/SearchResults'

// Ask and Search share one box: Enter searches (instant, no AI), Ctrl/Cmd+Enter
// asks. Asking also searches, so the answer sits above the passages it can draw on.
export default function SearchPage() {
  const { t } = useTranslation()
  // URL params (the command palette links here with ?q=…&mode=search|ask)
  const searchParams = useSearchParams()
  const urlQuery = searchParams?.get('q') || ''
  const rawMode = searchParams?.get('mode')
  const urlMode = rawMode === 'search' ? 'search' : 'ask'

  const [query, setQuery] = useState(urlQuery)
  // Search by meaning when an embedding model is set; otherwise exact words only
  const [preferredType, setPreferredType] = useState<'text' | 'vector'>('vector')
  const [searchSources, setSearchSources] = useState(true)
  const [searchNotes, setSearchNotes] = useState(true)

  // Notebook scope shared by Ask and Search; empty = whole knowledge base (#574, #87)
  const [scopeNotebookIds, setScopeNotebookIds] = useState<string[]>([])

  // Advanced models dialog
  const [showAdvancedModels, setShowAdvancedModels] = useState(false)
  const [customModels, setCustomModels] = useState<{
    strategy: string
    answer: string
    finalAnswer: string
  } | null>(null)

  // Save to notebooks dialog
  const [showSaveDialog, setShowSaveDialog] = useState(false)

  // Hooks
  const searchMutation = useSearch()
  const ask = useAsk()
  const { data: modelDefaults, isLoading: modelsLoading } = useModelDefaults()
  const { data: availableModels } = useModels()

  const modelNameById = useMemo(() => {
    if (!availableModels) {
      return new Map<string, string>()
    }
    return new Map(availableModels.map((model) => [model.id, model.name]))
  }, [availableModels])

  const resolveModelName = (id?: string | null) => {
    if (!id) return t('searchPage.notSet')
    return modelNameById.get(id) ?? id
  }

  const hasEmbeddingModel = !!modelDefaults?.default_embedding_model
  const searchType = hasEmbeddingModel ? preferredType : 'text'

  // Ask runs on the tools model; like the backend, fall back to the chat model when none is set
  const defaultAskModel = modelDefaults?.default_tools_model || modelDefaults?.default_chat_model || ''

  // Track if we've already auto-triggered from URL params
  const hasAutoTriggeredRef = useRef(false)
  const lastUrlParamsRef = useRef({ q: '', mode: '' })

  const runSearch = useCallback((text: string) => {
    searchMutation.mutate({
      query: text,
      type: searchType,
      limit: 100,
      search_sources: searchSources,
      search_notes: searchNotes,
      minimum_score: 0.2,
      ...(scopeNotebookIds.length > 0 ? { notebook_ids: scopeNotebookIds } : {})
    })
  }, [searchType, searchSources, searchNotes, scopeNotebookIds, searchMutation])

  const handleSearch = useCallback(() => {
    const text = query.trim()
    if (!text || ask.isStreaming) return
    // A new search replaces an answer to an earlier question
    if (ask.finalAnswer || ask.strategy) ask.reset()
    runSearch(text)
  }, [query, ask, runSearch])

  const handleAsk = useCallback(() => {
    const text = query.trim()
    if (!text || !defaultAskModel || ask.isStreaming) return

    const models = customModels || {
      strategy: defaultAskModel,
      answer: defaultAskModel,
      finalAnswer: defaultAskModel
    }

    ask.sendAsk(text, models, { notebookIds: scopeNotebookIds })
    runSearch(text)
  }, [query, defaultAskModel, customModels, scopeNotebookIds, ask, runSearch])

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    // Shift+Enter adds a line; Enter searches; Ctrl/Cmd+Enter asks
    if (e.key !== 'Enter' || e.shiftKey) return
    e.preventDefault()
    if (e.metaKey || e.ctrlKey) handleAsk()
    else handleSearch()
  }

  // Auto-trigger search/ask when arriving with URL params
  useEffect(() => {
    // Skip if already triggered or no query
    if (hasAutoTriggeredRef.current || !urlQuery) return

    // Wait for models to load: Ask needs its model, Search its embedding model
    if (modelsLoading) return

    if (urlMode === 'search') {
      handleSearch()
      hasAutoTriggeredRef.current = true
    } else if (urlMode === 'ask' && defaultAskModel) {
      handleAsk()
      hasAutoTriggeredRef.current = true
    }
  }, [urlQuery, urlMode, modelsLoading, defaultAskModel, handleSearch, handleAsk])

  // Handle URL param changes while on page (e.g., from command palette again)
  useEffect(() => {
    const currentQ = searchParams?.get('q') || ''
    const rawCurrentMode = searchParams?.get('mode')
    const currentMode = rawCurrentMode === 'search' ? 'search' : 'ask'

    // Check if URL params have changed
    if (currentQ !== lastUrlParamsRef.current.q || currentMode !== lastUrlParamsRef.current.mode) {
      lastUrlParamsRef.current = { q: currentQ, mode: currentMode }

      if (currentQ) {
        setQuery(currentQ)
        // Reset trigger flag so we auto-trigger with new params
        hasAutoTriggeredRef.current = false
      }
    }
  }, [searchParams])

  const busy = ask.isStreaming || searchMutation.isPending
  const showAnswer = ask.isStreaming || !!ask.strategy || !!ask.finalAnswer

  return (
    <AppShell title={t('navigation.askAndSearch')}>
      <div className="flex-1 overflow-y-auto">
        <div className="mx-auto w-full max-w-3xl p-4 md:p-6">
          <div className="space-y-4">
            {/* One box for both: Enter searches, Ctrl/Cmd+Enter asks */}
            <div className="space-y-2">
              <Textarea
                id="ask-search-query"
                name="ask-search-query"
                placeholder={t('searchPage.queryPlaceholder')}
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                onKeyDown={handleKeyDown}
                disabled={ask.isStreaming}
                rows={2}
                aria-label={t('common.accessibility.searchKB')}
                autoComplete="off"
              />
              <p className="text-xs text-muted-foreground">{t('searchPage.keysHint')}</p>
            </div>

            {/* Notebook scope */}
            <NotebookScopeSelector
              selectedIds={scopeNotebookIds}
              onChange={setScopeNotebookIds}
              disabled={busy}
            />

            {/* Without an embedding model, search and Ask match words, not meaning */}
            {!hasEmbeddingModel && !modelsLoading && (
              <div className="flex items-start gap-2 p-3 text-sm text-muted-foreground bg-muted rounded-md">
                <Info className="h-4 w-4 mt-0.5 shrink-0" />
                <span>{t('searchPage.noEmbeddingModel')}</span>
              </div>
            )}

            <div className="flex flex-wrap items-center gap-2">
              {hasEmbeddingModel && (
                <Segmented
                  aria-label={t('searchPage.searchMode')}
                  value={preferredType}
                  onValueChange={(value) => setPreferredType(value as 'text' | 'vector')}
                  disabled={busy}
                  options={[
                    { value: 'vector', label: t('searchPage.byMeaning') },
                    { value: 'text', label: t('searchPage.exactWords') },
                  ]}
                />
              )}
              <div className="ml-auto flex gap-2">
                <Button
                  variant="outline"
                  onClick={handleSearch}
                  disabled={busy || !query.trim()}
                  aria-label={t('common.accessibility.searchKBBtn')}
                >
                  {searchMutation.isPending && !ask.isStreaming ? (
                    <LoadingSpinner size="sm" className="mr-2" />
                  ) : (
                    <Search className="h-4 w-4 mr-2" />
                  )}
                  {t('searchPage.search')}
                </Button>
                <Button onClick={handleAsk} disabled={busy || !query.trim() || !defaultAskModel}>
                  {ask.isStreaming ? (
                    <LoadingSpinner size="sm" className="mr-2" />
                  ) : (
                    <MessageCircleQuestion className="h-4 w-4 mr-2" />
                  )}
                  {t('searchPage.ask')}
                </Button>
              </div>
            </div>

            {/* Less-used settings */}
            <Collapsible>
              <CollapsibleTrigger className="flex items-center gap-2 text-sm text-muted-foreground hover:text-foreground">
                <ChevronDown className="h-4 w-4" />
                {t('searchPage.options')}
              </CollapsibleTrigger>
              <CollapsibleContent className="mt-3 space-y-4">
                <div className="space-y-2" role="group" aria-labelledby="search-in-label">
                  <span id="search-in-label" className="text-sm font-medium leading-none">{t('searchPage.searchIn')}</span>
                  <div className="flex flex-wrap gap-4">
                    <div className="flex items-center space-x-2">
                      <Checkbox
                        id="sources"
                        name="sources"
                        checked={searchSources}
                        onCheckedChange={(checked) => setSearchSources(checked as boolean)}
                        disabled={busy}
                      />
                      <Label htmlFor="sources" className="font-normal cursor-pointer">
                        {t('searchPage.searchSources')}
                      </Label>
                    </div>
                    <div className="flex items-center space-x-2">
                      <Checkbox
                        id="notes"
                        name="notes"
                        checked={searchNotes}
                        onCheckedChange={(checked) => setSearchNotes(checked as boolean)}
                        disabled={busy}
                      />
                      <Label htmlFor="notes" className="font-normal cursor-pointer">
                        {t('searchPage.searchNotes')}
                      </Label>
                    </div>
                  </div>
                </div>

                <div className="space-y-2">
                  <div className="flex items-center justify-between">
                    <Label className="text-xs text-muted-foreground">
                      {customModels ? t('searchPage.usingCustomModels') : t('searchPage.usingDefaultModels')}
                    </Label>
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => setShowAdvancedModels(true)}
                      disabled={ask.isStreaming}
                      className="h-auto py-1 px-2"
                    >
                      <Settings className="h-3 w-3 mr-1" />
                      {t('searchPage.advanced')}
                    </Button>
                  </div>
                  <div className="flex gap-2 text-xs flex-wrap">
                    <Badge variant="secondary" className="font-mono text-[11px]">
                      {t('searchPage.strategy')}: {resolveModelName(customModels?.strategy || defaultAskModel)}
                    </Badge>
                    <Badge variant="secondary" className="font-mono text-[11px]">
                      {t('searchPage.answer')}: {resolveModelName(customModels?.answer || defaultAskModel)}
                    </Badge>
                    <Badge variant="secondary" className="font-mono text-[11px]">
                      {t('searchPage.final')}: {resolveModelName(customModels?.finalAnswer || defaultAskModel)}
                    </Badge>
                  </div>
                </div>
              </CollapsibleContent>
            </Collapsible>

            {/* The answer, above the passages it can draw on */}
            {showAnswer && (
              <div className="space-y-3">
                <StreamingResponse
                  isStreaming={ask.isStreaming}
                  strategy={ask.strategy}
                  answers={ask.answers}
                  finalAnswer={ask.finalAnswer}
                />
                {ask.finalAnswer && (
                  <Button variant="outline" onClick={() => setShowSaveDialog(true)}>
                    <Save className="h-4 w-4 mr-2" />
                    {t('searchPage.saveToNotebooks')}
                  </Button>
                )}
              </div>
            )}

            {/* Search Results */}
            {searchMutation.data && (
              <div className="mt-6">
                <SearchResults data={searchMutation.data} query={query.trim()} />
              </div>
            )}

            {/* Advanced Models Dialog */}
            <AdvancedModelsDialog
              open={showAdvancedModels}
              onOpenChange={setShowAdvancedModels}
              defaultModels={{
                strategy: customModels?.strategy || defaultAskModel,
                answer: customModels?.answer || defaultAskModel,
                finalAnswer: customModels?.finalAnswer || defaultAskModel
              }}
              onSave={setCustomModels}
            />

            {/* Save to Notebooks Dialog */}
            {ask.finalAnswer && (
              <SaveToNotebooksDialog
                open={showSaveDialog}
                onOpenChange={setShowSaveDialog}
                question={query.trim()}
                answer={ask.finalAnswer}
              />
            )}
          </div>
        </div>
      </div>
    </AppShell>
  )
}
