import asyncio
import os
import random
import re
import threading
import time
import weakref
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple, TypeVar, Union

from loguru import logger
from surrealdb import AsyncSurreal, RecordID  # type: ignore
from surrealdb.data.types.table import Table  # type: ignore

from open_notebook.database import embedded
from open_notebook.exceptions import DatabaseOperationError
from open_notebook.utils.proxy import ensure_internal_no_proxy

# Keep the internal SurrealDB websocket out of any configured HTTP proxy
# (issue #1160). Runs at import time - i.e. before any db_connection() can be
# opened - so it protects every entrypoint (API + worker) that touches the DB.
ensure_internal_no_proxy()

T = TypeVar("T", Dict[str, Any], List[Dict[str, Any]])

# Bare SurrealDB table/relation identifier: no ':', whitespace, or query
# syntax. Used to validate the parts of RELATE/UPSERT/UPDATE that name a
# table or edge-relation and therefore can't be bound as a query parameter
# (SurrealQL only allows binding record/table *values*, not identifiers in
# that position).
_IDENTIFIER_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")


def _ensure_safe_identifier(value: str, kind: str) -> str:
    """Validate a table/relationship name before it is interpolated into a query."""
    if not isinstance(value, str) or not _IDENTIFIER_RE.match(value):
        raise ValueError(f"Invalid {kind} name: {value!r}")
    return value


def _get_env_or_default(name: str, default: str) -> str:
    value = os.getenv(name)
    return value if value else default


def get_database_url() -> str:
    """Get database URL with backward compatibility"""
    surreal_url = os.getenv("SURREAL_URL")
    if surreal_url:
        return surreal_url

    # Fallback to the legacy variables. SURREAL_ADDRESS may already carry the
    # port ("host:8000", "[::1]:8000"); SURREAL_PORT only applies when it doesn't.
    address = os.getenv("SURREAL_ADDRESS", "localhost")
    if ":" not in address.rsplit("]", 1)[-1]:
        address = f"{address}:{os.getenv('SURREAL_PORT', '8000')}"
    return f"ws://{address}/rpc"


def get_database_password() -> str:
    """Get password with backward compatibility"""
    return os.getenv("SURREAL_PASSWORD") or os.getenv("SURREAL_PASS") or "root"


def get_database_namespace() -> str:
    """Get configured SurrealDB namespace."""
    return _get_env_or_default("SURREAL_NAMESPACE", "open_notebook")


def get_database_name() -> str:
    """Get configured SurrealDB database name."""
    return _get_env_or_default("SURREAL_DATABASE", "open_notebook")


def apply_database_defaults() -> None:
    """Give the job queue Open Notebook's namespace and database defaults.

    surreal-commands stores the ``command`` records and defaults both
    settings to ``test``, while Open Notebook defaults them to
    ``open_notebook``. With the variables unset the two used different
    databases, and every read of ``command`` through Open Notebook's own
    connection (the sources list, podcast episode status) found nothing
    (#1466). Writing the resolved values back keeps an explicitly set value
    and makes both libraries read the same one. surreal-commands reads the
    environment when it first connects, so this runs once at startup, in the
    API and in the worker.
    """
    os.environ["SURREAL_NAMESPACE"] = get_database_namespace()
    os.environ["SURREAL_DATABASE"] = get_database_name()
    if embedded.is_embedded(get_database_url()):
        embedded.share_with_job_queue()


def parse_record_ids(obj: Any) -> Any:
    """Recursively parse and convert RecordIDs into strings."""
    if isinstance(obj, dict):
        return {k: parse_record_ids(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [parse_record_ids(item) for item in obj]
    elif isinstance(obj, RecordID):
        return str(obj)
    return obj


def ensure_record_id(value: Union[str, RecordID]) -> RecordID:
    """Ensure a value is a RecordID.

    Normalises double-prefixed IDs like ``source:source:xyz`` down to
    ``source:xyz`` because LLM outputs occasionally emit citations that
    re-prepend the type prefix (e.g. `[source:source:abc]`). Without this,
    the fetch endpoint would receive a malformed ID and 404.
    """
    if isinstance(value, RecordID):
        return value
    if isinstance(value, str) and ":" in value:
        table, _, rest = value.partition(":")
        while rest.startswith(f"{table}:"):
            rest = rest[len(table) + 1 :]
        value = f"{table}:{rest}"
    return RecordID.parse(value)


# Connections are reused (ADR-017). Opening one costs about 40 ms, nearly all
# of it SurrealDB checking the password with a deliberately slow hash, while a
# query on an open connection takes under a millisecond. Each event loop (the
# API's, and the embedded worker's in its own thread) keeps a few signed-in
# connections; each `db_connection()` block borrows one for its duration.
POOL_IDLE_MAX = 8
# Sessions are renewed every few minutes rather than trusted indefinitely.
POOL_MAX_AGE_SECONDS = 300.0

_Idle = List[Tuple[Any, float]]
_pools: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, _Idle]" = (
    weakref.WeakKeyDictionary()
)
_pools_lock = threading.Lock()


