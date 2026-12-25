"""The Linux window talks to the app over a socket file, not a port (ADR-023).

GTK and WebKit are stand-ins here: they belong to the system's Python.
"""

import sys
import threading
import time
from http.server import BaseHTTPRequestHandler
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path
from socketserver import ThreadingUnixStreamServer
from unittest.mock import MagicMock

import pytest

import run_api

WINDOW = Path(__file__).parent.parent / "release" / "linux" / "notebook-plus-window"


@pytest.fixture
def window(monkeypatch, tmp_path):
    gi = MagicMock()
    gi.repository.Gtk.ApplicationWindow = gi.repository.Gtk.Application = object
    gi.repository.GLib.Error = type("GLibError", (Exception,), {})
    for name, module in (("gi", gi), ("gi.repository", gi.repository)):
        monkeypatch.setitem(sys.modules, name, module)
    monkeypatch.setenv("EMBER_OPEN_NOTEBOOK_DIR", str(tmp_path))
    # Menu entries made by 1.2.0 and earlier still set this.
    monkeypatch.setenv("EMBER_OPEN_NOTEBOOK_URL", "http://127.0.0.1:8502")
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    loader = SourceFileLoader("notebook_plus_window", str(WINDOW))
    spec = spec_from_loader(loader.name, loader)
    assert spec
    module = module_from_spec(spec)
    loader.exec_module(module)
    return module


@pytest.fixture
def app(window, tmp_path):
    """A small app on a real socket, made the way run_api.py makes it."""
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def answer(self):
            if self.path == "/too-large":  # refused without reading it
                self.send_response(413)
                self.send_header("Content-Length", "0")
                self.end_headers()
                self.close_connection = True
                return
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            if self.headers.get("Transfer-Encoding") == "chunked":
                while size := int(self.rfile.readline(), 16):
                    body += self.rfile.read(size)
                    self.rfile.readline()
            seen.append((self.command, self.path, dict(self.headers), body))
            if self.path == "/old":
                self.send_response(308)
                self.send_header("Location", "/new?a=1")
                self.end_headers()
                return
            self.send_response(200)
            if self.path.startswith("/_next/static/"):
                self.send_header("Cache-Control", "immutable")
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"ok")

        do_GET = do_POST = answer

        def log_message(self, *_):
            pass

    path = tmp_path / "app.sock"
    listening = run_api.listen_unix(str(path))
    assert path.stat().st_mode & 0o777 == 0o600
    server = ThreadingUnixStreamServer(str(path), Handler, bind_and_activate=False)
    server.socket.close()
    server.socket = listening
    threading.Thread(target=server.serve_forever, daemon=True).start()
    window.SOCKET_FILE.parent.mkdir(parents=True)
    window.SOCKET_FILE.write_text(str(path))
    yield seen
    server.shutdown()
    server.server_close()


def ask(window, path, body=None, method="GET", length=None):
    """Send a page's request through the window; returns what it answered with."""
    answered = threading.Event()
    result: dict = {}
    request = MagicMock()
    request.get_uri.return_value = window.URL + path
    request.get_http_method.return_value = method
    request.get_http_headers.return_value.foreach = lambda add: [
        add("Authorization", "Bearer x"),
        add("Origin", window.URL),
        length and add("X-Body-Length", str(length)),
    ]
    pieces = [*(body or []), b""]
    stream = MagicMock()
    stream.read_bytes = lambda *_: MagicMock(get_data=lambda: pieces.pop(0))
    request.get_http_body.return_value = stream if body else None

    def idle_add(function, *args):
        function(*args)
        answered.set()

    window.GLib.idle_add = idle_add
    request.finish_error = lambda error: result.update(error=error)
    request.finish = lambda *_: result.update(
        page=window.GLib.Bytes.new.call_args.args[0]
    )
    window.Gio.UnixInputStream.new = lambda pipe, _: result.update(pipe=pipe)
    unreachable = MagicMock()
    window.answer_page_request(request, unreachable)
    assert answered.wait(10)
    if "pipe" in result:
        with open(result.pop("pipe"), "rb") as pipe:
            result["body"] = pipe.read()
    result["unreachable"] = unreachable.called
    return result


