"""Notebook+ launcher for the Windows and Linux bundles.

    run      (default) start everything, open Notebook+, stop it all on exit
    start    start in the background and return once it answers
    stop     stop everything this launcher started
    status   show what is running
    password show the sign-in password
    install-desktop   (Linux) add Notebook+ to the app menu as its own window
    browser on|off    (Linux) let your phone and browsers in, through one port

It runs inside the bundle's Python environment (the `notebook-plus` /
`Notebook+.cmd` stub starts it through the bundled `uv`, which installs Python
and the app's packages on first start). Only the standard library is used.

Everything needs the password in app/.env, created on first start. Data lives
in app/data.

Linux uses no network port: the window reaches the app through a private socket
file, and the database runs inside the app. `browser on` opens one port on
127.0.0.1, NOTEBOOK_PLUS_UI_PORT (8502). Windows opens in a browser, so it
always listens on 127.0.0.1: NOTEBOOK_PLUS_UI_PORT (8502),
NOTEBOOK_PLUS_API_PORT (5055), NOTEBOOK_PLUS_DB_PORT (8000).
"""

from __future__ import annotations

import json
import os
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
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
WINDOW = ROOT / "linux" / "notebook-plus-window"
SYSTEM_PYTHON = "/usr/bin/python3"  # the one that has the system's GTK
SOCKET_FILE = RUN_DIR / "socket"  # says where the socket is; the window reads it
WINDOW_SETTINGS = {
    "EMBER_OPEN_NOTEBOOK_DIR": APP,
    "EMBER_OPEN_NOTEBOOK_RUN": ROOT / "notebook-plus",
}
WINDOW_PACKAGES = (
    "  Debian/Ubuntu: sudo apt install python3-gi gir1.2-webkit2-4.1\n"
    "  Arch: sudo pacman -S python-gobject webkit2gtk-4.1"
)
RESTARTING = RUN_DIR / "restarting"  # there while `browser on|off` restarts it
BROWSER_ACCESS = "NOTEBOOK_PLUS_BROWSER_ACCESS"
UI_INDEX = APP / "frontend" / "out" / "index.html"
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


def browser_access() -> bool:
    """Windows has no window of its own, so a browser always gets in there."""
    value = os.environ.get(BROWSER_ACCESS) or env_values().get(BROWSER_ACCESS, "")
    return WINDOWS or value.strip().lower() in ("1", "true", "yes", "on")


def browser_port_free() -> bool:
    """Whether the browser port can be opened; says so if it can't."""
    number = port("UI", 8502)
    try:
        with socket.socket() as probe:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            probe.bind((HOST, number))
        return True
    except OSError as e:
        print(
            f"Browsers and phones can't reach {NAME}: port {number} is not free ({e}).\n"
            f"To use another one, set NOTEBOOK_PLUS_UI_PORT in {ENV_FILE}.",
            flush=True,
        )
        return False


def set_env_value(key: str, value: str) -> None:
    """Change one line of app/.env, or add it."""
    ensure_env()
    lines = ENV_FILE.read_text(encoding="utf-8").splitlines()
    kept = [line for line in lines if line.split("=", 1)[0].strip() != key]
    ENV_FILE.write_text("\n".join([*kept, f"{key}={value}"]) + "\n", encoding="utf-8")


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


def socket_answers() -> bool:
    try:
        path = SOCKET_FILE.read_text(encoding="utf-8")
        with socket.socket(socket.AF_UNIX) as connection:
            connection.settimeout(2)
            connection.connect(path)
            connection.sendall(b"GET /health HTTP/1.0\r\n\r\n")
            return b" 200 " in connection.recv(64)
    except OSError:
        return False


def wait_for_socket(seconds: int) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end and running("api"):
        if socket_answers():
            return
        time.sleep(0.25)
    raise SystemExit(f"{NAME} did not start; see {LOG_DIR / 'api.log'}")


