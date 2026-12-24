"""Read documents in parts when they are too long to send to a model whole.

Quizzes, study guides, transformations and podcasts are about a document as a
whole, so picking a few passages (what the chats do) would miss most of it.
Instead the model reads the document part by part and takes notes, and the
output is written from the notes. See ADR-024.
"""

import asyncio
import hashlib
from dataclasses import dataclass, replace
from typing import Any, List, Optional, Sequence

from ai_prompter import Prompter
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import RunnableWithFallbacks
from langchain_text_splitters import RecursiveCharacterTextSplitter
from loguru import logger
from surrealdb import RecordID

from open_notebook.ai.models import model_manager
from open_notebook.ai.provision import LARGE_CONTEXT_TOKENS, provision_langchain_model
from open_notebook.database.repository import ensure_record_id, repo_query
from open_notebook.exceptions import (
    IncompleteGenerationError,
    InvalidInputError,
    OpenNotebookError,
)
from open_notebook.graphs.long_documents import (
    MAX_PROMPT_TOKENS,
    prompt_fits,
    prompt_window,
)
from open_notebook.utils import clean_thinking_content, token_count
from open_notebook.utils.error_classifier import classify_error
from open_notebook.utils.text_utils import extract_text_content, reached_output_limit

# Text read at once. Larger parts mean fewer calls but coarser notes.
PART_TOKENS = 30_000
# Longest notes on one part: a reply that takes well under the 180 s timeout.
MAX_NOTE_TOKENS = 3_000
# Refuse rather than make hundreds of calls (a 3-million-token text, or a
# shorter one for a model with a small window).
MAX_PARTS = 100
# Parts read at the same time.
_PARALLEL = 3
# Notes on notes, when one round doesn't make the text short enough.
_MAX_ROUNDS = 4
# What the instructions for taking notes add to a part.
_INSTRUCTION_TOKENS = 700
_WORDS_PER_TOKEN = 0.7
# Joining texts can take a few more tokens than they have apart.
_JOIN_TOKENS = 100
# Raise when the instructions change, so kept notes are written again.
_VERSION = "1"

# Shorter texts gain nothing from notes.
MIN_TOKENS = 1_000
# Room when a model whose window isn't known refused the whole text.
REFUSED_ROOM_TOKENS = 60_000


# Shown to the model with the notes.
NOTES_NOTICE = (
    "(This source is too long to read whole. These are notes on each of its parts, "
    "in order. Text in double quotes is copied word for word from the source; "
    "quote only that.)"
)


@dataclass(frozen=True)
class Document:
    title: str
    text: str
    # Set for a stored source: its notes are kept for next time.
    source_id: Optional[str] = None


async def room_for_documents(
    prompt: str, other_tokens: int, model_id: Optional[str]
) -> Optional[int]:
    """None when the prompt fits the model whole, else the tokens left for text.

    ``other_tokens`` is the part of the prompt that isn't documents.
    """
    tokens = token_count(prompt)
    if tokens - other_tokens < MIN_TOKENS:
        return None
    model = await provision_langchain_model(prompt, model_id, "transformation")
    if await prompt_fits(tokens, model):
        return None
    # The shortened prompt may go to another model than the whole one, and must
    # fit the one it goes to (provision.py).
    limit = await _short_prompt_window(model_id)
    if limit is None or limit >= LARGE_CONTEXT_TOKENS:
        limit = max(LARGE_CONTEXT_TOKENS, prompt_window(model) or MAX_PROMPT_TOKENS)
    return max(MIN_TOKENS, limit - other_tokens - _JOIN_TOKENS)


