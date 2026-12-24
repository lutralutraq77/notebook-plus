"""The database inside the app's own process (ADR-022)."""

import asyncio
import subprocess
import sys
import threading
import time

import pytest
from surreal_commands import CommandInput, CommandOutput, command, submit_command
from surreal_commands import repository as queue_repository
from surreal_commands.core import service as queue_service

from api import embedded_worker
from open_notebook.database import embedded, repository


class EchoInput(CommandInput):
    text: str


class EchoOutput(CommandOutput):
    text: str


@command("echo", app="embedded_test")
async def echo(data: EchoInput) -> EchoOutput:
    return EchoOutput(text=data.text.upper())


@pytest.fixture
def database(tmp_path, monkeypatch):
    # A space and a non-English letter, as home folders can have.
    url = f"surrealkv://{tmp_path / 'my nötes' / 'test.kv'}"
    monkeypatch.setenv("SURREAL_URL", url)
    monkeypatch.setenv("SURREAL_NAMESPACE", "test")
    monkeypatch.setenv("SURREAL_DATABASE", "test")
    # Put surreal-commands back as it was afterwards.
    for module in (queue_repository, queue_service):
        monkeypatch.setattr(module, "AsyncSurreal", module.AsyncSurreal)
        monkeypatch.setattr(module, "Surreal", module.Surreal)
    monkeypatch.setattr(queue_service, "_command_service", None)
    monkeypatch.setattr(embedded, "_job_listeners", [])
    repository.apply_database_defaults()
    yield url
    repository._pools.clear()
    embedded.close_engine(url)


def test_only_surrealkv_urls_are_embedded():
    assert embedded.is_embedded("surrealkv:///home/me/notes.kv")
    assert not embedded.is_embedded("ws://127.0.0.1:8000/rpc")


@pytest.mark.asyncio
async def test_records_are_kept_after_closing_and_reopening(database):
    await repository.repo_create("note", {"title": "Zellen é 日本"})
    [created] = await repository.repo_query("SELECT * FROM note")
    await repository.close_idle_connections()
    embedded.close_engine(database)
    [note] = await repository.repo_query("SELECT * FROM note")
    assert note == created
    assert note["title"] == "Zellen é 日本"


@pytest.mark.asyncio
async def test_clashing_writes_all_arrive(database):
    await repository.repo_query("CREATE counter:one SET n = 0")
    await asyncio.gather(
        *[
            repository._retry_on_conflict(
                lambda: repository.repo_query("UPDATE counter:one SET n += 1")
            )
            for _ in range(5)
        ]
    )
    assert (await repository.repo_query("SELECT n FROM counter"))[0]["n"] == 5


@pytest.mark.asyncio
async def test_other_threads_share_the_same_database(database):
    await repository.repo_create("note", {"title": "one"})
    rows = await asyncio.to_thread(
        lambda: asyncio.run(repository.repo_query("SELECT title FROM note"))
    )
    assert rows == [{"title": "one"}]


@pytest.mark.asyncio
async def test_a_second_process_is_kept_out(database):
    await repository.repo_create("note", {"title": "one"})
    code = (
        "import sys; from open_notebook.database import embedded\n"
        "try: embedded.EmbeddedConnection(sys.argv[1])\n"
        "except embedded.DatabaseInUse: print('kept out')"
    )
    result = subprocess.run(
        [sys.executable, "-c", code, database], capture_output=True, text=True
    )
    assert "kept out" in result.stdout, result.stderr


@pytest.mark.asyncio
async def test_a_job_runs_soon_after_it_is_queued(database, monkeypatch):
    # Long enough to fail the test if the worker had to find the job by itself.
    monkeypatch.setattr(embedded_worker, "JOB_CHECK_SECONDS", 60.0)
    waiting = submit_command("embedded_test", "echo", {"text": "queued before"})
    worker = asyncio.create_task(embedded_worker._listen_in_process(1))

    async def finished(job_id):
        end = time.monotonic() + 10
        while time.monotonic() < end:
            rows = await repository.repo_query(f"SELECT * FROM {job_id}")
            if rows[0]["status"] == "completed":
                return rows[0]["result"]["text"]
            await asyncio.sleep(0.02)
        pytest.fail(f"{job_id} is still {rows[0]['status']}")

    try:
        assert await finished(waiting) == "QUEUED BEFORE"
        # Sync code inside the running loop queues jobs too, as routes do.
        assert await finished(
            submit_command("embedded_test", "echo", {"text": "now"})
        ) == ("NOW")
    finally:
        worker.cancel()


@pytest.mark.asyncio
async def test_a_job_waiting_for_its_turn_is_started_once(database, monkeypatch):
    runs = []

    async def slow(job_id, *_):
        runs.append(str(job_id))
        await asyncio.sleep(0.3)

    monkeypatch.setattr(
        "surreal_commands.core.worker.execute_command_with_semaphore", slow
    )
    worker = asyncio.create_task(embedded_worker._listen_in_process(1))
    try:
        first = submit_command("embedded_test", "echo", {"text": "a"})
        await asyncio.sleep(0.1)
        second = submit_command("embedded_test", "echo", {"text": "b"})
        await asyncio.sleep(0.1)
        assert runs == [str(first), str(second)]
    finally:
        worker.cancel()


def test_a_failure_in_the_helper_thread_reaches_the_caller():
    async def fail():
        raise ValueError(threading.current_thread().name)

    with pytest.raises(ValueError, match="embedded-database"):
        embedded.run_in_thread(fail)
