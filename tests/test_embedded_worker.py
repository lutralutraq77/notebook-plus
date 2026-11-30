"""The opt-in embedded worker (api/embedded_worker.py)."""

import threading
from unittest.mock import patch

import pytest

from api import embedded_worker


@pytest.mark.parametrize(
    "value, expected",
    [("true", True), ("1", True), ("YES", True), ("", False), ("false", False)],
)
def test_flag(monkeypatch, value, expected):
    monkeypatch.setenv("OPEN_NOTEBOOK_EMBEDDED_WORKER", value)
    assert embedded_worker.enabled() is expected


def test_max_tasks_reads_the_worker_setting(monkeypatch):
    monkeypatch.setenv("OPEN_NOTEBOOK_WORKER_MAX_TASKS", "2")
    assert embedded_worker.max_tasks() == 2
    monkeypatch.setenv("OPEN_NOTEBOOK_WORKER_MAX_TASKS", "nonsense")
    assert embedded_worker.max_tasks() == 5


def test_worker_loop_runs_on_its_own_thread_and_starts_once(monkeypatch):
    monkeypatch.setenv("OPEN_NOTEBOOK_WORKER_MAX_TASKS", "3")
    started = threading.Event()
    seen = {}

    async def fake_listen(tasks):
        seen["tasks"] = tasks
        seen["thread"] = threading.current_thread().name
        started.set()
        threading.Event().wait()  # run "forever"

    monkeypatch.setattr(embedded_worker, "_thread", None)
    with patch("surreal_commands.core.worker.listen_for_commands", fake_listen):
        first = embedded_worker.start()
        assert started.wait(5)
        assert embedded_worker.start() is first
    assert seen == {"tasks": 3, "thread": "open-notebook-worker"}
    assert first is not None and first.daemon
