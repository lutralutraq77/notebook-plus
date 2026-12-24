import sqlite3
from typing import Annotated, Any, Dict, List, Optional, Tuple

from ai_prompter import Prompter
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import SystemMessage
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from typing_extensions import TypedDict

from open_notebook.ai.provision import provision_langchain_model
from open_notebook.config import LANGGRAPH_CHECKPOINT_FILE
from open_notebook.domain.notebook import Source, SourceInsight
from open_notebook.exceptions import IncompleteGenerationError, OpenNotebookError
from open_notebook.graphs import long_documents
from open_notebook.utils import clean_thinking_content, token_count
from open_notebook.utils.citations import (
    annotate_citations,
    quoted_citations_enabled,
)
from open_notebook.utils.context_builder import (
    build_source_context,
    format_source_context,
)
from open_notebook.utils.error_classifier import (
    classify_error,
    is_context_length_error,
)
from open_notebook.utils.excerpts import (
    EXCERPTS_NOTICE,
    LongText,
    Searches,
    pick_excerpts,
)
from open_notebook.utils.sync_bridge import run_sync
from open_notebook.utils.text_utils import extract_text_content

# Longer sources, with their insights, are sent as excerpts.
MAX_SOURCE_TOKENS = 50_000


class SourceChatState(TypedDict):
    messages: Annotated[list, add_messages]
    source_id: str
    source: Optional[Source]
    insights: Optional[List[SourceInsight]]
    context: Optional[str]
    model_override: Optional[str]
    context_indicators: Optional[Dict[str, List[str]]]


def _source_content_is_available(
    source_info: Dict,
    context_data: Dict,
) -> bool:
    """Return whether source text, whole or in part, is available."""
    status = context_data.get("metadata", {}).get("source_text_status")
    if status is not None:
        return status in {"available", "truncated", "excerpts"}
    full_text = source_info.get("full_text")
    return isinstance(full_text, str) and bool(full_text.strip())


def call_model_with_source_context(
    state: SourceChatState, config: RunnableConfig
) -> dict:
    """
    Main function that builds source context and calls the model.

    This function:
    1. Uses build_source_context to build source-specific context
    2. Applies the source_chat Jinja2 prompt template
    3. Handles model provisioning with override support
    4. Tracks context indicators for referenced insights/content
    """
    try:
        return _call_model_with_source_context_inner(state, config)
    except OpenNotebookError:
        raise
    except Exception as e:
        error_class, user_message = classify_error(e)
        raise error_class(user_message) from e


def _build_prompt(
    state: SourceChatState, context_data: Dict, quote_citations: bool
) -> Tuple[list, Dict[str, Any]]:
    """The messages to send for this context, and the state to save with them."""
    # Extract source and insights from context
    source = None
    insights = []
    context_indicators: dict[str, list[str | None]] = {
        "sources": [],
        "insights": [],
        "notes": [],
    }

    if context_data.get("sources"):
        source_info = context_data["sources"][0]  # First source
        source = Source(**source_info) if isinstance(source_info, dict) else source_info
        if (
            isinstance(source_info, dict)
            and _source_content_is_available(source_info, context_data)
            and source.id
        ):
            context_indicators["sources"].append(source.id)

    if context_data.get("insights"):
        for insight_data in context_data["insights"]:
            insight = (
                SourceInsight(**insight_data)
                if isinstance(insight_data, dict)
                else insight_data
            )
            insights.append(insight)
            context_indicators["insights"].append(insight.id)

    # Format context for the prompt
    formatted_context = _format_source_context(context_data)

    # Build prompt data for the template
    prompt_data = {
        "source": source.model_dump() if source else None,
        "insights": [insight.model_dump() for insight in insights] if insights else [],
        "context": formatted_context,
        "context_indicators": context_indicators,
    }

    # Apply the source_chat prompt template
    excerpts = context_data.get("metadata", {}).get("source_text_status") == "excerpts"
    system_prompt = Prompter(prompt_template="source_chat/system").render(
        data={
            **prompt_data,
            "quote_citations": quote_citations,
            "excerpts_notice": EXCERPTS_NOTICE if excerpts else None,
        }
    )
    payload = [SystemMessage(content=system_prompt)] + state.get("messages", [])
    return payload, {
        "source": source,
        "insights": insights,
        "context": formatted_context,
        "context_indicators": context_indicators,
    }


