# ADR-023: The Linux bundle runs without network ports

- **Status**: Accepted
- **Date**: 2026-12-24
- **Related**: [ADR-001](ADR-001-surrealdb.md), [ADR-004](ADR-004-background-workers.md), [ADR-017](ADR-017-pooled-database-connections.md), [ADR-019](ADR-019-api-serves-the-interface.md), `open_notebook/database/embedded.py`, `release/launcher.py`

## Context

The Linux bundle is a desktop app with its own window, yet it listened on three local ports: 8502 (interface), 5055 (API) and 8000 (SurrealDB). Ports clash with other programs, and every program and user on the computer can reach them.

## Decision

- **Window to app**: `run_api.py` listens on a Unix socket only its user can open. The window loads `notebook-plus://app`, a WebKitGTK custom scheme, and passes each request on over the socket.
- **App to database**: SurrealDB runs inside the API process, through the engine in the `surrealdb` package we already ship (`SURREAL_URL=surrealkv://…`).
- **Phones and browsers**: `./notebook-plus browser on` also opens port 8502 on 127.0.0.1. Off by default.
- Windows (no window of its own), Docker and source installs keep their ports and the database server.

## Alternatives considered

- **SurrealDB server on a Unix socket**: it only binds to IP addresses.
- **The engine in `surrealdb` 3**: it is SurrealDB 4, which rejects our schema.
- **Building our own engine module with RocksDB**: no conversion of existing data, but a Rust build for each platform.

## Consequences

- The engine reads SurrealKV, not RocksDB. The first start converts existing notebooks through `surreal export`, compares the number of records in each table and leaves the old folder alone. **Opening a RocksDB folder with the engine shows an empty database and no error**, so the two never share a folder name. `notebook-plus.converted` records which old folder was converted, so that another one copied in later is noticed.
- The engine is SurrealDB 2.3 (the server is 2.7), and updating the `surrealdb` package can change the storage format. Check that existing folders still open before raising it.
- The engine never frees overwritten data. A folder above 300 MB that tripled since the last time is rewritten at start-up.
- **It can lose a write without an error** when two requests change the same record at once (seen in half of the rounds with five writers; never with the server). So `embedded.py` sends one request at a time, from one thread. The price: a slow search, over a second in a library of thousands of passages, holds up other requests until it is done.
- It lets a second process open the same folder, which would damage it; a lock file prevents that. So no separate worker: background jobs need `OPEN_NOTEBOOK_EMBEDDED_WORKER`.
- Live queries report nothing in-process, so the worker is told about new jobs directly.
- surreal-commands opens its own connections; `share_with_job_queue()` replaces them. Check it when updating that package.
- WebKitGTK crashes when asked for a request body that holds a file. The window turns such bodies into bytes in the page first, so an upload is held in memory.
- In the window, page addresses are not `http`. Code that needs an absolute `http` address, a service worker for example, doesn't work there; use relative addresses.
- WebKit keeps answers from an address that isn't `http` until the app closes, unless they say otherwise. So the window adds `Cache-Control: no-cache` to every answer without a `Cache-Control` of its own.
