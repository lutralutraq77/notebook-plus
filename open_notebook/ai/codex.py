"""OpenAI models through the owner's ChatGPT plan, via the Codex CLI.

The ``codex`` provider runs ``codex exec`` (OpenAI's Codex CLI, installed
separately: ``npm install -g @openai/codex``) and uses the ChatGPT sign-in the
CLI already holds (``codex login`` on this machine). Usage draws from the
ChatGPT plan's Codex limits; no API key is involved. ``OPENAI_API_KEY`` and
``CODEX_API_KEY`` are blanked in the subprocess so a key can't take over.

Every call is plain text generation: the user's Codex config, rules and
AGENTS.md files are ignored, Codex's agent instructions are replaced with
Open Notebook's prompt, the shell and other tools, web search, analytics and
update checks are off, the sandbox is read-only, nothing is saved to Codex's
session history, and Codex runs in an empty directory outside the checkout.

``ChatCodex`` (LangChain) and ``CodexLanguageModel`` (Esperanto) wrap the
same call, like ``claude_code.py``; prompts are built the same way.
"""

from __future__ import annotations

import asyncio
import json
import os
import queue
import shutil
import tempfile
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, AsyncIterator, Dict, Iterator, List, Optional, Sequence, Union

from esperanto import LanguageModel
from esperanto.common_types import ChatCompletion, Choice, Message, Model, Usage
from langchain_core.callbacks import (
    AsyncCallbackManagerForLLMRun,
    CallbackManagerForLLMRun,
)
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult
from loguru import logger

from open_notebook.ai.claude_code import build_prompt
from open_notebook.config import DEFAULT_LLM_TIMEOUT_SECONDS
from open_notebook.exceptions import (
    AuthenticationError,
    ConfigurationError,
    ContextLengthExceededError,
    ExternalServiceError,
    NetworkError,
    RateLimitError,
)
from open_notebook.utils.error_classifier import classify_error
from open_notebook.utils.sync_bridge import run_sync

PROVIDER = "codex"
DEFAULT_MODEL = "gpt-5.5"

# Used when the CLI can't be asked for its model catalog.
FALLBACK_MODELS: tuple[tuple[str, str], ...] = (("gpt-5.5", "GPT-5.5"),)

INSTALL_HINT = (
    "The Codex provider needs the Codex CLI: install it with "
    "`npm install -g @openai/codex`, or set OPEN_NOTEBOOK_CODEX_BIN to its path."
)
LOGIN_HINT = (
    "Codex isn't signed in to ChatGPT, or its sign-in has expired. On this "
    "machine run `codex logout` and then `codex login`, and sign in with ChatGPT."
)

# Overrides the subprocess inherits on top of the parent environment.
_SUBPROCESS_ENV = {
    # A key would bill the API instead of using the ChatGPT plan.
    "OPENAI_API_KEY": "",
    "CODEX_API_KEY": "",
    "NO_COLOR": "1",
}

# Codex adds its own context (working directory, sandbox and approval
# settings). None of it belongs in Open Notebook's answers.
PREAMBLE = (
    "You are the language model behind Notebook+ (Open Notebook), a research "
    "and study assistant. The tool that relays your messages may add its own "
    "context (a working directory, sandbox or environment details). Ignore it "
    "completely: never mention or use it. You have no tools and no file access, "
    "and must not try to run commands. Follow the instructions below and answer "
    "only from them and the user's messages, as plain text or Markdown."
)

# Agent features that have no place in plain text generation. Unknown names
# make the CLI refuse to start, so only names this CLI lists are passed.
_FEATURES_OFF = (
    "shell_tool",
    "unified_exec",
    "apps",
    "plugins",
    "multi_agent",
    "browser_use",
    "computer_use",
    "image_generation",
    "hooks",
    "view_image",
    "goals",
)


class CodexPlanLimitError(RateLimitError):
    """The ChatGPT plan's Codex usage limit (or a rate limit) was reached."""


def _binary() -> str:
    configured = os.environ.get("OPEN_NOTEBOOK_CODEX_BIN", "").strip()
    if configured:
        return configured
    found = shutil.which("codex")
    if found:
        return found
    local = Path.home() / ".local/bin/codex"
    if local.exists():
        return str(local)
    raise ConfigurationError(INSTALL_HINT)