async def room_after_refusal(
    text_tokens: int, other_tokens: int, model_id: Optional[str]
) -> Optional[int]:
    """Tokens of text to try after a model refused ``text_tokens`` as too long.

    None when notes can't help, because the text is short already.
    """
    room = min(REFUSED_ROOM_TOKENS, text_tokens // 2)
    if room < MIN_TOKENS:
        return None
    window = await _short_prompt_window(model_id)
    if window is not None:
        room = min(room, window - other_tokens - _JOIN_TOKENS)
    return max(MIN_TOKENS, room)


async def _short_prompt_window(model_id: Optional[str]) -> Optional[int]:
    """The window, if known, of the model that gets prompts of ordinary length."""
    return prompt_window(
        await provision_langchain_model("", model_id, "transformation")
    )


def without_small_fallbacks(model: Any, tokens: int) -> Any:
    """The model, without Fallback Models that would drop part of the prompt.

    When a plan's limit is reached, an error is better than notes on a fraction
    of the text: the parts already read are kept for the next try.
    """
    if not isinstance(model, RunnableWithFallbacks):
        return model
    windows = [prompt_window(fallback) for fallback in model.fallbacks]
    if all(window is None or tokens <= window for window in windows):
        return model
    return model.runnable


async def shorten_documents(
    documents: Sequence[Document],
    room: int,
    model_id: Optional[str],
    purpose: Optional[str] = None,
) -> List[Document]:
    """The documents, with notes in place of the longest until all fit ``room``.

    ``purpose`` is what the notes are for, when that is more specific than
    knowing what the document says (a user's own transformation).
    """
    result = list(documents)
    for _ in range(_MAX_ROUNDS):
        before = list(result)
        for index in sorted(
            range(len(result)), key=lambda i: -token_count(result[i].text)
        ):
            sizes = [token_count(d.text) for d in result]
            if sum(sizes) <= room:
                return result
            if sizes[index] < MIN_TOKENS:
                break
            notes = await _notes(
                result[index],
                documents[index],
                max(MIN_TOKENS, room - sum(sizes) + sizes[index]),
                model_id,
                purpose,
            )
            if token_count(notes) < sizes[index]:
                result[index] = replace(result[index], text=notes)
        if result == before:
            break
    if sum(token_count(d.text) for d in result) <= room:
        return result
    raise InvalidInputError(
        "The selected sources are too long together for this model, even when "
        "read in parts. Select fewer sources, or use a model with a larger "
        "context window."
    )


def _split(text: str, tokens: int) -> List[str]:
    return RecursiveCharacterTextSplitter(
        chunk_size=tokens,
        chunk_overlap=0,
        length_function=token_count,
        separators=["\n\n", "\n", ". ", " ", ""],
    ).split_text(text)


async def _notes(
    document: Document,
    original: Document,
    room: int,
    model_id: Optional[str],
    purpose: Optional[str],
) -> str:
    """Notes on every part of the document, in order."""
    model = await provision_langchain_model("", model_id, "transformation")
    window = prompt_window(model)
    overhead = _INSTRUCTION_TOKENS + token_count(purpose or "")
    part_tokens = PART_TOKENS
    if window is not None:
        part_tokens = min(part_tokens, max(MIN_TOKENS, window - overhead))
    parts = _split(document.text, part_tokens)
    if len(parts) > MAX_PARTS:
        raise InvalidInputError(
            f"'{original.title}' is too long for this model: it would have to be "
            f"read in {len(parts)} parts (the limit is {MAX_PARTS}). Use a model "
            "with a larger context window."
        )
    # As detailed as there is room for, but at least four times shorter, so
    # that every round makes progress.
    part_tokens = min(part_tokens, token_count(document.text))
    note_tokens = min(
        MAX_NOTE_TOKENS,
        max(part_tokens // 10, min(part_tokens // 4, room // len(parts))),
    )
    # Two digits: a length that depends on the room exactly would never match
    # the notes kept from last time.
    words = max(50, int(float(f"{note_tokens * _WORDS_PER_TOKEN:.1e}")))
    logger.info(
        f"Reading '{original.title}' in {len(parts)} parts, {words} words of notes each"
    )

    kept = _KeptNotes(original, model_id or await _default_model_id(), purpose)
    await kept.drop_outdated()
    # A local model answers one request at a time; more would only time out.
    slots = asyncio.Semaphore(_PARALLEL if window is None else 1)

    async def read(number: int, part: str) -> str:
        async with slots:
            key = kept.key(part, words)
            notes = await kept.load(key)
            if notes is None:
                notes = await _take_notes(
                    original.title, part, number, len(parts), words, model_id, purpose
                )
                await kept.save(key, notes)
            return f"### Notes on part {number} of {len(parts)}\n\n{notes}"

    tasks = [asyncio.ensure_future(read(n, p)) for n, p in enumerate(parts, 1)]
    try:
        return "\n\n".join(await asyncio.gather(*tasks))
    finally:
        # After a failure, don't pay for the parts that haven't been read.
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


async def _take_notes(
    title: str,
    part: str,
    number: int,
    count: int,
    words: int,
    model_id: Optional[str],
    purpose: Optional[str],
) -> str:
    system = Prompter(prompt_template="study/part_notes").render(
        data={
            "title": title,
            "number": number,
            "count": count,
            "words": words,
            "purpose": purpose,
        }
    )
    try:
        model = without_small_fallbacks(
            await provision_langchain_model(
                system + part, model_id, "transformation", max_tokens=8192
            ),
            token_count(system + part),
        )
        response = await model.ainvoke(
            [SystemMessage(content=system), HumanMessage(content=part)]
        )
    except OpenNotebookError:
        raise
    except Exception as e:
        error_class, message = classify_error(e)
        raise error_class(message) from e
    notes = clean_thinking_content(extract_text_content(response.content)).strip()
    if reached_output_limit(response):
        # Small models copy the text instead of keeping to the length asked for.
        halves = _split(part, token_count(part) // 2 + _JOIN_TOKENS)
        if token_count(part) >= 2 * MIN_TOKENS and len(halves) > 1:
            logger.info(f"Notes on part {number} of '{title}' ran over; halving it")
            notes_on_halves = [
                await _take_notes(
                    title, half, number, count, max(50, words // 2), model_id, purpose
                )
                for half in halves
            ]
            return "\n\n".join(notes_on_halves)
        raise IncompleteGenerationError(
            f"The model reached its generation limit in its notes on part {number} "
            f"of '{title}'. Try again, or choose another model."
        )
    if not notes:
        raise IncompleteGenerationError(
            f"The model returned no notes on part {number} of '{title}'. Try "
            "again, or choose another model."
        )
    return notes


async def _default_model_id() -> str:
    defaults = await model_manager.get_defaults()
    return str(defaults.default_transformation_model or defaults.default_chat_model)


def _hash(*values: str) -> str:
    return hashlib.sha256("\0".join(values).encode("utf-8")).hexdigest()


class _KeptNotes:
    """Notes kept from last time. Losing them only costs reading again, so a
    database problem here is logged and never stops the work."""

    def __init__(self, document: Document, model_id: str, purpose: Optional[str]):
        self._source_id = document.source_id
        self._text_hash = _hash(document.text)
        self._task = (_VERSION, str(model_id), purpose or "")

    def key(self, part: str, words: int) -> str:
        return _hash(self._source_id or "", *self._task, str(words), part)

    async def _query(self, query: str, **values: Any) -> list:
        if not self._source_id:
            return []
        try:
            return await repo_query(
                query,
                {
                    "source": ensure_record_id(self._source_id),
                    "text_hash": self._text_hash,
                    **values,
                },
            )
        except Exception as e:
            logger.warning(f"Notes on {self._source_id} can't be reused: {e}")
            return []

    async def drop_outdated(self) -> None:
        """Delete notes made before the source's text changed."""
        await self._query(
            "DELETE source_part_notes "
            "WHERE source = $source AND text_hash != $text_hash"
        )

    async def load(self, key: str) -> Optional[str]:
        # Not "FROM $id": that came back empty on some servers (#1489).
        rows = await self._query(
            "SELECT notes FROM source_part_notes WHERE source = $source AND id = $id",
            id=RecordID("source_part_notes", key),
        )
        return str(rows[0]["notes"]) if rows else None

    async def save(self, key: str, notes: str) -> None:
        # Not for a source that was deleted while its parts were being read.
        await self._query(
            "IF $source.exists() { UPSERT $id "
            "SET source = $source, text_hash = $text_hash, notes = $notes }",
            id=RecordID("source_part_notes", key),
            notes=notes,
        )
