"""Ask without an embedding model: keyword search with passages.

Claude (or any chat model) can't produce embeddings, so an install with only a
chat provider has no vector search. Ask then falls back to keyword search: the
strategy model writes keyword-style terms and each search returns the passages
of the matching items that contain those words.
"""

import json
from typing import cast
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from langchain_core.runnables import RunnableConfig

from open_notebook.domain.notebook import keyword_passage_search
from open_notebook.graphs.ask import (
    Search,
    Strategy,
    ThreadState,
    call_model_with_messages,
    provide_answer,
    resolve_search_mode,
    trigger_queries,
)
from open_notebook.utils.keyword_passages import best_passages

EMPTY_CONFIG = cast(RunnableConfig, {"configurable": {}})


def _model_returning(content: str) -> MagicMock:
    model = MagicMock()
    model.ainvoke = AsyncMock(return_value=MagicMock(content=content))
    return model


STRATEGY_JSON = json.dumps(
    {
        "reasoning": "look things up",
        "searches": [{"term": "compactness", "instructions": "define it"}],
    }
)


class TestBestPassages:
    @pytest.fixture(autouse=True)
    def _one_chunk_per_paragraph(self):
        # Real chunking is token based (400 tokens); split on blank lines so
        # the tests control exactly which text lands in which chunk.
        with patch(
            "open_notebook.utils.keyword_passages.chunk_text",
            side_effect=lambda text: [p for p in text.split("\n\n") if p.strip()],
        ):
            yield

    def test_keeps_the_chunks_with_the_most_search_words(self):
        text = "\n\n".join(
            [
                "Intro about sets.",
                "A compact set is closed and bounded.",
                "Sequences and limits.",
                "Heine-Borel: compact iff closed and bounded in R^n.",
            ]
        )
        result = best_passages(text, "compact closed bounded", limit=2)
        assert result == [
            "A compact set is closed and bounded.",
            "Heine-Borel: compact iff closed and bounded in R^n.",
        ]

    def test_distinct_words_beat_one_word_repeated(self):
        text = "\n\n".join(
            [
                "limit limit limit limit limit",
                "the limit of a sequence converges",
            ]
        )
        assert best_passages(text, "sequence limit", limit=1) == [
            "the limit of a sequence converges"
        ]

    def test_passages_come_back_in_document_order(self):
        text = "\n\n".join(["b only", "nothing", "a and b"])
        assert best_passages(text, "a b", limit=2) == ["b only", "a and b"]

    def test_stopwords_alone_do_not_match(self):
        text = "\n\n".join(["first chunk", "what is the of"])
        # Only stopwords in the query: no real terms, so the opening chunk.
        assert best_passages(text, "what is the", limit=2) == ["first chunk"]

    def test_title_only_match_returns_the_opening_chunk(self):
        text = "\n\n".join(["Opening paragraph.", "Second paragraph."])
        assert best_passages(text, "zeta", limit=3) == ["Opening paragraph."]

    def test_empty_text_returns_nothing(self):
        assert best_passages("", "anything") == []
        assert best_passages("   ", "anything") == []


class TestKeywordPassageSearch:
    @pytest.mark.asyncio
    async def test_returns_vector_shaped_rows_with_passages(self):
        hits = [
            {
                "id": "source:1",
                "parent_id": "source:1",
                "title": "Notes",
                "relevance": 3.0,
            },
            {
                "id": "note:2",
                "parent_id": "note:2",
                "title": "My note",
                "relevance": 1.0,
            },
        ]
        rows = [
            {"id": "note:2", "content": "a note about compactness"},
            {"id": "source:1", "full_text": "compactness of sets"},
        ]
        with (
            patch(
                "open_notebook.domain.notebook.text_search",
                new=AsyncMock(return_value=hits),
            ) as text_search,
            patch(
                "open_notebook.domain.notebook.repo_query",
                new=AsyncMock(return_value=rows),
            ),
        ):
            result = await keyword_passage_search(
                "compactness", 10, True, True, notebook_ids=["notebook:a"]
            )

        assert text_search.await_args is not None
        assert text_search.await_args.kwargs["notebook_ids"] == ["notebook:a"]
        # Ranking from text_search is kept; each row carries its own text.
        assert [r["id"] for r in result] == ["source:1", "note:2"]
        assert result[0]["matches"] == ["compactness of sets"]
        assert result[1]["matches"] == ["a note about compactness"]
        assert result[0]["parent_id"] == "source:1"
        assert result[0]["relevance"] == 3.0

    @pytest.mark.asyncio
    async def test_no_hits_skips_the_text_lookup(self):
        with (
            patch(
                "open_notebook.domain.notebook.text_search",
                new=AsyncMock(return_value=[]),
            ),
            patch("open_notebook.domain.notebook.repo_query", new=AsyncMock()) as query,
        ):
            assert await keyword_passage_search("x", 10) == []
        query.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_items_without_text_are_dropped(self):
        hits = [{"id": "source:1", "parent_id": "source:1", "title": "t"}]
        with (
            patch(
                "open_notebook.domain.notebook.text_search",
                new=AsyncMock(return_value=hits),
            ),
            patch(
                "open_notebook.domain.notebook.repo_query",
                new=AsyncMock(return_value=[{"id": "source:1"}]),
            ),
        ):
            assert await keyword_passage_search("x", 10) == []


