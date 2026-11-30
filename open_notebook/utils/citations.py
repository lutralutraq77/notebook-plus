"""Quoted citations: find them in model output and check the quotes.

When quoted citations are on (Settings), prompts ask the model to back each
claim with a short exact quote inside the existing citation brackets:

    [source:abc123 "the exact words from the source"]

After generation, ``annotate_citations()`` checks each quote against the cited
item's stored text (a source's extracted text, a note's or an insight's
content), ignoring case and whitespace differences, and then punctuation if
needed. Each citation is rewritten with its result:

    [source:abc123 "the exact words, as the source has them" verified]
    [source:abc123 "the model's words" unverified]

A verified citation carries the source's own wording, so the frontend can find
and highlight it. Citations without a quote are marked unverified too, since
nothing was checked: ``[source:abc123 unverified]``.

The marker extends the existing ``[type:id]`` format, so text with plain
citations (feature off, or older answers) is left as it was.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Awaitable, Callable, Dict, List, Optional, Tuple

from loguru import logger

_TYPES = r"source_insight|insight|note|source"
_ID = r"[A-Za-z0-9_]+"

# [type:id "quote" status] / [type:id status] / [type:id]. Typographic quotes
# are accepted; a quote can't contain a closing bracket or a double quote.
CITATION = re.compile(
    rf"\[(?P<type>{_TYPES}):(?:(?P=type):)*(?P<id>{_ID})"
    r"(?:\s+[\"“](?P<quote>[^\"“”\]]+)[\"”])?"
    r"(?:\s+(?P<status>verified|unverified))?\s*\]"
)

# Quotes shorter than this match too easily to count as evidence.
MIN_QUOTE_WORDS = 4
MIN_QUOTE_CHARS = 20

_QUOTE_CHARS = {
    "‘": "'",
    "’": "'",
    "‚": "'",
    "‛": "'",
    "′": "'",
    "“": '"',
    "”": '"',
    "„": '"',
    "″": '"',
    "‐": "-",
    "‑": "-",
    "‒": "-",
    "–": "-",
    "—": "-",
    "−": "-",
    " ": " ",
}


def _normalize(text: str, drop_punctuation: bool) -> Tuple[str, List[int]]:
    """Normalised text plus, for each of its characters, the original index."""
    out: List[str] = []
    index: List[int] = []
    pending_space = False
    for i, raw in enumerate(text):
        char = _QUOTE_CHARS.get(raw, raw)
        char = unicodedata.normalize("NFKC", char).casefold()
        for c in char:
            if c.isspace() or (drop_punctuation and not c.isalnum()):
                pending_space = bool(out)
                continue
            if pending_space:
                out.append(" ")
                index.append(i)
                pending_space = False
            out.append(c)
            index.append(i)
    return "".join(out), index


def _find(
    needle: str, haystack: str, drop_punctuation: bool
) -> Optional[Tuple[int, int]]:
    norm_needle, _ = _normalize(needle, drop_punctuation)
    if not norm_needle:
        return None
    norm_hay, index = _normalize(haystack, drop_punctuation)
    at = norm_hay.find(norm_needle)
    if at == -1:
        return None
    start = index[at]
    end = index[at + len(norm_needle) - 1] + 1
    return start, end


# A line of only 1-2 character fragments, as PDF text extraction leaves when
# it puts subscripts and superscripts on their own line ("n n n+1").
_ARTIFACT_LINE = re.compile(
    r"^[ \t]*(?:\S{1,3}[ \t]+){0,7}\S{1,3}[ \t]*$", re.MULTILINE
)


def _without_artifact_lines(text: str) -> str:
    """Blank out extraction-artifact lines, keeping every index in place."""
    return _ARTIFACT_LINE.sub(lambda m: " " * len(m.group(0)), text)


def _long_enough(quote: str) -> bool:
    words = quote.split()
    return len(words) >= MIN_QUOTE_WORDS or len(" ".join(words)) >= MIN_QUOTE_CHARS


def _excerpt(text: str, start: int, end: int) -> str:
    """The source's wording, on one line, safe inside the marker's quotes."""
    excerpt = " ".join(text[start:end].split())
    for char in ('"', "\u201c", "\u201d"):
        excerpt = excerpt.replace(char, "'")
    return excerpt.replace("]", ")").replace("[", "(")


def find_quote(quote: str, text: str) -> Optional[str]:
    """The source's wording of ``quote`` if ``text`` contains it, else None.

    Case and whitespace never matter; punctuation is ignored if the first
    search fails. A quote with an ellipsis matches when its parts appear in
    order, close together.
    """
    quote = quote.strip()
    if not quote or not text or not _long_enough(quote):
        return None
    parts = [p.strip() for p in re.split(r"\.\.\.|…", quote) if p.strip()]
    if len(parts) > 1:
        position = 0
        spans: List[Tuple[int, int]] = []
        for part in parts:
            found = None
            for loose in (False, True):
                found = _find(part, text[position:], loose)
                if found:
                    break
            if not found:
                return None
            spans.append((position + found[0], position + found[1]))
            position += found[1]
        start, end = spans[0][0], spans[-1][1]
        if end - start > 3 * len(quote) + 200:
            return None
        return _excerpt(text, start, end)
    for loose in (False, True):
        found = _find(quote, text, loose)
        if found:
            return _excerpt(text, *found)
    # Last resort for PDF text: skip sub/superscript fragment lines. The
    # excerpt still comes from the original text, so it can be highlighted.
    found = _find(quote, _without_artifact_lines(text), True)
    if found:
        return _excerpt(text, *found)
    return None


@dataclass
class CitationStats:
    total: int = 0
    verified: int = 0

    @property
    def unverified(self) -> int:
        return self.total - self.verified


TextLoader = Callable[[str, str], Awaitable[Optional[str]]]


async def load_item_text(item_type: str, item_id: str) -> Optional[str]:
    """The stored text a citation can quote: source text, note or insight."""
    from open_notebook.domain.notebook import Note, Source, SourceInsight

    try:
        if item_type == "source":
            source = await Source.get(f"source:{item_id}")
            return source.full_text
        if item_type == "note":
            note = await Note.get(f"note:{item_id}")
            return note.content
        insight = await SourceInsight.get(f"source_insight:{item_id}")
        return insight.content
    except Exception as e:
        logger.debug(f"Citation target {item_type}:{item_id} not loadable: {e}")
        return None


async def annotate_citations(
    text: str,
    loader: TextLoader = load_item_text,
    mark_bare: bool = True,
) -> Tuple[str, CitationStats]:
    """Check every quoted citation in ``text`` and mark it verified or not."""
    stats = CitationStats()
    cache: Dict[Tuple[str, str], Optional[str]] = {}
    pieces: List[str] = []
    last = 0
    for match in CITATION.finditer(text):
        item_type = "source_insight" if match["type"] == "insight" else match["type"]
        item_id = match["id"]
        quote = match["quote"]
        if quote is None and not mark_bare:
            continue
        stats.total += 1
        replacement = f"[{item_type}:{item_id} unverified]"
        if quote is not None:
            key = (item_type, item_id)
            if key not in cache:
                cache[key] = await loader(item_type, item_id)
            excerpt = find_quote(quote, cache[key] or "")
            if excerpt:
                stats.verified += 1
                replacement = f'[{item_type}:{item_id} "{excerpt}" verified]'
            else:
                clean = " ".join(quote.split()).replace('"', "'")
                replacement = f'[{item_type}:{item_id} "{clean}" unverified]'
        pieces.append(text[last : match.start()])
        pieces.append(replacement)
        last = match.end()
    pieces.append(text[last:])
    return "".join(pieces), stats


async def quoted_citations_enabled() -> bool:
    """The Settings switch for quoted citations (off unless turned on).

    Reads the one field directly instead of through the ContentSettings
    singleton, so a lookup from a graph node never caches settings.
    """
    from open_notebook.database.repository import ensure_record_id, repo_query

    try:
        rows = await repo_query(
            "SELECT quoted_citations FROM ONLY $record",
            {"record": ensure_record_id("open_notebook:content_settings")},
        )
    except Exception as e:
        logger.debug(f"Could not read the quoted citations setting: {e}")
        return False
    row = rows[0] if isinstance(rows, list) and rows else rows
    return bool(isinstance(row, dict) and row.get("quoted_citations"))
