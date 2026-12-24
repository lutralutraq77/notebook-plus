"""Find the passages of long texts that best match a word search.

Used by Ask when no embedding model is configured, and by both chats when the
text in context is too long to send whole (``graphs/long_documents.py``).
Texts are split into the same chunks embedding would use, and the chunks are
ranked with SQLite's built-in full-text search: rare words weigh more than
common ones (BM25) and English word forms match each other ("converges" finds
"convergence"). The index lives in memory for one question and is thrown away,
so nothing is stored and the main database isn't involved.
"""

import re
import sqlite3
from contextlib import closing
from typing import List, Optional, Sequence

from open_notebook.utils.chunking import chunk_text

# Words too common to say anything about relevance. Short on purpose: search
# terms are written by a model and are already keyword-like.
_STOPWORDS = frozenset(
    "a an and are as at be by for from how in is it of on or that the this to "
    "what when where which who why with".split()
)

# Scripts written without spaces (Chinese, Japanese, Thai, Lao, Burmese, Khmer)
# or with endings glued to the word (Korean). SQLite would index a whole
# sentence as one word, so each character is indexed on its own and a search
# looks for the word and for pairs of its characters.
_UNSPACED = (
    r"\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af\uf900-\ufaff"
    r"\u0e00-\u0eff\u1000-\u109f\u1780-\u17ff"
)
_UNSPACED_CHAR = re.compile(f"([{_UNSPACED}])")
_UNSPACED_RUN_OR_OTHER = re.compile(f"[{_UNSPACED}]+|[^{_UNSPACED}]+")
# Vowel and tone marks of those scripts aren't \w, but belong to the word.
_WORD = re.compile(rf"[\w{_UNSPACED}]+")


def _terms(query: str) -> List[str]:
    """Lowercased search words, stopwords removed, order kept, no repeats."""
    seen: List[str] = []
    for word in _WORD.findall(query.lower()):
        if word not in _STOPWORDS and word not in seen:
            seen.append(word)
    return seen


def _spaced(text: str) -> str:
    return _UNSPACED_CHAR.sub(r" \1 ", text)


def _match_expression(query: str) -> Optional[str]:
    """The FTS5 query: any search word, plus all of them as one phrase."""
    phrases: List[str] = []
    terms = _terms(query)
    for term in terms:
        for run in _UNSPACED_RUN_OR_OTHER.findall(term):
            phrases.append(run)
            if _UNSPACED_CHAR.match(run) and len(run) > 2:
                phrases += [run[i : i + 2] for i in range(len(run) - 1)]
    if len(terms) > 1:
        phrases.append(" ".join(_WORD.findall(query.lower())))
    quoted = dict.fromkeys(f'"{_spaced(phrase).strip()}"' for phrase in phrases)
    return " OR ".join(quoted) or None


def search_chunks(
    chunks: Sequence[str], queries: Sequence[str], limit: int
) -> List[List[int]]:
    """For each query, the indexes of its best matching chunks, best first."""
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute(
            "CREATE VIRTUAL TABLE passage USING fts5("
            "body, content='', tokenize='porter unicode61')"
        )
        db.executemany(
            "INSERT INTO passage(rowid, body) VALUES (?, ?)",
            ((i, _spaced(chunk)) for i, chunk in enumerate(chunks)),
        )
        results: List[List[int]] = []
        for query in queries:
            match = _match_expression(query)
            rows = (
                db.execute(
                    "SELECT rowid FROM passage WHERE passage MATCH ? "
                    "ORDER BY bm25(passage), rowid LIMIT ?",
                    (match, limit),
                )
                if match
                else []
            )
            results.append([row[0] for row in rows])
        return results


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

    [found] = search_chunks(chunks, [query], limit)
    return [chunks[i] for i in sorted(found)] or chunks[:1]