def choose_socket() -> Path:
    """Where the app will listen: beside its data, or in a private temporary
    folder if that path is too long for a socket or the disk can't hold one."""
    RUN_DIR.chmod(0o700)
    path = RUN_DIR / "app.sock"
    path.unlink(missing_ok=True)
    try:
        with socket.socket(socket.AF_UNIX) as probe:
            probe.bind(str(path))
        path.unlink()
    except OSError:
        path = Path(tempfile.mkdtemp(prefix="notebook-plus-")) / "app.sock"
    SOCKET_FILE.write_text(str(path), encoding="utf-8")
    return path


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
    try:  # our own child stays around after it ends, until it is asked for
        if os.waitpid(pid, os.WNOHANG)[0] == pid:
            return False
    except ChildProcessError:
        pass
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
    if not SURREAL.exists() or not UI_INDEX.exists():
        raise SystemExit(
            f"This bundle is incomplete: {SURREAL} or {UI_INDEX} is missing."
        )

    base = {
        k: v
        for k, v in os.environ.items()
        if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")
    }
    api_env = {
        "LOGURU_LEVEL": "INFO",
        **base,
        **values,
        "FRONTEND_BIND_HOST": HOST,
        "API_RELOAD": "false",
        "OPEN_NOTEBOOK_EMBEDDED_WORKER": "true",
        "OPEN_NOTEBOOK_UPDATE_CHECK": "false",
        "PYTHONUTF8": "1",
    }
    print(
        f"Starting {NAME}…"
        + (" (first start: this sets everything up)" if created else ""),
        flush=True,
    )
    if WINDOWS:
        start_with_ports(base, values, api_env, background)
    else:
        browser = start_without_ports(api_env, background)
    if WINDOWS or browser:
        print(f"\n{NAME} is running at http://localhost:{port('UI', 8502)}")
    else:
        print(f"\n{NAME} is running, in its own window only.")
    print(
        f"Sign-in password: {values.get('OPEN_NOTEBOOK_PASSWORD', '(see app/.env)')}\n"
    )


def start_without_ports(api_env: dict[str, str], background: bool) -> bool:
    """Linux: one process, with the database inside it, on a private socket.
    True if browsers can reach it too."""
    if running("surrealdb"):  # started by a version that used ports
        stop()
    if running("api"):
        print("  api already running")
        wait_for_socket(300)
        return browser_access()
    env = {
        # Write each change to the disk at once, and keep the engine's memory
        # small; it caches up to this many values.
        "SURREAL_SYNC_DATA": "true",
        "SURREAL_SURREALKV_MAX_VALUE_CACHE_SIZE": "1000",
        **api_env,
        "SURREAL_URL": f"surrealkv://{DATA / 'surreal' / 'notebook-plus.kv'}",
    }
    env.pop("UI_PORT", None)
    prepare_database(env)
    env["API_SOCKET"] = str(choose_socket())
    # A taken port must not keep the window from opening.
    browser = browser_access() and browser_port_free()
    if browser:
        env["UI_PORT"] = str(port("UI", 8502))
    launch("api", [sys.executable, str(APP / "run_api.py")], APP, env, background)
    wait_for_socket(300)
    return browser


def database_needs_preparing(folder: Path) -> bool:
    """A quick look, so that a normal start doesn't load the code for it."""
    store, old = folder / "notebook-plus.kv", folder / "notebook-plus.db"
    if any(folder.glob("*.before")):
        return True
    if old.exists():  # already converted, or copied here since?
        files = {f.name: f.stat().st_size for f in old.iterdir() if f.is_file()}
        try:
            converted = json.loads((folder / "notebook-plus.converted").read_text())
        except (OSError, ValueError):
            converted = None
        if files != converted:
            return True
    size = sum(f.stat().st_size for f in store.rglob("*") if f.is_file())
    return size >= 300_000_000  # COMPACT_MIN_BYTES; it decides the rest


def prepare_database(env: dict[str, str]) -> None:
    """Convert notebooks of earlier versions, and tidy up a large database."""
    folder = DATA / "surreal"
    if not database_needs_preparing(folder):
        return
    result = subprocess.run(
        [
            sys.executable,
            *("-m", "open_notebook.database.embedded_store"),
            *(str(folder), str(SURREAL)),
        ],
        cwd=APP,
        env={**env, "LOGURU_LEVEL": "ERROR"},
        stdin=subprocess.DEVNULL,
    )
    if result.returncode != 0:
        raise SystemExit(f"{NAME} could not open your notebooks; nothing was changed.")


