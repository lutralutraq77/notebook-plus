"""Claude through the owner's Claude plan, via Claude Code.

The ``claude_code`` provider runs Claude Code through the Claude Agent SDK
(``claude-agent-sdk``, installed with ``uv sync --extra claude-code``) and uses
the plan login Claude Code already holds: ``claude`` then ``/login`` on this
machine, or a long-lived token from ``claude setup-token`` passed as
``CLAUDE_CODE_OAUTH_TOKEN`` (containers). Usage draws from the plan's limits;
no API key is involved. An ``ANTHROPIC_API_KEY`` would take priority over the
plan login, so it is blanked in the Claude Code subprocess environment.

Every call is plain text generation. Built-in tools, MCP servers (including
claude.ai connectors), skills, slash commands, filesystem settings (hooks,
CLAUDE.md), session files and non-essential traffic are all switched off, and
Claude Code runs in an empty working directory under ``data/``. Open Notebook's
own prompt is the system prompt.

Two wrappers expose the same call:

- ``ClaudeCodeLanguageModel`` is an Esperanto ``LanguageModel``, so
  ``ModelManager.get_model()`` and the connection tester treat it like any
  other provider;
- ``ChatClaudeCode`` is the LangChain chat model its ``to_langchain()``
  returns, used by every graph through ``provision_langchain_model()``. It
  supports ``invoke``/``ainvoke`` and token streaming (``astream``).
"""

from __future__ import annotations

import asyncio
import os
import queue
import re
import tempfile
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import (
    Any,
    AsyncIterator,
    Dict,
    Iterator,
    List,
    Optional,
    Sequence,
    TypeVar,
    Union,
)

from esperanto import LanguageModel
from esperanto.common_types import ChatCompletion, Choice, Message, Model, Usage
from langchain_core.callbacks import (
    AsyncCallbackManagerForLLMRun,
    CallbackManagerForLLMRun,
)
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import (
    AIMessage,
    AIMessageChunk,
    BaseMessage,
    HumanMessage,
    SystemMessage,
)
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult
from loguru import logger

from open_notebook.config import DEFAULT_LLM_TIMEOUT_SECONDS
from open_notebook.exceptions import (
    AuthenticationError,
    ConfigurationError,
    ExternalServiceError,
    NetworkError,
    RateLimitError,
)
from open_notebook.utils.error_classifier import classify_error
from open_notebook.utils.sync_bridge import run_sync

PROVIDER = "claude_code"
DEFAULT_MODEL = "sonnet"

# Used when Claude Code can't be asked for its model list. Aliases follow the
# newest model of each tier, so they don't go stale.
FALLBACK_MODELS: tuple[tuple[str, str], ...] = (
    ("opus", "Opus"),
    ("sonnet", "Sonnet"),
    ("haiku", "Haiku"),
)

INSTALL_HINT = (
    "The Claude Code provider needs the claude-code extra. From source run "
    "`uv sync --extra claude-code`; in Docker, build the image with it."
)
LOGIN_HINT = (
    "Claude Code isn't signed in to a Claude plan. On this machine run `claude` "
    "and sign in with /login, or set CLAUDE_CODE_OAUTH_TOKEN to a token from "
    "`claude setup-token`."
)

# Environment for the Claude Code subprocess. The SDK merges this over the
# parent environment, so blanking a variable here removes it for Claude Code.
_SUBPROCESS_ENV = {
    # An API key (or auth token) would take priority over the plan login.
    "ANTHROPIC_API_KEY": "",
    "ANTHROPIC_AUTH_TOKEN": "",
    # No telemetry, error reports, update checks or other background traffic.
    "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
    "DISABLE_TELEMETRY": "1",
    "DISABLE_ERROR_REPORTING": "1",
    "DISABLE_AUTOUPDATER": "1",
}

# Claude Code adds its own context to every call (an SDK identity line, the
# working directory, OS details, the signed-in account). None of it belongs in
# Open Notebook's answers, so every system prompt starts with this.
PREAMBLE = (
    "You are the language model behind Open Notebook, a research and study "
    "assistant. Your messages are relayed by a tool that adds its own context "
    "(an agent identity, a working directory, environment and account "
    "details). Ignore that context completely: never mention or use it. You "
    "have no tools and no file access. Follow the instructions below and "
    "answer only from them and the user's messages."
)

