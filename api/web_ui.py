"""Serves the built web interface (frontend/out) from the API process.

`npm run build` writes the interface as plain files, so no Node.js server runs
next to the API. Everything outside the API's own paths is a page or an asset;
pages call the API on the same address they were loaded from.

Without a build (development, or an API-only setup) requests pass through to
the API unchanged, except /config.
"""

import html
import json
import mimetypes
import os
import re
from pathlib import Path
from typing import Mapping, Optional

from starlette.datastructures import Headers
from starlette.middleware.gzip import GZipMiddleware
from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.staticfiles import StaticFiles
from starlette.types import ASGIApp, Receive, Scope, Send

UI_DIR = Path(__file__).resolve().parent.parent / "frontend" / "out"

# Python reads these from the Windows registry, where they are often wrong; a
# browser refuses to run a script sent as text/plain.
for _type, _suffix in (
    ("text/javascript", ".js"),
    ("text/css", ".css"),
    ("image/svg+xml", ".svg"),
    ("font/woff2", ".woff2"),
    ("application/manifest+json", ".webmanifest"),
):
    mimetypes.add_type(_type, _suffix)

_API_PATH = re.compile(r"^/(?:api|docs|redoc|health|openapi\.json)(?:/|$)")

# Pages with an id in the address are built once, under the id "_"; the browser
# reads the real id from the address (frontend/src/lib/hooks/use-route-id.ts).
# Next.js fetches <page>.txt and <page>/__next.*.txt when moving between pages.
_ID_PAGE = re.compile(r"^/(notebooks|sources)/(?!__next)([^/]+?)(\.txt|/.+)?/?$")

_REDIRECTS = {
    "/": ("/notebooks", 307),
    # The credentials page's old address, kept for bookmarks.
    "/settings/api-keys": ("/settings/models", 308),
}


class WebUIMiddleware:
    """Answers page and asset requests; hands everything else to the API."""

    def __init__(self, app: ASGIApp, directory: Path = UI_DIR) -> None:
        self.app = app
        self.directory = directory
        self.files = StaticFiles(directory=directory, check_dir=False)
        # Pages and scripts only: API responses, streams included, never pass here.
        self.compressed_ui = GZipMiddleware(self._serve, compresslevel=6)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] != "http"
            or scope["method"] not in ("GET", "HEAD")
            or _API_PATH.match(scope["path"])
        ):
            await self.app(scope, receive, send)
        elif scope["path"] == "/config":
            await JSONResponse(
                {"apiUrl": public_api_url()}, headers={"Cache-Control": "no-store"}
            )(scope, receive, send)
        elif not (self.directory / "index.html").is_file():
            await self.app(scope, receive, send)
        else:
            await self.compressed_ui(scope, receive, send)

    async def _serve(self, scope: Scope, receive: Receive, send: Send) -> None:
        await self._response(scope)(scope, receive, send)

    def _response(self, scope: Scope) -> Response:
        path = scope["path"]
        query = scope.get("query_string", b"").decode("latin-1")
        query = f"?{query}" if query else ""

        raw_path = scope.get("raw_path") or path.encode()
        page = raw_path.decode("latin-1").split("?", 1)[0]
        link = handoff_link(
            os.environ.get("OPEN_NOTEBOOK_DESKTOP_APP", "").strip().lower() == "true",
            Headers(scope=scope),
            ("/notebooks" if page == "/" else page) + query,
        )
        if link:
            return HTMLResponse(
                handoff_page(link), headers={"Cache-Control": "no-store"}
            )

        if path in _REDIRECTS:
            target, status = _REDIRECTS[path]
            return RedirectResponse(target + query, status)

        immutable = path.startswith("/_next/static/")
        for name in _candidates(path):
            # lookup_path never leaves the directory, whatever the path holds.
            full_path, stat = self.files.lookup_path(name)
            if stat and os.path.isfile(full_path):
                response = self.files.file_response(full_path, stat, scope)
                response.headers["Cache-Control"] = (
                    "public, max-age=31536000, immutable" if immutable else "no-cache"
                )
                return response
        if immutable:
            return Response(status_code=404)
        return HTMLResponse(
            (self.directory / "404.html").read_text(encoding="utf-8"),
            status_code=404,
            headers={"Cache-Control": "no-cache"},
        )


def _candidates(path: str) -> list[str]:
    if "\0" in path:
        return []
    match = _ID_PAGE.match(path)
    if match:
        page, _, rest = match.groups()
        return [f"{page}/_{rest or '.html'}"]
    name = path.strip("/")
    return [name, f"{name}.html"]


