"""The download-and-run launcher: ports, start-up, log size and memory limits."""

import importlib.util
import subprocess
import sys
import time
from pathlib import Path

import pytest


@pytest.fixture
def launcher():
    path = Path(__file__).parent.parent / "release" / "launcher.py"
    spec = importlib.util.spec_from_file_location("notebook_plus_launcher", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_only_a_large_log_is_rotated(launcher, monkeypatch, tmp_path):
    monkeypatch.setattr(launcher, "MAX_LOG_BYTES", 10)
    log = tmp_path / "api.log"
    launcher.rotate_log(log)  # no log yet
    log.write_text("short")
    launcher.rotate_log(log)
    assert log.read_text() == "short"
    log.write_text("longer than ten")
    launcher.rotate_log(log)
    assert not log.exists()
    assert (tmp_path / "api.log.1").read_text() == "longer than ten"


def test_your_own_database_settings_win(launcher):
    env = launcher.database_env({"SURREAL_RUNTIME_WORKER_THREADS": "8", "HOME": "/h"})
    assert env["SURREAL_RUNTIME_WORKER_THREADS"] == "8"
    assert env["SURREAL_ROCKSDB_BLOCK_CACHE_SIZE"] == str(128 * 1024 * 1024)
    assert env["HOME"] == "/h"


@pytest.fixture
def bundle(launcher, monkeypatch, tmp_path):
    """The launcher, working in an empty folder on Linux."""
    data = tmp_path / "data"
    monkeypatch.setattr(launcher, "DATA", data)
    monkeypatch.setattr(launcher, "RUN_DIR", data / "run")
    monkeypatch.setattr(launcher, "LOG_DIR", data / "logs")
    monkeypatch.setattr(launcher, "SOCKET_FILE", data / "run" / "socket")
    monkeypatch.setattr(launcher, "ENV_FILE", tmp_path / ".env")
    monkeypatch.delenv(launcher.BROWSER_ACCESS, raising=False)
    monkeypatch.delenv("NOTEBOOK_PLUS_UI_PORT", raising=False)
    for name in ("SURREAL", "UI_INDEX"):
        (tmp_path / name).touch()
        monkeypatch.setattr(launcher, name, tmp_path / name)
    return launcher


@pytest.fixture
def launched(bundle, monkeypatch):
    """What `start` starts, with its settings, instead of starting it."""
    programs = {}
    monkeypatch.setattr(
        bundle,
        "launch",
        lambda name, args, cwd, env, background: programs.update({name: env}),
    )
    monkeypatch.setattr(bundle, "wait_for_socket", lambda seconds: None)
    monkeypatch.setattr(bundle, "wait_for", lambda url, seconds, what: None)
    return programs


def test_linux_starts_one_program_and_gives_it_no_port(bundle, launched, capsys):
    bundle.start(background=True)
    assert list(launched) == ["api"]
    env = launched["api"]
    assert env["SURREAL_URL"].startswith("surrealkv://")
    assert env["API_SOCKET"] == bundle.SOCKET_FILE.read_text()
    assert "UI_PORT" not in env
    assert "http://" not in capsys.readouterr().out


def test_a_port_left_in_the_environment_does_not_open_one(
    bundle, launched, monkeypatch
):
    monkeypatch.setenv("UI_PORT", "8502")
    bundle.start(background=True)
    assert "UI_PORT" not in launched["api"]


def test_browser_access_opens_the_one_port_and_can_be_closed(
    bundle, launched, monkeypatch, capsys
):
    monkeypatch.setattr(bundle.sys, "argv", ["launcher.py", "browser", "on"])
    bundle.set_browser_access()
    password = bundle.env_values()["OPEN_NOTEBOOK_PASSWORD"]
    bundle.start(background=True)
    assert launched["api"]["UI_PORT"] == "8502"
    assert launched["api"]["FRONTEND_BIND_HOST"] == "127.0.0.1"
    assert "http://localhost:8502" in capsys.readouterr().out

    monkeypatch.setattr(bundle.sys, "argv", ["launcher.py", "browser", "off"])
    bundle.set_browser_access()
    bundle.start(background=True)
    assert "UI_PORT" not in launched["api"]
    assert bundle.ENV_FILE.read_text().count(bundle.BROWSER_ACCESS) == 1
    assert bundle.env_values()["OPEN_NOTEBOOK_PASSWORD"] == password
    assert bundle.ENV_FILE.stat().st_mode & 0o077 == 0


def test_windows_keeps_its_ports_and_its_database_server(bundle, launched, monkeypatch):
    monkeypatch.setattr(bundle, "WINDOWS", True)
    bundle.start(background=True)
    assert list(launched) == ["surrealdb", "api"]
    env = launched["api"]
    assert env["SURREAL_URL"] == "ws://127.0.0.1:8000/rpc"
    assert (env["API_PORT"], env["UI_PORT"]) == ("5055", "8502")
    assert "API_SOCKET" not in env


def test_the_socket_folder_is_private_and_a_long_path_gets_a_short_socket(
    bundle, monkeypatch, tmp_path
):
    bundle.RUN_DIR.mkdir(parents=True)
    assert bundle.choose_socket() == bundle.RUN_DIR / "app.sock"
    assert bundle.RUN_DIR.stat().st_mode & 0o077 == 0

    deep = tmp_path / ("x" * 120)
    deep.mkdir()
    monkeypatch.setattr(bundle, "RUN_DIR", deep)
    path = bundle.choose_socket()
    try:
        assert len(str(path)) < 100
        assert path.parent.stat().st_mode & 0o077 == 0
        assert bundle.SOCKET_FILE.read_text() == str(path)
    finally:
        path.parent.rmdir()


def test_a_program_that_ended_is_noticed_at_once(bundle):
    bundle.RUN_DIR.mkdir(parents=True)
    process = subprocess.Popen([sys.executable, "-c", ""])
    bundle.pid_file("api").write_text(str(process.pid))
    end = time.monotonic() + 10
    while bundle.running("api") and time.monotonic() < end:
        time.sleep(0.02)
    assert bundle.running("api") is None
    with pytest.raises(SystemExit, match="did not start"):
        bundle.wait_for_socket(60)


def test_only_old_or_large_databases_are_prepared(bundle, monkeypatch, tmp_path):
    folder = tmp_path / "surreal"
    folder.mkdir()
    assert not bundle.database_needs_preparing(folder)  # a new install
    (folder / "notebook-plus.db").mkdir()
    assert bundle.database_needs_preparing(folder)
    store = folder / "notebook-plus.kv"
    store.mkdir()
    assert not bundle.database_needs_preparing(folder)
    with open(store / "log", "wb") as f:
        f.truncate(300_000_000)
    assert bundle.database_needs_preparing(folder)
    store.rename(folder / "notebook-plus.kv.before")  # cut off while tidying up
    (folder / "notebook-plus.db").rmdir()
    assert bundle.database_needs_preparing(folder)


def test_a_failed_conversion_stops_the_start(bundle, launched, monkeypatch):
    (bundle.DATA / "surreal" / "notebook-plus.db").mkdir(parents=True)
    monkeypatch.setattr(bundle, "APP", Path(__file__).parent)
    monkeypatch.setattr(bundle.sys, "executable", "/bin/false")
    with pytest.raises(SystemExit, match="nothing was changed"):
        bundle.start(background=True)
    assert launched == {}
