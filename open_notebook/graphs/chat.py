import sqlite3
from typing import Annotated, Any, Optional

from ai_prompter import Prompter
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import SystemMessage
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from loguru import logger
from typing_extensions import TypedDict

from open_notebook.ai.provision import provision_langchain_model
from open_notebook.config import LANGGRAPH_CHECKPOINT_FILE
from open_notebook.domain.notebook import Notebook
from open_notebook.exceptions import IncompleteGenerationError, OpenNotebookError
from open_notebook.graphs import long_documents
from open_notebook.utils import clean_thinking_content, token_count
from open_notebook.utils.citations import (
    annotate_citations,
    quoted_citations_enabled,
)
from open_notebook.utils.error_classifier import (
    classify_error,
    is_context_length_error,
)
from open_notebook.utils.excerpts import EXCERPTS_NOTICE
from open_notebook.utils.sync_bridge import run_sync
from open_notebook.utils.text_utils import extract_text_content


class ThreadState(TypedDict):
    messages: Annotated[list, add_messages]
    notebook: Optional[Notebook]
    context: Optional[str]
    context_config: Optional[dict]
    model_override: Optional[str]


def _payload(
    state: ThreadState,
    context: Any,
    quote_citations: bool,
    excerpts_notice: Optional[str] = None,
) -> list:
    system_prompt = Prompter(prompt_template="chat/system").render(
        data={  # type: ignore[arg-type]
            **state,
            "context": context,
            "quote_citations": quote_citations,
            "excerpts_notice": excerpts_notice,
        }
    )
    return [SystemMessage(content=system_prompt)] + state.get("messages", [])


def _reply(state: ThreadState, model_id: Optional[str], quote_citations: bool) -> Any:
    """The model's reply, over excerpts of the context when it's too long whole."""

    def provision(payload: list) -> BaseChatModel:
        return run_sync(
            lambda: provision_langchain_model(
                str(payload), model_id, "chat", max_tokens=8192
            )
        )

    context = state.get("context")
    payload = _payload(state, context, quote_citations)
    model = provision(payload)
    if (
        not isinstance(context, dict)
        or long_documents.context_tokens(context) <= long_documents.MIN_EXCERPT_TOKENS
    ):
        return model.invoke(payload)

    if run_sync(lambda: long_documents.prompt_fits(token_count(str(payload)), model)):
        try:
            return model.invoke(payload)
        except Exception as e:
            if not is_context_length_error(e):
                raise
            logger.info("The model refused the whole context; sending excerpts")

    messages = state.get("messages", [])
    searches = run_sync(
        lambda: long_documents.write_searches(
            messages, long_documents.context_titles(context), model_id
        )
    )
    # A shorter prompt can go to another model than the whole one (provision.py).
    without_context = _payload(state, None, quote_citations)
    budget = long_documents.excerpt_budget(
        provision(without_context), token_count(str(without_context))
    )

    def ask(max_tokens: int) -> Any:
        excerpts = long_documents.excerpt_notebook_context(
            context, searches, max_tokens
        )
        payload = _payload(state, excerpts, quote_citations, EXCERPTS_NOTICE)
        return provision(payload).invoke(payload)

    try:
        return ask(budget)
    except Exception as e:
        smaller = long_documents.SMALL_EXCERPT_TOKENS
        if budget <= smaller or not is_context_length_error(e):
            raise
        return ask(smaller)


def call_model_with_messages(state: ThreadState, config: RunnableConfig) -> dict:
    try:
        quote_citations = run_sync(quoted_citations_enabled)
        model_id = config.get("configurable", {}).get("model_id") or state.get(
            "model_override"
        )
        ai_message = _reply(state, model_id, quote_citations)

        # Clean thinking content from AI response (e.g., <think>...</think> tags)
        content = extract_text_content(ai_message.content)
        cleaned_content = clean_thinking_content(content)
        if not cleaned_content.strip():
            # Raising inside the node keeps LangGraph from checkpointing a
            # blank AI message that would be replayed as context later.
            raise IncompleteGenerationError(
                "The model returned an empty response. Try again, or pick a "
                "different model if this keeps happening."
            )
        if quote_citations:
            cleaned_content, _ = run_sync(lambda: annotate_citations(cleaned_content))
        cleaned_message = ai_message.model_copy(update={"content": cleaned_content})

        return {"messages": cleaned_message}
    except OpenNotebookError:
        raise
    except Exception as e:
        error_class, user_message = classify_error(e)
        raise error_class(user_message) from e


conn = sqlite3.connect(
    LANGGRAPH_CHECKPOINT_FILE,
    check_same_thread=False,
)
memory = SqliteSaver(conn)

agent_state = StateGraph(ThreadState)
agent_state.add_node("agent", call_model_with_messages)
agent_state.add_edge(START, "agent")
agent_state.add_edge("agent", END)
graph = agent_state.compile(checkpointer=memory)
