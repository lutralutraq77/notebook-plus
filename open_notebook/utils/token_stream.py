"""Collect an LLM's tokens from inside a (sync) LangGraph run.

Pass ``TokenStreamHandler`` in the run's callbacks. LangChain then streams any
chat model that can stream (it is a "streaming" handler, the same kind
LangGraph uses), and every new token is passed to ``on_token``, which may be
called from a worker thread.
"""

from typing import Any, AsyncIterator, Callable, Iterator, TypeVar
from uuid import UUID

from langchain_core.callbacks import BaseCallbackHandler

T = TypeVar("T")


class TokenStreamHandler(BaseCallbackHandler):
    """Forwards each new LLM token; marks the run as streaming."""

    def __init__(self, on_token: Callable[[str], object]) -> None:
        super().__init__()
        self._on_token = on_token

    def on_llm_new_token(self, token: Any, **kwargs: Any) -> Any:  # type: ignore[override]
        # Some providers stream content blocks instead of plain strings.
        if isinstance(token, list):
            token = "".join(
                str(part.get("text", "")) if isinstance(part, dict) else str(part)
                for part in token
            )
        if token:
            self._on_token(str(token))

    # These two make LangChain treat this as a streaming handler
    # (langchain_core.tracers._streaming._StreamingCallbackHandler), so chat
    # models call their streaming API instead of returning the whole reply.
    def tap_output_aiter(
        self, run_id: UUID, output: AsyncIterator[T]
    ) -> AsyncIterator[T]:
        return output

    def tap_output_iter(self, run_id: UUID, output: Iterator[T]) -> Iterator[T]:
        return output
