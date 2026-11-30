"""Study outputs: parsing, validation, retry, rendering, migration seed and API."""

import json
import re
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from langchain_core.messages import AIMessage

from open_notebook.exceptions import IncompleteGenerationError, InvalidInputError
from open_notebook.study import generate as gen
from open_notebook.study.defaults import DEFAULT_INSTRUCTIONS, TITLES
from open_notebook.study.outputs import (
    KINDS,
    StudyOutputFormatError,
    check_markdown,
    extract_json,
    parse_flashcards,
    parse_output,
    parse_quiz,
    render_quiz,
)

CARDS = [
    {"front": f"Question {i}?", "back": f"Answer {i}", "source": "source:abc"}
    for i in range(12)
]
QUESTIONS = [
    {
        "question": f"Q{i}?",
        "options": ["one", "two", "three", "four"],
        "answer": i % 4,
        "explanation": "because",
        "source": "[source:abc]",
    }
    for i in range(10)
]

# ---------------------------------------------------------------------------
# JSON extraction
# ---------------------------------------------------------------------------


def test_extract_json_tolerates_fences_chatter_and_trailing_commas():
    assert extract_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert extract_json('Here you go:\n{"a": [1, 2,],}\nHope it helps') == {"a": [1, 2]}
    assert extract_json("[1, 2]") == [1, 2]


def test_extract_json_rejects_non_json():
    with pytest.raises(StudyOutputFormatError, match="not valid JSON"):
        extract_json("I cannot do that.")


# ---------------------------------------------------------------------------
# Flashcards and quiz
# ---------------------------------------------------------------------------


def test_flashcards_are_deduplicated_and_sources_cleaned():
    cards = CARDS + [{"front": "  question 0? ", "back": "dup"}]
    data = parse_flashcards(json.dumps({"cards": cards}))
    assert len(data["cards"]) == 12
    assert data["cards"][0]["source"] == "source:abc"
    assert data["cards"][0]["extra"] == ""


def test_flashcards_bare_list_is_accepted():
    assert len(parse_flashcards(json.dumps(CARDS))["cards"]) == 12


def test_too_few_flashcards_is_a_format_error():
    with pytest.raises(StudyOutputFormatError, match="distinct cards"):
        parse_flashcards(json.dumps({"cards": CARDS[:3]}))


def test_flashcard_missing_back_names_the_field():
    with pytest.raises(StudyOutputFormatError, match="cards.0.back"):
        parse_flashcards(json.dumps({"cards": [{"front": "x"}] * 6}))


def test_quiz_accepts_letters_and_strips_option_prefixes():
    questions = [
        dict(q, answer="C", options=["A) one", "B) two", "C) three", "D) four"])
        for q in QUESTIONS
    ]
    data = parse_quiz(json.dumps({"questions": questions}))
    assert data["questions"][0]["answer"] == 2
    assert data["questions"][0]["options"] == ["one", "two", "three", "four"]
    assert data["questions"][0]["source"] == "source:abc"


@pytest.mark.parametrize(
    "change, message",
    [
        ({"options": ["a", "b", "c"]}, "exactly 4"),
        ({"options": ["a", "a", "b", "c"]}, "different"),
        ({"answer": 4}, "0-based index"),
    ],
)
def test_quiz_rejects_bad_questions(change, message):
    questions = [dict(QUESTIONS[0], **change)] + QUESTIONS[1:]
    with pytest.raises(StudyOutputFormatError, match=message):
        parse_quiz(json.dumps({"questions": questions}))


def test_render_quiz_shows_answer_letter_and_citation():
    text = render_quiz({"questions": parse_quiz(json.dumps(QUESTIONS))["questions"]})
    assert "### 1. Q0?" in text
    assert "**Answer: A.** because [source:abc]" in text


# ---------------------------------------------------------------------------
# Markdown kinds
# ---------------------------------------------------------------------------

GUIDE = (
    "Here is your study guide:\n## Key terms\n- **Limit**: ...\n"
    "## Short-answer questions\n1. Why? Because.\n"
    "## Essay questions\n1. Discuss.\n" + "More text. " * 30
)


def test_study_guide_drops_a_one_line_preamble():
    text = check_markdown(KINDS["study_guide"], GUIDE)
    assert text.startswith("## Key terms")


def test_study_guide_needs_its_sections():
    with pytest.raises(StudyOutputFormatError, match="Essay"):
        check_markdown(KINDS["study_guide"], GUIDE.replace("## Essay questions", ""))


def test_faq_needs_enough_questions():
    faq = "\n".join(f"### Question {i}?\nAnswer {i}. " * 3 for i in range(5))
    with pytest.raises(StudyOutputFormatError, match="questions"):
        check_markdown(KINDS["faq"], faq)


def test_parse_output_returns_data_only_for_structured_kinds():
    content, data = parse_output("flashcards", json.dumps({"cards": CARDS}))
    assert data and "### 1. Question 0?" in content
    content, data = parse_output("study_guide", GUIDE)
    assert data is None


# ---------------------------------------------------------------------------
# Migration seed matches the defaults
# ---------------------------------------------------------------------------


def test_migration_seeds_the_default_instructions():
    migration = (
        Path(__file__).parent.parent / "open_notebook/database/migrations/29.surrealql"
    ).read_text()
    for kind, prompt in DEFAULT_INSTRUCTIONS.items():
        assert f"output_kind: {json.dumps(kind)}" in migration
        assert f"prompt: {json.dumps(prompt)}" in migration, kind
        assert f"name: {json.dumps(TITLES[kind][0])}" in migration
    assert len(re.findall(r"apply_default: false", migration)) == len(
        DEFAULT_INSTRUCTIONS
    )
    assert "apply_default: true" not in migration