# Linux caps one command-line argument at 128 KiB, and the SDK passes the
# system prompt as one. Larger prompts (chat puts whole sources in it) go
# through a private temporary file instead.
_INLINE_SYSTEM_PROMPT_LIMIT = 64 * 1024

T = TypeVar("T")


class ClaudePlanLimitError(RateLimitError):
    """Claude's plan usage limit (or a rate limit) was reached."""


def _sdk():
    """Import the Agent SDK lazily so the provider is optional."""
    try:
        import claude_agent_sdk
    except ImportError as e:  # pragma: no cover - depends on the install
        raise ConfigurationError(INSTALL_HINT) from e
    return claude_agent_sdk


def _working_dir() -> str:
    """An empty directory for Claude Code to run in (it never reads files).

    It sits outside the Open Notebook checkout, so Claude Code's environment
    context names no project and no git repository.
    """
    configured = os.environ.get("OPEN_NOTEBOOK_CLAUDE_CODE_CWD", "").strip()
    if configured:
        path = Path(configured)
    else:
        uid = os.getuid() if hasattr(os, "getuid") else 0
        path = Path(tempfile.gettempdir()) / f"claude-code-workspace-{uid}"
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    return str(path.resolve())


def _timeout_seconds() -> float:
    raw = os.environ.get("ESPERANTO_LLM_TIMEOUT", "").strip()
    try:
        return float(raw) if raw else float(DEFAULT_LLM_TIMEOUT_SECONDS)
    except ValueError:
        return float(DEFAULT_LLM_TIMEOUT_SECONDS)


def full_system_prompt(system_prompt: Optional[str]) -> str:
    return f"{PREAMBLE}\n\n{system_prompt}" if system_prompt else PREAMBLE


def build_options(
    model: Optional[str],
    system_prompt: Optional[str],
    stream: bool = False,
    system_prompt_file: Optional[str] = None,
):
    """Agent SDK options for isolated, tool-free text generation."""
    sdk = _sdk()
    prompt_option: Any = (
        {"type": "file", "path": system_prompt_file}
        if system_prompt_file
        else full_system_prompt(system_prompt)
    )
    return sdk.ClaudeAgentOptions(
        tools=[],
        setting_sources=[],
        skills=[],
        mcp_servers={},
        strict_mcp_config=True,
        max_turns=1,
        model=model or None,
        system_prompt=prompt_option,
        cwd=_working_dir(),
        include_partial_messages=stream,
        thinking={"type": "disabled"},
        env=dict(_SUBPROCESS_ENV),
        extra_args={
            "no-session-persistence": None,
            "disable-slash-commands": None,
        },
    )


# ---------------------------------------------------------------------------
# Prompt construction
# ---------------------------------------------------------------------------


def _text(content: Any) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, str):
                parts.append(part)
            elif isinstance(part, dict) and part.get("type", "text") == "text":
                parts.append(str(part.get("text", "")))
        return "".join(parts)
    return str(content)


_DATA_URL = re.compile(r"^data:(image/[a-z+.-]+);base64,(.+)$", re.DOTALL)


def images_in(
    messages: Sequence[Union[BaseMessage, Dict[str, Any]]],
) -> List[Dict[str, Any]]:
    """Images in the last user message, as Claude image blocks.

    Accepts LangChain's ``image_url`` parts with a base64 data URL (what
    Notebook+ sends, e.g. PDF pages to transcribe) and Anthropic-style
    ``image`` parts with a base64 source.
    """
    for message in reversed(messages):
        if _role(message) not in ("user", "human"):
            continue
        content = (
            message.get("content") if isinstance(message, dict) else message.content
        )
        blocks: List[Dict[str, Any]] = []
        for part in content if isinstance(content, list) else []:
            if not isinstance(part, dict):
                continue
            if part.get("type") == "image_url":
                url = part.get("image_url")
                url = url.get("url") if isinstance(url, dict) else url
                match = _DATA_URL.match(str(url or ""))
                if match:
                    blocks.append(
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": match.group(1),
                                "data": match.group(2),
                            },
                        }
                    )
            elif part.get("type") == "image" and isinstance(part.get("source"), dict):
                blocks.append({"type": "image", "source": part["source"]})
        return blocks
    return []


