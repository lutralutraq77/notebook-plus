'use client'

import { ChevronDown } from 'lucide-react'
import { Card, CardContent } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from '@/components/ui/collapsible'
import { useModalManager } from '@/lib/hooks/use-modal-manager'
import { useTranslation } from '@/lib/hooks/use-translation'
import type { SearchResponse } from '@/lib/types/search'

/**
 * Search hits, shared by the Ask and Search page and a notebook's search bar.
 * A title opens the item that matched; a passage of a source opens the source
 * with that passage highlighted.
 */
export function SearchResults({ data, query }: { data: SearchResponse; query: string }) {
  const { t } = useTranslation()
  const { openModal } = useModalManager()

  return (
    <div className="space-y-3">
      <h3 className="text-sm font-medium">{t('searchPage.resultsFound', { count: data.total_count })}</h3>

      {data.results.length === 0 ? (
        <Card>
          <CardContent className="pt-6 text-center text-muted-foreground">
            {t('searchPage.noResultsFor', { query })}
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-2">
          {data.results.map((result, index) => {
            const [type, id] = result.id.split(':')
            const modalType = type === 'source_insight' ? 'insight' : (type as 'source' | 'note' | 'insight')

            return (
              <Card key={index} className="transition-shadow hover:shadow-lift">
                <CardContent className="pt-4">
                  <div className="flex items-start justify-between gap-4">
                    <div className="flex-1">
                      <button
                        onClick={() => openModal(modalType, id)}
                        className="text-primary hover:underline font-medium text-left"
                      >
                        {result.title || t(type === 'note' ? 'sources.untitledNote' : 'sources.untitledSource')}
                      </button>
                      {/* Text search returns a raw BM25 score (it can be
                          negative), which is not a relevance users can read. */}
                      {(data.search_type !== 'text' || typeof result.similarity === 'number') && (
                        <Badge variant="secondary" className="ml-2 font-mono text-[11px]">
                          {result.final_score.toFixed(2)}
                        </Badge>
                      )}
                    </div>
                  </div>

                  {result.matches && result.matches.length > 0 && (
                    <Collapsible className="mt-3">
                      <CollapsibleTrigger className="flex items-center gap-2 text-sm text-muted-foreground hover:text-foreground">
                        <ChevronDown className="h-4 w-4" />
                        {t('searchPage.matches', { count: result.matches.length })}
                      </CollapsibleTrigger>
                      {/* Passages stay short here: a note's match is the whole note */}
                      <CollapsibleContent className="mt-2 space-y-1">
                        {result.matches.map((match, i) =>
                          modalType === 'source' ? (
                            <button
                              key={i}
                              onClick={() => openModal('source', id, { quote: match })}
                              title={t('searchPage.openAtPassage')}
                              className="block w-full text-left text-sm pl-6 py-1 border-l-2 border-muted line-clamp-4 hover:border-primary hover:text-foreground"
                            >
                              {match}
                            </button>
                          ) : (
                            <div key={i} className="text-sm pl-6 py-1 border-l-2 border-muted line-clamp-4">
                              {match}
                            </div>
                          )
                        )}
                      </CollapsibleContent>
                    </Collapsible>
                  )}
                </CardContent>
              </Card>
            )
          })}
        </div>
      )}
    </div>
  )
}
