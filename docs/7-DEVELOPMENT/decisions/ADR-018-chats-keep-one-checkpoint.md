# ADR-018: Chats keep only their latest checkpoint

- **Status**: Accepted
- **Date**: 2026-12

## Context

Notebook and source chats store their state in `data/sqlite-db/checkpoints.sqlite` through LangGraph's `SqliteSaver`. LangGraph writes a full checkpoint at every step, about three per message plus its pending writes, and each one holds the whole state, including the notebook context sent with that message. Nothing in the app reads any but the latest one. A 20-message chat over 400 KB of context took 39 MB. Deleting a chat session left all of it on disk.

## Decision

**Keep the latest checkpoint of each thread and delete the rest.**

- `invoke_chat_turn()` prunes the thread after every turn, also a failed one, once the unanswered question is removed.
- Deleting a chat session deletes its thread from the file.
- The API prunes every thread at startup and runs `VACUUM` when that frees 5 MB or more, so files from earlier versions shrink once.

All three are best-effort: an error is logged and the chat goes on.

## Alternatives considered

- **`durability="exit"`** (LangGraph writes one checkpoint per run): still one full copy per message, and a crash during a turn loses the question.
- **Leave the context out of the state**: smaller copies, but still one set per step, and the graph's nodes read it from there.
- **A periodic cleanup job**: more moving parts, and the file still grows in between.

## Consequences

- The file's size follows the number of chats, not the number of messages sent.
- LangGraph's history features (`get_state_history`, resuming from or branching off an earlier checkpoint) can't be used on these graphs.
- Conversations of sessions deleted before this change stay in the file, one checkpoint each.
- `prune_thread()` assumes ordinary channels; a LangGraph `DeltaChannel` needs its older checkpoints.
