"""The whole app on a socket file, with its database inside it (ADR-022)."""

import http.client
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).parent.parent
PASSWORD = "test-password"


def ask(path: Path, page: str, password: str = "") -> int:
    connection = http.client.HTTPConnection("localhost", timeout=10)
    connection.sock = socket.socket(socket.AF_UNIX)
    connection.sock.connect(str(path))
    headers = {"Authorization": f"Bearer {password}"} if password else {}
    connection.request("GET", page, headers=headers)
    return connection.getresponse().status


def test_the_app_starts_answers_on_its_socket_and_stops(tmp_path):
    path = tmp_path / "app.sock"
    env = {
        **os.environ,
        "API_SOCKET": str(path),
        "SURREAL_URL": f"surrealkv://{tmp_path / 'notes.kv'}",
        "SURREAL_NAMESPACE": "test",
        "SURREAL_DATABASE": "test",
        "OPEN_NOTEBOOK_PASSWORD": PASSWORD,
        "OPEN_NOTEBOOK_ENCRYPTION_KEY": "test-key",
        "OPEN_NOTEBOOK_EMBEDDED_WORKER": "true",
        "OPEN_NOTEBOOK_UPDATE_CHECK": "false",
        "DATA_FOLDER": str(tmp_path / "data"),
    }
    env.pop("UI_PORT", None)
    with open(tmp_path / "log", "w+") as log:
        app = subprocess.Popen(
            [sys.executable, str(ROOT / "run_api.py")],
            cwd=ROOT,
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            end = time.monotonic() + 60
            while time.monotonic() < end and app.poll() is None:
                try:
                    if ask(path, "/health") == 200:
                        break
                except OSError:
                    time.sleep(0.1)
            assert ask(path, "/api/notebooks") == 401
            assert ask(path, "/api/notebooks", PASSWORD) == 200
            app.send_signal(signal.SIGTERM)
            app.wait(20)
        finally:
            app.kill()
            app.wait()
            log.seek(0)
            print(log.read()[-3000:])  # shown if the test fails
    assert app.returncode in (0, -signal.SIGTERM)