def _working_dir() -> str:
    """An empty private directory outside the checkout: no project, no AGENTS.md."""
    uid = os.getuid() if hasattr(os, "getuid") else 0
    path = Path(tempfile.gettempdir()) / f"codex-workspace-{uid}"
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


_available_features: Optional[set[str]] = None


async def _features() -> set[str]:
    """Feature names this CLI knows (cached), so --disable never fails."""
    global _available_features
    if _available_features is None:
        names: set[str] = set()
        try:
            proc = await asyncio.create_subprocess_exec(
                _binary(),
                "features",
                "list",
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
                env={**os.environ, **_SUBPROCESS_ENV},
            )
            out, _ = await asyncio.wait_for(proc.communicate(), 30)
            names = {
                line.split()[0] for line in out.decode().splitlines() if line.strip()
            }
        except (OSError, asyncio.TimeoutError, ConfigurationError) as e:
            logger.debug(f"Could not list Codex features: {e}")
        _available_features = names
    return _available_features


def build_args(
    model: Optional[str], instructions_file: str, features: set[str]
) -> List[str]:
    """`codex exec` arguments for one isolated, tool-free text turn (prompt on stdin)."""
    args = [
        "exec",
        "--json",
        "--ephemeral",
        "--ignore-user-config",
        "--ignore-rules",
        "--skip-git-repo-check",
        "--sandbox",
        "read-only",
        "--color",
        "never",
        "-C",
        _working_dir(),
        "-c",
        f"model_instructions_file={json.dumps(instructions_file)}",
        "-c",
        "project_doc_max_bytes=0",
        "-c",
        'web_search="disabled"',
        "-c",
        "analytics.enabled=false",
        "-c",
        "check_for_update_on_startup=false",
        "-c",
        'approval_policy="never"',
    ]
    effort = os.environ.get("OPEN_NOTEBOOK_CODEX_REASONING_EFFORT", "").strip()
    if effort:
        args += ["-c", f"model_reasoning_effort={json.dumps(effort)}"]
    if model:
        args += ["-m", model]
    for name in _FEATURES_OFF:
        if name in features:
            args += ["--disable", name]
    args.append("-")
    return args


# ---------------------------------------------------------------------------
# Running a call
# ---------------------------------------------------------------------------


@dataclass
class CodexReply:
    text: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    duration_ms: int = 0


def plan_limit_error(detail: str = "") -> CodexPlanLimitError:
    message = "Codex's usage limit on your ChatGPT plan has been reached."
    if detail:
        # The CLI's message says when it resets, e.g. "try again at 3:05 PM".
        message += f" ({detail.strip()[:200]})"
    message += (
        " Try again later, or set a Fallback Model in Manage → Models to keep "
        "working on another model meanwhile."
    )
    return CodexPlanLimitError(message)


def error_for(detail: str) -> Exception:
    """Map a Codex failure message to a typed Open Notebook error."""
    lower = (detail or "").lower()
    # First: a token count in the message can contain "429" or "401".
    error_class, message = classify_error(Exception(detail))
    if error_class is ContextLengthExceededError:
        return error_class(message)
    if (
        "usage limit" in lower
        or "rate limit" in lower
        or "429" in lower
        or "quota" in lower
    ):
        return plan_limit_error(detail)
    if (
        "log in" in lower
        or "login" in lower
        or "sign in" in lower
        or "refresh token" in lower
        or "could not be refreshed" in lower
        or "401" in lower
        or "unauthorized" in lower
    ):
        return AuthenticationError(LOGIN_HINT)
    if "model" in lower and (
        "not supported" in lower or "not found" in lower or "does not exist" in lower
    ):
        return ConfigurationError(
            f"Codex can't use this model with your ChatGPT plan: {detail.strip()[:200]}"
        )
    if any(
        code in lower for code in ("500", "502", "503", "overloaded", "unavailable")
    ):
        return ExternalServiceError(
            "Codex is temporarily unavailable. Please try again in a few minutes."
        )
    short = (detail or "unknown error").strip()
    return ExternalServiceError(f"Codex error: {short[:300]}")


