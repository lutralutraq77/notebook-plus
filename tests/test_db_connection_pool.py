"""Database connections are pooled per event loop (ADR-017)."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from open_notebook.database import repository


class FakeConnection:
    opened = 0

    def __init__(self, url):
        FakeConnection.opened += 1
        self.signin = AsyncMock()
        self.use = AsyncMock()
        self.close = AsyncMock()
        self.recv_task = MagicMock(done=MagicMock(return_value=False))


@pytest.fixture(autouse=True)
def fake_surreal():
    FakeConnection.opened = 0
    with patch.object(repository, "AsyncSurreal", FakeConnection):
        yield
    repository._pools.clear()


@pytest.mark.asyncio
async def test_a_connection_is_signed_in_once_and_reused():
    async with repository.db_connection() as first:
        pass
    async with repository.db_connection() as second:
        pass
    assert second is first
    assert FakeConnection.opened == 1
    first.signin.assert_awaited_once()
    first.close.assert_not_awaited()


@pytest.mark.asyncio
async def test_concurrent_blocks_get_their_own_connections_and_all_return():
    async def borrow():
        async with repository.db_connection() as db:
            await asyncio.sleep(0.01)
            return db

    dbs = await asyncio.gather(*[borrow() for _ in range(3)])
    assert len({id(db) for db in dbs}) == 3
    assert len(repository._idle_connections()) == 3


@pytest.mark.asyncio
async def test_a_failed_block_drops_its_connection():
    with pytest.raises(RuntimeError):
        async with repository.db_connection() as broken:
            raise RuntimeError("transaction conflict")
    broken.close.assert_awaited_once()
    async with repository.db_connection() as fresh:
        assert fresh is not broken


@pytest.mark.asyncio
async def test_closed_and_old_connections_are_replaced():
    async with repository.db_connection() as dead:
        pass
    dead.recv_task.done.return_value = True  # the server closed it
    async with repository.db_connection() as replacement:
        assert replacement is not dead
    dead.close.assert_awaited_once()

    with patch.object(repository.time, "monotonic", return_value=1e12):
        async with repository.db_connection() as renewed:
            assert renewed is not replacement
    replacement.close.assert_awaited_once()


@pytest.mark.asyncio
async def test_the_pool_keeps_at_most_a_few_idle_connections_and_closes_them_on_shutdown():
    async def borrow():
        async with repository.db_connection():
            await asyncio.sleep(0.01)

    await asyncio.gather(*[borrow() for _ in range(repository.POOL_IDLE_MAX + 2)])
    idle = list(repository._idle_connections())
    assert len(idle) == repository.POOL_IDLE_MAX
    await repository.close_idle_connections()
    assert repository._idle_connections() == []
    for db, _ in idle:
        db.close.assert_awaited_once()


@pytest.mark.asyncio
async def test_a_failed_sign_in_closes_the_connection():
    made: list[FakeConnection] = []

    class FailingSignin(FakeConnection):
        def __init__(self, url):
            super().__init__(url)
            self.signin = AsyncMock(side_effect=RuntimeError("bad password"))
            made.append(self)

    with patch.object(repository, "AsyncSurreal", FailingSignin):
        with pytest.raises(RuntimeError, match="bad password"):
            async with repository.db_connection():
                pass
    made[0].close.assert_awaited_once()