# ---------------------------------------------------------------------------
# Generation with a fake model
# ---------------------------------------------------------------------------


class FakeModel:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    async def ainvoke(self, messages):
        self.calls.append(messages)
        return AIMessage(content=self.replies.pop(0))


SOURCES = [gen.SourceText(id="source:abc", title="Lecture 4", text="Sequences...")]


def _patched(model, instructions=("Write cards.", None)):
    return (
        patch.object(gen, "instructions_for", AsyncMock(return_value=instructions)),
        patch.object(gen, "provision_langchain_model", AsyncMock(return_value=model)),
    )


@pytest.mark.asyncio
async def test_generation_succeeds_first_time():
    model = FakeModel([json.dumps({"cards": CARDS})])
    p1, p2 = _patched(model)
    with p1, p2:
        result = await gen.generate_study_output("flashcards", SOURCES)
    assert result.attempts == 1
    assert result.title == "Flashcards: Lecture 4"
    assert result.source_ids == ["source:abc"]
    system = model.calls[0][0].content
    assert "Write cards." in system and '"cards"' in system
    assert "[source:abc] Lecture 4" in model.calls[0][1].content


@pytest.mark.asyncio
async def test_malformed_output_is_retried_once_with_the_reason():
    model = FakeModel(["not json at all", json.dumps({"cards": CARDS})])
    p1, p2 = _patched(model)
    with p1, p2:
        result = await gen.generate_study_output("flashcards", SOURCES)
    assert result.attempts == 2
    retry_prompt = model.calls[1][-1].content
    assert "did not follow the required format" in retry_prompt
    assert "not valid JSON" in retry_prompt


@pytest.mark.asyncio
async def test_second_failure_is_a_clear_error():
    model = FakeModel(["nope", "still nope"])
    p1, p2 = _patched(model)
    with p1, p2, pytest.raises(IncompleteGenerationError, match="even after a retry"):
        await gen.generate_study_output("quiz", SOURCES)


@pytest.mark.asyncio
async def test_sources_without_text_are_rejected():
    with pytest.raises(InvalidInputError, match="no text"):
        await gen.generate_study_output(
            "faq", [gen.SourceText(id="source:x", title="x", text="  ")]
        )


@pytest.mark.asyncio
async def test_too_much_text_is_rejected_before_calling_the_model():
    provision = AsyncMock()
    with (
        patch.object(gen, "instructions_for", AsyncMock(return_value=("x", None))),
        patch.object(gen, "provision_langchain_model", provision),
        patch.object(gen, "token_count", return_value=gen.MAX_INPUT_TOKENS + 1),
        pytest.raises(InvalidInputError, match="Select fewer sources"),
    ):
        await gen.generate_study_output("faq", SOURCES)
    provision.assert_not_called()


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------


@pytest.fixture
def client():
    from fastapi.testclient import TestClient

    from api.main import app

    return TestClient(app)


def test_kinds_endpoint_lists_every_kind(client):
    with patch(
        "api.routers.study.repo_query",
        AsyncMock(return_value=[{"id": "transformation:q", "output_kind": "quiz"}]),
    ):
        response = client.get("/api/study-outputs/kinds")
    assert response.status_code == 200
    kinds = {k["kind"]: k for k in response.json()}
    assert set(kinds) == set(KINDS)
    assert kinds["quiz"]["transformation_id"] == "transformation:q"
    assert kinds["quiz"]["structured"] is True


def _notebook(source_ids):
    notebook = MagicMock()
    notebook.get_sources = AsyncMock(
        return_value=[MagicMock(id=sid) for sid in source_ids]
    )
    return notebook


def test_sources_outside_the_notebook_are_refused(client):
    with patch(
        "api.routers.study.Notebook.get",
        AsyncMock(return_value=_notebook(["source:a"])),
    ):
        response = client.post(
            "/api/notebooks/notebook:n/study-outputs",
            json={"kind": "faq", "source_ids": ["source:b"]},
        )
    assert response.status_code == 400
    assert "source:b" in response.json()["detail"]


def test_generated_output_is_saved_as_a_note_in_the_notebook(client):
    source = MagicMock(id="source:a", title="Lecture", full_text="text")
    result = gen.StudyResult(
        kind="quiz",
        title="Quiz: Lecture",
        content="### 1. Q?",
        data={"questions": []},
        source_ids=["source:a"],
    )
    saved = {}

    async def fake_save(self):
        saved["note"] = self
        self.id = "note:new"
        return None

    with (
        patch(
            "api.routers.study.Notebook.get",
            AsyncMock(return_value=_notebook(["source:a"])),
        ),
        patch("api.routers.study.Source.get", AsyncMock(return_value=source)),
        patch(
            "api.routers.study.generate_study_output", AsyncMock(return_value=result)
        ),
        patch("api.routers.study.Note.save", fake_save),
        patch("api.routers.study.Note.add_to_notebook", AsyncMock()) as add,
    ):
        response = client.post(
            "/api/notebooks/notebook:n/study-outputs",
            json={"kind": "quiz", "source_ids": ["source:a"]},
        )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["kind"] == "quiz"
    assert body["study_data"] == {"questions": []}
    assert body["source_ids"] == ["source:a"]
    assert saved["note"].note_type == "ai"
    add.assert_awaited_once_with("notebook:n")
