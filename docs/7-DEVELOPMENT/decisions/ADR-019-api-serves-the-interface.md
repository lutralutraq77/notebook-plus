# ADR-019: The API serves the built interface; no Node.js at run time

- **Status**: Accepted
- **Date**: 2026-12-24
- **Related**: [ADR-003](ADR-003-streamlit-to-nextjs.md), [ADR-014](ADR-014-same-host-cors-without-password.md), `api/web_ui.py`

## Context

Every page is a client component that talks to the API, but a Next.js server ran in production to send the pages and forward `/api/*`. In the download bundle that was 156 of 267 MB on disk and over 100 MB of memory. The forwarding address was also fixed at build time, so notebook chat broke when the API ran on another port.

## Decision

`next build` exports the interface as plain files (`output: "export"`), and an ASGI middleware in the API process serves them. `run_api.py` listens on the interface's port (8502) as well as the API's (5055). The browser calls the API at the address the page came from; `API_URL` stays for an API with its own public address. Next.js still runs in development.

## Alternatives considered

- **Keep the Next.js server**: no work, but a runtime only used for static pages and forwarding.
- **A small Rust or Go file server**: one more process and one more binary per platform, still forwarding every request to Python.
- **Query-string addresses (`/notebooks?id=…`)** instead of one page file for every id: simpler to serve, but breaks bookmarks and links.

## Consequences

- The bundle and the Docker image carry no Node.js, and the browser has one origin, so CORS and proxy setup mostly disappear.
- No server features of Next.js in production: route handlers, `proxy.ts`, rewrites, server actions, server-side `useParams` values. Server-side needs go in `api/web_ui.py`.
- Pages with an id in the address are built once for a placeholder. They read the id with `useRouteId()` and need a `layout.tsx` with `generateStaticParams` and `RemountOnNavigate`, or state leaks from one id to the next; new ones must be added to `_ID_PAGE` in `api/web_ui.py`.
- Slide export with Marp needed a Node.js of its own, until [ADR-021](ADR-021-slide-export-without-marp-cli.md) removed Marp CLI.
