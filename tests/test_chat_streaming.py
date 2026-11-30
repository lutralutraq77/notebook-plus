"""Streaming chat: tokens reach the SSE endpoint from inside the sync graph."""

import json
from typing import TypedDict
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph

from open_notebook.exceptions import RateLimitError
from open_notebook.utils.token_stream import TokenStreamHandler


class _State(TypedDict):
    answer: str


def test_tokens_propagate_from_a_model_inside_a_sync_graph_node():
    """The chat node calls model.invoke() without a config; callbacks still arrive."""
    model = GenericFakeChatModel(messages=iter([AIMessage(content="one two three")]))

    def node(state: _State) -> dict:
        return {"answer": model.invoke("hi").content}

    builder = StateGraph(_State)
    builder.add_node("node", node)
    builder.add_edge(START, "node")
    builder.add_edge("node", END)
    tokens: list[str] = []
    result = builder.compile().invoke(  # type: ignore[call-overload]
        {"answer": ""},
        config=RunnableConfig(callbacks=[TokenStreamHandler(tokens.append)]),
    )
    assert "".join(tokens) == "one two three"
    assert result["answer"] == "one two three"


@pytest.fixture
def client():
    from fastapi.testclient import TestClient

    from api.main import app

    return TestClient(app)


def _events(response):
    return [
        json.loads(line[6:])
        for line in response.text.splitlines()
        if line.startswith("data: ")
    ]


def _prepared():
    session = MagicMock()
    session.save = AsyncMock()
    user = HumanMessage(content="q", id="u1")
    return AsyncMock(return_value=("chat_session:s", session, {}, user, None))


def test_stream_sends_tokens_then_the_saved_messages(client):
    def fake_turn(graph, state, config, user_message):
        handler = config["callbacks"][0]
        for token in ["Hel", "lo"]:
            handler.on_llm_new_token(token)
        return {
            "messages": [
                HumanMessage(content="q", id="u1"),
                AIMessage(content="Hello", id="a1"),
            ]
        }

    with (
        patch("api.routers.chat._prepare_chat_turn", _prepared()),
        patch("api.routers.chat.invoke_chat_turn", fake_turn),
    ):
        response = client.post(
            "/api/chat/execute/stream",
            json={"session_id": "s", "message": "q", "context": {}},
        )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = _events(response)
    assert [e["text"] for e in events if e["type"] == "token"] == ["Hel", "lo"]
    done = events[-1]
    assert done["type"] == "done"
    assert done["messages"][-1]["content"] == "Hello"


def test_stream_reports_typed_errors_with_their_status(client):
    def failing_turn(graph, state, config, user_message):
        raise RateLimitError("Claude's 5-hour limit on your plan has been reached.")

    with (
        patch("api.routers.chat._prepare_chat_turn", _prepared()),
        patch("api.routers.chat.invoke_chat_turn", failing_turn),
    ):
        response = client.post(
            "/api/chat/execute/stream",
            json={"session_id": "s", "message": "q", "context": {}},
        )
    events = _events(response)
    assert events == [
        {
            "type": "error",
            "status": 429,
            "message": "Claude's 5-hour limit on your plan has been reached.",
        }
    ]


def test_stream_unknown_session_is_a_404(client):
    from open_notebook.exceptions import NotFoundError

    with patch(
        "api.routers.chat._prepare_chat_turn",
        AsyncMock(side_effect=NotFoundError("missing")),
    ):
        response = client.post(
            "/api/chat/execute/stream",
            json={"session_id": "s", "message": "q", "context": {}},
        )
    assert response.status_code == 404
