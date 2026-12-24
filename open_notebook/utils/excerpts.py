"""Choose which parts of long texts to show a model that can't read them whole."""

from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Sequence

from open_notebook.utils.chunking import CHUNK_SIZE, chunk_text
from open_notebook.utils.keyword_passages import search_chunks
from open_notebook.utils.token_utils import token_count

# Tells the model what it is reading; both chats show it with the excerpts.
EXCERPTS_NOTICE = (
    "The documents are too long to show whole. You are given the passages that "
    "best match the user's message, not the full text. Answer from them. If "
    "they don't contain the answer, say that you only saw parts of the "
    "documents and suggest asking with more specific words; never conclude "
    "that something isn't in the documents because it isn't in these passages. "
    "Cite documents by their id only, never by a part number."
)

# Smaller than any budget, also when the embedding chunk size is set larger.
_PASSAGE_TOKENS = min(CHUNK_SIZE, 400)
# Best matches read per search. More than fit in any budget used today.
_HITS_PER_SEARCH = 100
# Reciprocal rank fusion: how fast a hit's value falls with its rank.
_RANK_OFFSET = 60


PASSAGE_BREAK = "\n\n"


@dataclass
class Searches:
    """What to look for in the texts to answer one question."""

    terms: List[str] = field(default_factory=list)
    # The question is about the text as a whole ("summarize this"), so
    # passages from all over it matter more than word matches.
    overview: bool = False


@dataclass
class LongText:
    text: str
    # Short summaries (insights) come first when the question is an overview.
    is_summary: bool = False


@dataclass
class _Chunk:
    text_index: int
    number: int  # position in its text, from 0
    text: str
    shown: str  # the text with its place in the document
    tokens: int


def _spread(indexes: Sequence[int], count: int) -> List[int]:
    """``count`` of the indexes, evenly spaced from the first to the last."""
    if count >= len(indexes):
        return list(indexes)
    if count < 2:
        return list(indexes[:count])
    last = len(indexes) - 1
    return [indexes[round(i * last / (count - 1))] for i in range(count)]


def _ranked(chunks: Sequence[_Chunk], terms: Sequence[str]) -> List[int]:
    """Chunks found by any search; those ranked high by several come first."""
    scores: Dict[int, float] = {}
    for found in search_chunks([c.text for c in chunks], terms, _HITS_PER_SEARCH):
        for rank, index in enumerate(found):
            scores[index] = scores.get(index, 0.0) + 1 / (_RANK_OFFSET + rank)
    return sorted(scores, key=lambda index: (-scores[index], index))


def pick_excerpts(
    texts: Sequence[LongText], searches: Searches, max_tokens: int
) -> List[str]:
    """Return the chosen excerpts of each text (``""`` when nothing was chosen).

    Together they stay within ``max_tokens``. Every text's opening is included
    first (up to a quarter of the budget), since it usually says what the text
    is; then the passages that match the searches. For an overview, or when no
    word matches, passages spread evenly over the texts are used.
    """
    chunks: List[_Chunk] = []
    for text_index, item in enumerate(texts):
        parts = chunk_text(item.text, chunk_size=_PASSAGE_TOKENS)
        for number, part in enumerate(parts):
            shown = (
                part
                if len(parts) == 1
                else f"--- part {number + 1} of {len(parts)} ---\n{part}"
            )
            tokens = token_count(shown + PASSAGE_BREAK)
            chunks.append(_Chunk(text_index, number, part, shown, tokens))
    if not chunks:
        return ["" for _ in texts]

    chosen: set[int] = set()
    used = 0

    def take(indexes: Iterable[int], budget: int) -> None:
        nonlocal used
        for index in indexes:
            if index in chosen or used + chunks[index].tokens > budget:
                continue
            chosen.add(index)
            used += chunks[index].tokens

    body = [i for i, c in enumerate(chunks) if not texts[c.text_index].is_summary]
    summaries = [i for i, c in enumerate(chunks) if texts[c.text_index].is_summary]
    average = max(1, sum(c.tokens for c in chunks) // len(chunks))

    take((i for i in body if chunks[i].number == 0), max_tokens // 4)
    ranked = _ranked(chunks, searches.terms)
    if searches.overview:
        take(summaries, max_tokens // 2)
        take(_spread(body, max_tokens // 2 // average), max_tokens * 3 // 4)
    take(ranked, max_tokens)
    if searches.overview or not ranked:
        rest = [i for i in body or summaries if i not in chosen]
        take(_spread(rest, (max_tokens - used) // average), max_tokens)
        take(summaries, max_tokens)

    excerpts: List[List[str]] = [[] for _ in texts]
    for index in sorted(chosen):
        chunk = chunks[index]
        excerpts[chunk.text_index].append(chunk.shown)
    return [PASSAGE_BREAK.join(parts) for parts in excerpts]
