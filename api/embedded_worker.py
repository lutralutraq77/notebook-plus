"""Run the background-job worker inside the API process (opt-in).

With OPEN_NOTEBOOK_EMBEDDED_WORKER=true, the API starts the surreal-commands
worker loop (source processing, embeddings, insights, podcasts) on its own
thread and event loop once migrations have run, instead of needing a separate
`surreal-commands-worker` process. The API already imports every command, so
this saves a whole Python process (~150 MB) and its start-up on single-user
setups such as scripts/run-local.sh and the desktop app.

Jobs run on their own event loop, so a slow job (a large PDF) doesn't block
API requests. Off by default: Docker keeps its separate supervisord worker.
"""

import asyncio
import os
import threading
import time
from typing import Optional

from loguru import logger

_thread: Optional[threading.Thread] = None


def enabled() -> bool:
    value = os.environ.get("OPEN_NOTEBOOK_EMBEDDED_WORKER", "")
    return value.strip().lower() in ("1", "true", "yes", "on")


def max_tasks() -> int:
    try:
        return max(1, int(os.environ.get("OPEN_NOTEBOOK_WORKER_MAX_TASKS", "5")))
    except ValueError:
        return 5


def _run(tasks: int) -> None:
    from surreal_commands.core.worker import listen_for_commands

    delay = 1.0
    while True:
        try:
            asyncio.run(listen_for_commands(tasks))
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