def _call_model_with_source_context_inner(
    state: SourceChatState, config: RunnableConfig
) -> dict:
    source_id = state.get("source_id")
    if not source_id:
        raise ValueError("source_id is required in state")

    model_id = config.get("configurable", {}).get("model_id") or state.get(
        "model_override"
    )
    quote_citations = run_sync(quoted_citations_enabled)
    searches: Optional[Searches] = None

    def provision(payload: list) -> BaseChatModel:
        return run_sync(
            lambda: provision_langchain_model(
                str(payload), model_id, "chat", max_tokens=8192
            )
        )

    async def shorten(text: str, max_tokens: int) -> str:
        """The source's passages that match the question."""
        nonlocal searches
        if searches is None:
            source = await Source.get(source_id)
            searches = await long_documents.write_searches(
                state.get("messages", []),
                [source.title] if source.title else [],
                model_id,
            )
        budget = min(max_tokens, long_documents.EXCERPT_TOKENS)
        return pick_excerpts([LongText(text)], searches, budget)[0]

    def ask(max_tokens: int) -> Tuple[Any, Dict[str, Any]]:
        context_data = run_sync(
            lambda: build_source_context(
                source_id=source_id, max_tokens=max_tokens, shorten=shorten
            )
        )
        payload, saved = _build_prompt(state, context_data, quote_citations)
        return provision(payload).invoke(payload), saved

    # Sent whole up to this size, or less if the model is known to read less.
    max_tokens = MAX_SOURCE_TOKENS
    without_context, _ = _build_prompt(state, {}, quote_citations)
    window = long_documents.prompt_window(provision(without_context))
    if window is not None:
        room = window - token_count(str(without_context))
        max_tokens = min(max_tokens, max(long_documents.MIN_EXCERPT_TOKENS, room))

    # A model that refuses the prompt as too long gets less of the source.
    retries = [
        size
        for size in (long_documents.EXCERPT_TOKENS, long_documents.SMALL_EXCERPT_TOKENS)
        if size < max_tokens
    ]
    while True:
        try:
            ai_message, saved = ask(max_tokens)
            break
        except Exception as e:
            if not retries or not is_context_length_error(e):
                raise
            max_tokens = retries.pop(0)

    # Clean thinking content from AI response (e.g., <think>...</think> tags)
    content = extract_text_content(ai_message.content)
    cleaned_content = clean_thinking_content(content)
    if not cleaned_content.strip():
        # Raising inside the node keeps LangGraph from checkpointing a blank
        # AI message that would be replayed as context later.
        raise IncompleteGenerationError(
            "The model returned an empty response. Try again, or pick a "
            "different model if this keeps happening."
        )
    if quote_citations:
        cleaned_content, _ = run_sync(lambda: annotate_citations(cleaned_content))
    cleaned_message = ai_message.model_copy(update={"content": cleaned_content})

    return {"messages": cleaned_message, **saved}


def _format_source_context(context_data: Dict) -> str:
    """Format context through the builder's shared budgeted renderer."""
    return format_source_context(context_data)


# Create SQLite checkpointer
conn = sqlite3.connect(
    LANGGRAPH_CHECKPOINT_FILE,
    check_same_thread=False,
)
memory = SqliteSaver(conn)

# Create the StateGraph
source_chat_state = StateGraph(SourceChatState)
source_chat_state.add_node("source_chat_agent", call_model_with_source_context)
source_chat_state.add_edge(START, "source_chat_agent")
source_chat_state.add_edge("source_chat_agent", END)
source_chat_graph = source_chat_state.compile(checkpointer=memory)