def _event_error(event: Dict[str, Any]) -> str:
    error = event.get("error")
    if isinstance(error, dict):
        return str(error.get("message") or error)
    return str(event.get("message") or error or "")


def parse_events(lines: Sequence[str], model: str) -> CodexReply:
    """Turn `codex exec --json` output into a reply, or raise a typed error."""
    texts: List[str] = []
    errors: List[str] = []
    usage: Dict[str, Any] = {}
    failed = False
    for line in lines:
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        kind = event.get("type")
        item = event.get("item") or {}
        if kind == "item.completed" and item.get("type") == "agent_message":
            texts.append(str(item.get("text") or ""))
        elif kind == "item.completed" and item.get("type") == "error":
            errors.append(str(item.get("message") or ""))
        elif kind == "error":
            errors.append(_event_error(event))
        elif kind == "turn.failed":
            failed = True
            errors.append(_event_error(event))
        elif kind == "turn.completed":
            usage = event.get("usage") or {}
    text = "\n\n".join(t for t in texts if t.strip()).strip()
    if failed or (not text and errors):
        # The last message is the final reason; retries come before it.
        raise error_for(
            next((e for e in reversed(errors) if e.strip()), "Codex returned an error.")
        )
    if not text:
        raise ExternalServiceError("Codex returned no reply.")
    return CodexReply(
        text=text,
        model=model,
        input_tokens=int(usage.get("input_tokens") or 0),
        output_tokens=int(usage.get("output_tokens") or 0),
    )


async def complete(
    messages: Sequence[Union[BaseMessage, Dict[str, Any]]],
    model: Optional[str] = None,
) -> CodexReply:
    """One Codex turn over ``messages`` (no streaming: the CLI sends whole messages)."""
    system_prompt, prompt = build_prompt(messages)
    if not prompt.strip():
        raise ExternalServiceError("Nothing to send to Codex: the prompt is empty.")
    used_model = model or DEFAULT_MODEL
    fd, instructions = tempfile.mkstemp(
        prefix="instructions-", suffix=".md", dir=_working_dir()
    )
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(full_system_prompt(system_prompt))
    started = time.monotonic()
    try:
        args = build_args(used_model, instructions, await _features())
        try:
            proc = await asyncio.create_subprocess_exec(
                _binary(),
                *args,
                cwd=_working_dir(),
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env={**os.environ, **_SUBPROCESS_ENV},
                start_new_session=True,
            )
        except FileNotFoundError as e:
            raise ConfigurationError(INSTALL_HINT) from e
        try:
            out, err = await asyncio.wait_for(
                proc.communicate(prompt.encode("utf-8")), _timeout_seconds()
            )
        except asyncio.TimeoutError as e:
            proc.kill()
            raise NetworkError(
                "Codex took too long to respond. Try again, use a faster model, or "
                "raise ESPERANTO_LLM_TIMEOUT (180 seconds by default)."
            ) from e
    finally:
        try:
            os.unlink(instructions)
        except OSError:
            pass

    lines = out.decode("utf-8", "replace").splitlines()
    try:
        reply = parse_events(lines, used_model)
    except ExternalServiceError as e:
        stderr = err.decode("utf-8", "replace").strip()
        if proc.returncode and stderr and "Codex returned no reply" in str(e):
            raise error_for(stderr.splitlines()[-1]) from e
        raise
    reply.duration_ms = int((time.monotonic() - started) * 1000)
    logger.debug(
        f"Codex reply from {used_model}: {len(reply.text)} chars in {reply.duration_ms} ms"
    )
    return reply


# ---------------------------------------------------------------------------
# Login check and model discovery
# ---------------------------------------------------------------------------


async def _run(*args: str, timeout: float = 30) -> tuple[int, str]:
    proc = await asyncio.create_subprocess_exec(
        _binary(),
        *args,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
        env={**os.environ, **_SUBPROCESS_ENV},
    )
    out, _ = await asyncio.wait_for(proc.communicate(), timeout)
    return proc.returncode or 0, out.decode("utf-8", "replace")


