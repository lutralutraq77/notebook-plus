"""Start an unpacked Notebook+ bundle, check it answers, stop it.

    python release/smoke_test.py dist/notebook-plus-1.0.0-linux-x64

Uses the bundle's own start file, so the first start installs Python and the
packages exactly as it does for users. Ports follow NOTEBOOK_PLUS_*_PORT.

On Linux the same checks run over the app's socket file, since it opens no
port, and the browser port is checked before, during and after `browser on`.
"""

from __future__ import annotations

import http.client
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

bundle = Path(sys.argv[1]).resolve()
windows = os.name == "nt"
stub = (
    ["cmd", "/c", str(bundle / "Notebook+.cmd")]
    if windows
    else [str(bundle / "notebook-plus")]
)
ui = int(os.environ.get("NOTEBOOK_PLUS_UI_PORT", 8502))
api = int(os.environ.get("NOTEBOOK_PLUS_API_PORT", 5055))
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class SocketConnection(http.client.HTTPConnection):
    def connect(self) -> None:
        path = (bundle / "app" / "data" / "run" / "socket").read_text(encoding="utf-8")
        self.sock = socket.socket(getattr(socket, "AF_UNIX"))
        self.sock.settimeout(self.timeout)
        self.sock.connect(path)


def get_from_socket(path: str, token: str | None = None) -> tuple[int, str]:
    connection = SocketConnection("localhost", timeout=30)
    connection.request(
        "GET", path, headers={"Authorization": f"Bearer {token}"} if token else {}
    )
    response = connection.getresponse()
    return response.status, response.read().decode("utf-8", "replace")


def port_open(number: int) -> bool:
    with socket.socket() as probe:
        probe.settimeout(2)
        return probe.connect_ex(("127.0.0.1", number)) == 0


def ask(path: str, token: str | None = None, from_ui: bool = False) -> tuple[int, str]:
    if windows:
        return get(f"http://127.0.0.1:{ui if from_ui else api}{path}", token)
    return get_from_socket(path, token)


def get(url: str, token: str | None = None) -> tuple[int, str]:
    request = urllib.request.Request(
        url, headers={"Authorization": f"Bearer {token}"} if token else {}
    )
    try:
        with opener.open(request, timeout=30) as response:
            return response.status, response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def logs() -> None:
    for log in sorted((bundle / "app" / "data" / "logs").glob("*.log")):
        print(f"----- {log.name} (last 40 lines)")
        print("\n".join(log.read_text(errors="replace").splitlines()[-40:]))


started = time.monotonic()
result = subprocess.run(stub + ["start"], timeout=1800, stdin=subprocess.DEVNULL)
print(f"start exited {result.returncode} after {time.monotonic() - started:.0f} s")
failures = []
try:
    if result.returncode != 0:
        failures.append("start failed")
    password = (
        subprocess.run(
            stub + ["password"],
            capture_output=True,
            text=True,
            timeout=600,
            stdin=subprocess.DEVNULL,
        )
        .stdout.strip()
        .splitlines()[-1]
    )
    checks = {
        "api health": ask("/health"),
        "login page": ask("/login", from_ui=True),
        "auth required": ask("/api/notebooks"),
        "signed-in api": ask("/api/notebooks", password),
        "providers": ask("/api/providers", password),
    }
    for name, (code, body) in checks.items():
        print(f"{name}: {code}")
    if checks["api health"][0] != 200:
        failures.append("API health")
    if checks["login page"][0] != 200 or "Notebook+" not in checks["login page"][1]:
        failures.append("web UI")
    if checks["auth required"][0] != 401:
        failures.append("API answered without the password")
    if checks["signed-in api"][0] != 200:
        failures.append("API with password")
    names: set = set()
    if checks["providers"][0] == 200:
        data = json.loads(checks["providers"][1])
        items = data.get("providers", []) if isinstance(data, dict) else data
        names = {p.get("name") for p in items}
    if not {"claude_code", "codex"} <= names:
        failures.append("subscription providers missing")
    if not windows:
        database_port = int(os.environ.get("NOTEBOOK_PLUS_DB_PORT", 8000))
        if any(port_open(number) for number in (ui, api, database_port)):
            failures.append("a network port is open")
        for choice, expected in (("on", True), ("off", False)):
            subprocess.run(
                stub + ["browser", choice], timeout=600, stdin=subprocess.DEVNULL
            )
            print(f"browser {choice}: port open = {port_open(ui)}")
            if port_open(ui) != expected:
                failures.append(f"browser {choice}")
finally:
    subprocess.run(stub + ["stop"], timeout=300, stdin=subprocess.DEVNULL)
    if failures:
        logs()

if failures:
    raise SystemExit("Smoke test failed: " + ", ".join(failures))
print("Smoke test passed")
