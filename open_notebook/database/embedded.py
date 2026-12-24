"""SurrealDB inside this process: no server and no network port (ADR-022).

Used when SURREAL_URL is ``surrealkv://<folder>``, as the Linux download bundle
sets it. The engine ships with the ``surrealdb`` package. One process at a time
may open a folder, so every connection here shares one engine, and a lock file
keeps other processes out: the engine itself would let them in, and the two
would overwrite each other's data.
"""

import asyncio
import threading
from concurrent.futures import Future
from pathlib import Path
from typing import Any, Callable, Coroutine, Dict, List, TextIO, TypeVar

from surrealdb import AsyncEmbeddedSurrealConnection

SCHEME = "surrealkv://"
JOB_TABLE = "command"

T = TypeVar("T")

_engines: Dict[str, "Engine"] = {}
_open_lock = threading.Lock()
_job_listeners: List[Callable[[], None]] = []


class DatabaseInUse(RuntimeError):
    """Another process has the database folder open."""


def is_embedded(url: str) -> bool:
    return url.startswith(SCHEME)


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


class Engine:
    """One open database folder, used from a thread of its own.

    Only one request runs at a time. The engine would run several side by side,
    but then it sometimes loses a write without an error when two change the
    same record, which the SurrealDB server never does.
    """

    def __init__(self, url: str) -> None:
        self._folder_lock = lock_folder(Path(url[len(SCHEME) :]))
        self._loop = asyncio.new_event_loop()
        self._turn = asyncio.Lock()
        self._thread = threading.Thread(
            target=self._loop.run_forever, name="embedded-database", daemon=True
        )
        self._thread.start()
        try:
            self._db = AsyncEmbeddedSurrealConnection(url)._db
            self.wait_for(self._db.connect)
        except BaseException:
            self._stop()
            raise

    def _submit(self, make: Callable[[], Coroutine[Any, Any, T]]) -> "Future[T]":
        async def main() -> T:
            return await make()  # the engine's calls need the loop to run already

        return asyncio.run_coroutine_threadsafe(main(), self._loop)

    def wait_for(self, make: Callable[[], Coroutine[Any, Any, T]]) -> T:
        """Run a coroutine to its end from sync code, also inside a running loop."""
        return self._submit(make).result()

    async def execute(self, request: bytes) -> bytes:
        async def in_turn() -> bytes:
            async with self._turn:
                return await self._db.execute(request)

        # As with a server, a request that was sent finishes even if its caller
        # is cancelled; otherwise the next one could start beside it.
        return await asyncio.shield(asyncio.wrap_future(self._submit(in_turn)))

    def close(self) -> None:
        async def in_turn() -> None:
            async with self._turn:
                await self._db.close()

        self.wait_for(in_turn)
        self._stop()

    def _stop(self) -> None:
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join()
        self._loop.close()
        self._folder_lock.close()


def _engine(url: str) -> Engine:
    """The process's one engine for this folder, opened on first use."""
    with _open_lock:
        if url not in _engines:
            _engines[url] = Engine(url)
        return _engines[url]


def close_engine(url: str) -> None:
    """Close the folder so that another process can open it."""
    with _open_lock:
        engine = _engines.pop(url, None)
        if engine is not None:
            engine.close()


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
        self.engine = _engine(url)
        self._db: Any = self.engine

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
        self._wait_for = self._connection.engine.wait_for

    def __enter__(self) -> "EmbeddedSyncConnection":
        return self

    def __exit__(self, *_: Any) -> None:
        pass

    def signin(self, vars: Any) -> None:
        pass

    def use(self, namespace: str, database: str) -> None:
        self._wait_for(lambda: self._connection.use(namespace, database))

    def create(self, record: Any, data: Any = None) -> Any:
        return self._wait_for(lambda: self._connection.create(record, data))


def share_with_job_queue() -> None:
    """Make surreal-commands use the shared engine; it opens its own
    connections and has no setting for how."""
    from surreal_commands import repository
    from surreal_commands.core import service

    for module in (repository, service):
        setattr(module, "AsyncSurreal", EmbeddedConnection)
        setattr(module, "Surreal", EmbeddedSyncConnection)
