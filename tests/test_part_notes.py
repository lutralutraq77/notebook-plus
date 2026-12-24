"""Documents too long to send whole are read in parts (ADR-024).

The models are fakes that record what they are sent, and the kept notes live in
a real in-memory database with every migration applied.
"""

import asyncio
import re
from types import SimpleNamespace
from typing import Any, List, Optional, cast
from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio
from langchain_core.language_models import FakeListChatModel
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableConfig
from surrealdb import AsyncSurreal

from commands import podcast_commands
from open_notebook.database.async_migrate import AsyncMigrationManager
from open_notebook.domain.notebook import Source
from open_notebook.domain.transformation import DefaultPrompts
from open_notebook.exceptions import (
    ContextLengthExceededError,
    IncompleteGenerationError,
    InvalidInputError,
    RateLimitError,
)
from open_notebook.graphs import long_documents, part_notes, transformation
from open_notebook.graphs.part_notes import NOTES_NOTICE, Document
from open_notebook.study import generate
from open_notebook.study.generate import SourceText
from open_notebook.utils import token_count

SOURCE = "source:book"
BRIEFING = "\n\n".join(
    f"## {heading}\n\n" + "The moon is made of old rock. " * 5
    for heading in ("Main argument", "Key evidence", "Open questions")
)


