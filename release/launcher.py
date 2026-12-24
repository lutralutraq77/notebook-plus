"""Notebook+ launcher for the Windows and Linux bundles.

    run      (default) start everything, open Notebook+, stop it all on exit
    start    start in the background and return once it answers
    stop     stop everything this launcher started
    status   show what is running
    password show the sign-in password
    install-desktop   (Linux) add Notebook+ to the app menu as its own window

It runs inside the bundle's Python environment (the `notebook-plus` /
`Notebook+.cmd` stub starts it through the bundled `uv`, which installs Python
and the app's packages on first start). Only the standard library is used.

Everything listens on 127.0.0.1 only and needs the password in app/.env,
created on first start. Data lives in app/data. Ports: NOTEBOOK_PLUS_UI_PORT
(8502), NOTEBOOK_PLUS_API_PORT (5055), NOTEBOOK_PLUS_DB_PORT (8000).
"""

from __future__ import annotations

import os
import secrets
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

WINDOWS = os.name == "nt"
ROOT = Path(__file__).resolve().parent
APP = ROOT / "app"
BIN = ROOT / "bin"
DATA = APP / "data"
RUN_DIR = DATA / "run"
LOG_DIR = DATA / "logs"
ENV_FILE = APP / ".env"
HOST = "127.0.0.1"
NAME = "Notebook+"
MAX_LOG_BYTES = 5_000_000

SURREAL = BIN / ("surreal.exe" if WINDOWS else "surreal")
NODE = BIN / "node" / ("node.exe" if WINDOWS else "bin/node")
LOCAL = urllib.request.build_opener(
    urllib.request.ProxyHandler({})
)  # never proxy 127.0.0.1


def port(name: str, default: int) -> int:
    return int(
        os.environ.get(f"NOTEBOOK_PLUS_{name}_PORT")
        or env_values().get(f"NOTEBOOK_PLUS_{name}_PORT")
        or default
    )


def env_values() -> dict[str, str]:
    values: dict[str, str] = {}
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def ensure_env() -> bool:
    """Create app/.env with a fresh password and keys. True if it was created."""
    if ENV_FILE.exists():
        return False
    ENV_FILE.write_text(
        "# Created by the Notebook+ launcher. Keep this file private.\n"
        f"OPEN_NOTEBOOK_PASSWORD={secrets.token_hex(12)}\n"
        f"OPEN_NOTEBOOK_ENCRYPTION_KEY={secrets.token_hex(32)}\n"
        "SURREAL_USER=root\n"
        f"SURREAL_PASSWORD={secrets.token_hex(16)}\n"
        "SURREAL_NAMESPACE=open_notebook\n"
        "SURREAL_DATABASE=open_notebook\n"
        "# One background job at a time (each subscription model call is its own process).\n"
        "OPEN_NOTEBOOK_WORKER_MAX_TASKS=1\n",
        encoding="utf-8",
    )
    if not WINDOWS:
        ENV_FILE.chmod(0o600)
    return True


def answers(url: str) -> bool:
    try:
        with LOCAL.open(url, timeout=2) as response:
            return response.status < 500
    except (urllib.error.URLError, OSError, ValueError):
        return False


def wait_for(url: str, seconds: int, what: str) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if answers(url):
            return
        time.sleep(0.25)
    raise SystemExit(
        f"{what} did not answer at {url} within {seconds} s; see {LOG_DIR}"
    )


_job = None  # Windows job object: its processes end when this launcher ends


