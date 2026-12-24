"""Converting and compacting the in-process database's folder (ADR-023)."""

import asyncio
import json
import sys
from pathlib import Path

import pytest

from open_notebook.database import embedded, embedded_store

# As `surreal export` writes it, with a relation table and a multi-line function.
EXPORT = r"""-- ------------------------------
-- OPTION
-- ------------------------------
OPTION IMPORT;
DEFINE FUNCTION fn::first() {
RETURN (SELECT * FROM note
 LIMIT 1);
} PERMISSIONS FULL;
DEFINE TABLE note TYPE ANY SCHEMALESS PERMISSIONS NONE;
DEFINE FIELD title ON note TYPE string PERMISSIONS FULL;
DEFINE EVENT gone ON note WHEN $event = "CREATE" THEN (CREATE log);
INSERT [ { id: note:a, title: 'line\nbreak; INSERT [ é 日本', n: 1.5dec, at: d'2026-12-24T18:45:12.179535427Z', no: NULL }, { id: note:⟨b c⟩, title: "it's" } ];
INSERT [ { id: note:c, title: 'third', vector: [0.1f, 0.30000000000000004f] } ];
DEFINE TABLE empty TYPE ANY SCHEMALESS PERMISSIONS NONE;
DEFINE TABLE notebook TYPE ANY SCHEMALESS PERMISSIONS NONE;
INSERT [ { id: notebook:n } ];
DEFINE TABLE artifact TYPE RELATION SCHEMALESS PERMISSIONS NONE;
DEFINE FIELD in ON artifact TYPE record PERMISSIONS FULL;
DEFINE FIELD out ON artifact TYPE record PERMISSIONS FULL;
INSERT RELATION [ { __: true, id: artifact:x, in: note:a, out: notebook:n } ];
"""
COUNTS = {"note": 3, "notebook": 1, "artifact": 1, "empty": 0}


@pytest.fixture(autouse=True)
def names(monkeypatch):
    monkeypatch.setenv("SURREAL_NAMESPACE", "test")
    monkeypatch.setenv("SURREAL_DATABASE", "test")


@pytest.fixture
def data(tmp_path):
    (tmp_path / embedded_store.OLD_NAME).mkdir()
    (tmp_path / embedded_store.OLD_NAME / "CURRENT").write_text("old data")
    return tmp_path


def surreal(folder: Path, counts=COUNTS, export=EXPORT, fail="") -> Path:
    """Answers `export` and `sql` as the real program does for this export."""
    program = folder / "surreal"
    counted = [[{"count": n}] if n else [] for n in counts.values()]
    program.write_text(
        f"#!{sys.executable}\n"
        "import json, os, sys\n"
        f"with open({str(folder / 'calls')!r}, 'a') as calls:\n"
        "    batch = os.environ.get('SURREAL_EXPORT_BATCH_SIZE')\n"
        "    print(json.dumps([batch, *sys.argv[1:]]), file=calls)\n"
        f"if {fail!r}: sys.exit({fail!r})\n"
        # The real program insists on a password when it sees this one.
        "if os.environ.get('SURREAL_USER'): sys.exit('--password is missing')\n"
        "if sys.argv[1] == 'export':\n"
        f"    open(sys.argv[-1], 'w', encoding='utf-8').write({export!r})\n"
        "elif 'INFO FOR DB' in sys.stdin.read():\n"
        f"    print({json.dumps([{'tables': dict.fromkeys(counts, '')}])!r})\n"
        "else:\n"
        f"    print({json.dumps([rows for _, rows in sorted(zip(counts, counted))])!r})\n"
    )
    program.chmod(0o755)
    return program


def contents(folder: Path):
    """Every row and definition, as text the engine itself writes."""

    async def read():
        db = await embedded_store._open(folder)
        try:
            [info] = await embedded_store._run(db, "INFO FOR DB")
            found = {"functions": info["functions"], "tables": info["tables"]}
            for table in info["tables"]:
                [rows, parts] = await embedded_store._run(
                    db,
                    f"SELECT VALUE <string>$this FROM {table}; INFO FOR TABLE {table}",
                )
                found[table] = (sorted(rows), parts["fields"], parts["events"])
            return found
        finally:
            await db.close()

    return asyncio.run(read())


