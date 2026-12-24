"""Chats over text too long to send whole: the app sends matching passages.

The models here are fakes that record their prompts; everything between the
chat's context and the prompt is real.
"""

from types import SimpleNamespace
from typing import Any, List, Optional, cast
from unittest.mock import AsyncMock, patch

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph

from open_notebook.ai.claude_code import _error_for
from open_notebook.ai.codex import error_for as codex_error_for
from open_notebook.domain.notebook import Source, SourceInsight
from open_notebook.exceptions import ContextLengthExceededError, ExternalServiceError
from open_notebook.graphs import chat, long_documents, source_chat
from open_notebook.utils import token_count
from open_notebook.utils.error_classifier import classify_error
from open_notebook.utils.excerpts import (
    EXCERPTS_NOTICE,
    LongText,
    Searches,
    pick_excerpts,
)
from open_notebook.utils.token_stream import TokenStreamHandler

NEEDLE = "The zebra crossing was painted by Ms. Quill in 1951."
CONFIG = cast(RunnableConfig, {"configurable": {}})


def _filler(words: int, tag: str = "filler") -> str:
    """Paragraphs of 50 words that match no search in these tests."""
    return "\n\n".join(
        " ".join(f"{tag}{(p * 7 + w) % 97}" for w in range(50))
        for p in range(words // 50)
    )


def _long_text(words: int = 12_000) -> str:
    """The needle sits three quarters into the text."""
    before = words * 3 // 4
    return f"{_filler(before)}\n\n{NEEDLE}\n\n{_filler(words - before, 'late')}"


class FakeModel:
    """Writes searches when asked to, else answers. Records every chat prompt.

    ``reads`` is the size above which it refuses a prompt, as real ones do.
    """

    def __init__(
        self,
        searches: str = "zebra crossing",
        num_ctx: Optional[int] = None,
        reads: Optional[int] = None,
    ) -> None:
        self.num_ctx = num_ctx
        self.prompts: List[str] = []
        self.search_prompts: List[str] = []
        self._searches = searches
        self._reads = reads

    async def ainvoke(self, prompt: str, config: Any = None) -> AIMessage:
        self.search_prompts.append(prompt)
        if self._searches == "fail":
            raise RuntimeError("no searches today")
        return AIMessage(content=self._searches)

    def invoke(self, payload: list) -> AIMessage:
        prompt = str(payload[0].content)
        self.prompts.append(prompt)
        if self._reads is not None and token_count(prompt) > self._reads:
            raise RuntimeError("prompt is too long: 210000 tokens > 200000 maximum")
        return AIMessage(content="an answer")


@pytest.fixture
def settings():
    """No quoted citations; tests set a Large Context Model on the result."""
    defaults = SimpleNamespace(large_context_model=None)
    with (
        patch.object(chat, "quoted_citations_enabled", AsyncMock(return_value=False)),
        patch.object(
            source_chat, "quoted_citations_enabled", AsyncMock(return_value=False)
        ),
        patch.object(
            long_documents.model_manager,
            "get_defaults",
            AsyncMock(return_value=defaults),
        ),
    ):
        yield defaults


def _use(model: Any):
    provision = AsyncMock(return_value=model)
    return (
        patch.object(chat, "provision_langchain_model", provision),
        patch.object(source_chat, "provision_langchain_model", provision),
        patch.object(long_documents, "provision_langchain_model", provision),
    )


def _run_chat(model: FakeModel, context: Any, question: str = "Who painted it?"):
    state = {
        "messages": [HumanMessage(content=question)],
        "notebook": None,
        "context": context,
    }
    a, b, c = _use(model)
    with a, b, c:
        return chat.call_model_with_messages(cast(Any, state), CONFIG)


def _context(text: str, **source: Any) -> dict:
    item = {"id": "source:a", "title": "Roads", "insights": [], "full_text": text}
    return {"sources": [{**item, **source}], "notes": []}


class TestPickExcerpts:
    def test_finds_the_passage_and_keeps_to_the_budget(self):
        [found] = pick_excerpts(
            [LongText(_long_text())], Searches(["zebra crossing"]), 2_000
        )
        assert NEEDLE in found
        assert token_count(found) <= 2_050  # joins between passages aren't counted
        assert "--- part 1 of " in found  # the opening says what the text is

    def test_passages_stay_in_document_order(self):
        text = f"alpha start\n\n{_filler(3000)}\n\nomega end"
        [found] = pick_excerpts([LongText(text)], Searches(["omega", "alpha"]), 1_500)
        assert found.index("alpha start") < found.index("omega end")

    def test_a_match_beats_the_openings_of_many_texts(self):
        texts = [LongText(_filler(2000, f"t{i}x")) for i in range(20)]
        texts.append(LongText(_long_text(2000)))
        found = pick_excerpts(texts, Searches(["zebra crossing"]), 2_000)
        assert NEEDLE in found[-1]
        assert len(found) == 21
        assert "" in found  # no room for all of them

    def test_an_overview_covers_the_whole_text(self):
        parts = [f"chapter{i}mark {_filler(1000, f'c{i}x')}" for i in range(10)]
        [found] = pick_excerpts(
            [LongText("\n\n".join(parts))], Searches(["zebra"], overview=True), 6_000
        )
        assert all(f"c{i}x" in found for i in range(10))
        assert token_count(found) > 4_000  # uses the room it has

    def test_an_overview_starts_with_the_summaries(self):
        texts = [
            LongText(_filler(10_000)),
            LongText("In short: roads.", is_summary=True),
        ]
        assert pick_excerpts(texts, Searches(overview=True), 1_000)[1]
        assert not pick_excerpts(texts, Searches(["filler3"]), 1_000)[1]

    def test_without_any_match_the_text_is_sampled(self):
        [found] = pick_excerpts(
            [LongText(f"{_filler(5000)}\n\n{_filler(5000, 'late')}")],
            Searches(["nowhere"]),
            2_000,
        )
        assert "filler" in found and "late" in found

    def test_a_short_text_has_no_passage_numbers(self):
        assert pick_excerpts([LongText("just this")], Searches(["this"]), 100) == [
            "just this"
        ]

    def test_a_passage_found_by_two_searches_comes_first(self):
        text = "\n\n".join(
            [_filler(400), f"kiwi {_filler(400, 'a')}", f"plum {_filler(400, 'b')}"]
            + [f"kiwi plum {_filler(400, 'c')}", _filler(400, "d")]
        )
        searches = Searches(["kiwi", "plum"])
        [found] = pick_excerpts([LongText(text)], searches, 500)
        assert "kiwi plum" in found
        assert found.count("--- part ") == 1  # no room for another

    def test_openings_leave_room_for_matches(self):
        texts = [LongText(f"opening{i} {_filler(1000, f't{i}x')}") for i in range(30)]
        found = "".join(pick_excerpts(texts, Searches(["t29x9"]), 4_000))
        openings = found.count("opening")
        assert 1 < openings < 30
        assert token_count(found.split("--- part 2 of")[0]) <= 1_100

    @pytest.mark.parametrize("budget", [1_000, 4_000, 5_200, 11_000])
    def test_full_budgets_are_not_exceeded(self, budget):
        """Counting the breaks between passages: a caller drops what is over."""
        text = "\n\n".join(f"## Part {i}\n\n- zebra {_filler(100)}" for i in range(200))
        [found] = pick_excerpts([LongText(text)], Searches(["zebra"]), budget)
        assert budget * 0.6 < token_count(found) <= budget

    def test_only_summaries_and_no_match(self):
        texts = [LongText(_filler(1000, f"s{i}x"), is_summary=True) for i in range(5)]
        assert any(pick_excerpts(texts, Searches(["nowhere"]), 1_000))
        overview = pick_excerpts(texts, Searches(overview=True), 4_000)
        assert token_count("".join(overview)) > 2_500  # uses the room it has

    def test_a_large_embedding_chunk_size_changes_nothing(self):
        with patch("open_notebook.utils.chunking.CHUNK_SIZE", 8_000):
            [found] = pick_excerpts(
                [LongText(_long_text())], Searches(["zebra crossing"]), 1_000
            )
        assert NEEDLE in found

    def test_nothing_to_pick_from(self):
        assert pick_excerpts([], Searches(["x"]), 100) == []
        assert pick_excerpts([LongText("  ")], Searches(["x"]), 100) == [""]


class TestWriteSearches:
    async def _write(self, model: Any, *messages: Any) -> Searches:
        with patch.object(
            long_documents, "provision_langchain_model", AsyncMock(return_value=model)
        ):
            return await long_documents.write_searches(list(messages), ["Roads"], None)

    @pytest.mark.asyncio
    async def test_reads_a_messy_list_and_adds_the_question(self):
        model = FakeModel(
            '<think>hm</think>- "zebra"\n\n2. road paint\n**Overview.**\n'
        )
        searches = await self._write(model, HumanMessage(content="Who painted it?"))
        assert searches.terms == ["zebra", "road paint", "Who painted it?"]
        assert searches.overview is True

    @pytest.mark.asyncio
    async def test_a_leading_number_can_be_part_of_the_search(self):
        searches = await self._write(FakeModel("1951 census"), HumanMessage("q"))
        assert searches.terms == ["1951 census", "q"]

    @pytest.mark.asyncio
    async def test_at_most_eight_searches(self):
        model = FakeModel("\n".join(f"term{i}" for i in range(30)))
        searches = await self._write(model, HumanMessage(content="q"))
        assert searches.terms == [f"term{i}" for i in range(8)] + ["q"]

    @pytest.mark.asyncio
    async def test_sees_the_conversation_and_the_titles(self):
        model = FakeModel()
        await self._write(
            model,
            HumanMessage(content="Name two painters"),
            AIMessage(content="Ms. Quill and Mr. Ink"),
            HumanMessage(content="And the second one?"),
        )
        [prompt] = model.search_prompts
        assert "- Roads" in prompt
        assert "User: Name two painters" in prompt
        assert "Assistant: Ms. Quill and Mr. Ink" in prompt
        assert "User: And the second one?" in prompt

    def test_the_chats_model_writes_them_from_titles(self, settings):
        """The session's model, not the default one, and it knows the titles."""
        model = FakeModel(num_ctx=8192)
        context = _context(_long_text())
        context["notes"].append({"id": "note:n", "title": "My bees", "content": "b"})
        state = {"messages": [HumanMessage(content="q")], "context": context}
        a, b, c = _use(model)
        with a, b, c as provision:
            chat.call_model_with_messages(
                cast(Any, state),
                cast(RunnableConfig, {"configurable": {"model_id": "model:mine"}}),
            )
        [search_prompt] = model.search_prompts
        assert "- Roads" in search_prompt and "- My bees" in search_prompt
        assert {call.args[1:] for call in provision.await_args_list} == {
            ("model:mine", "chat")
        }

    @pytest.mark.asyncio
    async def test_a_failing_model_leaves_the_question(self):
        searches = await self._write(
            FakeModel("fail"), HumanMessage(content="Who painted it?")
        )
        assert searches == Searches(["Who painted it?"])

    def test_searches_are_not_streamed_into_the_chat(self, settings):
        """Inside the graph, only the answer's tokens reach the reader."""
        replies = iter([AIMessage(content="secret"), AIMessage(content="the answer")])
        model = GenericFakeChatModel(messages=replies)
        builder = StateGraph(chat.ThreadState)
        builder.add_node("agent", chat.call_model_with_messages)
        builder.add_edge(START, "agent")
        builder.add_edge("agent", END)
        tokens: List[str] = []
        a, b, c = _use(model)
        with a, b, c, patch.object(long_documents, "MAX_PROMPT_TOKENS", 5_000):
            builder.compile().invoke(
                cast(
                    Any,
                    {
                        "messages": [HumanMessage(content="q")],
                        "context": _context(_long_text()),
                    },
                ),
                config=RunnableConfig(callbacks=[TokenStreamHandler(tokens.append)]),
            )
        assert "".join(tokens) == "the answer"


class TestNotebookChat:
    def test_text_that_fits_is_sent_whole(self, settings):
        model = FakeModel()
        _run_chat(model, _context(_long_text()))
        [prompt] = model.prompts
        assert "late96" in prompt and "full_text" in prompt
        assert EXCERPTS_NOTICE not in prompt
        assert model.search_prompts == []

    def test_longer_text_is_sent_as_excerpts(self, settings):
        model = FakeModel()
        context = _context(_long_text())
        with (
            patch.object(long_documents, "MAX_PROMPT_TOKENS", 20_000),
            patch.object(long_documents, "EXCERPT_TOKENS", 2_000),
        ):
            result = _run_chat(model, context)
        [prompt] = model.prompts
        assert NEEDLE in prompt
        assert EXCERPTS_NOTICE in prompt
        assert token_count(prompt) < 6_000
        assert result["messages"].content == "an answer"
        # The context saved with the conversation is untouched.
        assert context == _context(_long_text())

    def test_a_large_context_model_gets_everything(self, settings):
        settings.large_context_model = "model:large"
        model = FakeModel()
        with patch.object(long_documents, "MAX_PROMPT_TOKENS", 20_000):
            _run_chat(model, _context(_long_text()))
        assert EXCERPTS_NOTICE not in model.prompts[0]

    def test_a_refused_prompt_is_retried_with_less(self, settings):
        """Down to what a small model reads, then no further."""
        searches = "zebra crossing\nfiller3 filler5\nlate3 late5"  # match everywhere
        model = FakeModel(searches, reads=8_000)
        _run_chat(model, _context(_long_text(40_000)))
        assert [EXCERPTS_NOTICE in p for p in model.prompts] == [False, True, True]
        assert NEEDLE in model.prompts[-1]
        assert len(model.search_prompts) == 1

        tiny = FakeModel(searches, reads=100)
        with pytest.raises(ContextLengthExceededError):
            _run_chat(tiny, _context(_long_text(40_000)))
        assert len(tiny.prompts) == 3

    def test_other_errors_are_not_retried(self, settings):
        model = FakeModel()
        with (
            patch.object(model, "invoke", side_effect=RuntimeError("odd")) as invoke,
            pytest.raises(ExternalServiceError),
        ):
            _run_chat(model, _context(_long_text()))
        assert invoke.call_count == 1

    def test_ollama_prompts_stay_inside_the_window(self, settings):
        # Searches that match everywhere, so the budget is what limits it.
        model = FakeModel("zebra crossing\nfiller3 filler5\nlate3", num_ctx=8192)
        _run_chat(model, _context(_long_text()))
        [prompt] = model.prompts
        assert NEEDLE in prompt
        assert token_count(prompt) <= 8192 * 3 // 4 + 300  # titles, ids, joins

    @pytest.mark.parametrize("sources", [10, 150])
    def test_many_sources_fit_too(self, settings, sources):
        """Ids, titles and escaped line breaks count; a very long list goes."""
        model = FakeModel("zebra crossing\nfiller3", num_ctx=8192)
        context = {
            "sources": [
                {
                    "id": f"source:number{i}",
                    "title": f"A rather long title for source number {i}",
                    "insights": [],
                    "full_text": _filler(500).replace(" ", "\n"),
                }
                for i in range(sources)
            ]
        }
        context["sources"][-1]["full_text"] = _long_text(2_000)
        _run_chat(model, context)
        [prompt] = model.prompts
        assert NEEDLE in prompt
        assert token_count(prompt) <= 8192 * 3 // 4 + 100
        listed = prompt.count("'id': 'source:number")
        assert (listed == 10) if sources == 10 else (0 < listed < 50)
        assert ("sources_not_shown" in prompt) is (sources == 150)

    def test_what_was_left_out_is_still_listed(self, settings):
        model = FakeModel()
        context = _context(
            _long_text(),
            insights=[
                {"id": "source_insight:1", "insight_type": "Summary", "content": "Hm."},
                {
                    "id": "source_insight:2",
                    "insight_type": "Key points",
                    "content": "A zebra crossing appears.",
                    "created": "yesterday",
                },
            ],
        )
        context["sources"].append({"id": "source:b", "title": "Bees", "insights": []})
        context["notes"].append({"id": "note:n", "title": "Mine", "content": "zebra"})
        with patch.object(long_documents, "MAX_PROMPT_TOKENS", 20_000):
            _run_chat(model, context)
        [prompt] = model.prompts
        assert "source:b" in prompt and "Bees" in prompt
        assert "note:n" in prompt
        assert "source_insight:2" in prompt and "yesterday" not in prompt
        assert "source_insight:1" not in prompt

    def test_a_long_note_is_searched_too(self, settings):
        model = FakeModel()
        note = {"id": "note:n", "title": "Mine", "content": _long_text()}
        with patch.object(long_documents, "MAX_PROMPT_TOKENS", 20_000):
            _run_chat(model, {"sources": [], "notes": [note]})
        assert NEEDLE in model.prompts[0]
        assert token_count(model.prompts[0]) < 10_000

    def test_a_long_conversation_over_little_text_is_not_searched(self, settings):
        model = FakeModel(num_ctx=2048)
        _run_chat(model, _context("short"), question="why? " * 3_000)
        assert model.search_prompts == []
        assert "short" in model.prompts[0]


class TestSourceChat:
    def _run(self, model: FakeModel, text: str, insights: Any = ()) -> dict:
        source = Source(id="source:a", title="Roads", full_text=text)
        a, b, c = _use(model)
        with (
            a,
            b,
            c,
            patch.object(Source, "get", AsyncMock(return_value=source)),
            patch.object(Source, "get_insights", AsyncMock(return_value=insights)),
        ):
            return source_chat.call_model_with_source_context(
                cast(
                    Any,
                    {
                        "source_id": "source:a",
                        "messages": [HumanMessage(content="Who painted it?")],
                    },
                ),
                CONFIG,
            )

    def test_a_source_that_fits_is_sent_whole(self, settings):
        model = FakeModel()
        self._run(model, _long_text())
        [prompt] = model.prompts
        assert "late96" in prompt
        assert EXCERPTS_NOTICE not in prompt
        assert model.search_prompts == []

    def test_a_longer_source_is_searched_to_its_end(self, settings):
        """It used to be cut off after the first 50,000 tokens."""
        model = FakeModel()
        text = _long_text(60_000)
        assert token_count(text[: text.index(NEEDLE)]) > source_chat.MAX_SOURCE_TOKENS
        insight = SourceInsight(id="source_insight:1", insight_type="S", content="Hm.")
        result = self._run(model, text, [insight])
        [prompt] = model.prompts
        assert NEEDLE in prompt
        assert EXCERPTS_NOTICE in prompt
        assert "source_insight:1" in prompt
        # "[Passage 3 of 9]" looked like a citation: a model cited "passage:3".
        assert "--- part " in prompt and "[Passage" not in prompt
        assert token_count(prompt) < 35_000
        assert result["context_indicators"]["sources"] == ["source:a"]

    def test_ollama_prompts_stay_inside_the_window(self, settings):
        model = FakeModel("zebra crossing\nfiller3 filler5\nlate3", num_ctx=8192)
        self._run(model, _long_text())
        [prompt] = model.prompts
        assert NEEDLE in prompt
        assert token_count(prompt) <= 8192 * 3 // 4 + 300

    def test_a_refused_prompt_is_retried_with_less(self, settings):
        searches = "zebra crossing\nfiller3 filler5\nlate3 late5"
        model = FakeModel(searches, reads=8_000)
        text = _long_text(20_000)
        self._run(model, text)
        assert [EXCERPTS_NOTICE in p for p in model.prompts] == [False, True, True]
        sizes = [token_count(p) for p in model.prompts]
        assert sizes[0] > 38_000 > sizes[1] > 20_000 > 8_000 > sizes[2]
        assert NEEDLE in model.prompts[-1]
        assert len(model.search_prompts) == 1

    @pytest.mark.parametrize("window", [4096, 8192, 32768])
    def test_the_passages_survive_a_full_budget(self, settings, window):
        text = "\n\n".join(f"## Part {i}\n\n- zebra {_filler(100)}" for i in range(600))
        model = FakeModel("zebra", num_ctx=window)
        self._run(model, text)
        assert EXCERPTS_NOTICE in model.prompts[0]


@pytest.mark.parametrize(
    "message",
    [
        "prompt is too long: 210000 tokens > 200000 maximum",
        # Not a rate limit (429) or a sign-in problem (401).
        "prompt is too long: 214290 tokens > 200000 maximum",
        "maximum context length is 32768 tokens, you requested 40100",
        "Your input exceeds the context window of this model.",
        "the request exceeds the available context size, try increasing it",
        "The input token count (1100000) exceeds the maximum number of tokens allowed",
        "Input is too long for requested model.",
    ],
)
def test_providers_context_errors_are_recognized(message):
    assert classify_error(RuntimeError(message))[0] is ContextLengthExceededError


def test_subscription_providers_report_context_errors_as_such():
    assert isinstance(
        _error_for("invalid_request", "Prompt is too long"), ContextLengthExceededError
    )
    assert isinstance(
        codex_error_for("Input of 214290 tokens exceeds the context window."),
        ContextLengthExceededError,
    )
    assert type(codex_error_for("something odd")) is ExternalServiceError