def tie_to_launcher(process: subprocess.Popen) -> None:
    """Windows `run`: put the process in a job that is killed with the launcher,
    so closing the console window stops Notebook+ completely."""
    global _job
    import ctypes
    from ctypes import wintypes

    kernel32 = getattr(ctypes, "WinDLL")("kernel32", use_last_error=True)
    if _job is None:

        class IO_COUNTERS(ctypes.Structure):
            _fields_ = [
                (n, ctypes.c_ulonglong)
                for n in (
                    "ReadOperationCount",
                    "WriteOperationCount",
                    "OtherOperationCount",
                    "ReadTransferCount",
                    "WriteTransferCount",
                    "OtherTransferCount",
                )
            ]

        class BASIC(ctypes.Structure):
            _fields_ = [
                ("PerProcessUserTimeLimit", ctypes.c_int64),
                ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", wintypes.DWORD),
                ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t),
                ("PriorityClass", wintypes.DWORD),
                ("SchedulingClass", wintypes.DWORD),
            ]

        class EXTENDED(ctypes.Structure):
            _fields_ = [
                ("BasicLimitInformation", BASIC),
                ("IoInfo", IO_COUNTERS),
                ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t),
            ]

        kernel32.CreateJobObjectW.restype = wintypes.HANDLE
        job = kernel32.CreateJobObjectW(None, None)
        info = EXTENDED()
        info.BasicLimitInformation.LimitFlags = (
            0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        )
        kernel32.SetInformationJobObject(
            job, 9, ctypes.byref(info), ctypes.sizeof(info)
        )
        _job = job
    kernel32.AssignProcessToJobObject(_job, wintypes.HANDLE(int(process._handle)))  # type: ignore[attr-defined]


def pid_file(name: str) -> Path:
    return RUN_DIR / f"{name}.pid"


def alive(pid: int) -> bool:
    if WINDOWS:
        out = subprocess.run(
            ["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True
        ).stdout
        return str(pid) in out
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def running(name: str) -> int | None:
    try:
        pid = int(pid_file(name).read_text())
    except (OSError, ValueError):
        return None
    return pid if alive(pid) else None


def rotate_log(path: Path) -> None:
    """Start a new log once the old one is large, keeping one older file."""
    try:
        if path.stat().st_size > MAX_LOG_BYTES:
            path.replace(path.with_name(path.name + ".1"))
    except OSError:
        pass  # no log yet, or still open on Windows


def database_env(base: dict[str, str]) -> dict[str, str]:
    """Memory limits for SurrealDB on a personal computer.

    By default its cache may grow to about half the computer's memory. Any
    SURREAL_* variable you set yourself wins.
    """
    return {
        "SURREAL_ROCKSDB_BLOCK_CACHE_SIZE": str(128 * 1024 * 1024),
        "SURREAL_ROCKSDB_WRITE_BUFFER_SIZE": str(32 * 1024 * 1024),
        "SURREAL_ROCKSDB_MAX_WRITE_BUFFER_NUMBER": "4",
        "SURREAL_RUNTIME_WORKER_THREADS": "2",
        **base,
    }


def launch(
    name: str, args: list[str], cwd: Path, env: dict[str, str], background: bool
) -> None:
    if running(name):
        print(f"  {name} already running")
        return
    rotate_log(LOG_DIR / f"{name}.log")
    log = open(LOG_DIR / f"{name}.log", "ab")
    kwargs: dict = {
        "cwd": str(cwd),
        "env": env,
        "stdin": subprocess.DEVNULL,
        "stdout": log,
        "stderr": subprocess.STDOUT,
    }
    if WINDOWS:
        # Windows-only constants (getattr keeps type checks on Linux happy).
        flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP") | getattr(
            subprocess, "CREATE_NO_WINDOW"
        )
        if background:
            flags |= getattr(subprocess, "DETACHED_PROCESS")
        kwargs["creationflags"] = flags
    else:
        kwargs["start_new_session"] = True
    process = subprocess.Popen(args, **kwargs)
    if WINDOWS and not background:
        try:
            tie_to_launcher(process)
        except Exception as e:  # noqa: BLE001 - stopping on exit still works via `stop`
            print(f"  (could not tie {name} to this window: {e})")
    pid_file(name).write_text(str(process.pid))