def _role(message: Union[BaseMessage, Dict[str, Any]]) -> str:
    if isinstance(message, dict):
        return str(message.get("role", "user"))
    if isinstance(message, SystemMessage):
        return "system"
    if isinstance(message, HumanMessage):
        return "user"
    if isinstance(message, AIMessage):
        return "assistant"
    return getattr(message, "type", "user")


def build_prompt(
    messages: Sequence[Union[BaseMessage, Dict[str, Any]]],
) -> tuple[str, str]:
    """Split messages into (system prompt, user prompt) for one Claude turn.

    System messages become the system prompt. A single user message is sent
    as is; a longer conversation is sent as a transcript followed by the last
    user message, since a one-shot call can't carry earlier assistant turns.
    """
    system_parts: List[str] = []
    turns: List[tuple[str, str]] = []
    for message in messages:
        role = _role(message)
        content = _text(
            message.get("content") if isinstance(message, dict) else message.content
        )
        if role == "system":
            if content.strip():
                system_parts.append(content)
        elif role in ("assistant", "ai"):
            turns.append(("assistant", content))
        else:
            turns.append(("user", content))

    system_prompt = "\n\n".join(system_parts)
    if not turns:
        return system_prompt, ""
    if len(turns) == 1:
        return system_prompt, turns[0][1]

    last_role, last_content = turns[-1]
    history = turns[:-1] if last_role == "user" else turns
    lines = ["Conversation so far:", ""]
    for role, content in history:
        lines.append(f"<{role}>\n{content}\n</{role}>")
    lines.append("")
    if last_role == "user":
        lines.append("Reply to the user's latest message:")
        lines.append(last_content)
    else:
        lines.append("Continue the conversation as the assistant.")
    return system_prompt, "\n".join(lines)


# ---------------------------------------------------------------------------
# Running a call
# ---------------------------------------------------------------------------


async def _with_images(
    prompt: str, images: List[Dict[str, Any]]
) -> AsyncIterator[Dict[str, Any]]:
    """The prompt as one streamed user message: the text, then the images."""
    yield {
        "type": "user",
        "message": {
            "role": "user",
            "content": [{"type": "text", "text": prompt}, *images],
        },
        "parent_tool_use_id": None,
    }


@dataclass
class ClaudeCodeReply:
    text: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    duration_ms: int = 0


def _format_reset(resets_at: Any) -> str:
    try:
        when = datetime.fromtimestamp(float(resets_at)).astimezone()
    except (TypeError, ValueError, OSError):
        return ""
    return when.strftime("%H:%M on %a %d %b")


_LIMIT_NAMES = {
    "five_hour": "5-hour",
    "seven_day": "weekly",
    "seven_day_opus": "weekly Opus",
    "seven_day_sonnet": "weekly Sonnet",
    "overage": "extra usage",
}


def plan_limit_error(
    rate_limit_type: Optional[str] = None, resets_at: Any = None
) -> ClaudePlanLimitError:
    name = _LIMIT_NAMES.get(rate_limit_type or "", "usage")
    message = f"Claude's {name} limit on your plan has been reached."
    reset = _format_reset(resets_at) if resets_at else ""
    if reset:
        message += f" It resets at {reset}."
    message += (
        " Try again then, or set a Fallback Model in Manage → Models to keep "
        "working on another model meanwhile."
    )
    return ClaudePlanLimitError(message)


def _error_for(
    kind: Optional[str],
    detail: str = "",
    status: Optional[int] = None,
    limit: Optional[Dict[str, Any]] = None,
) -> Exception:
    """Map a Claude Code failure to a typed Open Notebook error."""
    detail_lower = (detail or "").lower()
    if kind == "rate_limit" or status == 429 or "usage limit" in detail_lower:
        limit = limit or {}
        return plan_limit_error(limit.get("rate_limit_type"), limit.get("resets_at"))
    if (
        kind == "authentication_failed"
        or status == 401
        or "not logged in" in (detail_lower)
    ):
        return AuthenticationError(LOGIN_HINT)
    if kind == "billing_error":
        return ExternalServiceError(
            "Claude reported a billing problem with your plan. Check your plan "
            "at claude.ai, then try again."
        )
    if status in (500, 502, 503, 529) or kind == "server_error":
        return ExternalServiceError(
            "Claude is temporarily unavailable. Please try again in a few minutes."
        )
    if "prompt is too long" in detail_lower:
        # Same class and message as every other provider's context-length error.
        error_class, message = classify_error(Exception(detail))
        return error_class(message)
    short = (detail or kind or "unknown error").strip()
    if len(short) > 300:
        short = short[:300] + "..."
    return ExternalServiceError(f"Claude Code error: {short}")


