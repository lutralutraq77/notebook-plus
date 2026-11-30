"""Claude Code (subscription) provider: prompts, errors, isolation and wiring.

No test here starts Claude Code: SDK calls are replaced with fake message
streams. Tests that build SDK objects are skipped when the claude-code extra
is not installed.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from open_notebook.ai.claude_code import (
    ChatClaudeCode,
    ClaudeCodeLanguageModel,
    ClaudePlanLimitError,
    _error_for,
    build_prompt,
    plan_limit_error,
)
from open_notebook.exceptions import (
    AuthenticationError,
    ExternalServiceError,
    RateLimitError,
)
from open_notebook.utils.error_classifier import classify_error

# ---------------------------------------------------------------------------
# Prompt construction
# ---------------------------------------------------------------------------


def test_single_user_message_is_sent_as_is():
    system, prompt = build_prompt([HumanMessage(content="Summarise this.")])
    assert system == ""
    assert prompt == "Summarise this."


def test_system_messages_become_the_system_prompt():
    system, prompt = build_prompt(
        [SystemMessage(content="Be brief."), HumanMessage(content="Hi")]
    )
    assert system == "Be brief."
    assert prompt == "Hi"


def test_conversation_becomes_a_transcript_ending_with_the_last_question():
    system, prompt = build_prompt(
        [
            SystemMessage(content="sys"),
            HumanMessage(content="My name is Ada."),
            AIMessage(content="Hi Ada."),
            HumanMessage(content="What is my name?"),
        ]
    )
    assert system == "sys"
    assert "<user>\nMy name is Ada.\n</user>" in prompt
    assert "<assistant>\nHi Ada.\n</assistant>" in prompt
    assert prompt.rstrip().endswith("What is my name?")
    # The latest question is not repeated inside the transcript.
    assert prompt.count("What is my name?") == 1


def test_dict_messages_and_content_blocks_are_supported():
    system, prompt = build_prompt(
        [
            {"role": "system", "content": "s"},
            {"role": "user", "content": [{"type": "text", "text": "a"}, "b"]},
        ]
    )
    assert (system, prompt) == ("s", "ab")


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------


def test_rate_limit_maps_to_plan_limit_error_with_reset_time():
    error = _error_for(
        "rate_limit",
        limit={"rate_limit_type": "seven_day_opus", "resets_at": 1796025600},
    )
    assert isinstance(error, ClaudePlanLimitError)
    assert isinstance(error, RateLimitError)
    assert "weekly Opus limit" in str(error)
    assert "resets at" in str(error)
    assert "Fallback Model" in str(error)


def test_status_429_is_a_plan_limit_even_without_details():
    assert isinstance(_error_for(None, "", status=429), ClaudePlanLimitError)


def test_authentication_failure_explains_how_to_sign_in():
    error = _error_for("authentication_failed")
    assert isinstance(error, AuthenticationError)
    assert "/login" in str(error)
    assert "setup-token" in str(error)


def test_overloaded_maps_to_external_service_error():
    assert isinstance(_error_for(None, "", status=529), ExternalServiceError)


def test_classify_error_keeps_typed_messages():
    error = plan_limit_error("five_hour", 1796025600)
    exc_class, message = classify_error(error)
    assert exc_class is ClaudePlanLimitError
    assert message == str(error)


# ---------------------------------------------------------------------------
# Wiring
# ---------------------------------------------------------------------------


def test_language_model_wrapper():
    model = ClaudeCodeLanguageModel(model_name="haiku")
    assert model.provider == "claude_code"
    lc = model.to_langchain()
    assert isinstance(lc, ChatClaudeCode)
    assert lc.model == "haiku"


@pytest.mark.asyncio
async def test_model_manager_returns_claude_code_model():
    from open_notebook.ai.models import Model, ModelManager

    record = Model(id="model:cc", name="opus", provider="claude_code", type="language")
    with patch.object(Model, "get", AsyncMock(return_value=record)):
        model = await ModelManager().get_model("model:cc")
    assert isinstance(model, ClaudeCodeLanguageModel)
    assert model.get_model_name() == "opus"


@pytest.mark.asyncio
async def test_model_manager_rejects_non_language_claude_code_models():
    from open_notebook.ai.models import Model, ModelManager
    from open_notebook.exceptions import ConfigurationError

    record = Model(id="model:cc", name="x", provider="claude_code", type="embedding")
    with patch.object(Model, "get", AsyncMock(return_value=record)):
        with pytest.raises(ConfigurationError):
            await ModelManager().get_model("model:cc")


@pytest.mark.asyncio
async def test_fallback_model_takes_over_on_plan_limit():
    from open_notebook.ai import provision

    class LimitedClaude(GenericFakeChatModel):
        async def _agenerate(self, *args, **kwargs):
            raise plan_limit_error("five_hour")

    primary = MagicMock(spec=ClaudeCodeLanguageModel)
    primary.provider = "claude_code"
    primary.get_model_name.return_value = "opus"
    fallback_lc = GenericFakeChatModel(
        messages=iter([AIMessage(content="from fallback")])
    )
    fallback = MagicMock(spec=ClaudeCodeLanguageModel)
    fallback.provider = "claude_code"
    fallback.get_model_name.return_value = "sonnet"
    fallback.to_langchain.return_value = fallback_lc
    defaults = MagicMock(fallback_model="model:sonnet")

    with (
        patch.object(
            provision.model_manager, "get_defaults", AsyncMock(return_value=defaults)
        ),
        patch.object(
            provision.model_manager, "get_model", AsyncMock(return_value=fallback)
        ),
    ):
        chain = await provision._with_plan_limit_fallback(
            LimitedClaude(messages=iter([])), primary
        )
    result = await chain.ainvoke("hi")
    assert result.content == "from fallback"


@pytest.mark.asyncio
async def test_no_fallback_configured_returns_the_model_unchanged():
    from open_notebook.ai import provision

    model = ChatClaudeCode(model="opus")
    primary = ClaudeCodeLanguageModel(model_name="opus")
    defaults = MagicMock(fallback_model=None)
    with patch.object(
        provision.model_manager, "get_defaults", AsyncMock(return_value=defaults)
    ):
        assert await provision._with_plan_limit_fallback(model, primary) is model
