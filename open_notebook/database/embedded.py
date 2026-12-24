"""SurrealDB inside this process: no server and no network port (ADR-022).

Used when SURREAL_URL is ``surrealkv://<folder>``, as the Linux download bundle
sets it. The engine ships with the ``surrealdb`` package. One process at a time
may open a folder, so every connection here shares one engine, and a lock file
keeps other processes out: the engine itself would let them in, and the two
would overwrite each other's data.
"""

import asyncio
import threading
from pathlib import Path
from typing import Any, Callable, Coroutine, Dict, List, TextIO, TypeVar

from surrealdb import AsyncEmbeddedSurrealConnection

SCHEME = "surrealkv://"
JOB_TABLE = "command"

T = TypeVar("T")

_engines: Dict[str, Any] = {}
_locks: Dict[str, TextIO] = {}
_open_lock = threading.Lock()
_job_listeners: List[Callable[[], None]] = []


class DatabaseInUse(RuntimeError):
    """Another process has the database folder open."""


def is_embedded(url: str) -> bool:
    return url.startswith(SCHEME)


def run_in_thread(make: Callable[[], Coroutine[Any, Any, T]]) -> T:
    """Run a coroutine to its end from sync code, also inside a running loop."""
    result: List[T] = []
    failure: List[BaseException] = []

    async def main() -> T:
        return await make()  # the engine's calls need the loop to run already

    def target() -> None:
        try:
            result.append(asyncio.run(main()))
        except BaseException as e:  # noqa: BLE001 - raised again in the caller
            failure.append(e)

    thread = threading.Thread(target=target, name="embedded-database")
    thread.start()
    thread.join()
    if failure:
        raise failure[0]
    return result[0]


def lock_folder(folder: Path) -> TextIO:
    """Claim a database folder for this process until the returned file closes."""
    folder.parent.mkdir(parents=True, exist_ok=True)
    handle = open(f"{folder}.lock", "w")
    try:
        import fcntl
    except ImportError:  # Windows: the bundle there still runs a server
        return handle
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as e:
        handle.close()
        raise DatabaseInUse(
            f"{folder} is already open in another process. Stop that one first."
        ) from e
    return handle


def _engine(url: str) -> Any:
    """The process's one engine for this folder, opened on first use."""
    with _open_lock:
        if url not in _engines:
            lock = lock_folder(Path(url[len(SCHEME) :]))
            try:
                engine = AsyncEmbeddedSurrealConnection(url)._db
                run_in_thread(engine.connect)
            except BaseException:
                lock.close()
                raise
            _engines[url], _locks[url] = engine, lock
        return _engines[url]


def close_engine(url: str) -> None:
    """Close the folder so that another process can open it."""
    with _open_lock:
        engine = _engines.pop(url, None)
        if engine is not None:
            run_in_thread(engine.close)
            _locks.pop(url).close()


def on_new_job(listener: Callable[[], None]) -> None:
    """Call ``listener`` after each new background job (from any thread)."""
    _job_listeners.append(listener)


class EmbeddedConnection(AsyncEmbeddedSurrealConnection):
    """Stands in for ``AsyncSurreal(url)``: same calls, shared engine.

    There is no server to sign in to, and closing a connection must not close
    the engine under the others.
    """

    def __init__(self, url: str) -> None:
        super().__init__(url)
        self._db = _engine(url)

    async def connect(self, url: Any = None) -> None:
        pass

    async def signin(self, vars: Any) -> Any:
        pass

    async def close(self) -> None:
        pass

    async def create(self, record: Any, data: Any = None) -> Any:
        created = await super().create(record, data)
        # Live queries, which the job worker waits on with a server, never
        # report anything in-process, so say it ourselves.
        if str(record) == JOB_TABLE:
            for listener in list(_job_listeners):
                listener()
        return created


class EmbeddedSyncConnection:
    """Stands in for ``Surreal(url)`` where surreal-commands queues a job from
    sync code; it has only the calls used there."""

    def __init__(self, url: str) -> None:
        self._connection = EmbeddedConnection(url)

    def __enter__(self) -> "EmbeddedSyncConnection":
        return self

    def __exit__(self, *_: Any) -> None:
        pass

    def signin(self, vars: Any) -> None:
        pass

    def use(self, namespace: str, database: str) -> None:
        run_in_thread(lambda: self._connection.use(namespace, database))

    def create(self, record: Any, data: Any = None) -> Any:
        return run_in_thread(lambda: self._connection.create(record, data))


def share_with_job_queue() -> None:
    """Make surreal-commands use the shared engine; it opens its own
    connections and has no setting for how."""
    from surreal_commands import repository
    from surreal_commands.core import service

    for module in (repository, service):
        setattr(module, "AsyncSurreal", EmbeddedConnection)
        setattr(module, "Surreal", EmbeddedSyncConnection)
