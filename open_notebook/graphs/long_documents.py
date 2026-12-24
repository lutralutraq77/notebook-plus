"""Answer chat questions about text that is too long to send whole.

Both chats send the selected text whole while it fits. When it doesn't, the
model first writes a few searches for the question, the app picks the passages
that match (``utils/excerpts.py``), and only those are sent. No embedding model
is involved. See ADR-022.
"""

import re
from copy import deepcopy
from typing import Any, Dict, List, Optional, Sequence

from ai_prompter import Prompter
from langchain_core.messages import AnyMessage
from loguru import logger

from open_notebook.ai.models import model_manager
from open_notebook.ai.provision import provision_langchain_model
from open_notebook.utils import clean_thinking_content, token_count
from open_notebook.utils.excerpts import LongText, Searches, pick_excerpts
from open_notebook.utils.text_utils import extract_text_content

# Above this a prompt isn't sent whole, unless a Large Context Model is set:
# most models read 200k tokens or fewer, and the reply needs room too.
MAX_PROMPT_TOKENS = 170_000

# Excerpts per question: about 75 passages.
EXCERPT_TOKENS = 30_000
# For the last try, after a model refused even that much.
SMALL_EXCERPT_TOKENS = 4_000
# Never less than a few passages, even when the conversation fills the window.
MIN_EXCERPT_TOKENS = 1_000

# About one passage: taken off as well when excerpts turn out too long.
_PASSAGE_ROOM = 400
_MAX_SEARCHES = 8
_RECENT_MESSAGES = 6
_MESSAGE_CHARS = 2_000
_MAX_TITLES = 50
_NOT_LETTERS = re.compile(r"[\W\d_]+")
_LIST_MARKER = re.compile(r"^\s*(?:[-*\u2022]|\d+[.)])\s+")


def prompt_window(model: Any) -> Optional[int]:
    """Prompt tokens a model reads, if known: three quarters of its window.

    Only Ollama models say how large their window is (``num_ctx``). It matters
    most there: Ollama drops the start of a longer prompt without an error.
    """
    window = getattr(model, "num_ctx", None)
    return window * 3 // 4 if isinstance(window, int) else None


async def prompt_fits(tokens: int, model: Any) -> bool:
    """Whether a prompt of this size can be sent whole to this model."""
    window = prompt_window(model)
    if window is not None:
        return tokens <= window
    if tokens <= MAX_PROMPT_TOKENS:
        return True
    # Prompts this long go to the Large Context Model (provision.py), and whoever
    # set one chose it for them. If it refuses, the chat falls back to excerpts.
    return bool((await model_manager.get_defaults()).large_context_model)


def excerpt_budget(model: Any, other_tokens: int) -> int:
    """Tokens of excerpts to send next to ``other_tokens`` of prompt."""
    window = prompt_window(model)
    if window is None:
        return EXCERPT_TOKENS
    return min(EXCERPT_TOKENS, max(MIN_EXCERPT_TOKENS, window - other_tokens))


def _parse_searches(reply: str) -> Searches:
    searches = Searches()
    for line in reply.splitlines():
        term = _LIST_MARKER.sub("", line).strip().strip("\"'`").strip()
        if not term:
            continue
        if _NOT_LETTERS.sub("", term).upper() == "OVERVIEW":
            searches.overview = True
        elif len(searches.terms) < _MAX_SEARCHES:
            searches.terms.append(term)
    return searches


async def write_searches(
    messages: Sequence[AnyMessage], titles: Sequence[str], model_id: Optional[str]
) -> Searches:
    """Have the chat model turn the latest question into word searches.

    It sees the recent conversation, so "and the second one?" becomes a search
    for what was meant. The question's own words are always searched too, and
    are all there is when this call fails.
    """
    recent = [
        {
            "role": "User" if message.type == "human" else "Assistant",
            "text": extract_text_content(message.content)[:_MESSAGE_CHARS],
        }
        for message in messages[-_RECENT_MESSAGES:]
    ]
    question = recent[-1]["text"] if recent else ""
    try:
        prompt = Prompter(prompt_template="chat/searches").render(
            data={"titles": list(titles)[:_MAX_TITLES], "conversation": recent}
        )
        model = await provision_langchain_model(
            prompt, model_id, "chat", max_tokens=8192
        )
        # No callbacks: they would stream the searches into the chat.
        reply = await model.ainvoke(prompt, config={"callbacks": []})
        searches = _parse_searches(
            clean_thinking_content(extract_text_content(reply.content))
        )
    except Exception as e:
        logger.warning(f"Couldn't write searches, using the question's words: {e}")
        searches = Searches()
    searches.terms.append(question)
    return searches


def excerpt_notebook_context(
    context: Dict[str, Any], searches: Searches, max_tokens: int
) -> Dict[str, Any]:
    """A copy of a notebook chat's context, cut down to ``max_tokens``.

    Excerpts take the place of its texts. Sources and notes in which nothing
    was chosen stay listed by id and title, so the model knows what else there
    is, unless that list would take too much of the budget.
    """
    listed = context_tokens(_with_excerpts(context, searches, 0))
    list_all = listed <= max_tokens // 4
    # Room for ids and titles, then for what str() adds to the text (it escapes
    # line breaks and backslashes), which is only known once it's written.
    budget = max_tokens - listed if list_all else max_tokens * 3 // 4
    while True:
        reduced = _with_excerpts(context, searches, budget, list_all)
        excess = context_tokens(reduced) - max_tokens
        if excess <= 0 or budget <= max_tokens // 4:
            return reduced
        budget -= excess + _PASSAGE_ROOM


def _with_excerpts(
    context: Dict[str, Any], searches: Searches, max_tokens: int, list_all: bool = True
) -> Dict[str, Any]:
    """The context with at most ``max_tokens`` of excerpts for its texts."""
    reduced = deepcopy(context)
    slots: List[Dict[str, Any]] = []
    texts: List[LongText] = []

    def add(item: Dict[str, Any], key: str, is_summary: bool = False) -> None:
        text = item.pop(key, None)
        if isinstance(text, str) and text.strip():
            slots.append(item)
            texts.append(LongText(text, is_summary))

    for source in reduced.get("sources") or []:
        add(source, "full_text")
        source["insights"] = [
            {key: insight.get(key) for key in ("id", "insight_type", "content")}
            for insight in source.get("insights") or []
        ]
        for insight in source["insights"]:
            add(insight, "content", is_summary=True)
    for note in reduced.get("notes") or []:
        add(note, "content")

    if max_tokens > 0:
        for item, excerpts in zip(slots, pick_excerpts(texts, searches, max_tokens)):
            if excerpts:
                item["excerpts"] = excerpts
    for source in reduced.get("sources") or []:
        source["insights"] = [i for i in source["insights"] if "excerpts" in i]
    if not list_all:
        for kind in ("sources", "notes"):
            items = reduced.get(kind) or []
            shown = [i for i in items if "excerpts" in i or i.get("insights")]
            reduced[kind] = shown
            reduced[f"{kind}_not_shown"] = len(items) - len(shown)
    return reduced


def context_titles(context: Dict[str, Any]) -> List[str]:
    items = (context.get("sources") or []) + (context.get("notes") or [])
    return [str(item["title"]) for item in items if item.get("title")]


def context_tokens(context: Any) -> int:
    return token_count(str(context))
