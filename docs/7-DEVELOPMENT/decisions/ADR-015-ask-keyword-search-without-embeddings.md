# ADR-015: Ask falls back to keyword search without an embedding model

- **Status**: Accepted
- **Date**: 2026-11

## Context

Ask searched only with `vector_search`, so the API and the search page refused to run it without a default embedding model. Language-only providers have no embedding models: Anthropic doesn't make one (its documentation points to Voyage AI), and the Claude Code (subscription) provider is language-only too. An install that runs on Claude alone therefore had no Ask, even though keyword search (`fn::text_search`, BM25) already covers the same sources, notes and insights.

`fn::text_search` returns ranked ids, titles and relevance but no text, and a source's full text can be far longer than the passages Ask needs.

## Decision

**When no default embedding model is set, Ask uses keyword search.** `resolve_search_mode()` in `open_notebook/graphs/ask.py` chooses once per question, in the strategy stage:

- The strategy prompt (`prompts/ask/entry.jinja`) gets `keyword_search` and, when it is true, tells the model that searches match words, not meaning: one to three words per term, synonyms and abbreviations as separate searches.
- Each search calls `keyword_passage_search()` (`open_notebook/domain/notebook.py`): `text_search` for the ranking, one query for the hits' text, then `best_passages()` (`open_notebook/utils/keyword_passages.py`) keeps the chunks (same chunker as embedding) with the most distinct search words (ranked by BM25 since [ADR-022](ADR-022-excerpts-for-long-chat-context.md)). Rows have the shape Ask already reads from `vector_search`.
- The API's embedding-model checks for `/search/ask` and `/search/ask/simple` are removed, and the search page shows a note instead of blocking Ask.

With an embedding model set, nothing changes.

## Alternatives considered

- **Have the language model produce embeddings**: not possible; chat models don't expose vectors, and asking one to emit numbers wouldn't give a usable embedding space.
- **Send whole sources to the answer model**: works for one short source, but cost grows with the library and every search would repeat it.
- **Have the language model rerank keyword hits**: better recall on paraphrases, but one more model call per search on every question. Not adopted; the strategy model already writes several searches, which covers synonyms.

## Consequences

- Ask works on language-only setups, including Claude through a Claude plan.
- Keyword Ask misses passages that use different words from the search terms; troubleshooting docs say to rephrase with the source's words, or add an embedding model.
- Assigning an embedding model later switches Ask to vector search automatically. Sources added before that have no embeddings until they're rebuilt from the **Advanced** page.
