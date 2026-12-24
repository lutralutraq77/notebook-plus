import asyncio
import os
import sqlite3
from contextlib import closing
from typing import Any

from langchain_core.messages import BaseMessage, RemoveMessage
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.sqlite import SqliteSaver
from loguru import logger

# Rows that belong to a checkpoint with a newer one in the same thread.
_DELETE_OLD = {
    table: (
        f"DELETE FROM {table} WHERE EXISTS (SELECT 1 FROM checkpoints AS newer "
        f"WHERE newer.thread_id = {table}.thread_id "
        f"AND newer.checkpoint_ns = {table}.checkpoint_ns "
        f"AND newer.checkpoint_id > {table}.checkpoint_id)"
    )
    for table in ("writes", "checkpoints")
}
_VACUUM_MIN_BYTES = 5_000_000


async def get_session_message_count(graph, session_id: str) -> int:
    """Get message count from LangGraph state, returns 0 on error."""
    try:
        # Use sync get_state() in a thread (SqliteSaver doesn't support async)
        thread_state = await asyncio.to_thread(
            graph.get_state,
            config=RunnableConfig(configurable={"thread_id": session_id}),
        )
        if thread_state and thread_state.values and "messages" in thread_state.values:
            return len(thread_state.values["messages"])
    except Exception as e:
        logger.warning(f"Could not fetch message count for session {session_id}: {e}")
    return 0


def discard_unanswered_message(graph, thread_id: str, message: BaseMessage) -> None:
    """Remove a user message whose turn failed from the thread's checkpoint.

    LangGraph checkpoints the graph input before running the nodes, so when the
    model call fails the question stays in history with no answer, and a retry
    adds it a second time. Synchronous (SqliteSaver). Best-effort: never raises,
    so it can't mask the original error.
    """
    if not message.id:
        return
    try:
        config = RunnableConfig(configurable={"thread_id": thread_id})
        state = graph.get_state(config)
        messages = (state.values or {}).get("messages", []) if state else []
        if any(getattr(m, "id", None) == message.id for m in messages):
            graph.update_state(config, {"messages": [RemoveMessage(id=message.id)]})
    except Exception:
        logger.exception(f"Could not discard unanswered message in {thread_id}")


def prune_thread(graph, thread_id: str) -> None:
    """Keep only the latest checkpoint of a chat thread. Best-effort.

    LangGraph saves the whole state, notebook context included, about three
    times per message, and nothing reads the older copies (ADR-018).
    """
    saver = getattr(graph, "checkpointer", None)
    if not isinstance(saver, SqliteSaver):
        return
    try:
        with saver.cursor() as cur:
            for table in ("writes", "checkpoints"):
                cur.execute(_DELETE_OLD[table] + " AND thread_id = ?", (thread_id,))
    except Exception:
        logger.exception(f"Could not prune old checkpoints of {thread_id}")


async def delete_thread(graph, thread_id: str) -> None:
    """Delete a chat session's stored conversation. Best-effort."""
    saver = getattr(graph, "checkpointer", None)
    if not isinstance(saver, SqliteSaver):
        return
    try:
        await asyncio.to_thread(saver.delete_thread, thread_id)
    except Exception:
        logger.exception(f"Could not delete the checkpoints of {thread_id}")


def compact_checkpoints(path: str) -> None:
    """Drop superseded checkpoints from every thread and shrink the file.

    Runs at API startup, for files written before turns were pruned. Quick when
    there is nothing to do. Best-effort: the chats work without it.
    """
    if not os.path.exists(path):
        return
    try:
        with closing(sqlite3.connect(path, isolation_level=None)) as conn:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master")}
            if not {"checkpoints", "writes"} <= tables:
                return
            before = os.path.getsize(path)
            conn.execute("BEGIN IMMEDIATE")
            for table in ("writes", "checkpoints"):
                conn.execute(_DELETE_OLD[table])
            conn.execute("COMMIT")
            free = conn.execute("PRAGMA freelist_count").fetchone()[0]
            page = conn.execute("PRAGMA page_size").fetchone()[0]
            if free * page < _VACUUM_MIN_BYTES:
                return
            conn.execute("VACUUM")
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        saved = (before - os.path.getsize(path)) / 1e6
        logger.info(f"Chat history file compacted: {saved:.0f} MB freed")
    except Exception as e:
        logger.warning(f"Could not compact the chat history file: {e}")


def invoke_chat_turn(
    graph, state: dict, config: RunnableConfig, user_message: BaseMessage
) -> Any:
    """Run one chat turn; if it fails, drop the unanswered question.

    Synchronous on purpose: call it via asyncio.to_thread so the invoke and the
    rollback run together in the worker thread, even if the request task is
    cancelled while waiting (client disconnect). Afterwards only the thread's
    latest checkpoint is kept (ADR-018).
    """
    thread_id = config.get("configurable", {}).get("thread_id")
    try:
        # LangGraph accepts a partial state dict at runtime, but its typed
        # signature requires the full state type.
        return graph.invoke(input=state, config=config)
    except Exception:
        if thread_id:
            discard_unanswered_message(graph, thread_id, user_message)
        raise
    finally:
        if thread_id:
            prune_thread(graph, thread_id)
