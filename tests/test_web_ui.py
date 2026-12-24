"""The API process serves the built web interface (api/web_ui.py)."""

import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

import run_api
from api.web_ui import APP_MARKER, WebUIMiddleware, handoff_link, handoff_page

FILES = {
    "index.html": "index",
    "404.html": "not found page",
    "login.html": "login page " + "x" * 2000,
    "notebooks.html": "notebook list",
    "notebooks.txt": "notebook list data",
    "notebooks/__next._tree.txt": "notebook list tree",
    "notebooks/_.html": "one notebook",
    "notebooks/_.txt": "one notebook data",
    "notebooks/_/__next._tree.txt": "one notebook tree",
    "sources/_.html": "one source",
    "settings/models.html": "models page",
    "_next/static/chunks/app.js": "script",
    "manifest.webmanifest": "{}",
}


@pytest.fixture
def client(tmp_path, monkeypatch):
    for name in ("API_URL", "NEXT_PUBLIC_API_URL", "OPEN_NOTEBOOK_DESKTOP_APP"):
        monkeypatch.delenv(name, raising=False)
    out = tmp_path / "out"
    for name, text in FILES.items():
        (out / name).parent.mkdir(parents=True, exist_ok=True)
        (out / name).write_text(text)
    (tmp_path / "secret.html").write_text("secret")
    return TestClient(_app(out), follow_redirects=False)


def _app(directory: Path) -> FastAPI:
    app = FastAPI()

    # Like the password check: everything that reaches the API needs a password.
    @app.middleware("http")
    async def refuse(request, call_next):
        return JSONResponse({"detail": "password"}, status_code=401)

    app.add_middleware(WebUIMiddleware, directory=directory)
    return app


@pytest.mark.parametrize(
    "path, text",
    [
        ("/login", FILES["login.html"]),
        ("/notebooks", "notebook list"),
        ("/notebooks.txt", "notebook list data"),
        ("/notebooks/__next._tree.txt", "notebook list tree"),
        ("/notebooks/notebook:abc", "one notebook"),
        ("/notebooks/notebook%3Aabc", "one notebook"),
        ("/notebooks/notebook%3Aabc.txt", "one notebook data"),
        ("/notebooks/notebook%3Aabc/__next._tree.txt", "one notebook tree"),
        ("/sources/source:abc", "one source"),
        ("/settings/models", "models page"),
    ],
)
def test_pages_need_no_password(client, path, text):
    response = client.get(path)
    assert (response.status_code, response.text) == (200, text)
    assert response.headers["cache-control"] == "no-cache"


@pytest.mark.parametrize(
    "method, path",
    [
        ("GET", "/api/notebooks"),
        ("GET", "/api"),
        ("GET", "/docs"),
        ("GET", "/openapi.json"),
        ("GET", "/health"),
        ("POST", "/notebooks"),
    ],
)
def test_the_api_keeps_its_paths_and_password(client, method, path):
    assert client.request(method, path).status_code == 401


def test_old_addresses_redirect(client):
    root = client.get("/")
    assert (root.status_code, root.headers["location"]) == (307, "/notebooks")
    keys = client.get("/settings/api-keys?a=1")
    assert (keys.status_code, keys.headers["location"]) == (308, "/settings/models?a=1")


def test_unknown_page_and_missing_script(client):
    page = client.get("/nope")
    assert (page.status_code, page.text) == (404, "not found page")
    assert client.get("/_next/static/chunks/old.js").status_code == 404


@pytest.mark.parametrize(
    "path",
    [
        "/..%2fsecret",
        "/%2e%2e/secret.html",
        "/..%5csecret",
        "/notebooks/x/..%2f..%2f..%2fsecret.html",
        "/a%00b",
    ],
)
def test_nothing_outside_the_build_is_served(client, path):
    response = client.get(path)
    assert response.status_code == 404
    assert "secret" not in response.text


def test_scripts_are_typed_and_cached_for_good(client):
    script = client.get("/_next/static/chunks/app.js")
    assert script.headers["content-type"].startswith("text/javascript")
    assert "immutable" in script.headers["cache-control"]
    manifest = client.get("/manifest.webmanifest")
    assert manifest.headers["content-type"] == "application/manifest+json"


def test_pages_are_compressed_and_revalidated(client):
    page = client.get("/login", headers={"accept-encoding": "gzip"})
    assert page.headers["content-encoding"] == "gzip"
    again = client.get("/login", headers={"if-none-match": page.headers["etag"]})
    assert again.status_code == 304


def test_config_says_same_address_unless_api_url_is_set(client, monkeypatch):
    # The Host header is the client's; it must never become the API address.
    evil = client.get("/config", headers={"host": "evil.example"})
    assert evil.json() == {"apiUrl": ""}
    monkeypatch.setenv("API_URL", "https://api.example.com")
    assert client.get("/config").json() == {"apiUrl": "https://api.example.com"}


