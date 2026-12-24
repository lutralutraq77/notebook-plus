"""The download-and-run launcher: log size and database memory limits."""

import importlib.util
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
