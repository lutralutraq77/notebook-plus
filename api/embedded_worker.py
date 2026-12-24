"""Run the background-job worker inside the API process (opt-in).

With OPEN_NOTEBOOK_EMBEDDED_WORKER=true, the API starts the surreal-commands
worker loop (source processing, embeddings, insights, podcasts) on its own
thread and event loop once migrations have run, instead of needing a separate
`surreal-commands-worker` process. The API already imports every command, so
this saves a whole Python process (~150 MB) and its start-up on single-user
setups such as scripts/run-local.sh and the desktop app.

Jobs run on their own event loop, so a slow job (a large PDF) doesn't block
API requests. Off by default: Docker keeps its separate supervisord worker.

With the database inside this process too (ADR-022), the worker is told about
new jobs directly instead of through a SurrealDB live query.
"""

import asyncio
import os
import threading
import time
from typing import Any, Dict, Optional

from loguru import logger

from open_notebook.database import embedded
from open_notebook.database.repository import db_connection, get_database_url

_thread: Optional[threading.Thread] = None


def enabled() -> bool:
    value = os.environ.get("OPEN_NOTEBOOK_EMBEDDED_WORKER", "")
    return value.strip().lower() in ("1", "true", "yes", "on")


def max_tasks() -> int:
    try:
        return max(1, int(os.environ.get("OPEN_NOTEBOOK_WORKER_MAX_TASKS", "5")))
    except ValueError:
        return 5


# New jobs announce themselves; this only catches one whose announcement was lost.
JOB_CHECK_SECONDS = 10.0


async def _run_job(job: Dict[str, Any], semaphore: asyncio.Semaphore) -> None:
    from surreal_commands.core.worker import execute_command_with_semaphore

    job_id = job["id"]
    try:
        await execute_command_with_semaphore(
            job_id,
            f"{job['app']}.{job['name']}",
            job["args"],
            job.get("context"),
            semaphore,
        )
    except Exception as e:
        # Only a job that couldn't even begin ends up here (one that began
        # records its own failure). Left "new", it would be tried forever.
        logger.error(f"Background job {job_id} could not run: {e}")
        async with db_connection() as db:
            await db.query(
                "UPDATE $job SET status = 'failed', error_message = $error",
                {"job": job_id, "error": str(e)},
            )


async def _listen_in_process(tasks: int) -> None:
    """surreal-commands' ``listen_for_commands`` without its live query."""
    loop = asyncio.get_running_loop()
    new_job = asyncio.Event()

    def announce() -> None:
        if not loop.is_closed():
            loop.call_soon_threadsafe(new_job.set)

    embedded.on_new_job(announce)
    semaphore = asyncio.Semaphore(tasks)
    # A job stays "new" while it waits for its turn; don't start it twice.
    started: Dict[str, asyncio.Task] = {}
    while True:
        new_job.clear()
        started = {key: task for key, task in started.items() if not task.done()}
        try:
            async with db_connection() as db:
                jobs = await db.query(
                    "SELECT * FROM command WHERE status = 'new' ORDER BY created ASC"
                )
        except Exception as e:  # ending here would cancel the running jobs
            logger.error(f"Could not look for background jobs: {e}")
            jobs = []
        for job in jobs:
            key = str(job["id"])
            if key not in started:
                started[key] = asyncio.create_task(_run_job(job, semaphore))
        try:
            await asyncio.wait_for(new_job.wait(), JOB_CHECK_SECONDS)
        except asyncio.TimeoutError:
            pass


def _run(tasks: int) -> None:
    from surreal_commands.core.worker import listen_for_commands

    in_process = embedded.is_embedded(get_database_url())
    listen = _listen_in_process if in_process else listen_for_commands
    delay = 1.0
    while True:
        try:
            asyncio.run(listen(tasks))
            logger.warning("Embedded worker loop ended; restarting")
        except Exception as e:
            logger.error(f"Embedded worker stopped: {e}. Restarting in {delay:g}s")
        time.sleep(delay)
        delay = min(delay * 2, 30.0)


def start() -> Optional[threading.Thread]:
    """Start the worker thread once (no-op when already running)."""
    global _thread
    if _thread is not None and _thread.is_alive():
        return _thread
    tasks = max_tasks()
    _thread = threading.Thread(
        target=_run, args=(tasks,), name="open-notebook-worker", daemon=True
    )
    _thread.start()
    logger.info(f"Embedded background worker started ({tasks} concurrent tasks)")
    return _thread
