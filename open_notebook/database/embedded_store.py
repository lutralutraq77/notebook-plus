"""Prepare the in-process database's folder before the app opens it (ADR-023).

    python -m open_notebook.database.embedded_store <data folder> <surreal program>

Two jobs, both done by writing a fresh copy next to the old one and swapping it
in only once it is complete:

- **Convert**: earlier versions kept the notebooks in RocksDB, a format the
  in-process engine can't read (it would show an empty database, without an
  error). The bundled SurrealDB program exports them, without a port, and the
  old folder stays as it was.
- **Compact**: the in-process engine never frees what was overwritten or
  deleted, so a much-edited folder is rewritten now and then.
"""

import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, TextIO

from surrealdb import AsyncEmbeddedSurrealConnection

from open_notebook.database.embedded import SCHEME, DatabaseInUse, lock_folder
from open_notebook.database.repository import (
    get_database_name,
    get_database_namespace,
)

OLD_NAME = "notebook-plus.db"
NAME = "notebook-plus.kv"
CONVERTED = "notebook-plus.converted"  # which old files were converted
USER_TABLES = ("notebook", "source", "note")
BATCH = 50
# Compact when the folder is this large and has grown this much since last time.
COMPACT_MIN_BYTES = 300_000_000
COMPACT_GROWTH = 3


class StoreError(RuntimeError):
    """The copy isn't complete; nothing was changed."""


def folder_bytes(folder: Path) -> int:
    return sum(f.stat().st_size for f in folder.rglob("*") if f.is_file())


def files_in(folder: Path) -> Dict[str, int]:
    """Names and sizes: enough to tell one old database from another, also
    after copying it. The launcher compares the same (without this module)."""
    return {f.name: f.stat().st_size for f in sorted(folder.iterdir()) if f.is_file()}


async def _open(folder: Path) -> AsyncEmbeddedSurrealConnection:
    db = AsyncEmbeddedSurrealConnection(f"{SCHEME}{folder}")
    await db.connect()
    await db.use(get_database_namespace(), get_database_name())
    return db


async def _run(db: Any, statements: str) -> List[Any]:
    """Run statements and return each one's result. The SDK's own ``query``
    reports only the first statement, errors included."""
    try:
        response = await db.query_raw(statements)
    except RuntimeError as e:  # the engine's own errors, such as a parse error
        raise StoreError(str(e)) from e
    if response.get("error"):
        raise StoreError(str(response["error"]))
    results = []
    for part in response["result"]:
        if part["status"] != "OK":
            raise StoreError(str(part["result"]))
        results.append(part["result"])
    return results


async def _count_rows(db: Any) -> Dict[str, int]:
    [info] = await _run(db, "INFO FOR DB")
    counts = {}
    for table in info["tables"]:
        [rows] = await _run(db, f"SELECT count() FROM `{table}` GROUP ALL")
        counts[table] = rows[0]["count"] if rows else 0
    return counts


async def _load(folder: Path, lines: Iterable[str]) -> Dict[str, int]:
    """Fill a new database from SurrealQL as `surreal export` writes it: each
    INSERT on a line of its own, definitions over one or more lines."""
    db = await _open(folder)
    try:
        definitions: List[str] = []

        async def define() -> None:
            if "".join(definitions).strip():
                await _run(db, "OPTION IMPORT;\n" + "".join(definitions))
            definitions.clear()

        for line in lines:
            if line.startswith(("INSERT [", "INSERT RELATION [")):
                await define()
                # OPTION IMPORT: no events, and values stay as they are.
                await _run(db, "OPTION IMPORT;\n" + line)
            elif line.startswith("DEFINE FIELD "):
                # A relation table already has its `in` and `out`.
                definitions.append(line.replace("FIELD", "FIELD OVERWRITE", 1))
            elif not line.startswith(("--", "OPTION IMPORT;")):
                definitions.append(line)
        await define()
        return await _count_rows(db)
    finally:
        await db.close()


async def _dump(folder: Path, out: TextIO) -> Dict[str, int]:
    """Write an in-process database as the same kind of SurrealQL."""
    db = await _open(folder)
    try:
        [info] = await _run(db, "INFO FOR DB")
        for kind in ("params", "functions", "analyzers"):
            out.writelines(f"{text};\n" for text in info[kind].values())
        for table, definition in info["tables"].items():
            out.write(f"{definition};\n")
            [parts] = await _run(db, f"INFO FOR TABLE `{table}`")
            for kind in ("fields", "indexes", "events"):
                out.writelines(f"{text};\n" for text in parts[kind].values())
            relation = " RELATION" if "TYPE RELATION" in definition else ""
            [ids] = await _run(db, f"SELECT VALUE <string>id FROM `{table}`")
            for start in range(0, len(ids), BATCH):
                batch = ", ".join(ids[start : start + BATCH])
                [rows] = await _run(db, f"SELECT VALUE <string>$this FROM [{batch}]")
                # A line break can only be inside a string, where \n means the same.
                text = ", ".join(rows).replace("\r", "\\r").replace("\n", "\\n")
                out.write(f"INSERT{relation} [ {text} ];\n")
        return await _count_rows(db)
    finally:
        await db.close()


def _surreal(program: Path, *args: str, **kwargs: Any) -> str:
    # The app's SURREAL_* settings are for a server; the program reads some of
    # the same names (SURREAL_USER) and then asks for a password too.
    env = {k: v for k, v in os.environ.items() if not k.startswith("SURREAL_")}
    env["SURREAL_EXPORT_BATCH_SIZE"] = str(BATCH)
    result = subprocess.run(
        [str(program), *args],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        **kwargs,
    )
    if result.returncode != 0:
        raise StoreError(
            "Your notebooks could not be read from the old database. If an "
            "earlier Notebook+ is still running, stop it and try again.\n"
            + (result.stderr or result.stdout).strip()[-1000:]
        )
    return result.stdout


