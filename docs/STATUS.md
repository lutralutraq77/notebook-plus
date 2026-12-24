# Status: large documents without an embedding model

Updated: 2026-12-24

## Pieces: 0 of 3 done

Finished when: a book-length source can be chatted with, asked about, summarized and turned into a quiz, with no embedding model set.

1. Chats read the matching passages when the text is too long to send whole: in progress (left: review and merge)
2. Ask picks better passages by word search: in progress (left: review and merge)
3. Study outputs, transformations and podcasts read long documents in parts: not started. It needs a background job, so it waits for the work on running without network ports.

## Decisions

- Pieces 1 and 2 first (chosen 2026-12-24). They don't touch the database.
- How it works and what else was considered: [ADR-022](7-DEVELOPMENT/decisions/ADR-022-excerpts-for-long-chat-context.md).
