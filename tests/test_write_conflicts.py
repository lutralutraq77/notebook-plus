"""Writes that lose to another write to the same record are repeated in place."""

from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, patch

import pytest

from open_notebook.database import repository

CONFLICT = (
    "The query was not executed due to a failed transaction. Failed to commit "
    "transaction due to a read or write conflict. This transaction can be retried"
)
ROW = [{"id": "source:a", "title": "A"}]

WRITES = {
    "update": lambda: repository.repo_update("source", "source:a", {"title": "A"}),
    "upsert": lambda: repository.repo_upsert("source", "source:a", {"title": "A"}),
    "relate": lambda: repository.repo_relate("source:a", "reference", "notebook:b"),
    "create": lambda: repository.repo_create("source", {"title": "A"}),
    "insert": lambda: repository.repo_insert("source", [{"title": "A"}]),
}


@pytest.fixture
def connection():
    """A database connection whose replies each test sets."""
    fake = AsyncMock()
    fake.insert = fake.query  # one list of replies for both ways of writing

    @asynccontextmanager
    async def lend():
        yield fake

    with (
        patch.object(repository, "db_connection", lend),
        patch.object(repository, "CONFLICT_WAIT_SECONDS", 0),
    ):
        yield fake


@pytest.mark.asyncio
@pytest.mark.parametrize("write", WRITES.values(), ids=WRITES.keys())
async def test_a_conflicting_write_is_repeated(connection, write):
    connection.query.side_effect = [CONFLICT, CONFLICT, ROW]
    assert await write() == ROW
    assert connection.query.await_count == 3


@pytest.mark.asyncio
@pytest.mark.parametrize("write", WRITES.values(), ids=WRITES.keys())
async def test_a_lasting_conflict_is_raised_for_the_job_to_retry(connection, write):
    connection.query.return_value = CONFLICT
    with pytest.raises(RuntimeError) as error:
        await write()
    assert repository.is_transaction_conflict(error.value)
    assert connection.query.await_count == repository.CONFLICT_MAX_ATTEMPTS


@pytest.mark.asyncio
@pytest.mark.parametrize("write", WRITES.values(), ids=WRITES.keys())
async def test_other_errors_are_not_repeated(connection, write):
    connection.query.return_value = "Database index `x` already contains 'a'"
    with pytest.raises(RuntimeError):
        await write()
    assert connection.query.await_count == 1


@pytest.mark.asyncio
async def test_queries_of_unknown_content_are_not_repeated(connection):
    connection.query.return_value = CONFLICT
    with pytest.raises(RuntimeError):
        await repository.repo_query("CREATE a; CREATE b;")
    assert connection.query.await_count == 1
