"""Re-indexing (rebuild embeddings) must not mark notes or insights as edited."""

from datetime import datetime, timezone
from pathlib import Path

import pytest
from surrealdb import AsyncSurreal, RecordID

from open_notebook.database.async_migrate import AsyncMigrationManager

MIGRATIONS = Path("open_notebook/database/migrations")
PINNED = datetime(2020, 1, 1, tzinfo=timezone.utc)
TABLES = (("note", "n"), ("source_insight", "i"))


def record(value: object) -> dict[str, object]:
    assert isinstance(value, list) and len(value) == 1
    row = value[0]
    assert isinstance(row, dict)
    return row


def test_manager_registers_migration_32() -> None:
    manager = AsyncMigrationManager()
    assert len(manager.up_migrations) >= 32
    assert len(manager.up_migrations) == len(manager.down_migrations)
    for table, _ in TABLES:
        assert (
            f"DEFINE FIELD OVERWRITE updated ON TABLE {table} DEFAULT time::now();"
            in manager.up_migrations[31].sql
        )
        assert (
            f"DEFINE FIELD OVERWRITE updated ON TABLE {table} "
            "DEFAULT time::now() VALUE time::now();" in manager.down_migrations[31].sql
        )


@pytest.mark.asyncio
async def test_writing_an_embedding_keeps_updated() -> None:
    """The embed command's UPDATE leaves a pinned updated in place, an edit
    through repo_update still sets it, and rolling back restores the bump."""
    manager = AsyncMigrationManager()
    async with AsyncSurreal("mem://") as db:
        await db.use("embedding_regression", "updated")

        async def embed(table: str, key: str) -> dict[str, object]:
            await db.query(
                f'UPDATE {table}:{key} SET updated = d"2020-01-01T00:00:00Z";'
            )
            # What commands/embedding_commands.py runs
            return record(
                await db.query(
                    "UPDATE $record_id SET embedding = $embedding",
                    {"record_id": RecordID(table, key), "embedding": [0.1, 0.2]},
                )
            )

        await db.query((MIGRATIONS / "1.surrealql").read_text())
        await db.query(manager.up_migrations[18].sql)  # migration 19: insights
        await db.query(
            "CREATE note:n SET title = 'Note', content = 'x', embedding = [];"
        )
        await db.query("CREATE source:s SET title = 'Source';")
        await db.query(
            "CREATE source_insight:i SET source = source:s, insight_type = 't', "
            "content = 'x', embedding = [];"
        )

        await db.query(manager.up_migrations[31].sql)
        for table, key in TABLES:
            row = await embed(table, key)
            assert row["updated"] == PINNED
            assert row["embedding"] == [0.1, 0.2]

        # An edit sets updated explicitly (as repo_update does), so it still moves.
        edited = record(
            await db.query(
                "UPDATE note:n SET content = 'edited', updated = time::now();"
            )
        )
        assert edited["updated"] != PINNED

        await db.query(manager.down_migrations[31].sql)
        for table, key in TABLES:
            row = await embed(table, key)
            assert row["updated"] != PINNED