async def check_login() -> tuple[bool, str]:
    """Confirm Codex is signed in with ChatGPT (not an API key) and answers."""
    try:
        _, status = await _run("login", "status")
    except ConfigurationError as e:
        return False, str(e)
    except Exception as e:
        return False, f"Could not start Codex: {str(e)[:200]}"
    lower = status.lower()
    if "api key" in lower:
        return False, (
            "Codex is signed in with an API key, not your ChatGPT plan. Run "
            "`codex logout` and then `codex login` with ChatGPT."
        )
    if "chatgpt" not in lower:
        return False, LOGIN_HINT
    # The stored sign-in can have expired; a one-word reply proves it works.
    try:
        reply = await complete(
            [{"role": "user", "content": "Reply with the single word OK."}]
        )
    except AuthenticationError:
        return False, LOGIN_HINT
    except Exception as e:
        return False, str(e)[:300]
    return (
        True,
        f"Signed in with ChatGPT; {reply.model} answered in {reply.duration_ms / 1000:.1f} s.",
    )


async def list_models() -> List[Dict[str, str]]:
    """Models the ChatGPT plan offers in Codex, as [{"name", "description"}]."""
    try:
        code, out = await _run("debug", "models", timeout=60)
        data = json.loads(out[out.index("{") :] if "{" in out else out)
        items = data.get("models", data) if isinstance(data, dict) else data
        models = [
            {
                "name": str(m.get("slug")),
                "description": str(m.get("display_name") or ""),
            }
            for m in items
            if isinstance(m, dict)
            and m.get("slug")
            and m.get("visibility", "list") == "list"
        ]
        if models:
            return models
    except Exception as e:
        logger.warning(f"Could not list Codex models: {e}")
    return [{"name": name, "description": label} for name, label in FALLBACK_MODELS]


# ---------------------------------------------------------------------------
# LangChain chat model and Esperanto language model
# ---------------------------------------------------------------------------


class ChatCodex(BaseChatModel):
    """LangChain chat model backed by Codex on the owner's ChatGPT plan."""

    model: str = DEFAULT_MODEL

    @property
    def _llm_type(self) -> str:
        return "codex"

    @property
    def _identifying_params(self) -> Dict[str, Any]:
        return {"model": self.model}

    def _result(self, reply: CodexReply) -> ChatResult:
        message = AIMessage(
            content=reply.text,
            id=f"codex-{uuid.uuid4().hex}",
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
        # The CLI delivers whole messages, so the reply arrives as one chunk.
        reply = await complete(messages, self.model)
        chunk = ChatGenerationChunk(message=AIMessageChunk(content=reply.text))
        if run_manager:
            await run_manager.on_llm_new_token(reply.text, chunk=chunk)
        yield chunk

    def _stream(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Optional[CallbackManagerForLLMRun] = None,
        **kwargs: Any,
    ) -> Iterator[ChatGenerationChunk]:
        """Sync streaming for the checkpointed chat graphs: one chunk, from a worker thread."""
        results: "queue.Queue[Any]" = queue.Queue()

        def worker() -> None:
            try:
                results.put(asyncio.run(complete(messages, self.model)))
            except BaseException as e:  # noqa: BLE001 - re-raised in the caller
                results.put(e)

        threading.Thread(target=worker, daemon=True).start()
        item = results.get()
        if isinstance(item, BaseException):
            raise item
        chunk = ChatGenerationChunk(message=AIMessageChunk(content=item.text))
        if run_manager:
            run_manager.on_llm_new_token(item.text, chunk=chunk)
        yield chunk


@dataclass
class CodexLanguageModel(LanguageModel):
    """Esperanto-compatible wrapper so ModelManager can return this provider."""

    @property
    def provider(self) -> str:
        return PROVIDER

    def _get_default_model(self) -> str:
        return DEFAULT_MODEL

    def _get_models(self) -> List[Model]:
        return [
            Model(id=name, owned_by="OpenAI", type="language")
            for name, _ in FALLBACK_MODELS
        ]

    def _completion(self, reply: CodexReply) -> ChatCompletion:
        return ChatCompletion(
            id=f"codex-{uuid.uuid4().hex}",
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
        return self._completion(
            run_sync(lambda: complete(messages, self.get_model_name()))
        )

    async def achat_complete(self, messages, stream=None, **kwargs):  # type: ignore[override]
        return self._completion(await complete(messages, self.get_model_name()))

    def to_langchain(self) -> ChatCodex:
        return ChatCodex(model=self.get_model_name())