def test_the_window_finds_the_app_only_while_it_answers(window, app):
    assert window.is_running()
    window.SOCKET_FILE.write_text(str(window.SOCKET_FILE.parent / "gone.sock"))
    assert not window.is_running()
    window.SOCKET_FILE.unlink()
    assert not window.is_running()


def test_page_requests_reach_the_app(window, app):
    assert ask(window, "/api/notebooks?a=b#c") == {"body": b"ok", "unreachable": False}
    [(method, path, headers, _)] = app
    assert (method, path) == ("GET", "/api/notebooks?a=b")
    assert headers["Authorization"] == "Bearer x"
    assert "Origin" not in headers


@pytest.mark.parametrize(
    "path, caching",
    [
        ("/api/notebooks", ["no-cache"]),
        ("/_next/static/app.js", ["immutable"]),
    ],
)
def test_lists_are_never_answered_from_an_old_copy(window, app, path, caching):
    ask(window, path)
    headers = window.Soup.MessageHeaders.new.return_value.append.call_args_list
    assert [
        call.args[1] for call in headers if call.args[0] == "Cache-Control"
    ] == caching


def test_an_upload_arrives_whole(window, app):
    ask(window, "/api/sources", body=[b"first ", b"second"], method="POST")
    assert app[0][0] == "POST"
    assert app[0][3] == b"first second"


def test_the_app_is_told_how_large_an_upload_is(window, app):
    ask(window, "/api/sources", body=[b"first ", b"second"], method="POST", length=12)
    _, _, headers, body = app[0]
    assert body == b"first second"
    assert headers["Content-Length"] == "12"
    assert "Transfer-Encoding" not in headers


def test_an_upload_refused_halfway_still_gets_its_answer(window, app):
    ask(window, "/too-large", body=[b"x" * 1_000_000] * 20, method="POST")
    answer = window.WebKit2.URISchemeResponse.new.return_value
    assert answer.set_status.call_args.args[0] == 413


def test_closing_the_window_while_it_starts_stops_the_start(
    window, monkeypatch, tmp_path
):
    program = tmp_path / "notebook-plus"
    program.write_text(
        f'#!/bin/sh\necho $1 >> "{tmp_path}/calls"\n'
        "if [ $1 = start ]; then sleep 30; fi\n"
    )
    program.chmod(0o755)
    monkeypatch.setattr(window, "RUN", str(program))
    app = window.NotebookApp.__new__(window.NotebookApp)
    app.started_here, app.starting, app.starter = False, True, None
    app.window, app.quit = MagicMock(), MagicMock()
    starting = threading.Thread(target=app._start)
    starting.start()
    calls = tmp_path / "calls"
    end = time.monotonic() + 10
    while not calls.exists() and time.monotonic() < end:
        time.sleep(0.02)
    app.stop_and_quit()
    starting.join(5)
    assert not starting.is_alive()
    assert calls.read_text().split() == ["start", "stop"]
    assert app.quit.called


def test_a_redirect_is_followed_by_the_page(window, app):
    assert b'location.replace("/new?a=1")' in ask(window, "/old")["page"]


def test_a_request_without_the_app_fails_and_says_so(window):
    result = ask(window, "/api/notebooks")
    assert "error" in result
    assert result["unreachable"]


@pytest.mark.parametrize(
    "link, ours",
    [
        ("notebook-plus://app/sources", "notebook-plus://app/sources"),
        ("http://localhost:8502/sources?a=1", "notebook-plus://app/sources?a=1"),
        ("http://127.0.0.1:8502/x", "notebook-plus://app/x"),
        ("http://localhost:3000/x", None),
        ("https://example.com:8502/x", None),
        ("notebook-plus://application/x", None),
    ],
)
def test_links_to_the_app_stay_in_the_window(window, link, ours):
    assert window.as_ours(link) == ours


def test_hand_over_links_open_the_same_page(window):
    assert window.page_for("open-notebook:///notebooks/x?a=1") == (
        "notebook-plus://app/notebooks/x?a=1"
    )
    assert window.page_for("https://example.com") == "notebook-plus://app/notebooks"
