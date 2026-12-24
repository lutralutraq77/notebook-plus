from typing import cast

from esperanto import LanguageModel
from langchain_core.language_models.chat_models import BaseChatModel
from loguru import logger

from open_notebook.ai.models import model_manager
from open_notebook.exceptions import ConfigurationError
from open_notebook.utils import token_count

# Longer prompts go to the Large Context Model.
LARGE_CONTEXT_TOKENS = 105_000


async def provision_langchain_model(
    content, model_id, default_type, **kwargs
) -> BaseChatModel:
    """
    Returns the best model to use based on the context size and on whether there is a specific model being requested in Config.
    If context > 105_000, returns the large_context_model
    If model_id is specified in Config, returns that model
    Otherwise, returns the default model for the given type
    """
    tokens = token_count(content)
    model = None
    selection_reason = ""

    if tokens > LARGE_CONTEXT_TOKENS:
        selection_reason = f"large_context (content has {tokens} tokens)"
        logger.debug(
            f"Using large context model because the content has {tokens} tokens"
        )
        model = await model_manager.get_default_model("large_context", **kwargs)
    elif model_id:
        selection_reason = f"explicit model_id={model_id}"
        model = await model_manager.get_model(model_id, **kwargs)
    else:
        selection_reason = f"default for type={default_type}"
        model = await model_manager.get_default_model(default_type, **kwargs)

    logger.debug(f"Using model: {model}")

    if model is None:
        logger.error(
            f"Model provisioning failed: No model found. "
            f"Selection reason: {selection_reason}. "
            f"model_id={model_id}, default_type={default_type}. "
            f"Please check Manage → Models and ensure a default model is configured for '{default_type}'."
        )
        raise ConfigurationError(
            f"No model configured for {selection_reason}. "
            f"Please go to Manage → Models and configure a default model for '{default_type}'."
        )

    if not isinstance(model, LanguageModel):
        logger.error(
            f"Model type mismatch: Expected LanguageModel but got {type(model).__name__}. "
            f"Selection reason: {selection_reason}. "
            f"model_id={model_id}, default_type={default_type}."
        )
        raise ConfigurationError(
            f"Model is not a LanguageModel: {model}. "
            f"Please check that the model configured for '{default_type}' is a language model, not an embedding or speech model."
        )

    chat_model = model.to_langchain()
    if model.provider in ("claude_code", "codex"):
        return await _with_plan_limit_fallback(chat_model, model, **kwargs)
    return chat_model


async def _with_plan_limit_fallback(
    chat_model: BaseChatModel, primary: LanguageModel, **kwargs
) -> BaseChatModel:
    """Retry on the Fallback Model when Claude reports a plan limit.

    Only Claude Code models get this: plan limits are specific to it. The
    fallback can be any language model, including another Claude Code model
    (for example Sonnet when the weekly Opus limit is used up).
    """
    from open_notebook.ai.claude_code import ClaudePlanLimitError
    from open_notebook.ai.codex import CodexPlanLimitError

    defaults = await model_manager.get_defaults()
    fallback_id = defaults.fallback_model
    if not fallback_id:
        return chat_model
    try:
        fallback = await model_manager.get_model(fallback_id, **kwargs)
    except Exception as e:
        logger.warning(f"Fallback model {fallback_id} could not be loaded: {e}")
        return chat_model
    if not isinstance(fallback, LanguageModel):
        logger.warning(f"Fallback model {fallback_id} is not a language model")
        return chat_model
    if (
        fallback.provider == primary.provider
        and fallback.get_model_name() == primary.get_model_name()
    ):
        return chat_model
    logger.debug(
        f"Plan-limit fallback for {primary.get_model_name()}: "
        f"{fallback.provider}/{fallback.get_model_name()}"
    )
    # RunnableWithFallbacks supports invoke/ainvoke/astream, which is all the
    # graphs use; it is not a BaseChatModel subclass.
    return cast(
        BaseChatModel,
        chat_model.with_fallbacks(
            [fallback.to_langchain()],
            exceptions_to_handle=(ClaudePlanLimitError, CodexPlanLimitError),
        ),
    )
