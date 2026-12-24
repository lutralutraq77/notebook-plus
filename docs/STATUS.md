# Status: large documents without an embedding model

Updated: 2026-12-24

## Pieces: 2 of 3 done

Finished when: a book-length source can be chatted with, asked about, summarized and turned into a quiz, with no embedding model set.

1. Chats read the matching passages when the text is too long to send whole: done
2. Ask picks better passages by word search: done
3. Study outputs, transformations and podcasts read long documents in parts: in progress (left: review and merge)

## Decisions

- Pieces 1 and 2 first (chosen 2026-12-24). They don't touch the database.
- Piece 3 needs no background job after all: notes on the parts are kept, so trying again continues where it stopped ([ADR-023](7-DEVELOPMENT/decisions/ADR-023-notes-on-parts-of-long-documents.md)).
- How it works and what else was considered: [ADR-022](7-DEVELOPMENT/decisions/ADR-022-excerpts-for-long-chat-context.md).
