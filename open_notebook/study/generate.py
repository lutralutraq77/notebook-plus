"""Generate a study output from one or more sources.

The instructions (what to write) come from the built-in transformation for the
kind, so they can be edited on the Transformations page; the output format
contract (prompts/study/generate.jinja) is fixed, because the output is
parsed. A reply that doesn't follow the format is sent back once with the
reason; a second failure is a clear error, not a broken note.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field, replace
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ai_prompter import Prompter
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from loguru import logger

from open_notebook.ai.provision import provision_langchain_model
from open_notebook.database.repository import ensure_record_id, repo_query
from open_notebook.exceptions import (
    ContextLengthExceededError,
    IncompleteGenerationError,
    InvalidInputError,
    OpenNotebookError,
)
from open_notebook.graphs.long_documents import MAX_PROMPT_TOKENS
from open_notebook.graphs.part_notes import (
    NOTES_NOTICE,
    Document,
    room_after_refusal,
    room_for_documents,
    shorten_documents,
    without_small_fallbacks,
)
from open_notebook.study.defaults import DEFAULT_INSTRUCTIONS
from open_notebook.study.outputs import (
    KINDS,
    StudyOutputFormatError,
    clean_mistake,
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

# Sources are sent whole while they fit, else as notes on their parts. Above this
# the model would have little room left to answer (and Claude's context is 200k
# tokens on most models).
MAX_INPUT_TOKENS = MAX_PROMPT_TOKENS

# Mistakes of earlier quizzes offered for reuse (about 25 tokens each).
MAX_KNOWN_MISTAKES = 60


@dataclass
class SourceText:
    id: str
    title: str
    text: str
    # A source in the library, so notes on its parts can be kept with it.
    is_stored: bool = False
    # The text is notes on the source's parts, not the source itself.
    is_notes: bool = False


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


async def known_mistakes(notebook_id: str) -> List[Dict[str, str]]:
    """Mistakes in the notebook's quizzes, most frequent first, one per key.

    A new quiz is asked to reuse these keys, so that the same mistake can be
    counted across quizzes.
    """
    rows = await repo_query(
        "SELECT VALUE in.study_data.questions.mistakes FROM artifact "
        "WHERE out = $id AND in.kind = 'quiz'",
        {"id": ensure_record_id(notebook_id)},
    )
    counts: Counter[str] = Counter()
    labels: Dict[str, str] = {}

    def collect(value: Any) -> None:
        if isinstance(value, list):
            for item in value:
                collect(item)
        elif mistake := clean_mistake(value):
            counts[mistake["key"]] += 1
            labels.setdefault(mistake["key"], mistake["label"])

    collect(rows)
    return [
        {"key": key, "label": labels[key]}
        for key, _ in counts.most_common(MAX_KNOWN_MISTAKES)
    ]


def sources_message(sources: Sequence[SourceText]) -> str:
    parts = ["# SOURCES"]
    for source in sources:
        note = f"{NOTES_NOTICE}\n\n" if source.is_notes else ""
        parts.append(
            f"\n## [{source.id}] {source.title}\n\n{note}{source.text.strip()}"
        )
    return "\n".join(parts)


async def in_parts(
    sources: Sequence[SourceText],
    room: int,
    model_id: Optional[str],
    purpose: Optional[str] = None,
) -> List[SourceText]:
    """The sources, the longest ones replaced by notes until all fit ``room``."""
    shortened = await shorten_documents(
        [Document(s.title, s.text, s.id if s.is_stored else None) for s in sources],
        room,
        model_id,
        purpose,
    )
    return [
        s if s.text == d.text else replace(s, text=d.text, is_notes=True)
        for s, d in zip(sources, shortened)
    ]


async def _ask_about(
    system: str,
    sources: Sequence[SourceText],
    model_id: Optional[str],
    purpose: Optional[str] = None,
) -> Tuple[Any, List[BaseMessage], str]:
    """The model, the messages sent and its reply; notes go out if text won't fit."""

    async def ask(sent: Sequence[SourceText]) -> Tuple[Any, List[BaseMessage], str]:
        human = sources_message(sent)
        model = await provision_langchain_model(
            system + human, model_id, "transformation", max_tokens=8192
        )
        model = without_small_fallbacks(model, token_count(system + human))
        messages: List[BaseMessage] = [
            SystemMessage(content=system),
            HumanMessage(content=human),
        ]
        return model, messages, await _reply(model, messages)

    # The message without the sources' text, with a notice for each.
    frame = [replace(s, text="", is_notes=True) for s in sources]
    prompt_without_text = system + sources_message(frame)
    check_size(prompt_without_text)
    other_tokens = token_count(prompt_without_text)
    room = await room_for_documents(
        system + sources_message(sources), other_tokens, model_id
    )
    sent = list(sources)
    if room is not None:
        sent = await in_parts(sources, room, model_id, purpose)
    try:
        return await ask(sent)
    except ContextLengthExceededError:
        text_tokens = sum(token_count(s.text) for s in sent)
        room = await room_after_refusal(text_tokens, other_tokens, model_id)
        if room is None:
            raise
        logger.info("The model refused the sources as too long; sending notes")
        return await ask(await in_parts(sources, room, model_id, purpose))