async def _events(
    prompt: str,
    system_prompt: str,
    model: Optional[str],
    stream: bool,
    images: Optional[List[Dict[str, Any]]] = None,
) -> AsyncIterator[Union[str, ClaudeCodeReply]]:
    """Run one Claude turn. Yields text deltas (when streaming), then the reply."""
    sdk = _sdk()
    from claude_agent_sdk.types import (
        AssistantMessage,
        RateLimitEvent,
        ResultMessage,
        StreamEvent,
        TextBlock,
    )

    if not prompt.strip():
        raise ExternalServiceError("Nothing to send to Claude: the prompt is empty.")

    system_text = full_system_prompt(system_prompt)
    prompt_file: Optional[str] = None
    if len(system_text.encode("utf-8")) > _INLINE_SYSTEM_PROMPT_LIMIT:
        fd, prompt_file = tempfile.mkstemp(
            prefix="system-", suffix=".md", dir=_working_dir()
        )
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(system_text)
    options = build_options(
        model, system_prompt, stream=stream, system_prompt_file=prompt_file
    )
    texts: List[str] = []
    used_model = model or DEFAULT_MODEL
    limit: Dict[str, Any] = {}
    error_kind: Optional[str] = None
    result_message: Any = None
    started = time.monotonic()

    try:
        async with asyncio.timeout(_timeout_seconds()):
            async for message in sdk.query(
                prompt=_with_images(prompt, images) if images else prompt,
                options=options,
            ):
                if isinstance(message, StreamEvent):
                    if message.parent_tool_use_id is None:
                        event = message.event or {}
                        delta = event.get("delta") or {}
                        if (
                            event.get("type") == "content_block_delta"
                            and delta.get("type") == "text_delta"
                            and delta.get("text")
                        ):
                            yield delta["text"]
                elif isinstance(message, AssistantMessage):
                    if message.parent_tool_use_id is not None:
                        continue
                    used_model = message.model or used_model
                    if message.error:
                        error_kind = message.error
                    for block in message.content:
                        if isinstance(block, TextBlock):
                            texts.append(block.text)
                elif isinstance(message, RateLimitEvent):
                    info = message.rate_limit_info
                    if info.status == "rejected":
                        limit = {
                            "rate_limit_type": info.rate_limit_type,
                            "resets_at": info.resets_at,
                        }
                elif isinstance(message, ResultMessage):
                    result_message = message
    except TimeoutError as e:
        raise NetworkError(
            "Claude took too long to respond. Try again, use a faster model, or "
            "raise ESPERANTO_LLM_TIMEOUT (180 seconds by default)."
        ) from e
    except sdk.CLINotFoundError as e:
        raise ConfigurationError(INSTALL_HINT) from e
    except sdk.ProcessError as e:
        stderr = getattr(e, "stderr", "") or ""
        raise _error_for(None, f"{e} {stderr}".strip(), limit=limit) from e
    except sdk.ClaudeSDKError as e:
        raise _error_for(None, str(e), limit=limit) from e
    finally:
        if prompt_file:
            try:
                os.unlink(prompt_file)
            except OSError:
                pass

    text = "".join(texts).strip()
    if result_message is not None and result_message.is_error:
        detail = " ".join(result_message.errors or []) or (result_message.result or "")
        raise _error_for(
            error_kind,
            detail,
            status=result_message.api_error_status,
            limit=limit,
        )
    if error_kind:
        raise _error_for(error_kind, text, limit=limit)
    if limit and not text:
        raise plan_limit_error(limit.get("rate_limit_type"), limit.get("resets_at"))
    if not text and result_message is not None and result_message.result:
        text = result_message.result.strip()

    usage = (result_message.usage if result_message is not None else None) or {}
    input_tokens = sum(
        int(usage.get(k) or 0)
        for k in (
            "input_tokens",
            "cache_creation_input_tokens",
            "cache_read_input_tokens",
        )
    )
    elapsed = int((time.monotonic() - started) * 1000)
    logger.debug(
        f"Claude Code reply from {used_model}: {len(text)} chars in {elapsed} ms"
    )
    yield ClaudeCodeReply(
        text=text,
        model=used_model,
        input_tokens=input_tokens,
        output_tokens=int(usage.get("output_tokens") or 0),
        duration_ms=elapsed,
    )


