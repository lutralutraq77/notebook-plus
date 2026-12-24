"""Chats keep only the latest checkpoint of each thread (ADR-018)."""

import os
import sqlite3
from typing import Annotated

import pytest
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from typing_extensions import TypedDict

from open_notebook.utils.graph_utils import (
    compact_checkpoints,
    delete_thread,
    invoke_chat_turn,
)


class State(TypedDict):
    messages: Annotated[list, add_messages]
    context: str


def reply(state: State) -> dict:
    if state["messages"][-1].content == "fail":
        raise RuntimeError("model failed")
    return {"messages": AIMessage(content=f"re: {state['messages'][-1].content}")}


@pytest.fixture
def chat(tmp_path):
    path = str(tmp_path / "checkpoints.sqlite")
    conn = sqlite3.connect(path, check_same_thread=False)
    builder = StateGraph(State)
    builder.add_node("agent", reply)
    builder.add_edge(START, "agent")
    builder.add_edge("agent", END)
    yield builder.compile(checkpointer=SqliteSaver(conn)), conn, path
    conn.close()


def config(thread: str) -> RunnableConfig:
    return RunnableConfig(configurable={"thread_id": thread})


def ask(graph, thread: str, text: str, context: str = "ctx") -> None:
    message = HumanMessage(content=text, id=f"{thread}-{text}")
    invoke_chat_turn(
        graph, {"messages": [message], "context": context}, config(thread), message
    )


def texts(graph, thread: str) -> list[str]:
    values = graph.get_state(config(thread)).values
    return [m.content for m in values.get("messages", [])]


def count(conn, thread: str) -> int:
    return conn.execute(
        "SELECT count(*) FROM checkpoints WHERE thread_id = ?", (thread,)
    ).fetchone()[0]


def test_a_chat_keeps_its_messages_in_one_checkpoint(chat):
    graph, conn, _ = chat
    for text in ("a", "b", "c"):
        ask(graph, "one", text)
        ask(graph, "two", text)
    assert texts(graph, "one") == ["a", "re: a", "b", "re: b", "c", "re: c"]
    assert texts(graph, "two") == texts(graph, "one")
    assert (count(conn, "one"), count(conn, "two")) == (1, 1)


def test_a_failed_turn_leaves_the_earlier_conversation(chat):
    graph, conn, _ = chat
    ask(graph, "one", "a")
    with pytest.raises(RuntimeError):
        ask(graph, "one", "fail")
    assert texts(graph, "one") == ["a", "re: a"]
    ask(graph, "one", "b")
    assert texts(graph, "one") == ["a", "re: a", "b", "re: b"]
    assert count(conn, "one") == 1


@pytest.mark.asyncio
async def test_deleting_a_session_deletes_its_conversation(chat):
    graph, conn, _ = chat
    ask(graph, "one", "a")
    ask(graph, "two", "a")
    await delete_thread(graph, "one")
    assert (count(conn, "one"), count(conn, "two")) == (0, 1)


def test_startup_compacts_a_file_from_an_earlier_version(chat):
    graph, conn, path = chat
    big = "notebook text " * 50_000
    for i in range(8):
        for thread in ("one", "two"):
            graph.invoke(
                {"messages": [HumanMessage(content=f"q{i}")], "context": big},
                config(thread),
            )
    conn.commit()
    conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    before, said = os.path.getsize(path), texts(graph, "one")

    compact_checkpoints(path)

    assert os.path.getsize(path) < before / 5
    assert (count(conn, "one"), count(conn, "two")) == (1, 1)
    assert texts(graph, "one") == said and len(said) == 16
    ask(graph, "one", "next")
    assert texts(graph, "one")[-1] == "re: next"


def test_compacting_ignores_missing_empty_and_broken_files(tmp_path):
    compact_checkpoints(str(tmp_path / "missing.sqlite"))
    assert not (tmp_path / "missing.sqlite").exists()
    for name, content in (("empty.sqlite", b""), ("broken.sqlite", b"no database")):
        (tmp_path / name).write_bytes(content)
        compact_checkpoints(str(tmp_path / name))
        assert (tmp_path / name).read_bytes() == content