def _idle_connections() -> _Idle:
    loop = asyncio.get_running_loop()
    with _pools_lock:
        return _pools.setdefault(loop, [])


def _alive(db: Any) -> bool:
    """False once the server has closed a WebSocket connection (its reader
    task ends then). Other connection kinds have no reader and count as alive."""
    task = getattr(db, "recv_task", None)
    return task is None or not task.done()


async def _close_quietly(db: Any) -> None:
    try:
        await db.close()
    except Exception as e:  # a broken connection may fail to close cleanly
        logger.debug(f"Closing a database connection failed: {e}")


async def _open_connection() -> Any:
    url = get_database_url()
    db: Any = (
        embedded.EmbeddedConnection(url)
        if embedded.is_embedded(url)
        else AsyncSurreal(url)
    )
    try:
        await db.signin(
            {
                "username": os.environ.get("SURREAL_USER"),
                "password": get_database_password(),
            }
        )
        await db.use(get_database_namespace(), get_database_name())
    except BaseException:
        await _close_quietly(db)
        raise
    return db


@asynccontextmanager
async def db_connection():
    """A signed-in connection, lent for the block and returned to the pool
    afterwards. A block that raises gives up its connection instead."""
    idle = _idle_connections()
    now = time.monotonic()
    db: Any = None
    opened = now
    while idle:
        candidate, candidate_opened = idle.pop()
        if _alive(candidate) and now - candidate_opened < POOL_MAX_AGE_SECONDS:
            db, opened = candidate, candidate_opened
            break
        await _close_quietly(candidate)
    if db is None:
        db = await _open_connection()
    reusable = False
    try:
        yield db
        reusable = True
    finally:
        if reusable and _alive(db) and len(idle) < POOL_IDLE_MAX:
            idle.append((db, opened))
        else:
            await _close_quietly(db)


async def close_idle_connections() -> None:
    """Close this event loop's pooled connections (on shutdown)."""
    idle = _idle_connections()
    while idle:
        db, _ = idle.pop()
        await _close_quietly(db)


# Two writes to one record at the same moment: SurrealDB rolls one back and says
# it can be retried. The other write takes milliseconds, so a few short waits
# (about 2 seconds in all) get past it. Raising instead would make a background
# job start over, reading its PDF again after a wait of seconds or minutes.
CONFLICT_MAX_ATTEMPTS = 8
CONFLICT_WAIT_SECONDS = 0.02
CONFLICT_MAX_WAIT_SECONDS = 0.5

R = TypeVar("R")


def is_transaction_conflict(error: BaseException) -> bool:
    """True if SurrealDB rejected the query with a retryable transaction conflict.

    Checks the wrapped cause too: ObjectModel.delete() re-raises DB errors as a
    generic DatabaseOperationError.
    """
    cause = error.__cause__ or error.__context__
    return any("can be retried" in str(err).lower() for err in (error, cause) if err)


async def _retry_on_conflict(write: Callable[[], Awaitable[R]]) -> R:
    """Run a write again when it loses to another one. Only for writes of a
    single statement: nothing of a rolled-back statement is stored."""
    attempt = 1
    while True:
        try:
            return await write()
        except Exception as e:
            if attempt >= CONFLICT_MAX_ATTEMPTS or not is_transaction_conflict(e):
                raise
        wait = min(CONFLICT_WAIT_SECONDS * 2**attempt, CONFLICT_MAX_WAIT_SECONDS)
        await asyncio.sleep(wait * random.uniform(0.5, 1))
        attempt += 1


async def repo_query(
    query_str: str, vars: Optional[Dict[str, Any]] = None
) -> List[Dict[str, Any]]:
    """Execute a SurrealQL query and return the results"""

    async with db_connection() as connection:
        try:
            result = parse_record_ids(await connection.query(query_str, vars))
            if isinstance(result, str):
                raise RuntimeError(result)
            return result
        except RuntimeError as e:
            # RuntimeError is raised for retriable transaction conflicts - log at debug to avoid noise
            logger.debug(str(e))
            raise
        except Exception as e:
            logger.exception(e)
            raise