def stop_one(name: str) -> None:
    pid = running(name)
    if pid:
        if WINDOWS:
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True
            )
        else:
            try:
                os.killpg(pid, signal.SIGTERM)
            except OSError:
                pass
            for _ in range(40):
                if not alive(pid):
                    break
                time.sleep(0.25)
            else:
                try:
                    os.killpg(pid, signal.SIGKILL)
                except OSError:
                    pass
        print(f"  stopped {name}")
    pid_file(name).unlink(missing_ok=True)


def start(background: bool) -> None:
    for d in (RUN_DIR, LOG_DIR, DATA / "surreal"):
        d.mkdir(parents=True, exist_ok=True)
    created = ensure_env()
    values = env_values()
    ui, api, db = port("UI", 8502), port("API", 5055), port("DB", 8000)
    if not SURREAL.exists() or not NODE.exists():
        raise SystemExit(
            f"This bundle is incomplete: {SURREAL.name} or Node.js is missing from {BIN}."
        )

    base = {
        k: v
        for k, v in os.environ.items()
        if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")
    }
    surreal_settings = {
        k: v
        for k, v in values.items()
        if k.startswith(("SURREAL_ROCKSDB_", "SURREAL_RUNTIME_"))
    }
    print(
        f"Starting {NAME}…"
        + (" (first start: this sets everything up)" if created else "")
    )
    launch(
        "surrealdb",
        [
            str(SURREAL),
            "start",
            "--log",
            "warn",
            "--bind",
            f"{HOST}:{db}",
            "--user",
            values.get("SURREAL_USER", "root"),
            "--pass",
            values.get("SURREAL_PASSWORD", "root"),
            "rocksdb:surreal/notebook-plus.db",
        ],
        DATA,
        database_env({**base, **surreal_settings}),
        background,
    )
    api_env = {
        "LOGURU_LEVEL": "INFO",
        **base,
        **values,
        # The bundled Node.js, after the user's own: the YouTube fallback uses it.
        "PATH": os.pathsep.join(
            p for p in (base.get("PATH", ""), str(NODE.parent)) if p
        ),
        "SURREAL_URL": f"ws://{HOST}:{db}/rpc",
        "API_HOST": HOST,
        "API_PORT": str(api),
        "API_RELOAD": "false",
        "OPEN_NOTEBOOK_EMBEDDED_WORKER": "true",
        "OPEN_NOTEBOOK_UPDATE_CHECK": "false",
        "PYTHONUTF8": "1",
    }
    launch("api", [sys.executable, str(APP / "run_api.py")], APP, api_env, background)
    ui_env = {
        **base,
        "HOSTNAME": HOST,
        "PORT": str(ui),
        "NODE_ENV": "production",
        "INTERNAL_API_URL": f"http://{HOST}:{api}",
        "OPEN_NOTEBOOK_DESKTOP_APP": values.get("OPEN_NOTEBOOK_DESKTOP_APP", ""),
    }
    if api != 5055:
        ui_env["API_URL"] = f"http://{HOST}:{api}"
    launch("frontend", [str(NODE), "server.js"], APP / "frontend", ui_env, background)

    wait_for(f"http://{HOST}:{db}/health", 60, "The database")
    wait_for(f"http://{HOST}:{api}/health", 300, "The API")
    wait_for(f"http://{HOST}:{ui}/login", 120, "The web interface")
    print(f"\n{NAME} is running at http://localhost:{ui}")
    print(
        f"Sign-in password: {values.get('OPEN_NOTEBOOK_PASSWORD', '(see app/.env)')}\n"
    )


def stop() -> None:
    for name in ("frontend", "api", "surrealdb"):
        stop_one(name)


def status() -> None:
    for name in ("surrealdb", "api", "frontend"):
        print(f"  {name}: {'running' if running(name) else 'stopped'}")