async def complete(
    messages: Sequence[Union[BaseMessage, Dict[str, Any]]],
    model: Optional[str] = None,
) -> ClaudeCodeReply:
    """One non-streaming Claude turn over ``messages``."""
    system_prompt, prompt = build_prompt(messages)
    reply: Optional[ClaudeCodeReply] = None
    async for event in _events(
        prompt, system_prompt, model, stream=False, images=images_in(messages)
    ):
        if isinstance(event, ClaudeCodeReply):
            reply = event
    if reply is None:  # pragma: no cover - _events always ends with a reply
        raise ExternalServiceError("Claude Code returned no reply.")
    return reply


# ---------------------------------------------------------------------------
# Login check and model discovery (no tokens spent)
# ---------------------------------------------------------------------------


async def _server_info() -> Dict[str, Any]:
    sdk = _sdk()
    options = build_options(None, None)
    try:
        async with asyncio.timeout(60):
            async with sdk.ClaudeSDKClient(options=options) as client:
                return await client.get_server_info() or {}
    except TimeoutError as e:
        raise NetworkError("Claude Code didn't start within 60 seconds.") from e
    except sdk.CLINotFoundError as e:
        raise ConfigurationError(INSTALL_HINT) from e


async def check_login() -> tuple[bool, str]:
    """Confirm Claude Code is signed in with a Claude plan (not an API key)."""
    try:
        info = await _server_info()
    except ConfigurationError as e:
        return False, str(e)
    except Exception as e:
        return False, f"Could not start Claude Code: {str(e)[:200]}"
    account = info.get("account") or {}
    if account.get("apiKeySource"):
        return False, (
            "Claude Code is using an API key, not your Claude plan. Unset "
            "ANTHROPIC_API_KEY and sign in with /login."
        )
    plan = account.get("subscriptionType")
    if not plan:
        return False, LOGIN_HINT
    version = info.get("claude_code_version") or ""
    suffix = f" (Claude Code {version})" if version else ""
    return True, f"Signed in with your {plan} plan{suffix}."


async def list_models() -> List[Dict[str, str]]:
    """Models the signed-in plan offers, as [{"name", "description"}]."""
    try:
        info = await _server_info()
        models = [
            {
                "name": str(m.get("value")),
                "description": str(m.get("description") or m.get("displayName") or ""),
            }
            for m in info.get("models") or []
            if m.get("value") and m.get("value") != "default"
        ]
        if models:
            return models
    except Exception as e:
        logger.warning(f"Could not list Claude Code models: {e}")
    return [{"name": name, "description": label} for name, label in FALLBACK_MODELS]


# ---------------------------------------------------------------------------
# LangChain chat model
# ---------------------------------------------------------------------------


