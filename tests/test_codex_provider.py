"""Codex (ChatGPT subscription) provider: isolation, replies, errors, wiring.

No test here contacts OpenAI: a fake `codex` script stands in for the CLI.
"""

import json
import os
import stat
import textwrap
from unittest.mock import AsyncMock, patch

import pytest
from langchain_core.messages import HumanMessage, SystemMessage

from open_notebook.ai import codex
from open_notebook.ai.codex import (
    ChatCodex,
    CodexLanguageModel,
    CodexPlanLimitError,
    build_args,
    error_for,
    parse_events,
)
from open_notebook.exceptions import (
    AuthenticationError,
    ConfigurationError,
    ExternalServiceError,
    RateLimitError,
)


def jsonl(*events):
    return [json.dumps(e) for e in events]


def test_args_isolate_codex(tmp_path):
    args = build_args(
        "gpt-5.5", str(tmp_path / "i.md"), {"shell_tool", "apps", "plugins"}
    )
    for flag in (
        "--json",
        "--ephemeral",
        "--ignore-user-config",
        "--ignore-rules",
        "--skip-git-repo-check",
    ):
        assert flag in args
    assert args[args.index("--sandbox") + 1] == "read-only"
    assert f'model_instructions_file="{tmp_path / "i.md"}"' in args
    assert "project_doc_max_bytes=0" in args and 'web_search="disabled"' in args
    assert args[args.index("-m") + 1] == "gpt-5.5"
    disabled = [args[i + 1] for i, a in enumerate(args) if a == "--disable"]
    # Only features this CLI knows are switched off (unknown names abort Codex).
    assert set(disabled) == {"shell_tool", "apps", "plugins"}
    assert args[-1] == "-"  # prompt on stdin


def test_reply_and_usage_from_events():
    reply = parse_events(
        jsonl(
            {"type": "thread.started", "thread_id": "t"},
            {
                "type": "item.completed",
                "item": {"type": "reasoning", "text": "thinking"},
            },
            {
                "type": "item.completed",
                "item": {"type": "agent_message", "text": "Paris."},
            },
            {
                "type": "turn.completed",
                "usage": {"input_tokens": 120, "output_tokens": 3},
            },
        ),
        "gpt-5.5",
    )
    assert (
        reply.text == "Paris."
        and reply.input_tokens == 120
        and reply.output_tokens == 3
    )


def test_expired_sign_in_is_an_authentication_error():
    with pytest.raises(AuthenticationError, match="codex login"):
        parse_events(
            jsonl(
                {
                    "type": "error",
                    "message": "Your access token could not be refreshed. Please log out and sign in again.",
                },
                {
                    "type": "turn.failed",
                    "error": {"message": "unexpected status 401 Unauthorized"},
                },
            ),
            "gpt-5.5",
        )


def test_usage_limit_is_a_plan_limit_error():
    err = error_for("You've hit your usage limit. Try again at 3:05 PM.")
    assert isinstance(err, CodexPlanLimitError) and isinstance(err, RateLimitError)
    assert "3:05 PM" in str(err) and "Fallback Model" in str(err)


def test_other_failures_are_service_errors():
    assert isinstance(error_for("stream disconnected"), ExternalServiceError)
    with pytest.raises(ExternalServiceError, match="no reply"):
        parse_events(jsonl({"type": "turn.completed", "usage": {}}), "gpt-5.5")


@pytest.fixture
def fake_codex(tmp_path, monkeypatch):
    """A stand-in `codex` that records its arguments, env and stdin."""
    log = tmp_path / "call.json"
    script = tmp_path / "codex"
    script.write_text(
        textwrap.dedent(f"""\
        #!/usr/bin/env python3
        import json, os, sys
        if sys.argv[1:3] == ["features", "list"]:
            print("shell_tool  stable  true\\napps  stable  true")
            sys.exit(0)
        args = sys.argv[1:]
        instructions = open(args[args.index("-c") + 1].split("=", 1)[1].strip('"')).read()
        prompt = sys.stdin.read()
        json.dump({{"args": args, "instructions": instructions, "prompt": prompt,
                   "api_key": os.environ.get("OPENAI_API_KEY"), "cwd": os.getcwd()}}, open({str(log)!r}, "w"))
        print(json.dumps({{"type": "item.completed", "item": {{"type": "agent_message", "text": "Hello from fake Codex"}}}}))
        print(json.dumps({{"type": "turn.completed", "usage": {{"input_tokens": 10, "output_tokens": 4}}}}))
    """)
    )
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("OPEN_NOTEBOOK_CODEX_BIN", str(script))
    monkeypatch.setenv("OPENAI_API_KEY", "sk-should-not-be-used")
    monkeypatch.setattr(codex, "_available_features", None)
    return log


@pytest.mark.asyncio
async def test_chat_model_runs_codex_with_our_prompt(fake_codex):
    reply = await ChatCodex(model="gpt-5.5").ainvoke(
        [
            SystemMessage(content="You help students."),
            HumanMessage(content="What is a limit?"),
        ]
    )
    assert reply.content == "Hello from fake Codex"
    call = json.loads(fake_codex.read_text())
    assert call["prompt"] == "What is a limit?"
    assert (
        "You help students." in call["instructions"]
        and "no tools" in call["instructions"]
    )
    assert call["api_key"] == ""  # the plan sign-in is used, never an API key
    assert not call["cwd"].startswith(os.path.abspath("."))  # outside the checkout
    assert {"--disable", "shell_tool"} <= set(call["args"])


@pytest.mark.asyncio
async def test_streaming_delivers_the_whole_reply(fake_codex):
    chunks = [str(c.content) async for c in ChatCodex().astream("hi")]
    assert "".join(chunks) == "Hello from fake Codex"


def test_sync_invoke_works_for_checkpointed_graphs(fake_codex):
    assert ChatCodex().invoke("hi").content == "Hello from fake Codex"


@pytest.mark.asyncio
async def test_missing_cli_is_a_configuration_error(monkeypatch):
    monkeypatch.setenv("OPEN_NOTEBOOK_CODEX_BIN", "/nonexistent/codex")
    monkeypatch.setattr(codex, "_available_features", set())
    with pytest.raises(ConfigurationError, match="Codex CLI"):
        await codex.complete([HumanMessage(content="hi")])


def test_language_model_wraps_the_chat_model():
    model = CodexLanguageModel(model_name="gpt-6-astra")
    assert model.provider == "codex"
    lc = model.to_langchain()
    assert isinstance(lc, ChatCodex) and lc.model == "gpt-6-astra"


@pytest.mark.asyncio
async def test_model_manager_returns_codex_model_and_rejects_other_types():
    from open_notebook.ai.models import Model, ModelManager

    record = Model(id="model:cx", name="gpt-5.5", provider="codex", type="language")
    with patch.object(Model, "get", AsyncMock(return_value=record)):
        model = await ModelManager().get_model("model:cx")
    assert isinstance(model, CodexLanguageModel) and model.get_model_name() == "gpt-5.5"

    record = Model(id="model:cx", name="x", provider="codex", type="embedding")
    with patch.object(Model, "get", AsyncMock(return_value=record)):
        with pytest.raises(ConfigurationError, match="only provides language models"):
            await ModelManager().get_model("model:cx")
