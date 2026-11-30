# mypy: disable-error-code="arg-type,index,union-attr,attr-defined"
"""Claude Code provider against fake Agent SDK message streams.

Skipped when the claude-code extra (claude-agent-sdk) is not installed. No
test here starts Claude Code.
"""

import pytest

sdk = pytest.importorskip("claude_agent_sdk")

from open_notebook.ai import claude_code  # noqa: E402
from open_notebook.ai.claude_code import (  # noqa: E402
    PREAMBLE,
    ChatClaudeCode,
    ClaudePlanLimitError,
)


def test_options_isolate_claude_code():
    options = claude_code.build_options("haiku", "Be brief.")
    assert options.tools == []
    assert options.setting_sources == []
    assert options.skills == []
    assert options.mcp_servers == {}
    assert options.strict_mcp_config is True
    assert options.max_turns == 1
    assert options.env["ANTHROPIC_API_KEY"] == ""
    assert options.env["DISABLE_TELEMETRY"] == "1"
    assert "no-session-persistence" in options.extra_args
    assert options.system_prompt.startswith(PREAMBLE)
    assert options.system_prompt.endswith("Be brief.")
    assert "open-notebook" not in str(options.cwd)


def _fake_query(*messages):
    async def query(prompt, options):
        for message in messages:
            yield message

    return query


def _result(**kwargs):
    from claude_agent_sdk.types import ResultMessage

    values = dict(
        subtype="success",
        duration_ms=5,
        duration_api_ms=5,
        is_error=False,
        num_turns=1,
        session_id="s",
        usage={"input_tokens": 3, "output_tokens": 2},
    )
    values.update(kwargs)
    return ResultMessage(**values)


@pytest.mark.asyncio
async def test_reply_text_and_usage(monkeypatch):
    from claude_agent_sdk.types import AssistantMessage, TextBlock

    monkeypatch.setattr(
        sdk,
        "query",
        _fake_query(
            AssistantMessage(
                content=[TextBlock(text="Paris")], model="claude-haiku-5-5"
            ),
            _result(),
        ),
    )
    reply = await ChatClaudeCode(model="haiku").ainvoke("Capital of France?")
    assert reply.content == "Paris"
    assert reply.usage_metadata["output_tokens"] == 2
    assert reply.response_metadata["model_name"] == "claude-haiku-5-5"


@pytest.mark.asyncio
async def test_streaming_yields_text_deltas(monkeypatch):
    from claude_agent_sdk.types import AssistantMessage, StreamEvent, TextBlock

    def delta(text):
        return StreamEvent(
            uuid="u",
            session_id="s",
            event={
                "type": "content_block_delta",
                "delta": {"type": "text_delta", "text": text},
            },
        )

    monkeypatch.setattr(
        sdk,
        "query",
        _fake_query(
            delta("1 2 "),
            delta("3"),
            AssistantMessage(content=[TextBlock(text="1 2 3")], model="m"),
            _result(),
        ),
    )
    chunks = [c.content async for c in ChatClaudeCode().astream("count") if c.content]
    assert chunks == ["1 2 ", "3"]


@pytest.mark.asyncio
async def test_rejected_rate_limit_raises_plan_limit_error(monkeypatch):
    from claude_agent_sdk.types import (
        AssistantMessage,
        RateLimitEvent,
        RateLimitInfo,
        TextBlock,
    )

    monkeypatch.setattr(
        sdk,
        "query",
        _fake_query(
            RateLimitEvent(
                rate_limit_info=RateLimitInfo(
                    status="rejected", resets_at=1796025600, rate_limit_type="five_hour"
                ),
                uuid="u",
                session_id="s",
            ),
            AssistantMessage(
                content=[TextBlock(text="limit reached")], model="m", error="rate_limit"
            ),
            _result(is_error=True, api_error_status=429),
        ),
    )
    with pytest.raises(ClaudePlanLimitError, match="5-hour limit"):
        await ChatClaudeCode().ainvoke("hi")


def test_sync_invoke_works_inside_a_running_loop(monkeypatch):
    """Chat graphs call invoke() from sync nodes that may run inside a loop."""
    import asyncio

    from claude_agent_sdk.types import AssistantMessage, TextBlock

    monkeypatch.setattr(
        sdk,
        "query",
        _fake_query(
            AssistantMessage(content=[TextBlock(text="ok")], model="m"), _result()
        ),
    )

    async def inside_loop():
        return ChatClaudeCode().invoke("hi").content

    assert asyncio.run(inside_loop()) == "ok"


@pytest.mark.asyncio
async def test_large_system_prompt_goes_through_a_temporary_file(monkeypatch):
    """Linux caps one command-line argument at 128 KiB; chat puts sources there."""
    import os

    from claude_agent_sdk.types import AssistantMessage, TextBlock

    seen = {}

    async def query(prompt, options):
        seen["option"] = options.system_prompt
        path = options.system_prompt["path"]
        with open(path, encoding="utf-8") as handle:
            seen["text"] = handle.read()
        yield AssistantMessage(content=[TextBlock(text="ok")], model="m")
        yield _result()

    monkeypatch.setattr(sdk, "query", query)
    monkeypatch.setattr(claude_code, "_INLINE_SYSTEM_PROMPT_LIMIT", 100)
    big = "context " * 50
    reply = await claude_code.complete(
        [{"role": "system", "content": big}, {"role": "user", "content": "hi"}]
    )
    assert reply.text == "ok"
    assert seen["option"]["type"] == "file"
    assert seen["text"].startswith(PREAMBLE) and big in seen["text"]
    assert not os.path.exists(seen["option"]["path"])


def test_sync_stream_yields_deltas_and_reports_tokens(monkeypatch):
    """Chat graphs are sync: streaming there runs the SDK in its own thread."""
    from claude_agent_sdk.types import AssistantMessage, StreamEvent, TextBlock

    from open_notebook.utils.token_stream import TokenStreamHandler

    def delta(text):
        return StreamEvent(
            uuid="u",
            session_id="s",
            event={
                "type": "content_block_delta",
                "delta": {"type": "text_delta", "text": text},
            },
        )

    monkeypatch.setattr(
        sdk,
        "query",
        _fake_query(
            delta("a "),
            delta("b"),
            AssistantMessage(content=[TextBlock(text="a b")], model="m"),
            _result(),
        ),
    )
    tokens: list[str] = []
    reply = ChatClaudeCode().invoke(
        "hi", config={"callbacks": [TokenStreamHandler(tokens.append)]}
    )
    assert tokens == ["a ", "b"]
    assert reply.content == "a b"