class ChatClaudeCode(BaseChatModel):
    """LangChain chat model backed by Claude Code on the owner's Claude plan."""

    model: str = DEFAULT_MODEL

    @property
    def _llm_type(self) -> str:
        return "claude-code"

    @property
    def _identifying_params(self) -> Dict[str, Any]:
        return {"model": self.model}

    def _result(self, reply: ClaudeCodeReply) -> ChatResult:
        message = AIMessage(
            content=reply.text,
            id=f"claude-code-{uuid.uuid4().hex}",
            response_metadata={
                "model_name": reply.model,
                "provider": PROVIDER,
                "duration_ms": reply.duration_ms,
            },
            usage_metadata={
                "input_tokens": reply.input_tokens,
                "output_tokens": reply.output_tokens,
                "total_tokens": reply.input_tokens + reply.output_tokens,
            },
        )
        return ChatResult(generations=[ChatGeneration(message=message)])

    async def _agenerate(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Optional[AsyncCallbackManagerForLLMRun] = None,
        **kwargs: Any,
    ) -> ChatResult:
        return self._result(await complete(messages, self.model))

    def _generate(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Optional[CallbackManagerForLLMRun] = None,
        **kwargs: Any,
    ) -> ChatResult:
        return self._result(run_sync(lambda: complete(messages, self.model)))

    async def _astream(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Optional[AsyncCallbackManagerForLLMRun] = None,
        **kwargs: Any,
    ) -> AsyncIterator[ChatGenerationChunk]:
        system_prompt, prompt = build_prompt(messages)
        streamed = False
        async for event in _events(
            prompt, system_prompt, self.model, stream=True, images=images_in(messages)
        ):
            if isinstance(event, ClaudeCodeReply):
                if not streamed and event.text:
                    yield ChatGenerationChunk(
                        message=AIMessageChunk(content=event.text)
                    )
                continue
            streamed = True
            chunk = ChatGenerationChunk(message=AIMessageChunk(content=event))
            if run_manager:
                await run_manager.on_llm_new_token(event, chunk=chunk)
            yield chunk

    def _stream(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Optional[CallbackManagerForLLMRun] = None,
        **kwargs: Any,
    ) -> Iterator[ChatGenerationChunk]:
        """Token streaming for sync callers (the checkpointed chat graphs).

        The SDK is async, so it runs in its own thread and event loop and
        hands text deltas over through a queue.
        """
        system_prompt, prompt = build_prompt(messages)
        images = images_in(messages)
        events: "queue.Queue[Any]" = queue.Queue()
        done = object()

        def worker() -> None:
            async def pump() -> None:
                async for event in _events(
                    prompt, system_prompt, self.model, True, images=images
                ):
                    events.put(event)

            try:
                asyncio.run(pump())
            except BaseException as e:  # noqa: BLE001 - re-raised in the caller
                events.put(e)
            finally:
                events.put(done)

        threading.Thread(target=worker, daemon=True).start()
        streamed = False
        while True:
            item = events.get()
            if item is done:
                break
            if isinstance(item, BaseException):
                raise item
            if isinstance(item, ClaudeCodeReply):
                if not streamed and item.text:
                    yield ChatGenerationChunk(message=AIMessageChunk(content=item.text))
                continue
            streamed = True
            chunk = ChatGenerationChunk(message=AIMessageChunk(content=item))
            if run_manager:
                run_manager.on_llm_new_token(item, chunk=chunk)
            yield chunk


# ---------------------------------------------------------------------------
# Esperanto language model
# ---------------------------------------------------------------------------


@dataclass
class ClaudeCodeLanguageModel(LanguageModel):
    """Esperanto-compatible wrapper so ModelManager can return this provider."""

    @property
    def provider(self) -> str:
        return PROVIDER

    def _get_default_model(self) -> str:
        return DEFAULT_MODEL

    def _get_models(self) -> List[Model]:
        return [
            Model(id=name, owned_by="Anthropic", type="language")
            for name, _ in FALLBACK_MODELS
        ]

    def _completion(self, reply: ClaudeCodeReply) -> ChatCompletion:
        return ChatCompletion(
            id=f"claude-code-{uuid.uuid4().hex}",
            choices=[
                Choice(
                    index=0,
                    message=Message(role="assistant", content=reply.text),
                    finish_reason="stop",
                )
            ],
            model=reply.model,
            provider=PROVIDER,
            usage=Usage(
                prompt_tokens=reply.input_tokens,
                completion_tokens=reply.output_tokens,
                total_tokens=reply.input_tokens + reply.output_tokens,
            ),
        )

    def chat_complete(self, messages, stream=None, **kwargs):  # type: ignore[override]
        reply = run_sync(lambda: complete(messages, self.get_model_name()))
        return self._completion(reply)

    async def achat_complete(self, messages, stream=None, **kwargs):  # type: ignore[override]
        return self._completion(await complete(messages, self.get_model_name()))

    def to_langchain(self) -> ChatClaudeCode:
        return ChatClaudeCode(model=self.get_model_name())