def test_old_notebooks_are_converted_once_and_kept(data, monkeypatch, capsys):
    monkeypatch.setenv("SURREAL_USER", "root")  # app/.env has it
    embedded_store.prepare(data, surreal(data))
    assert "5 records" in capsys.readouterr().out
    found = contents(data / embedded_store.NAME)
    assert len(found["note"][0]) == 3
    # The engine writes the line break as it is.
    assert "'line\nbreak; INSERT [ é 日本'" in found["note"][0][0]
    assert "1.5dec" in found["note"][0][0]
    assert "no: NULL" in found["note"][0][0]
    assert "2026-12-24T18:45:12.179535427Z" in found["note"][0][0]
    assert "0.30000000000000004f" in "".join(found["note"][0])
    assert "in: note:a" in found["artifact"][0][0]
    assert "log" not in found["tables"], "an event ran during the import"
    assert "LIMIT 1" in found["functions"]["first"]
    assert (data / embedded_store.OLD_NAME / "CURRENT").read_text() == "old data"

    # Later starts leave it alone.
    embedded_store.prepare(data, surreal(data, fail="must not run"))
    assert contents(data / embedded_store.NAME) == found


@pytest.mark.parametrize(
    "problem, message",
    [
        ({"fail": "LOCK held"}, "LOCK held"),
        ({"counts": {**COUNTS, "note": 4}}, "incomplete"),
        ({"counts": {**COUNTS, "source": 2}}, "incomplete"),
        ({"export": EXPORT + "INSERT [ { broken;\n"}, "Parse error"),
    ],
)
def test_a_problem_leaves_the_old_notebooks_in_use(data, problem, message):
    with pytest.raises(embedded_store.StoreError, match=message):
        embedded_store.prepare(data, surreal(data, **problem))
    assert not (data / embedded_store.NAME).exists()
    # And the next start tries again.
    embedded_store.prepare(data, surreal(data))
    assert len(contents(data / embedded_store.NAME)["note"][0]) == 3


def test_an_old_record_that_no_longer_fits_its_field_still_comes_along(data):
    export = EXPORT.replace("title: 'third'", "title: 3")
    embedded_store.prepare(data, surreal(data, export=export))
    assert "title: 3" in "".join(contents(data / embedded_store.NAME)["note"][0])


def test_the_old_database_is_read_without_a_server(data):
    embedded_store.prepare(data, surreal(data))
    calls = [json.loads(line) for line in (data / "calls").read_text().splitlines()]
    where = ["--endpoint", f"rocksdb:{data / embedded_store.OLD_NAME}"]
    where += ["--namespace", "test", "--database", "test"]
    [export, tables, counts] = calls
    assert export[:-1] == ["50", "export", "--log", "error", *where]
    assert tables == counts
    assert tables[1:] == ["sql", "--log", "none", "--json", "--hide-welcome", *where]


def test_a_missing_record_is_named(data):
    with pytest.raises(embedded_store.StoreError, match=r"\{'note': \(4, 3\)\}"):
        embedded_store.prepare(data, surreal(data, counts={**COUNTS, "note": 4}))


def test_a_new_install_has_nothing_to_convert(tmp_path):
    embedded_store.prepare(tmp_path, tmp_path / "no-such-program")
    assert not (tmp_path / embedded_store.NAME).exists()


def test_compacting_frees_space_and_keeps_everything(data, monkeypatch):
    embedded_store.prepare(data, surreal(data))
    folder = data / embedded_store.NAME

    async def edit_a_lot():
        db = await embedded_store._open(folder)
        for i in range(40):
            await embedded_store._run(
                db, f"UPDATE note:c SET big = '{str(i % 10) * 20000}'"
            )
        await db.close()

    asyncio.run(edit_a_lot())
    before, size = contents(folder), embedded_store.folder_bytes(folder)
    assert not embedded_store.needs_compacting(folder), "small folders don't matter"
    monkeypatch.setattr(embedded_store, "COMPACT_MIN_BYTES", 100_000)
    embedded_store.prepare(data, data / "no-such-program")
    assert contents(folder) == before
    assert embedded_store.folder_bytes(folder) < size / 3
    assert not embedded_store.needs_compacting(folder)