def public_api_url() -> str:
    """API_URL when set (the API has another public address); else "", which
    means the address the page was loaded from."""
    return (
        os.environ.get("API_URL") or os.environ.get("NEXT_PUBLIC_API_URL") or ""
    ).strip()


# --- Desktop app hand-off (opt-in) ------------------------------------------
#
# With OPEN_NOTEBOOK_DESKTOP_APP=true, opening the interface in a browser on
# the computer it runs on shows a short page that opens the same page in the
# desktop app (an open-notebook: link its launcher handles). The desktop window
# identifies itself with APP_MARKER in its user agent. Visits from other
# devices (a phone through Tailscale or a reverse proxy) are untouched.

APP_MARKER = "EmberOpenNotebook/"
SCHEME = "open-notebook"

_LOOPBACK_HOST = re.compile(
    r"(?:localhost|127(?:\.\d{1,3}){3}|\[::1\])(?::\d+)?", re.IGNORECASE
)
_LOOPBACK_ADDRESS = re.compile(
    r"(?:127(?:\.\d{1,3}){3}|::1|::ffff:127(?:\.\d{1,3}){3})", re.IGNORECASE
)


def _is_page_load(headers: Mapping[str, str]) -> bool:
    """A page load, not a script, data request or Next.js navigation data.

    A page load re-sent by the installed service worker (public/sw.js) loses
    `Sec-Fetch-Dest: document`, so an HTML Accept header counts too.
    """
    dest = headers.get("sec-fetch-dest")
    if dest == "document" or headers.get("sec-fetch-mode") == "navigate":
        return True
    if dest and dest != "empty":  # script, style, image, serviceworker…
        return False
    if any(
        headers.get(name)
        for name in ("rsc", "next-router-prefetch", "next-router-state-tree")
    ):
        return False
    return "text/html" in (headers.get("accept") or "")


def handoff_link(enabled: bool, headers: Mapping[str, str], path: str) -> Optional[str]:
    """The open-notebook: link to hand the request to, or None to serve the page."""
    if not enabled or not _is_page_load(headers):
        return None
    if APP_MARKER in (headers.get("user-agent") or ""):
        return None
    host = headers.get("host") or ""
    if not _LOOPBACK_HOST.fullmatch(host):
        return None
    # Proxied visits (Tailscale serve, a reverse proxy) come from another device.
    forwarded_host = headers.get("x-forwarded-host")
    if forwarded_host and forwarded_host.lower() != host.lower():
        return None
    forwarded_for = (headers.get("x-forwarded-for") or "").split(",")[0].strip()
    if forwarded_for and not _LOOPBACK_ADDRESS.fullmatch(forwarded_for):
        return None
    if headers.get("forwarded") or headers.get("tailscale-user-login"):
        return None
    safe = path.startswith("/") and not path.startswith("//")
    return f"{SCHEME}://{path if safe else '/notebooks'}"


def handoff_page(link: str) -> str:
    """The small page a browser shows; it opens the desktop app at once."""
    script_link = json.dumps(link).replace("<", "\\u003c")
    return _HANDOFF_PAGE.replace("@HREF@", html.escape(link)).replace(
        "@LINK@", script_link
    )


_HANDOFF_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Notebook+</title>
<style>
  :root { color-scheme: light dark; --bg: #f4f4f0; --fg: #23252a; --muted: #6b6d72; --fern: #2f6b4f; }
  @media (prefers-color-scheme: dark) { :root { --bg: #17181b; --fg: #ececea; --muted: #a0a2a6; --fern: #5fa883; } }
  body { margin: 0; min-height: 100vh; display: grid; place-items: center; background: var(--bg); color: var(--fg);
         font: 15px/1.5 system-ui, "Adwaita Sans", Cantarell, sans-serif; }
  main { max-width: 26rem; padding: 24px; text-align: center; }
  .mark { display: inline-flex; gap: 3px; margin-bottom: 18px; }
  .mark span { width: 10px; height: 10px; border-radius: 3px; }
  h1 { font-size: 20px; margin: 0 0 8px; }
  p { color: var(--muted); margin: 0 0 22px; }
  a { display: inline-block; padding: 8px 16px; border-radius: 6px; background: var(--fern); color: #fff;
      text-decoration: none; font-weight: 600; }
</style>
</head>
<body>
<main>
  <div class="mark" aria-hidden="true"><span style="background:#2f6b4f"></span><span style="background:#b8892c"></span><span style="background:#2b7a78"></span></div>
  <h1>Notebook+ opens in its own window</h1>
  <p>This page is now open in the Notebook+ app. You can close this tab.</p>
  <a href="@HREF@">Open in the app</a>
</main>
<script>location.href = @LINK@;</script>
</body>
</html>
"""
