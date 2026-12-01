"""The sidebar's Quick access: only notebooks the user adds, in the order added."""

from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from surrealdb import AsyncSurreal

from open_notebook.database.async_migrate import AsyncMigrationManager

MIGRATIONS = Path("open_notebook/database/migrations")
PINNED = datetime(2020, 1, 1, tzinfo=timezone.utc)


def test_manager_registers_migration_31() -> None:
    manager = AsyncMigrationManager()
    assert len(manager.up_migrations) >= 31
    assert len(manager.up_migrations) == len(manager.down_migrations)
    assert (
        "quick_access_at ON TABLE notebook TYPE option<datetime>"
        in manager.up_migrations[30].sql
    )
    assert (
        "REMOVE FIELD IF EXISTS quick_access_at ON TABLE notebook"
        in manager.down_migrations[30].sql
    )


async def notebook_row(db: Any) -> dict[str, object]:
    result = await db.query("SELECT * FROM notebook:n;")
    assert isinstance(result, list) and len(result) == 1
    row = result[0]
    assert isinstance(row, dict)
    return row


@pytest.mark.asyncio
async def test_adding_and_removing_stores_the_time_and_leaves_updated_alone() -> None:
    manager = AsyncMigrationManager()
    async with AsyncSurreal("mem://") as db:
        await db.use("quick_access", "notebooks")
        await db.query((MIGRATIONS / "1.surrealql").read_text())
        # last_viewed_at, updated without VALUE, quick_access_at
        for index in (17, 26, 30):
            await db.query(manager.up_migrations[index].sql)
        await db.query(
            "CREATE notebook:n SET name = 'Notebook', updated = d'2020-01-01T00:00:00Z';"
        )

        # A new notebook is not in Quick access.
        assert (await notebook_row(db)).get("quick_access_at") is None

        await db.query("UPDATE notebook:n SET quick_access_at = time::now();")
        row = await notebook_row(db)
        assert row["quick_access_at"] is not None
        assert row["updated"] == PINNED

        await db.query("UPDATE notebook:n SET quick_access_at = NONE;")
        assert (await notebook_row(db)).get("quick_access_at") is None


@pytest.fixture
def client() -> TestClient:
    from api.main import app

    return TestClient(app)


def _notebook() -> MagicMock:
    notebook = MagicMock(
        id="notebook:n", archived=False, created="", updated="", description=""
    )
    notebook.name = "MATH201"
    notebook.save = AsyncMock()
    return notebook


@pytest.mark.parametrize(
    "payload,query,saved",
    [
        ({"quick_access": True}, "SET quick_access_at = time::now()", False),
        ({"quick_access": False}, "SET quick_access_at = NONE", False),
        (
            {"name": "Analysis", "quick_access": True},
            "SET quick_access_at = time::now()",
            True,
        ),
    ],
)
def test_update_adds_or_removes_without_saving_other_fields(
    client, payload, query, saved
) -> None:
    notebook = _notebook()
    row = {
        "id": "notebook:n",
        "name": "MATH201",
        "quick_access_at": "2026-12-01T03:00:00Z",
    }
    repo = AsyncMock(return_value=[row])
    with (
        patch("api.routers.notebooks.Notebook.get", AsyncMock(return_value=notebook)),
        patch("api.routers.notebooks.repo_query", repo),
    ):
        response = client.put("/api/notebooks/notebook:n", json=payload)
    assert response.status_code == 200, response.text
    assert response.json()["quick_access_at"] == "2026-12-01T03:00:00Z"
    assert any(query in call.args[0] for call in repo.call_args_list)
    assert notebook.save.await_count == (1 if saved else 0)