def _text(tokens: int, tag: str = "w") -> str:
    """Numbered paragraphs of about 100 tokens each."""
    paragraph = " ".join(["word"] * 95)
    return "\n\n".join(f"{tag}{i} {paragraph}" for i in range(tokens // 100))


class FakeModel:
    """Notes on a part name its first paragraph; anything else gets ``reply``.

    ``reads`` is the size above which it refuses a prompt, as real ones do.
    """

    def __init__(
        self,
        reply: str = "the answer",
        num_ctx: Optional[int] = None,
        reads: Optional[int] = None,
        note: str = "",
    ) -> None:
        self.num_ctx = num_ctx
        self.reply = reply
        self.reads = reads
        self.note = note
        self.parts: List[str] = []
        self.systems: List[str] = []
        self.answers: List[str] = []
        self.at_once = 0
        self.most_at_once = 0
        self.fail_on: Optional[str] = None

    async def ainvoke(self, messages: list) -> AIMessage:
        system, human = str(messages[0].content), str(messages[1].content)
        if self.reads is not None and token_count(system + human) > self.reads:
            raise RuntimeError("prompt is too long: 214290 tokens > 200000 maximum")
        if "is too long to read at once" not in system:
            self.answers.append(human)
            return AIMessage(content=self.reply)
        self.systems.append(system)
        self.at_once += 1
        self.most_at_once = max(self.most_at_once, self.at_once)
        await asyncio.sleep(0.001)
        self.at_once -= 1
        self.parts.append(human)
        first = human.split(" ", 1)[0]
        if first == self.fail_on:
            raise RuntimeError("429 too many requests")
        return AIMessage(content=f"noted {first} {self.note}".strip())


@pytest_asyncio.fixture
async def db():
    connection: Any
    async with AsyncSurreal("mem://") as connection:
        await connection.use("part_notes", "tests")
        for migration in AsyncMigrationManager().up_migrations:
            await connection.query(migration.sql)
        await connection.query("CREATE source:book SET title = 'Book'")

        async def query(sql: str, values: Optional[dict] = None) -> Any:
            return await connection.query(sql, values or {})

        with patch.object(part_notes, "repo_query", query):
            yield connection


@pytest.fixture
def settings():
    defaults = SimpleNamespace(
        large_context_model=None,
        default_transformation_model="model:default",
        default_chat_model=None,
    )
    with patch.object(
        long_documents.model_manager, "get_defaults", AsyncMock(return_value=defaults)
    ):
        yield defaults


@pytest.fixture
def use(settings):
    """Make a fake model the one every module gets."""
    provision = AsyncMock()
    prompts = SimpleNamespace(transformation_instructions=None)
    with (
        patch.object(DefaultPrompts, "get_instance", AsyncMock(return_value=prompts)),
        patch.object(part_notes, "provision_langchain_model", provision),
        patch.object(generate, "provision_langchain_model", provision),
        patch.object(transformation, "provision_langchain_model", provision),
        patch.object(podcast_commands, "provision_langchain_model", provision),
        patch.object(
            generate, "instructions_for", AsyncMock(return_value=("Do.", None))
        ),
        patch.object(
            generate, "quoted_citations_enabled", AsyncMock(return_value=False)
        ),
    ):

        def _use(model: FakeModel) -> FakeModel:
            provision.return_value = model
            provision.side_effect = None
            model.provision = provision  # type: ignore[attr-defined]
            return model

        yield _use


async def _kept(db: Any) -> int:
    return len(await db.query("SELECT id FROM source_part_notes"))


class TestShortenDocuments:
    @pytest.mark.asyncio
    async def test_every_part_is_read_once_and_in_order(self, use):
        model = use(FakeModel())
        [short] = await part_notes.shorten_documents(
            [Document("Book", _text(100_000))], 50_000, None
        )
        paragraphs = [p for part in model.parts for p in re.findall(r"w\d+", part)]
        assert sorted(paragraphs, key=lambda p: int(p[1:])) == [
            f"w{i}" for i in range(1000)
        ]
        assert 4 <= len(model.parts) <= 5
        assert all(token_count(p) <= part_notes.PART_TOKENS for p in model.parts)
        headings = re.findall(r"### Notes on part (\d) of (\d)", short.text)
        assert [int(n) for n, _ in headings] == list(range(1, len(headings) + 1))
        noted = [int(n) for n in re.findall(r"noted w(\d+)", short.text)]
        assert noted == sorted(noted) and len(noted) == len(model.parts)
        assert model.most_at_once > 1

    @pytest.mark.asyncio
    async def test_short_documents_stay_whole(self, use):
        model = use(FakeModel())
        documents = [
            Document("Short", _text(10_000, "s")),
            Document("Long", _text(90_000, "l")),
        ]
        short, long = await part_notes.shorten_documents(documents, 40_000, None)
        assert short == documents[0]
        assert "noted l0" in long.text
        assert all('"Long"' in system for system in model.systems)

    @pytest.mark.asyncio
    async def test_notes_that_are_still_too_long_are_shortened_again(self, use):
        model = use(FakeModel(note=_text(2_500, "n")))
        [short] = await part_notes.shorten_documents(
            [Document("Book", _text(300_000))], 12_000, None
        )
        assert token_count(short.text) <= 12_000
        assert sum("Notes on part" in part for part in model.parts) == 1

    @pytest.mark.asyncio
    async def test_gives_up_when_notes_do_not_get_shorter(self, use):
        use(FakeModel(note=_text(30_000, "n")))
        with pytest.raises(InvalidInputError, match="Select fewer sources"):
            await part_notes.shorten_documents(
                [Document("Book", _text(60_000))], 20_000, None
            )

    @pytest.mark.asyncio
    async def test_refuses_an_endless_number_of_parts(self, use):
        model = use(FakeModel(num_ctx=4096))
        with pytest.raises(InvalidInputError, match="larger context window"):
            await part_notes.shorten_documents(
                [Document("Book", _text(400_000))], 2_000, None
            )
        assert model.parts == []

    @pytest.mark.asyncio
    async def test_parts_fit_a_small_window_one_at_a_time(self, use):
        model = use(FakeModel(num_ctx=8192))
        await part_notes.shorten_documents(
            [Document("Book", _text(30_000))], 5_000, None
        )
        assert model.most_at_once == 1
        for system, part in zip(model.systems, model.parts):
            assert token_count(system + part) <= 8192 * 3 // 4

    @pytest.mark.asyncio
    async def test_parts_leave_room_for_long_instructions(self, use):
        model = use(FakeModel(num_ctx=8192))
        text = _text(30_000)
        await part_notes.shorten_documents([Document("Book", text)], 5_000, None)
        assert len(model.parts) == 6
        await part_notes.shorten_documents(
            [Document("Book", text)], 5_000, None, _text(2_000, "rule")
        )
        for system, part in zip(model.systems, model.parts):
            assert token_count(system + part) <= 8192 * 3 // 4

    @pytest.mark.asyncio
    async def test_notes_get_the_room_that_other_sources_leave(self, use):
        model = use(FakeModel(num_ctx=8192))
        documents = [
            Document("Short", _text(1_500, "s")),
            Document("Long", _text(30_000, "l")),
        ]
        await part_notes.shorten_documents(documents, 7_000, None)
        found = re.search(r"At most (\d+) words", model.systems[0])
        assert found
        note_tokens = int(found[1]) / part_notes._WORDS_PER_TOKEN
        assert 5_000 < note_tokens * len(model.parts) < 5_700

    @pytest.mark.asyncio
    async def test_the_highest_number_of_parts_is_still_read(self, use):
        model = use(FakeModel())
        text = _text(100_000)
        count = len(part_notes._split(text, part_notes.PART_TOKENS))
        with patch.object(part_notes, "MAX_PARTS", count):
            await part_notes.shorten_documents([Document("Book", text)], 50_000, None)
        assert len(model.parts) == count

    @pytest.mark.asyncio
    async def test_the_purpose_and_length_reach_the_model(self, use):
        model = use(FakeModel())
        await part_notes.shorten_documents(
            [Document("Book", _text(60_000))], 50_000, "model:x", "List {{ dates }}."
        )
        assert "List {{ dates }}." in model.systems[0]  # data, not a template
        assert "At most 2100 words" in model.systems[0]
        ids = {call.args[1] for call in model.provision.await_args_list}
        assert ids == {"model:x"}

    @pytest.mark.asyncio
    async def test_many_medium_sources_get_shorter(self, use):
        """Each is one part, so its notes are measured by its own length."""
        model = use(FakeModel())
        documents = [Document(f"D{i}", _text(3_000, f"d{i}x")) for i in range(10)]
        short = await part_notes.shorten_documents(documents, 25_000, None)
        assert sum(token_count(d.text) for d in short) <= 25_000
        assert all("At most 520 words" in system for system in model.systems)

    @pytest.mark.asyncio
    async def test_stops_when_notes_are_no_shorter(self, use):
        model = use(FakeModel(note=_text(4_000, "n")))
        documents = [Document(f"D{i}", _text(3_000, f"d{i}x")) for i in range(5)]
        with pytest.raises(InvalidInputError, match="Select fewer sources"):
            await part_notes.shorten_documents(documents, 10_000, None)
        assert len(model.parts) == 5

    @pytest.mark.asyncio
    async def test_cut_off_notes_are_an_error_and_not_kept(self, db, use):
        model = use(FakeModel())
        cut_off = AIMessage(
            content="half a", response_metadata={"done_reason": "length"}
        )
        with (
            patch.object(model, "ainvoke", AsyncMock(return_value=cut_off)),
            pytest.raises(IncompleteGenerationError, match="generation limit"),
        ):
            await part_notes.shorten_documents(
                [Document("Book", _text(60_000), SOURCE)], 50_000, None
            )
        assert await _kept(db) == 0

    @pytest.mark.asyncio
    async def test_a_failure_stops_the_other_parts(self, use):
        model = use(FakeModel())
        model.fail_on = "w0"
        with pytest.raises(RateLimitError):
            await part_notes.shorten_documents(
                [Document("Book", _text(200_000))], 50_000, None
            )
        started = len(model.systems)
        await asyncio.sleep(0.05)
        assert len(model.systems) == started < 7

    @pytest.mark.asyncio
    async def test_a_part_whose_notes_run_over_is_halved(self, db, use):
        """A small model copied its part and stopped halfway through it."""
        model = use(FakeModel())
        read = model.ainvoke

        async def runs_over_on_long_parts(messages: list) -> AIMessage:
            reply = await read(messages)
            if token_count(str(messages[1].content)) > 16_000:
                reply.response_metadata = {"finish_reason": "length"}
            return reply

        text = _text(60_000)
        with patch.object(model, "ainvoke", runs_over_on_long_parts):
            [short] = await part_notes.shorten_documents(
                [Document("Book", text, SOURCE)], 50_000, None
            )
        parts = part_notes._split(text, part_notes.PART_TOKENS)
        read_whole = [p for p in model.parts if token_count(p) <= 16_000]
        read_whole.sort(key=text.index)
        assert "\n\n".join(read_whole) == text
        noted = re.findall(r"noted (w\d+)", short.text)
        assert noted == [p.split(" ", 1)[0] for p in read_whole]
        assert await _kept(db) == len(parts) < len(read_whole)
        assert any("At most 1050 words" in system for system in model.systems)

    @pytest.mark.asyncio
    async def test_empty_notes_are_an_error(self, use):
        model = use(FakeModel())
        with (
            patch.object(
                model,
                "ainvoke",
                AsyncMock(return_value=AIMessage(content="<think>x</think>")),
            ),
            pytest.raises(IncompleteGenerationError, match="no notes on part"),
        ):
            await part_notes.shorten_documents(
                [Document("Book", _text(60_000))], 50_000, None
            )


class TestRoom:
    """The shortened prompt has to fit the model that it will be sent to."""

    @staticmethod
    def _by_length(use, short: FakeModel, long: FakeModel) -> None:
        async def provision(content, model_id, kind, **_):
            return long if token_count(content) > 105_000 else short

        use(short).provision.side_effect = provision  # type: ignore[attr-defined]

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "short, long, room",
        [
            (None, 8_192, 105_000),
            (None, 128_000, 105_000),
            (8_192, None, 6_144),
            (None, 200_000, 150_000),
            (200_000, None, 170_000),
        ],
    )
    async def test_long_and_short_prompts_go_to_different_models(
        self, use, short, long, room
    ):
        self._by_length(use, FakeModel(num_ctx=short), FakeModel(num_ctx=long))
        found = await part_notes.room_for_documents(_text(180_000), 500, None)
        assert found == room - 500 - 100

    @pytest.mark.asyncio
    async def test_after_a_refusal_the_shorter_prompt_fits_its_model(self, use):
        self._by_length(use, FakeModel(num_ctx=8_192), FakeModel())
        assert await part_notes.room_after_refusal(500_000, 500, None) == 5_544
        use(FakeModel())
        assert await part_notes.room_after_refusal(500_000, 500, None) == 60_000
        assert await part_notes.room_after_refusal(1_900, 500, None) is None

    def test_a_fallback_model_must_hold_the_whole_prompt(self):
        def runnable(num_ctx: Optional[int]) -> Any:
            chat = FakeListChatModel(responses=[""])
            object.__setattr__(chat, "num_ctx", num_ctx)
            return chat

        main = runnable(None)
        both = main.with_fallbacks([runnable(8_192)])
        assert part_notes.without_small_fallbacks(both, 6_144) is both
        assert part_notes.without_small_fallbacks(both, 30_000) is main
        assert part_notes.without_small_fallbacks(main, 30_000) is main


class TestKeptNotes:
    async def _read(self, text: str, model_id: str = "model:x", purpose=None):
        await part_notes.shorten_documents(
            [Document("Book", text, SOURCE)], 50_000, model_id, purpose
        )

    @pytest.mark.asyncio
    async def test_a_source_is_read_once_per_task_and_model(self, db, use):
        model = use(FakeModel())
        text = _text(100_000)
        await self._read(text)
        count = len(model.parts)
        assert await _kept(db) == count
        await self._read(text)
        assert len(model.parts) == count
        await self._read(text, purpose="List the dates.")
        assert len(model.parts) == 2 * count
        await self._read(text, model_id="model:y")
        assert len(model.parts) == 3 * count

    @pytest.mark.asyncio
    async def test_another_default_model_reads_again(self, db, settings, use):
        """Without a Transformation Model, the default chat model does the work."""
        model = use(FakeModel())
        settings.default_transformation_model = None
        document = Document("Book", _text(60_000), SOURCE)
        for chat_model, reads in (("model:c", 1), ("model:c", 1), ("model:d", 2)):
            settings.default_chat_model = chat_model
            await part_notes.shorten_documents([document], 50_000, None)
            count = len(part_notes._split(document.text, part_notes.PART_TOKENS))
            assert len(model.parts) == reads * count

    @pytest.mark.asyncio
    async def test_a_failure_keeps_what_was_read(self, db, use):
        model = use(FakeModel())
        text = _text(200_000)
        model.fail_on = part_notes._split(text, part_notes.PART_TOKENS)[4].split()[0]
        # One at a time, so that nothing else is half done when part 5 fails.
        with (
            patch.object(part_notes, "_PARALLEL", 1),
            pytest.raises(RateLimitError),
        ):
            await self._read(text)
        assert len(model.parts) == 5
        assert await _kept(db) == 4
        model.fail_on = None
        model.parts.clear()
        await self._read(text)
        total = len(part_notes._split(text, part_notes.PART_TOKENS))
        assert len(model.parts) == total - 4

    @pytest.mark.asyncio
    async def test_notes_on_an_older_text_go(self, db, use):
        use(FakeModel())
        await self._read(_text(60_000, "old"))
        await self._read(_text(60_000, "new"))
        rows = await db.query("SELECT notes FROM source_part_notes")
        assert rows and all("noted new" in row["notes"] for row in rows)

    @pytest.mark.asyncio
    async def test_notes_go_with_their_source(self, db, use):
        use(FakeModel())
        await self._read(_text(60_000))
        assert await _kept(db) > 0
        await db.query("DELETE source:book")
        assert await _kept(db) == 0
        # Deleted while its parts were being read: nothing is left behind.
        await self._read(_text(60_000))
        assert await _kept(db) == 0

    @pytest.mark.asyncio
    async def test_a_database_problem_does_not_stop_the_work(self, use):
        model = use(FakeModel())
        with patch.object(
            part_notes, "repo_query", AsyncMock(side_effect=RuntimeError("down"))
        ):
            await self._read(_text(60_000))
        assert model.parts

    @pytest.mark.asyncio
    async def test_migration_34_rolls_back(self, db):
        await db.query(AsyncMigrationManager().down_migrations[33].sql)
        info = await db.query("INFO FOR DB")
        assert "source_part_notes" not in info["tables"]
        await db.query("DELETE source:book")  # the event is gone too


def _book(text: str) -> SourceText:
    return SourceText(id=SOURCE, title="Book", text=text, is_stored=True)


class TestStudyOutputs:
    @pytest.mark.asyncio
    async def test_text_that_fits_is_sent_whole(self, use):
        model = use(FakeModel(reply=BRIEFING))
        await generate.generate_study_output("briefing", [_book(_text(100_000))])
        [sent] = model.answers
        assert model.parts == []
        assert "w999 " in sent and NOTES_NOTICE not in sent

    @pytest.mark.asyncio
    async def test_a_book_is_read_in_parts(self, db, use):
        model = use(FakeModel(reply=BRIEFING))
        article = SourceText(id="source:a", title="Article", text=_text(5_000, "a"))
        result = await generate.generate_study_output(
            "briefing", [_book(_text(300_000)), article]
        )
        [sent] = model.answers
        assert len(model.parts) >= 10
        assert f"## [{SOURCE}] Book\n\n{NOTES_NOTICE}" in sent
        assert sent.count(NOTES_NOTICE) == 1 and "a49 " in sent
        assert result.source_ids == [SOURCE, "source:a"]
        assert await _kept(db) == len(model.parts)
        assert "<instructions>" not in model.systems[0]

    @pytest.mark.asyncio
    async def test_a_large_context_model_gets_everything(self, settings, use):
        settings.large_context_model = "model:large"
        model = use(FakeModel(reply=BRIEFING))
        await generate.generate_study_output("briefing", [_book(_text(200_000))])
        assert model.parts == [] and "w1999 " in model.answers[0]

    @pytest.mark.asyncio
    async def test_a_refused_prompt_is_retried_with_notes(self, db, use):
        model = use(FakeModel(reply=BRIEFING, reads=50_000))
        await generate.generate_study_output("briefing", [_book(_text(100_000))])
        [sent] = model.answers
        assert NOTES_NOTICE in sent

    @pytest.mark.asyncio
    async def test_a_refusal_that_notes_cannot_help_is_reported(self, use):
        use(FakeModel(reads=10))
        with pytest.raises(ContextLengthExceededError):
            await generate.generate_study_output("briefing", [_book("short text")])

    @pytest.mark.asyncio
    async def test_ollama_gets_what_its_window_holds(self, db, use):
        model = use(FakeModel(reply=BRIEFING, num_ctx=8192))
        await generate.generate_study_output("briefing", [_book(_text(30_000))])
        [sent] = model.answers
        assert NOTES_NOTICE in sent
        assert token_count(sent) <= 8192 * 3 // 4

    @pytest.mark.asyncio
    async def test_quotes_are_checked_against_the_source(self, db, use):
        """The model only saw notes; the quote must be in the source's own text."""
        text = f"{_text(200_000)}\n\nThe moon is made of old rock, as we know."
        reply = f'Rock [{SOURCE} "The moon is made of old rock"].'
        use(FakeModel(reply=reply))
        with patch.object(
            generate, "quoted_citations_enabled", AsyncMock(return_value=True)
        ):
            result = await generate.generate_transformation_note(
                "T", "Say something.", [_book(text)]
            )
        checked, _ = await generate.verify_quotes(
            "transformation", reply, None, [_book(text)]
        )
        unchecked, _ = await generate.verify_quotes(
            "transformation", reply, None, [_book("other text")]
        )
        assert result.content == checked != unchecked

    @pytest.mark.asyncio
    async def test_own_transformations_say_what_the_notes_are_for(self, db, use):
        model = use(FakeModel(reply="1951"))
        await generate.generate_transformation_note(
            "Dates", "List every date.", [_book(_text(200_000))]
        )
        assert all("List every date." in system for system in model.systems)


class TestTransformation:
    async def _run(self, source: Optional[Source], **state: Any) -> dict:
        with patch.object(Source, "add_insight", AsyncMock()):
            return await transformation.run_transformation(
                {
                    "source": source,
                    "transformation": SimpleNamespace(
                        prompt="List every date.",
                        title="Dates",
                        output_kind=None,
                        model_id=None,
                    ),
                    **state,
                },
                cast(RunnableConfig, {"configurable": {}}),
            )

    @pytest.mark.asyncio
    async def test_a_book_is_read_in_parts(self, db, use):
        model = use(FakeModel(reply="1951"))
        source = Source(id=SOURCE, title="Book", full_text=_text(200_000))
        assert (await self._run(source))["output"] == "1951"
        assert model.answers[0].startswith(NOTES_NOTICE)
        assert "List every date." in model.systems[0]
        assert await _kept(db) == len(model.parts) >= 7

    @pytest.mark.asyncio
    async def test_the_model_is_chosen_for_the_text_as_sent(self, use):
        """Not for str(payload), which counts escaped line breaks and backslashes."""
        model = use(FakeModel(reply="1951"))
        text = "\\alpha\n" * 20_000
        await self._run(None, input_text=text)
        contents = {call.args[0] for call in model.provision.await_args_list}
        assert len(contents) == 1 and contents.pop().endswith(text)

    @pytest.mark.asyncio
    async def test_a_source_being_added_keeps_its_notes(self, db, use):
        """transform_content saves the insight itself, so the graph must not."""
        from open_notebook.graphs.source import transform_content

        model = use(FakeModel(reply="1951"))
        source = Source(id=SOURCE, title="Book", full_text=_text(200_000))
        task = SimpleNamespace(
            name="dates",
            prompt="List every date.",
            title="Dates",
            output_kind=None,
            model_id=None,
        )
        with patch.object(Source, "add_insight", AsyncMock()) as add_insight:
            await transform_content(
                cast(Any, {"source": source, "transformation": task})
            )
        add_insight.assert_awaited_once_with("Dates", "1951")
        assert '"Book"' in model.systems[0]
        assert await _kept(db) == len(model.parts) >= 7

    def test_a_text_that_is_too_long_is_not_retried(self):
        from surreal_commands import registry

        from commands.source_commands import process_source_command  # noqa: F401

        command = registry.get_command_by_id("open_notebook.process_source")
        assert InvalidInputError in command.retry_config.stop_on

    @pytest.mark.asyncio
    async def test_pasted_text_is_read_in_parts_but_not_kept(self, db, use):
        model = use(FakeModel(reply="1951"))
        await self._run(None, input_text=_text(200_000))
        assert model.answers[0].startswith(NOTES_NOTICE)
        assert await _kept(db) == 0

    @pytest.mark.asyncio
    async def test_a_refused_prompt_is_retried_with_notes(self, use):
        model = use(FakeModel(reply="1951", reads=50_000))
        await self._run(None, input_text=_text(100_000))
        assert model.answers[0].startswith(NOTES_NOTICE)


class TestPodcastContent:
    @pytest.mark.asyncio
    async def test_content_that_fits_is_untouched(self, use):
        use(FakeModel())
        text = _text(100_000)
        assert (
            await podcast_commands.fit_podcast_content(text, ["m:a", "m:b"], 3_000)
            == text
        )

    @pytest.mark.asyncio
    async def test_the_large_context_setting_does_not_count(self, settings, use):
        """podcast-creator always uses the profile's own models."""
        settings.large_context_model = "model:large"
        use(FakeModel())
        short = await podcast_commands.fit_podcast_content(
            _text(200_000), ["m:a", "m:b"], 3_000
        )
        assert short.startswith(NOTES_NOTICE) and "noted w0" in short

    @pytest.mark.asyncio
    async def test_the_smaller_window_counts(self, use):
        outline, transcript = FakeModel(), FakeModel(num_ctx=16_384)
        use(outline).provision.side_effect = lambda _, model_id, *a, **k: (  # type: ignore[attr-defined]
            outline if model_id == "m:a" else transcript
        )
        text = _text(20_000)
        short = await podcast_commands.fit_podcast_content(text, ["m:a", "m:b"], 3_000)
        assert token_count(short) <= 16_384 * 3 // 4 - 3_000
        assert outline.parts and not transcript.parts

    @pytest.mark.asyncio
    async def test_a_long_episode_leaves_a_small_window_some_content(self, use):
        use(FakeModel(num_ctx=8_192))
        text = _text(1_500)
        assert await podcast_commands.fit_podcast_content(text, ["m:a"], 9_000) == text

    @pytest.mark.asyncio
    async def test_refused_content_is_tried_again_as_notes(self, use, tmp_path):
        use(FakeModel())
        create = AsyncMock(side_effect=[RuntimeError("prompt is too long"), "done"])
        text = _text(150_000)
        result = await podcast_commands.create_or_use_notes(
            create, text, "m:a", 3_000, tmp_path
        )
        assert result == "done"
        first, second = [call.args[0] for call in create.await_args_list]
        assert first == text and second.startswith(NOTES_NOTICE)

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "error, has_clips",
        [
            (RuntimeError("no such voice"), False),
            # An unreadable reply about AI models, not a refusal.
            (ValueError("Invalid json output: the context window is"), False),
            # The voice model refused a line, after other lines were spoken.
            (RuntimeError("prompt is too long"), True),
        ],
    )
    async def test_other_errors_are_not_tried_again(
        self, use, tmp_path, error, has_clips
    ):
        use(FakeModel())
        if has_clips:
            (tmp_path / "clips").mkdir()
        create = AsyncMock(side_effect=error)
        with pytest.raises(type(error), match=str(error)):
            await podcast_commands.create_or_use_notes(
                create, _text(5_000), "m:a", 3_000, tmp_path
            )
        create.assert_awaited_once()