def test_odd_line_ends_survive_converting_and_compacting(data, monkeypatch):
    export = EXPORT.replace("'third'", "'one\rtwo'")
    embedded_store.prepare(data, surreal(data, export=export))
    folder = data / embedded_store.NAME
    before = contents(folder)
    assert "one\rtwo" in "".join(before["note"][0]).replace("\\r", "\r")
    embedded_store.compact(folder)
    assert contents(folder) == before


def test_a_compaction_that_cannot_be_swapped_in_changes_nothing(
    data, monkeypatch, capsys
):
    embedded_store.prepare(data, surreal(data))
    folder = data / embedded_store.NAME
    before = contents(folder)
    rename = Path.rename

    def fail_for_the_copy(self, target):
        if self.name.endswith(".partial"):
            raise OSError("disk trouble")
        return rename(self, target)

    monkeypatch.setattr(embedded_store, "COMPACT_MIN_BYTES", 1)
    Path(f"{folder}.size").unlink()
    monkeypatch.setattr(Path, "rename", fail_for_the_copy)
    embedded_store.prepare(data, data / "no-such-program")
    assert "disk trouble" in capsys.readouterr().out
    assert contents(folder) == before
    assert not Path(f"{folder}.before").exists()


def test_a_database_made_after_a_cut_off_swap_does_not_replace_yours(data):
    embedded_store.prepare(data, surreal(data))
    folder = data / embedded_store.NAME
    before = contents(folder)
    folder.rename(f"{folder}.before")
    Path(f"{folder}.partial").mkdir()
    folder.mkdir()
    embedded_store.prepare(data, data / "no-such-program")
    assert contents(folder) == before
    assert len(list(data.glob("*.replaced-*"))) == 1


def fill(folder: Path, statement: str) -> None:
    async def run():
        db = await embedded_store._open(folder)
        await embedded_store._run(db, statement)
        await db.close()

    asyncio.run(run())


def test_old_notebooks_copied_in_after_a_first_start_are_found(data):
    folder = data / embedded_store.NAME
    fill(folder, "CREATE model:default SET name = 'made at the first start'")
    embedded_store.prepare(data, surreal(data))
    assert len(contents(folder)["note"][0]) == 3
    [aside] = data.glob("*.replaced-*")
    assert "model" in contents(aside)["tables"]


@pytest.mark.parametrize("table", ["notebook", "source", "note"])
def test_two_sets_of_notebooks_are_never_mixed_or_hidden(data, table):
    folder = data / embedded_store.NAME
    fill(folder, f"CREATE {table}:new")
    before = contents(folder)
    with pytest.raises(embedded_store.StoreError, match="two sets of notebooks"):
        embedded_store.prepare(data, surreal(data))
    assert contents(folder) == before


def test_other_old_notebooks_copied_over_converted_ones_are_noticed(data):
    embedded_store.prepare(data, surreal(data))
    (data / embedded_store.OLD_NAME / "CURRENT").write_text("other old data")
    with pytest.raises(embedded_store.StoreError, match="two sets of notebooks"):
        embedded_store.prepare(data, surreal(data))


def test_a_compaction_cut_off_during_the_swap_is_undone(data):
    embedded_store.prepare(data, surreal(data))
    folder = data / embedded_store.NAME
    before = contents(folder)
    folder.rename(f"{folder}.before")
    Path(f"{folder}.partial").mkdir()
    embedded_store.prepare(data, data / "no-such-program")
    assert contents(folder) == before
    assert not Path(f"{folder}.before").exists()
    assert not Path(f"{folder}.partial").exists()


def test_it_waits_for_no_one_when_the_folder_is_in_use(data):
    with embedded.lock_folder(data / embedded_store.NAME):
        with pytest.raises(embedded.DatabaseInUse):
            embedded_store.prepare(data, surreal(data))