_FILE_EXTENSION = re.compile(
    r"\.(pdf|docx?|pptx?|xlsx?|txt|md|epub|html?|rtf|odt|mp3|mp4|m4a|wav)$",
    re.IGNORECASE,
)


def make_title(kind: str, sources: Sequence[SourceText]) -> str:
    return titled(KINDS[kind].label, sources)


def titled(label: str, sources: Sequence[SourceText]) -> str:
    """'<label>: <first source>' (+ how many more), as notes are titled."""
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
    mistakes_to_reuse: Sequence[Dict[str, str]] = (),
) -> StudyResult:
    if kind not in KINDS:
        raise InvalidInputError(f"Unknown study output: {kind}")
    usable = usable_sources(sources)

    stored_instructions, stored_model = await instructions_for(kind)
    quote_citations = await quoted_citations_enabled()
    system = Prompter(prompt_template="study/generate").render(
        data={
            "instructions": instructions or stored_instructions,
            "kind": kind,
            "quote_citations": quote_citations,
            "known_mistakes": list(mistakes_to_reuse),
        }
    )
    model, messages, reply = await _ask_about(system, usable, model_id or stored_model)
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


def usable_sources(sources: Sequence[SourceText]) -> List[SourceText]:
    usable = [s for s in sources if s.text and s.text.strip()]
    if not usable:
        raise InvalidInputError(
            "The selected sources have no text yet. Wait for them to finish "
            "processing, or pick other sources."
        )
    return usable


def check_size(prompt: str) -> None:
    tokens = token_count(prompt)
    if tokens > MAX_INPUT_TOKENS:
        raise InvalidInputError(
            f"The selected sources are too long together (about {tokens:,} "
            f"tokens; the limit is {MAX_INPUT_TOKENS:,}). Select fewer sources."
        )


# Notes made by one of the user's own transformations (not a study kind).
TRANSFORMATION_KIND = "transformation"


async def generate_transformation_note(
    title: str,
    prompt: str,
    sources: Sequence[SourceText],
    model_id: Optional[str] = None,
) -> StudyResult:
    """Run one of the user's transformations over several sources at once.

    The instructions are built as the transformation graph builds them (the
    default transformation instructions, then the transformation's prompt),
    but every selected source goes in together and the reply is cited like a
    study guide. The prompt is user text: it is passed to the fixed template
    as data, never compiled as a template (docs/7-DEVELOPMENT/security.md).
    The output is free-form, so only an empty reply is refused.
    """
    from open_notebook.domain.transformation import DefaultPrompts

    usable = usable_sources(sources)
    instructions = prompt
    defaults = await DefaultPrompts.get_instance(force_reload=True)
    default_instructions = getattr(defaults, "transformation_instructions", None)
    if default_instructions:
        instructions = f"{default_instructions}\n\n{prompt}"

    quote_citations = await quoted_citations_enabled()
    system = Prompter(prompt_template="study/generate").render(
        data={
            "instructions": instructions,
            "kind": TRANSFORMATION_KIND,
            "quote_citations": quote_citations,
        }
    )
    _, _, reply = await _ask_about(system, usable, model_id, purpose=instructions)
    fenced = re.fullmatch(r"```(?:markdown|md)?\s*(.*?)```", reply, re.DOTALL)
    content = (fenced.group(1) if fenced else reply).strip()
    if not content:
        raise IncompleteGenerationError(
            f"The model returned nothing for '{title}'. Try again, or choose "
            "another model for this transformation."
        )
    if quote_citations:
        content, _ = await verify_quotes(TRANSFORMATION_KIND, content, None, usable)
    return StudyResult(
        kind=TRANSFORMATION_KIND,
        title=titled(title, usable),
        content=content,
        data=None,
        source_ids=[s.id for s in usable],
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