def test_without_a_build_only_config_is_answered(tmp_path):
    client = TestClient(_app(tmp_path / "missing"))
    assert client.get("/config").status_code == 200
    assert client.get("/notebooks").status_code == 401


# --- desktop hand-off ---------------------------------------------------------

PAGE = "/notebooks/notebook%3Aabc"
LINK = f"open-notebook://{PAGE}"
BRAVE = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/141.0 Safari/537.36"


def link(headers=None, path=PAGE, enabled=True):
    base = {
        "host": "localhost:8502",
        "sec-fetch-dest": "document",
        "user-agent": BRAVE,
    }
    return handoff_link(enabled, {**base, **(headers or {})}, path)


VIA_WORKER = {
    "sec-fetch-dest": "empty",
    "sec-fetch-mode": "same-origin",
    "accept": "text/html,application/xhtml+xml",
}


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"host": "127.0.0.1:8502"},
        {"x-forwarded-host": "localhost:8502", "x-forwarded-for": "::ffff:127.0.0.1"},
        VIA_WORKER,
    ],
)
def test_browser_on_this_computer_is_sent_to_the_app(headers):
    assert link(headers) == LINK


@pytest.mark.parametrize(
    "headers",
    [
        {"user-agent": f"{BRAVE} {APP_MARKER}1"},
        {"host": "studio.tail1234.ts.net"},
        {"host": "localhost.evil.example"},
        {"x-forwarded-host": "studio.tail1234.ts.net"},
        {"x-forwarded-for": "100.101.102.103"},
        {"tailscale-user-login": "me@example.com"},
        {"sec-fetch-dest": "script"},
        {**VIA_WORKER, "rsc": "1"},
        {"sec-fetch-dest": "empty", "accept": "application/json"},
        {"sec-fetch-dest": "serviceworker", "accept": "*/*"},
    ],
)
def test_everything_else_gets_the_page_itself(headers):
    assert link(headers) is None


def test_handoff_is_off_by_default_and_stays_on_this_site():
    assert link(enabled=False) is None
    assert link(path="//evil.example/x") == "open-notebook:///notebooks"


def test_handoff_page_escapes_the_link():
    page = handoff_page('open-notebook:///a"<b>')
    assert 'href="open-notebook:///a&quot;&lt;b&gt;"' in page
    assert '"<b>' not in page


def test_handoff_replaces_the_page_when_enabled(client, monkeypatch):
    monkeypatch.setenv("OPEN_NOTEBOOK_DESKTOP_APP", "true")
    headers = {"host": "localhost:8502", "sec-fetch-dest": "document"}
    response = client.get(PAGE + "?q=1", headers=headers)
    assert f'href="{LINK}?q=1"' in response.text
    script = client.get("/_next/static/chunks/app.js", headers={"host": "localhost"})
    assert script.text == "script"


# --- two ports, one process ---------------------------------------------------


def _free_port() -> int:
    with socket.create_server(("127.0.0.1", 0)) as s:
        return s.getsockname()[1]


def test_listening_sockets_let_the_server_send_at_once():
    """Without a named TCP protocol the event loop leaves Nagle's algorithm on."""
    with run_api.listen("127.0.0.1", 0) as sock:
        assert sock.proto == socket.IPPROTO_TCP
        with pytest.raises(SystemExit, match="Cannot listen on"):
            run_api.listen("127.0.0.1", sock.getsockname()[1])


def test_run_api_listens_on_both_ports(tmp_path):
    """run_api.py with a stand-in for api.main, so no database is needed."""
    root = Path(__file__).parent.parent
    (tmp_path / "run_api.py").write_text((root / "run_api.py").read_text())
    (tmp_path / "api").mkdir()
    (tmp_path / "api" / "main.py").write_text(
        "async def app(scope, receive, send):\n"
        "    assert scope['type'] == 'http'\n"
        "    await send({'type': 'http.response.start', 'status': 200, 'headers': []})\n"
        "    await send({'type': 'http.response.body', 'body': b'ok'})\n"
    )
    ports = [_free_port(), _free_port()]
    env = {
        "API_PORT": str(ports[0]),
        "UI_PORT": str(ports[1]),
        "API_RELOAD": "false",
        "SYSTEMROOT": "C:\\Windows",
    }
    process = subprocess.Popen(
        [sys.executable, "run_api.py"], cwd=tmp_path, env=env, stderr=subprocess.DEVNULL
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        for port in ports:
            for attempt in range(100):
                try:
                    with opener.open(f"http://127.0.0.1:{port}/", timeout=5) as r:
                        assert r.read() == b"ok"
                    break
                except OSError:
                    assert process.poll() is None and attempt < 99
                    time.sleep(0.1)
    finally:
        process.terminate()
        process.wait(10)
