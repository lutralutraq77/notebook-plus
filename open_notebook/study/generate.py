"""Generate a study output from one or more sources.

The instructions (what to write) come from the built-in transformation for the
kind, so they can be edited on the Transformations page; the output format
contract (prompts/study/generate.jinja) is fixed, because the output is
parsed. A reply that doesn't follow the format is sent back once with the
reason; a second failure is a clear error, not a broken note.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ai_prompter import Prompter
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from loguru import logger

from open_notebook.ai.provision import provision_langchain_model
from open_notebook.database.repository import repo_query
from open_notebook.exceptions import (
    IncompleteGenerationError,
    InvalidInputError,
    OpenNotebookError,
)
from open_notebook.study.defaults import DEFAULT_INSTRUCTIONS
from open_notebook.study.outputs import (
    KINDS,
    StudyOutputFormatError,
    parse_output,
    render_flashcards,
    render_quiz,
)
from open_notebook.utils import clean_thinking_content, token_count
from open_notebook.utils.citations import (
    annotate_citations,
    find_quote,
    quoted_citations_enabled,
)
from open_notebook.utils.error_classifier import classify_error
from open_notebook.utils.text_utils import extract_text_content

# Sources are sent whole. Above this the model would have little room left to
# answer (and Claude's context is 200k tokens on most models).
MAX_INPUT_TOKENS = 170_000


@dataclass
class SourceText:
    id: str
    title: str
    text: str


@dataclass
class StudyResult:
    kind: str
    title: str
    content: str
    data: Optional[Dict[str, Any]]
    source_ids: List[str] = field(default_factory=list)
    attempts: int = 1


async def instructions_for(kind: str) -> Tuple[str, Optional[str]]:
    """(instructions, model id) from the kind's transformation, else defaults."""
    rows = await repo_query(
        "SELECT prompt, model_id, created FROM transformation "
        "WHERE output_kind = $kind ORDER BY created ASC LIMIT 1",
        {"kind": kind},
    )
    if rows and str(rows[0].get("prompt") or "").strip():
        model_id = rows[0].get("model_id")
        return str(rows[0]["prompt"]), str(model_id) if model_id else None
    return DEFAULT_INSTRUCTIONS[kind], None


def sources_message(sources: Sequence[SourceText]) -> str:
    parts = ["# SOURCES"]
    for source in sources:
        parts.append(f"\n## [{source.id}] {source.title}\n\n{source.text.strip()}")
    return "\n".join(parts)


_FILE_EXTENSION = re.compile(
    r"\.(pdf|docx?|pptx?|xlsx?|txt|md|epub|html?|rtf|odt|mp3|mp4|m4a|wav)$",
    re.IGNORECASE,
)


def make_title(kind: str, sources: Sequence[SourceText]) -> str:
    label = KINDS[kind].label
    first = _FILE_EXTENSION.sub("", sources[0].title.strip()) or "Untitled source"
    if len(first) > 80:
        first = first[:77] + "..."
    if len(sources) == 1:
        return f"{label}: {first}"
    return f"{label}: {first} + {len(sources) - 1} more"


async def _reply(model: Any, messages: List[BaseMessage]) -> str:
    try:
        response = await model.ainvoke(messages)
    except OpenNotebookError:
        raise
    except Exception as e:
        error_class, message = classify_error(e)
        raise error_class(message) from e
    return clean_thinking_content(extract_text_content(response.content)).strip()


async def generate_study_output(
    kind: str,
    sources: Sequence[SourceText],
    model_id: Optional[str] = None,
    instructions: Optional[str] = None,
) -> StudyResult:
    if kind not in KINDS:
        raise InvalidInputError(f"Unknown study output: {kind}")
    usable = [s for s in sources if s.text and s.text.strip()]
    if not usable:
        raise InvalidInputError(
            "The selected sources have no text yet. Wait for them to finish "
            "processing, or pick other sources."
        )

    stored_instructions, stored_model = await instructions_for(kind)
    quote_citations = await quoted_citations_enabled()
    system = Prompter(prompt_template="study/generate").render(
        data={
            "instructions": instructions or stored_instructions,
            "kind": kind,
            "quote_citations": quote_citations,
        }
    )
    human = sources_message(usable)
    tokens = token_count(system + human)
    if tokens > MAX_INPUT_TOKENS:
        raise InvalidInputError(
            f"The selected sources are too long together (about {tokens:,} "
            f"tokens; the limit is {MAX_INPUT_TOKENS:,}). Select fewer sources."
        )

    model = await provision_langchain_model(
        system + human,
        model_id or stored_model,
        "transformation",
        max_tokens=8192,
    )
    messages: List[BaseMessage] = [
        SystemMessage(content=system),
        HumanMessage(content=human),
    ]
    reply = await _reply(model, messages)
    attempts = 1
    try:
        content, data = parse_output(kind, reply)
    except StudyOutputFormatError as first_error:
        logger.info(f"Study output '{kind}' malformed ({first_error}); retrying once")
        messages += [
            AIMessage(content=reply),
            HumanMessage(
                content=(
                    f"Your reply did not follow the required format: {first_error}. "
                    "Reply again with the complete output, following the OUTPUT "
                    "FORMAT exactly and with nothing else."
                )
            ),
        ]
        reply = await _reply(model, messages)
        attempts = 2
        try:
            content, data = parse_output(kind, reply)
        except StudyOutputFormatError as second_error:
            raise IncompleteGenerationError(
                f"The model's {KINDS[kind].label.lower()} did not follow the "
                f"required format, even after a retry ({second_error}). Try "
                "again, or choose a stronger Transformation Model in Manage → "
                "Models."
            ) from second_error

    if quote_citations:
        content, data = await verify_quotes(kind, content, data, usable)

    return StudyResult(
        kind=kind,
        title=make_title(kind, usable),
        content=content,
        data=data,
        source_ids=[s.id for s in usable],
        attempts=attempts,
    )


async def verify_quotes(
    kind: str,
    content: str,
    data: Optional[Dict[str, Any]],
    sources: Sequence[SourceText],
) -> Tuple[str, Optional[Dict[str, Any]]]:
    """Check quotes against the sources' text and mark each citation."""
    texts = {s.id: s.text for s in sources}

    async def loader(item_type: str, item_id: str) -> Optional[str]:
        return texts.get(f"{item_type}:{item_id}")

    if data is None:
        content, _ = await annotate_citations(content, loader)
        return content, None

    items = data.get("cards") or data.get("questions") or []
    for item in items:
        if not item.get("source"):
            continue
        quote = str(item.get("quote") or "")
        excerpt = find_quote(quote, texts.get(item["source"], ""))
        item["quote"] = excerpt or (" ".join(quote.split()) or None)
        item["quote_verified"] = bool(excerpt)
    content = render_flashcards(data) if kind == "flashcards" else render_quiz(data)
    return content, data