def run() -> None:
    """Foreground: start, open the browser, stop everything when this ends."""

    def finish(*_):
        raise KeyboardInterrupt

    for name in (
        "SIGTERM",
        "SIGHUP",
        "SIGBREAK",
    ):  # closed terminal, logout, Ctrl+Break
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), finish)
    try:
        start(background=False)
        webbrowser.open(f"http://localhost:{port('UI', 8502)}")
        print(f"Close this window or press Ctrl+C to stop {NAME}.")
        names = ("surrealdb", "api", "frontend")
        while all(running(n) for n in names):
            time.sleep(2)
        print("A part of Notebook+ stopped; see the logs in", LOG_DIR)
    except KeyboardInterrupt:
        pass
    finally:
        print(f"Stopping {NAME}…")
        stop()


def install_desktop() -> None:
    """Linux: add a Notebook+ window to the app menu (needs GTK 3 and WebKitGTK 4.1)."""
    if WINDOWS:
        raise SystemExit(
            "The desktop window is for Linux; on Windows, Notebook+ opens in your browser."
        )
    window = ROOT / "linux" / "notebook-plus-window"
    apps = Path.home() / ".local/share/applications"
    icons = Path.home() / ".local/share/icons/hicolor/scalable/apps"
    apps.mkdir(parents=True, exist_ok=True)
    icons.mkdir(parents=True, exist_ok=True)
    shutil.copy(ROOT / "linux" / "notebook-plus.svg", icons / "notebook-plus.svg")
    stub = ROOT / "notebook-plus"
    (apps / "notebook-plus.desktop").write_text(
        "[Desktop Entry]\nType=Application\nName=Notebook+\nGenericName=Study Notebook\n"
        "Comment=Your sources, study guides, flashcards, quizzes and chat, in their own window\n"
        f"Exec=env EMBER_OPEN_NOTEBOOK_DIR={APP} EMBER_OPEN_NOTEBOOK_RUN={stub} "
        f"EMBER_OPEN_NOTEBOOK_URL=http://127.0.0.1:{port('UI', 8502)} "
        f"EMBER_OPEN_NOTEBOOK_API_HEALTH=http://127.0.0.1:{port('API', 5055)}/health "
        f"/usr/bin/python3 {window} %u\n"
        "Icon=notebook-plus\nTerminal=false\nCategories=Education;\nStartupWMClass=io.github.notebookplus\n"
        "MimeType=x-scheme-handler/open-notebook;\n",
        encoding="utf-8",
    )
    lines = ENV_FILE.read_text(encoding="utf-8") if ENV_FILE.exists() else ""
    if "OPEN_NOTEBOOK_DESKTOP_APP=" not in lines:
        ensure_env()
        with ENV_FILE.open("a", encoding="utf-8") as f:
            f.write(
                "# Browser visits on this computer open the Notebook+ window instead.\nOPEN_NOTEBOOK_DESKTOP_APP=true\n"
            )
    for tool in (
        ["update-desktop-database", str(apps)],
        [
            "xdg-mime",
            "default",
            "notebook-plus.desktop",
            "x-scheme-handler/open-notebook",
        ],
    ):
        if shutil.which(tool[0]):
            subprocess.run(tool, capture_output=True)
    print(
        "Added Notebook+ to your app menu. It needs GTK 3 and WebKitGTK 4.1 for Python"
    )
    print(
        "(Debian/Ubuntu: sudo apt install python3-gi gir1.2-webkit2-4.1; Arch: pacman -S python-gobject webkit2gtk-4.1)."
    )


def show_password() -> None:
    ensure_env()
    print(env_values().get("OPEN_NOTEBOOK_PASSWORD", ""))


def main() -> None:
    command = sys.argv[1] if len(sys.argv) > 1 else "run"
    actions = {
        "run": run,
        "start": lambda: start(background=True),
        "stop": stop,
        "status": status,
        "password": show_password,
        "install-desktop": install_desktop,
    }
    if command not in actions:
        print(__doc__)
        raise SystemExit(2)
    actions[command]()


if __name__ == "__main__":
    main()
