# ADR-016: Chunk size follows the embedding model

- **Status**: Accepted
- **Date**: 2026-12

## Context

Sources are split into chunks of `OPEN_NOTEBOOK_CHUNK_SIZE` tokens (default 400, counted with o200k), and each chunk gets one vector. Cloud embedding models read thousands of tokens, so 400 always fit.

The Local (built-in) provider (`open_notebook/ai/local_embedding.py`) runs small ONNX models on the CPU. These read a fixed number of WordPiece tokens and silently ignore the rest: 256 for all-MiniLM-L6-v2 (the default), 512 for the bge models, 128 for the multilingual MiniLM. Measured on real chunks of the docs, MiniLM ignored 23% of plain-text and 13% of Markdown content at the default size. Text that is never embedded can't be found by search.

A fixed smaller `OPEN_NOTEBOOK_CHUNK_SIZE` would fix one model but shrink chunks for every other model, and a user switching models would have to remember to change it.

## Decision

**Embedding code chunks with `embedding_chunk_size()`** (`open_notebook/utils/embedding.py`): `CHUNK_SIZE`, or less when the default embedding model declares a smaller budget through a `max_chunk_tokens()` method. `chunk_text()` takes an optional `chunk_size`, and overlap scales with it.

- Source embedding (`commands/embedding_commands.py`) and single-text embedding (`generate_embedding()`, used for notes and insights) use it.
- Local models declare `(max_tokens − 2) / 1.35`: two tokens go to `[CLS]` and `[SEP]`, and WordPiece counts ran up to 1.35× o200k for 99% of chunks (prose and Markdown). That gives 188 tokens for MiniLM, 377 for bge, 93 for the multilingual model.
- Models without `max_chunk_tokens()` (all cloud and server providers) keep `CHUNK_SIZE`, so nothing changes for them.
- Keyword passages for Ask without embeddings ([ADR-015](ADR-015-ask-keyword-search-without-embeddings.md)) keep `CHUNK_SIZE`.

Rebuilding embeddings re-chunks every source, so switching models stays one flow: choose the new default embedding model, then rebuild.

## Alternatives considered

- **Count chunks with each model's own tokenizer**: exact, but ties the chunker to every embedding model's tokenizer and to its load time. The ratio leaves at most a few tokens unread on rare Markdown-heavy chunks.
- **Set `OPEN_NOTEBOOK_CHUNK_SIZE=200` for local models**: simple, but wrong after switching to a 512-token model and easy to forget.
- **Let the model truncate**: what happened before; silent loss of up to a quarter of the text.

## Consequences

- Local models with short limits produce about twice as many chunks; Ask then retrieves shorter passages per hit.
- If the default embedding model changes while a source is being embedded, that source can end up chunked for one model and embedded by the other. A rebuild after switching corrects it.
