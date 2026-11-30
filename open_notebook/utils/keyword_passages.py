"""Pick the passages of a document that best match a keyword search.

Used by Ask when no embedding model is configured. Keyword search
(``fn::text_search``) ranks whole sources, notes and insights but returns no
text, and a source's full text can be far too long to hand to the answering
model. This module splits a document into the same chunks embedding would use
and keeps the few that contain the most search words, so the model reads the
relevant parts and not the whole document.
"""

import re
from typing import List

from open_notebook.utils.chunking import chunk_text

_WORD = re.compile(r"\w+", re.UNICODE)

# Words too common to say anything about relevance. Short on purpose: search
# terms are written by the strategy model and are already keyword-like.
_STOPWORDS = frozenset(
    "a an and are as at be by for from how in is it of on or that the this to "
    "what when where which who why with".split()
)


def _terms(query: str) -> List[str]:
    """Lowercased search words, stopwords removed, order kept, no repeats."""
    seen: List[str] = []
    for word in _WORD.findall(query.lower()):
        if word not in _STOPWORDS and word not in seen:
            seen.append(word)
    return seen


def _score(passage: str, terms: List[str], phrase: str) -> int:
    """Higher when more distinct search words appear, then by how often.

    Distinct words dominate so a passage that mentions every word once beats
    one that repeats a single word many times. The whole phrase appearing
    verbatim counts as much as two extra distinct words.
    """
    lower = passage.lower()
    words = _WORD.findall(lower)
    distinct = sum(1 for t in terms if t in words)
    occurrences = sum(min(words.count(t), 5) for t in terms)
    phrase_bonus = 2 if phrase and len(terms) > 1 and phrase in lower else 0
    return (distinct + phrase_bonus) * 100 + occurrences


def best_passages(text: str, query: str, limit: int = 3) -> List[str]:
    """Return up to ``limit`` chunks of ``text`` that best match ``query``.

    Passages come back in document order so the model reads them as they
    appear in the source. When no chunk contains any search word (the match
    was on the title, or on a word form the chunker split differently), the
    opening chunk is returned so the model still sees what the item is about.
    """
    if not text or not text.strip() or limit < 1:
        return []

    chunks = chunk_text(text)
    if not chunks:
        return []

    terms = _terms(query)
    if not terms:
        return chunks[:1]

    phrase = " ".join(_WORD.findall(query.lower()))
    scored = [(_score(c, terms, phrase), i) for i, c in enumerate(chunks)]
    matching = [(s, i) for s, i in scored if s > 0]
    if not matching:
        return chunks[:1]

    top = sorted(matching, key=lambda si: (-si[0], si[1]))[:limit]
    return [chunks[i] for _, i in sorted(top, key=lambda si: si[1])]