async def repo_create(table: str, data: Dict[str, Any]) -> Dict[str, Any]:
    """Create a new record in the specified table"""
    # Remove 'id' attribute if it exists in data
    data.pop("id", None)
    data["created"] = datetime.now(timezone.utc)
    data["updated"] = datetime.now(timezone.utc)

    async def write() -> Any:
        async with db_connection() as connection:
            result = parse_record_ids(await connection.insert(table, data))
            # SurrealDB may return a string error message instead of the expected record
            if isinstance(result, str):
                raise RuntimeError(result)
            return result

    try:
        return await _retry_on_conflict(write)
    except RuntimeError as e:
        logger.error(str(e))
        raise
    except Exception as e:
        logger.exception(e)
        raise RuntimeError("Failed to create record")


async def repo_relate(
    source: Union[str, RecordID],
    relationship: str,
    target: Union[str, RecordID],
    data: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """Create a relationship between two records with optional data"""
    if data is None:
        data = {}
    # relationship is an edge-table name, not a record value, so it can't be
    # bound as a query parameter; validate it against an identifier allowlist
    # instead of trusting the caller. source/target are always bound.
    _ensure_safe_identifier(relationship, "relationship")
    query = f"RELATE $source->{relationship}->$target CONTENT $data;"
    # logger.debug(f"Relate query: {query}")

    variables = {
        "source": ensure_record_id(source),
        "target": ensure_record_id(target),
        "data": data,
    }
    return await _retry_on_conflict(lambda: repo_query(query, variables))


async def repo_upsert(
    table: str, id: Optional[str], data: Dict[str, Any], add_timestamp: bool = False
) -> List[Dict[str, Any]]:
    """Create or update a record in the specified table"""
    data.pop("id", None)
    if add_timestamp:
        data["updated"] = datetime.now(timezone.utc)
    _ensure_safe_identifier(table, "table")
    target: Union[RecordID, Table] = ensure_record_id(id) if id else Table(table)
    query = "UPSERT $target MERGE $data;"
    return await _retry_on_conflict(
        lambda: repo_query(query, {"target": target, "data": data})
    )


async def repo_update(
    table: str, id: Union[str, RecordID], data: Dict[str, Any]
) -> List[Dict[str, Any]]:
    """Update an existing record by table and id"""
    # If id already contains the table name, use it as is
    try:
        _ensure_safe_identifier(table, "table")
        if isinstance(id, RecordID):
            record_id: RecordID = id
        elif ":" in id and id.startswith(f"{table}:"):
            record_id = ensure_record_id(id)
        else:
            record_id = RecordID(table, id)
        data.pop("id", None)
        if "created" in data and isinstance(data["created"], str):
            data["created"] = datetime.fromisoformat(data["created"])
        data["updated"] = datetime.now(timezone.utc)
        query = "UPDATE $target MERGE $data;"
        # logger.debug(f"Update query: {query}")
        result = await _retry_on_conflict(
            lambda: repo_query(query, {"target": record_id, "data": data})
        )
        # if isinstance(result, list):
        #     return [_return_data(item) for item in result]
        return parse_record_ids(result)
    except Exception as e:
        raise RuntimeError(f"Failed to update record: {str(e)}")


async def repo_delete(record_id: Union[str, RecordID]):
    """Delete a record by record id"""

    try:
        async with db_connection() as connection:
            result = await connection.delete(ensure_record_id(record_id))
    except Exception as e:
        logger.exception(e)
        raise RuntimeError(f"Failed to delete record: {str(e)}")
    # SurrealDB may return a string error message (e.g. a retriable transaction
    # conflict) instead of raising; don't report that as a successful delete
    if isinstance(result, str):
        logger.debug(result)
        raise DatabaseOperationError(f"Failed to delete record: {result}")
    return result


async def repo_insert(
    table: str,
    data: List[Dict[str, Any]],
    batch_size: int = 50,
) -> List[Dict[str, Any]]:
    """Insert records in bounded batches using a single database connection."""
    if not data:
        return []
    if isinstance(data, dict):
        data = [data]

    results = []
    if batch_size <= 0:
        raise ValueError("batch_size must be greater than zero")
    async with db_connection() as connection:
        for i in range(0, len(data), batch_size):
            chunk = data[i : i + batch_size]

            async def write(chunk: List[Dict[str, Any]] = chunk) -> Any:
                result = parse_record_ids(await connection.insert(table, chunk))
                # SurrealDB may return a string error message instead of the expected records
                if isinstance(result, str):
                    raise RuntimeError(result)
                return result

            try:
                result = await _retry_on_conflict(write)
                if isinstance(result, list):
                    results.extend(result)
                elif result is not None:
                    results.append(result)
            except RuntimeError as e:
                # Log transaction conflicts at debug level (they are expected during concurrent operations)
                error_str = str(e).lower()
                if "transaction" in error_str or "conflict" in error_str:
                    logger.debug(str(e))
                else:
                    logger.error(str(e))
                raise
            except Exception as e:
                logger.exception(e)
                raise RuntimeError("Failed to create record")
    return results