def _count_old_rows(program: Path, endpoint: str, names: List[str]) -> Dict[str, int]:
    def ask(statements: str) -> List[Any]:
        out = _surreal(
            program,
            *("sql", "--log", "none", "--json", "--hide-welcome"),
            *("--endpoint", endpoint, *names),
            input=statements + "\n",
        )
        answers = [line for line in out.splitlines() if line.startswith("[")]
        if not answers:
            raise StoreError("The old database gave no answer:\n" + out[-1000:])
        return json.loads(answers[0])

    tables = sorted(ask("INFO FOR DB;")[0]["tables"])
    if not tables:
        return {}
    counts = ask(" ".join(f"SELECT count() FROM `{t}` GROUP ALL;" for t in tables))
    return {t: rows[0]["count"] if rows else 0 for t, rows in zip(tables, counts)}


def _check(before: Dict[str, int], after: Dict[str, int]) -> None:
    if before != after:
        changed = {
            t: (before.get(t), after.get(t))
            for t in before.keys() | after.keys()
            if before.get(t) != after.get(t)
        }
        raise StoreError(f"The copy is incomplete, so it isn't used: {changed}")


def _remember_size(folder: Path) -> None:
    Path(f"{folder}.size").write_text(str(folder_bytes(folder)))


def convert(program: Path, old: Path, new: Path) -> int:
    """RocksDB folder -> in-process folder. Returns how many rows were copied."""
    endpoint = f"rocksdb:{old}"
    names = ["--namespace", get_database_namespace(), "--database", get_database_name()]
    partial = Path(f"{new}.partial")
    with tempfile.TemporaryDirectory(dir=new.parent) as scratch:
        export = Path(scratch) / "export.surql"
        _surreal(
            program,
            *("export", "--log", "error", "--endpoint", endpoint, *names),
            str(export),
        )
        before = _count_old_rows(program, endpoint, names)
        with open(export, encoding="utf-8", newline="\n") as lines:
            after = asyncio.run(_load(partial, lines))
    _check(before, after)
    partial.rename(new)
    _remember_size(new)
    return sum(after.values())


def needs_compacting(folder: Path) -> bool:
    size = folder_bytes(folder)
    try:
        last = int(Path(f"{folder}.size").read_text())
    except (OSError, ValueError):
        last = 0
    return size >= COMPACT_MIN_BYTES and size >= COMPACT_GROWTH * last


def compact(folder: Path) -> None:
    partial, before_swap = Path(f"{folder}.partial"), Path(f"{folder}.before")
    with tempfile.TemporaryFile(
        "w+", encoding="utf-8", newline="\n", dir=folder.parent
    ) as copy:
        before = asyncio.run(_dump(folder, copy))
        copy.seek(0)
        _check(before, asyncio.run(_load(partial, copy)))
    folder.rename(before_swap)
    try:
        partial.rename(folder)
    except OSError:
        before_swap.rename(folder)
        raise
    _remember_size(folder)
    shutil.rmtree(before_swap)


def _clean_up(folder: Path) -> None:
    """Undo a copy that was cut off."""
    before_swap = Path(f"{folder}.before")
    partial = Path(f"{folder}.partial")
    if before_swap.exists():
        if not partial.exists() and folder.exists():  # the swap was finished
            shutil.rmtree(before_swap)
        else:
            if folder.exists():  # made by something else after the cut
                _set_aside(folder)
            before_swap.rename(folder)
    shutil.rmtree(partial, ignore_errors=True)


def _set_aside(folder: Path) -> Path:
    aside = Path(f"{folder}.replaced-{time.time_ns()}")
    folder.rename(aside)
    return aside


async def _has_notebooks(folder: Path) -> bool:
    db = await _open(folder)
    try:
        counts = await _count_rows(db)
    finally:
        await db.close()
    return any(counts.get(table) for table in USER_TABLES)


def _is_converted(data: Path) -> bool:
    try:
        return json.loads((data / CONVERTED).read_text()) == files_in(data / OLD_NAME)
    except (OSError, ValueError):
        return False


def _make_way(folder: Path, old: Path) -> None:
    """Old notebooks arrived after this version was already used here."""
    if asyncio.run(_has_notebooks(folder)):
        raise StoreError(
            f"There are two sets of notebooks in {folder.parent}: {folder.name}, in "
            f"use now, and {old.name}, from an earlier version. Move {old.name} to "
            f"another folder to keep the first, or {folder.name} to change to the second."
        )
    print(f"The empty database made before is now {_set_aside(folder).name}")


def prepare(data: Path, program: Path) -> None:
    folder, old = data / NAME, data / OLD_NAME
    with lock_folder(folder):
        _clean_up(folder)
        if old.exists() and not _is_converted(data):
            if folder.exists():
                _make_way(folder, old)
            print("Moving your notebooks to the new database format, once.")
            print("A large library can take several minutes.", flush=True)
            rows = convert(program, old, folder)
            # Reading the old files can change them a little, so note them now.
            (data / CONVERTED).write_text(json.dumps(files_in(old)))
            print(f"Done: {rows} records. The old copy stays in {old}", flush=True)
        elif folder.exists() and needs_compacting(folder):
            print("Tidying up the database; this can take a few minutes.", flush=True)
            try:
                compact(folder)
            except Exception as e:  # noqa: BLE001 - the folder still works as it is
                shutil.rmtree(f"{folder}.partial", ignore_errors=True)
                print(f"Skipped: {e}", flush=True)


if __name__ == "__main__":
    try:
        prepare(Path(sys.argv[1]), Path(sys.argv[2]))
    except (StoreError, DatabaseInUse) as e:
        raise SystemExit(str(e))