def start_with_ports(
    base: dict[str, str],
    values: dict[str, str],
    api_env: dict[str, str],
    background: bool,
) -> None:
    """Windows: a database server and the app, both on 127.0.0.1."""
    ui, api, db = port("UI", 8502), port("API", 5055), port("DB", 8000)
    surreal_settings = {
        k: v
        for k, v in values.items()
        if k.startswith(("SURREAL_ROCKSDB_", "SURREAL_RUNTIME_"))
    }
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
    env = {
        **api_env,
        "SURREAL_URL": f"ws://{HOST}:{db}/rpc",
        "API_HOST": HOST,
        "API_PORT": str(api),
        # The API process serves the web interface too, on its own port.
        "UI_PORT": str(ui),
    }
    launch("api", [sys.executable, str(APP / "run_api.py")], APP, env, background)
    wait_for(f"http://{HOST}:{db}/health", 60, "The database")
    wait_for(f"http://{HOST}:{api}/health", 300, "The API")
    wait_for(f"http://{HOST}:{ui}/login", 120, "The web interface")


def stop() -> None:
    for name in ("api", "surrealdb"):
        stop_one(name)


def status() -> None:
    for name in ("surrealdb", "api") if WINDOWS else ("api",):
        print(f"  {name}: {'running' if running(name) else 'stopped'}")
    if not WINDOWS:
        print(f"  browser access: {'on' if browser_access() else 'off'}")


def can_open_window() -> bool:
    check = "import gi; gi.require_version('WebKit2', '4.1')"
    try:
        return (
            subprocess.run([SYSTEM_PYTHON, "-c", check], capture_output=True)
        ).returncode == 0
    except OSError:
        return False


def run_window() -> None:
    """Linux: show the window; it starts Notebook+ and stops it when closed."""
    if not can_open_window():
        raise SystemExit(
            f"{NAME} opens in its own window, which needs GTK 3 and WebKitGTK 4.1:\n"
            f"{WINDOW_PACKAGES}\n"
            "To use a browser instead: ./notebook-plus browser on"
        )
    window = subprocess.Popen(
        [SYSTEM_PYTHON, str(WINDOW)],
        env={**os.environ, **{k: str(v) for k, v in WINDOW_SETTINGS.items()}},
    )
    try:
        window.wait()
    except KeyboardInterrupt:
        # The window stops Notebook+ before it ends, if it started it.
        window.terminate()
        window.wait()


def set_browser_access() -> None:
    choice = sys.argv[2] if len(sys.argv) > 2 else ""
    if WINDOWS or choice not in ("on", "off"):
        raise SystemExit("Usage (Linux): ./notebook-plus browser on|off")
    set_env_value(BROWSER_ACCESS, "true" if choice == "on" else "false")
    if choice == "on":
        print(
            f"Browser access is on: http://localhost:{port('UI', 8502)}, on this "
            "computer only.\nFor your phone, see docs/5-CONFIGURATION/phone-access.md."
        )
    else:
        print(f"Browser access is off: {NAME} uses no network port.")
    if running("api"):
        RESTARTING.touch()  # so that a `run` elsewhere doesn't take it for a crash
        try:
            stop()
            start(background=True)
        finally:
            RESTARTING.unlink(missing_ok=True)
    elif choice == "on":
        browser_port_free()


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
    if not browser_access():
        run_window()
        return
    try:
        RESTARTING.unlink(missing_ok=True)  # left behind by a killed restart
        start(background=False)
        webbrowser.open(f"http://localhost:{port('UI', 8502)}")
        print(f"Close this window or press Ctrl+C to stop {NAME}.")
        names = ("surrealdb", "api") if WINDOWS else ("api",)
        while RESTARTING.exists() or all(running(n) for n in names):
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
    apps = Path.home() / ".local/share/applications"
    icons = Path.home() / ".local/share/icons/hicolor/scalable/apps"
    apps.mkdir(parents=True, exist_ok=True)
    icons.mkdir(parents=True, exist_ok=True)
    shutil.copy(ROOT / "linux" / "notebook-plus.svg", icons / "notebook-plus.svg")
    settings = " ".join(f"{k}={v}" for k, v in WINDOW_SETTINGS.items())
    (apps / "notebook-plus.desktop").write_text(
        "[Desktop Entry]\nType=Application\nName=Notebook+\nGenericName=Study Notebook\n"
        "Comment=Your sources, study guides, flashcards, quizzes and chat, in their own window\n"
        f"Exec=env {settings} {SYSTEM_PYTHON} {WINDOW} %u\n"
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
    print("Added Notebook+ to your app menu. It needs GTK 3 and WebKitGTK 4.1:")
    print(WINDOW_PACKAGES)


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
        "browser": set_browser_access,
    }
    if command not in actions:
        print(__doc__)
        raise SystemExit(2)
    actions[command]()


if __name__ == "__main__":
    main()
