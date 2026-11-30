"""Start an unpacked Notebook+ bundle, check it answers, stop it.

    python release/smoke_test.py dist/notebook-plus-1.0.0-linux-x64

Uses the bundle's own start file, so the first start installs Python and the
packages exactly as it does for users. Ports follow NOTEBOOK_PLUS_*_PORT.
"""

from __future__ import annotations

import json
import os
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
        "api health": get(f"http://127.0.0.1:{api}/health"),
        "login page": get(f"http://127.0.0.1:{ui}/login"),
        "auth required": get(f"http://127.0.0.1:{api}/api/notebooks"),
        "signed-in api": get(f"http://127.0.0.1:{api}/api/notebooks", password),
        "providers": get(f"http://127.0.0.1:{api}/api/providers", password),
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
finally:
    subprocess.run(stub + ["stop"], timeout=300, stdin=subprocess.DEVNULL)
    if failures:
        logs()

if failures:
    raise SystemExit("Smoke test failed: " + ", ".join(failures))
print("Smoke test passed")
