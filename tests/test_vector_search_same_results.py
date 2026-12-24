"""Migration 33 makes fn::vector_search faster; its results must not change."""

import random
from typing import Any

import pytest
from surrealdb import AsyncSurreal, RecordID

from open_notebook.database.async_migrate import AsyncMigrationManager


async def _library(db: Any) -> None:
    rng = random.Random(7)

    def vector(size: int = 4) -> list[float]:
        return [rng.uniform(-1, 1) for _ in range(size)]

    for n in range(2):
        await db.query("CREATE $id SET name = 'n'", {"id": RecordID("notebook", n)})
    for s in range(6):
        source = RecordID("source", s)
        await db.query(
            "CREATE $id SET title = $t, full_text = 'x'", {"id": source, "t": f"S{s}"}
        )
        # Source 5 is in both notebooks.
        for n in {s % 2, 1 if s == 5 else s % 2, 0 if s == 5 else s % 2}:
            await db.query(
                "RELATE $s->reference->$n", {"s": source, "n": RecordID("notebook", n)}
            )
        for i in range(5):
            # Left over from other models: empty and longer vectors are skipped.
            embedding = [] if i == 3 else vector(6 if i == 4 else 4)
            created = await db.query(
                "CREATE source_embedding SET source = $s, order = $i, "
                "content = $c, embedding = $e",
                {"s": source, "i": i, "c": f"chunk {s}.{i}", "e": embedding},
            )
            assert isinstance(created, list), created
        await db.query(
            "CREATE source_insight SET source = $s, insight_type = 'summary', "
            "content = $c, embedding = $e",
            {"s": source, "c": f"insight {s}", "e": vector()},
        )
    for k in range(6):
        note = RecordID("note", k)
        await db.query(
            "CREATE $id SET title = $t, content = $t, embedding = $e",
            {"id": note, "t": f"N{k}", "e": None if k == 0 else vector()},
        )
        await db.query(
            "RELATE $s->artifact->$n", {"s": note, "n": RecordID("notebook", k % 2)}
        )


def _rows(result: Any) -> list[tuple]:
    assert isinstance(result, list), result
    return [
        (
            str(r["id"]),
            str(r["parent_id"]),
            r["title"],
            round(r["similarity"], 9),
            sorted(r["matches"]),
        )
        for r in result
    ]


@pytest.mark.asyncio
async def test_same_results_as_before_migration_33() -> None:
    manager = AsyncMigrationManager()
    db: Any
    async with AsyncSurreal("mem://") as db:
        await db.use("search_regression", "same_results")
        for migration in manager.up_migrations:
            await db.query(migration.sql)
        await _library(db)

        async def search_all() -> list[list[tuple]]:
            found = []
            for scope in (None, [], [RecordID("notebook", 0)]):
                for sources, notes in ((True, True), (True, False), (False, True)):
                    for minimum in (-1.0, 0.3):
                        found.append(
                            _rows(
                                await db.query(
                                    "RETURN fn::vector_search([0.1, 0.9, -0.3, 0.2],"
                                    " 4, $s, $n, $m, $scope);",
                                    {
                                        "s": sources,
                                        "n": notes,
                                        "m": minimum,
                                        "scope": scope,
                                    },
                                )
                            )
                        )
            return found

        after = await search_all()
        await db.query(manager.down_migrations[32].sql)
        assert after == await search_all()
        # Every other search takes any similarity, so it has to find something.
        assert all(after[::2])