class TestSearchMode:
    @pytest.mark.asyncio
    async def test_keyword_without_embedding_model(self):
        with patch(
            "open_notebook.graphs.ask.model_manager.get_embedding_model",
            new=AsyncMock(return_value=None),
        ):
            assert await resolve_search_mode() == "keyword"

    @pytest.mark.asyncio
    async def test_vector_with_embedding_model(self):
        with patch(
            "open_notebook.graphs.ask.model_manager.get_embedding_model",
            new=AsyncMock(return_value=object()),
        ):
            assert await resolve_search_mode() == "vector"

    @pytest.mark.asyncio
    @pytest.mark.parametrize(("mode", "guided"), [("keyword", True), ("vector", False)])
    async def test_strategy_prompt_and_state_follow_the_mode(self, mode, guided):
        state = cast(ThreadState, {"question": "what is compactness?"})
        with (
            patch(
                "open_notebook.graphs.ask.resolve_search_mode",
                new=AsyncMock(return_value=mode),
            ),
            patch(
                "open_notebook.graphs.ask.provision_langchain_model",
                new=AsyncMock(return_value=_model_returning(STRATEGY_JSON)),
            ) as provision,
        ):
            result = await call_model_with_messages(state, EMPTY_CONFIG)

        assert result["search_mode"] == mode
        prompt = provision.call_args.args[0]
        assert ("These searches match words, not meaning" in prompt) is guided

    @pytest.mark.asyncio
    async def test_trigger_queries_forwards_the_mode(self):
        state = cast(
            ThreadState,
            {
                "question": "q",
                "strategy": Strategy(
                    reasoning="r", searches=[Search(term="t", instructions="i")]
                ),
                "search_mode": "keyword",
            },
        )
        sends = await trigger_queries(state, EMPTY_CONFIG)
        assert sends[0].arg["search_mode"] == "keyword"

    @pytest.mark.asyncio
    async def test_keyword_mode_answers_from_keyword_passages(self):
        state = {
            "question": "q",
            "term": "compactness",
            "instructions": "define it",
            "notebook_ids": ["notebook:a"],
            "search_mode": "keyword",
        }
        rows = [{"id": "source:1", "matches": ["compactness of sets"]}]
        with (
            patch(
                "open_notebook.graphs.ask.keyword_passage_search",
                new=AsyncMock(return_value=rows),
            ) as keyword,
            patch("open_notebook.graphs.ask.vector_search", new=AsyncMock()) as vector,
            patch(
                "open_notebook.graphs.ask.provision_langchain_model",
                new=AsyncMock(return_value=_model_returning("partial answer")),
            ),
        ):
            result = await provide_answer(state, EMPTY_CONFIG)  # type: ignore[arg-type]

        vector.assert_not_awaited()
        assert keyword.await_args is not None
        assert keyword.await_args.args[0] == "compactness"
        assert keyword.await_args.kwargs["notebook_ids"] == ["notebook:a"]
        assert result == {"answers": ["partial answer"]}


@pytest.fixture
def client():
    from api.main import app

    return TestClient(app)


class TestAskApiWithoutEmbeddingModel:
    @pytest.mark.parametrize("path", ["/api/search/ask", "/api/search/ask/simple"])
    def test_ask_no_longer_requires_an_embedding_model(self, path, client):
        async def fake_stream(*args, **kwargs):
            yield {"write_final_answer": {"final_answer": "an answer"}}

        with (
            patch(
                "api.routers.search.Model.get",
                new=AsyncMock(return_value=MagicMock(id="model:x")),
            ),
            patch(
                "api.routers.search.model_manager.get_embedding_model",
                new=AsyncMock(return_value=None),
            ),
            patch("api.routers.search.ask_graph.astream", new=fake_stream),
        ):
            response = client.post(
                path,
                json={
                    "question": "q",
                    "strategy_model": "model:x",
                    "answer_model": "model:x",
                    "final_answer_model": "model:x",
                },
            )
        assert response.status_code == 200, response.text
