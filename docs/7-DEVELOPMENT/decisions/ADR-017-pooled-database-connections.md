# ADR-017: Pooled database connections

- **Status**: Accepted
- **Date**: 2026-12

## Context

`db_connection()` (`open_notebook/database/repository.py`) opened a new SurrealDB WebSocket connection for every `repo_*` call, signed in, selected the namespace and database, ran one query and closed. Measured locally: **40 ms per query**, nearly all of it the sign-in (SurrealDB checks the password with a deliberately slow hash). The same query on an open connection takes **0.6 ms**.

API requests run several queries, so the cost added up: 45 ms for `/api/models`, about 90 ms for a notebook, its sources, notes or chat history, 265 ms for one source. Opening a notebook makes a dozen requests, and the embedding and processing jobs make many more.

## Decision

**Keep signed-in connections in a small pool per event loop**, and lend one to each `db_connection()` block for its duration.

- Pools are keyed by the running event loop (a `WeakKeyDictionary`), because a connection belongs to the loop that opened it: the API's loop and the embedded worker's loop (its own thread) each get their own.
- At most `POOL_IDLE_MAX` (8) idle connections are kept; extra ones are closed when returned.
- A connection is not reused when its block raised (it may be mid-transaction or broken), when the server closed it (the client's reader task has ended), or after `POOL_MAX_AGE_SECONDS` (300 s), so sessions are renewed regularly.
- The API closes its idle connections on shutdown (`close_idle_connections()`).
- The function's contract is unchanged: callers still write `async with db_connection() as db`, and tests that replace `db_connection` keep working.

The SurrealDB client matches replies to requests by id, so sharing one connection between tasks would also work. Lending each block its own connection keeps the old isolation and is simpler to reason about.

Measured after the change (same machine and data): `/api/models` 3 ms, a notebook 4 ms, its chat history 5 ms, sources and notes 5–7 ms. One source went from 265 to 51 ms. The rest of that is surreal-commands' job-status lookup, which opens its own connection; the source endpoints now make that lookup once instead of twice.

## Alternatives considered

- **One shared connection per loop**: fewer connections, but a broken connection fails every concurrent request at once, and a long query delays the others.
- **Keep one connection per call and cache only the sign-in token**: still a WebSocket handshake per query, and token expiry to manage.
- **Leave it**: every page and job keeps paying 40 ms per query.

## Consequences

- Up to 8 idle connections per event loop stay open to SurrealDB.
- A connection dropped while idle is noticed on the next borrow and replaced. A connection dropped during a query still fails that query, as before.
- surreal-commands (job status, the worker's own bookkeeping) still opens its own connections; that library is not changed here.
