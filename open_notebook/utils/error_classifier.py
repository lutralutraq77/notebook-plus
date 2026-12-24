"""
Error classification utility for LLM provider errors.

Maps raw exceptions from AI providers/Esperanto/LangChain to user-friendly
error messages and appropriate exception types.
"""

from loguru import logger

from open_notebook.exceptions import (
    AuthenticationError,
    ConfigurationError,
    ContextLengthExceededError,
    ExternalServiceError,
    NetworkError,
    OpenNotebookError,
    RateLimitError,
)

_CONTEXT_LENGTH_MESSAGE = (
    "Content too large for the selected model. Try using a smaller selection or a "
    "model with a larger context window."
)

# Classification rules: (keywords, exception_class, user_message or None to pass through)
_CLASSIFICATION_RULES: list[tuple[list[str], type[OpenNotebookError], str | None]] = [
    # Prompts that are too long, in the providers' own words. First, because the
    # token counts in these messages can contain "401" or "429".
    (
        [
            "context length",
            "maximum context",
            "context_length_exceeded",
            "context window",
            "context size",
            "input token count",
            "prompt is too long",
            "input is too long",
        ],
        ContextLengthExceededError,
        _CONTEXT_LENGTH_MESSAGE,
    ),
    # Authentication errors
    (
        ["authentication", "unauthorized", "invalid api key", "invalid_api_key", "401"],
        AuthenticationError,
        "Authentication failed. Please check your API key in Manage -> Models.",
    ),
    # Rate limit errors
    (
        ["rate limit", "rate_limit", "429", "too many requests", "quota exceeded"],
        RateLimitError,
        "Rate limit exceeded. Please wait a moment and try again.",
    ),
    # Model not found (pass through original message)
    (
        ["model not found", "does not exist", "model_not_found"],
        ConfigurationError,
        None,
    ),
    # Configuration errors from provision.py (pass through)
    (
        ["no model configured", "please go to settings", "please go to manage"],
        ConfigurationError,
        None,
    ),
    # Network errors (connect timeouts included: the provider was never reached)
    (
        [
            "connecterror",
            "connecttimeout",
            "connection timed out",
            "connection refused",
            "connection error",
        ],
        NetworkError,
        "Could not connect to the AI provider. Please check your network connection and provider URL.",
    ),
    # Read timeouts: the provider was reached but didn't answer within
    # ESPERANTO_LLM_TIMEOUT (180 s unless set)
    (
        ["timeoutexception", "timed out", "timeout"],
        NetworkError,
        "The AI provider took too long to respond. Try again, use a faster model, or raise ESPERANTO_LLM_TIMEOUT (180 seconds by default).",
    ),
    # Other context length errors
    (
        [
            "token limit",
            "max_tokens",
        ],
        ContextLengthExceededError,
        _CONTEXT_LENGTH_MESSAGE,
    ),
    # Payload too large errors
    (
        ["413", "payload too large", "request entity too large"],
        ExternalServiceError,
        "The request payload is too large for the AI provider. Try reducing the content size or using a different model.",
    ),
    # Provider availability errors
    (
        [
            "500",
            "502",
            "503",
            "service unavailable",
            "overloaded",
            "internal server error",
        ],
        ExternalServiceError,
        "The AI provider is temporarily unavailable. Please try again in a few minutes.",
    ),
]


def classify_error(exception: BaseException) -> tuple[type[OpenNotebookError], str]:
    """
    Classify a raw exception into a user-friendly error type and message.

    Args:
        exception: Any exception from LLM providers/Esperanto/LangChain

    Returns:
        Tuple of (exception_class, user_friendly_message)
    """
    # Typed errors already carry a user-facing message (for example Claude's
    # plan-limit reset time); re-classifying by keyword would replace it.
    if isinstance(exception, OpenNotebookError):
        return type(exception), str(exception)

    error_str = str(exception).lower()
    error_type_name = type(exception).__name__.lower()
    combined = f"{error_type_name}: {error_str}"

    for keywords, exc_class, message in _CLASSIFICATION_RULES:
        for keyword in keywords:
            if keyword in combined:
                user_message = (
                    message if message is not None else _truncate(str(exception))
                )
                return exc_class, user_message

    # Unclassified error - log for future improvement
    logger.warning(f"Unclassified LLM error ({type(exception).__name__}): {exception}")
    return ExternalServiceError, f"AI service error: {_truncate(str(exception))}"


def is_context_length_error(exception: BaseException) -> bool:
    """Whether the model refused the prompt because it is too long."""
    return classify_error(exception)[0] is ContextLengthExceededError


def _truncate(text: str, max_length: int = 200) -> str:
    """Truncate text to max_length to avoid leaking verbose internal details."""
    if len(text) <= max_length:
        return text
    return text[:max_length] + "..."
