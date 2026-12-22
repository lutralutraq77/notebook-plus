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
    DECK_FRONTMATTER,
    KINDS,
    StudyOutputFormatError,
    check_markdown,
    check_mindmap,
    check_slides,
    clean_mistake_key,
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


MIX_UP = {"key": "confusion:meiosis/mitosis", "label": "You mix up the two"}


def _first_question(**change):
    questions = [dict(QUESTIONS[0], **change)] + QUESTIONS[1:]
    return parse_quiz(json.dumps({"questions": questions}))["questions"][0]


def test_quiz_keeps_concepts_and_mistakes():
    question = _first_question(
        concepts=["Meiosis", "Mitosis"], mistakes=[None, MIX_UP, None, None]
    )
    assert question["concepts"] == ["Meiosis", "Mitosis"]
    assert question["mistakes"] == [None, MIX_UP, None, None]


@pytest.mark.parametrize(
    "value, expected",
    [
        (None, []),
        (7, []),
        ({"a": 1}, []),
        ("Meiosis", ["Meiosis"]),
        (["", None, 3, " Cell  division "], ["Cell division"]),
        (["A", "a", "B", "C", "D"], ["A", "B", "C"]),
    ],
)
def test_bad_concepts_are_dropped_and_the_question_kept(value, expected):
    assert _first_question(concepts=value)["concepts"] == expected


@pytest.mark.parametrize(
    "value, expected",
    [
        (None, []),
        ("none", []),
        ({"key": "gap:x", "label": "x"}, []),
        # Not one per option: no telling which option each belongs to.
        ([None, MIX_UP], []),
        # The right option (index 0) shows no mistake.
        ([MIX_UP, None, None, None], []),
        ([MIX_UP, MIX_UP, "x", {"key": "gap:x"}], [None, MIX_UP, None, None]),
        (
            [None, {"key": "typo:x", "label": "x"}, {"key": 1, "label": 2}, MIX_UP],
            [None, None, None, MIX_UP],
        ),
    ],
)
def test_bad_mistakes_are_dropped_and_the_question_kept(value, expected):
    assert _first_question(mistakes=value)["mistakes"] == expected


@pytest.mark.parametrize(
    "key, expected",
    [
        ("confusion:mitosis/meiosis", "confusion:meiosis/mitosis"),
        ("Confusion: Mitosis / Meiosis", "confusion:meiosis/mitosis"),
        ("gap:Krebs' cycle", "gap:krebs-cycle"),
        ("slip:unit_of  force", "slip:unit-of-force"),
        ("partial:Fläche", "partial:fläche"),
        ("misread", "misread"),
        ("misread:question", "misread"),
        ("confusion:mitosis", None),
        ("confusion:mitosis/Mitosis", None),
        ("confusion:a/b/c", None),
        ("gap:", None),
        ("gap", None),
        ("other:x", None),
        (None, None),
    ],
)
def test_mistake_keys_have_one_canonical_form(key, expected):
    assert clean_mistake_key(key) == expected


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
    migrations = Path(__file__).parent.parent / "open_notebook/database/migrations"
    migration = (migrations / "29.surrealql").read_text() + (
        migrations / "30.surrealql"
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
async def test_broken_concepts_and_mistakes_do_not_use_the_retry():
    questions = [dict(q, concepts=5, mistakes=["?", 1]) for q in QUESTIONS]
    model = FakeModel([json.dumps({"questions": questions})])
    p1, p2 = _patched(model)
    with p1, p2:
        result = await gen.generate_study_output("quiz", SOURCES)
    assert result.attempts == 1
    assert result.data and len(result.data["questions"]) == 10


@pytest.mark.asyncio
async def test_quiz_prompt_offers_earlier_mistakes_for_reuse():
    for known, offered in (([MIX_UP], True), ([], False)):
        model = FakeModel([json.dumps(QUESTIONS)])
        p1, p2 = _patched(model)
        with p1, p2:
            await gen.generate_study_output("quiz", SOURCES, mistakes_to_reuse=known)
        system = model.calls[0][0].content
        assert '"mistakes": [null, {"key": "confusion:a/b"' in system
        assert ("Earlier quizzes already use" in system) is offered
        assert ('"confusion:meiosis/mitosis": You mix up the two' in system) is offered


@pytest.mark.asyncio
async def test_known_mistakes_are_counted_and_deduplicated():
    gap = {"key": "gap:spindle", "label": "You don't know the spindle"}
    swapped = {"key": "confusion:mitosis/meiosis", "label": "Other words"}
    # One entry per quiz note; older quizzes have no mistakes.
    rows = [[[None, gap, None, MIX_UP], []], [[None, swapped, "x", None], None], None]
    with patch.object(gen, "repo_query", AsyncMock(return_value=rows)):
        assert await gen.known_mistakes("notebook:n") == [MIX_UP, gap]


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
        patch("api.routers.study.known_mistakes", AsyncMock(return_value=[])),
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


# ---------------------------------------------------------------------------
# Mind maps and slides
# ---------------------------------------------------------------------------

MINDMAP = """Here is the outline:
# Sequences
## Definition
- $a: \\mathbb{N} \\to \\mathbb{R}$ [source:abc]
## Convergence
- epsilon-N
  - N depends on epsilon
## Theorems
- Monotone convergence
"""


def test_mindmap_drops_preamble_and_citations():
    text = check_mindmap(MINDMAP)
    assert text.startswith("# Sequences")
    assert "[source:abc]" not in text


@pytest.mark.parametrize(
    "outline, message",
    [
        ("## A\n- x\n## B\n- y\n## C\n- z", "topic"),
        ("# A\n# B\n## C\n- x\n## D\n## E", "exactly one"),
        ("# A\n## B\n- x", "main ideas"),
        ("# A\n## B\n## C\n## D", "bullets"),
    ],
)
def test_mindmap_structure_is_checked(outline, message):
    with pytest.raises(StudyOutputFormatError, match=message):
        check_mindmap(outline)


def _deck(slides, notes=True, bullets=3):
    parts = []
    for i in range(slides):
        body = f"## Slide {i}\n" + "\n".join(f"- point {j}" for j in range(bullets))
        if notes:
            body += f"\n\n<!-- Notes {i} [source:abc] -->"
        parts.append(body)
    return "\n\n---\n\n".join(parts)


def test_slides_get_our_frontmatter_and_a_title_slide():
    deck = check_slides("---\nmarp: true\ntheme: gaia\n---\n\n" + _deck(8))
    assert deck.startswith(DECK_FRONTMATTER)
    assert "theme: gaia" not in deck
    assert deck.count("\n---\n") == 1 + 7  # frontmatter close + separators
    assert "<!-- _class: lead -->" in deck
    # Citations stay in the speaker notes.
    assert "<!-- Notes 0 [source:abc] -->" in deck


def test_slide_citations_on_the_slide_are_removed():
    deck = check_slides(_deck(6).replace("- point 0", "- point 0 [source:abc]"))
    visible = re.sub(r"<!--.*?-->", "", deck, flags=re.DOTALL)
    assert "[source:" not in visible


@pytest.mark.parametrize(
    "deck, message",
    [
        (_deck(3), "3 slides"),
        (_deck(8, bullets=7), "at most 5"),
        (_deck(8, notes=False), "speaker notes"),
        (_deck(6).replace("## Slide 2", "Slide 2"), "slide 3 has no"),
    ],
)
def test_slide_rules_are_enforced(deck, message):
    with pytest.raises(StudyOutputFormatError, match=message):
        check_slides(deck)


def test_export_refuses_notes_that_are_not_slides(client):
    note = MagicMock(kind="quiz", content="x", title="Quiz")
    with patch("api.routers.study.Note.get", AsyncMock(return_value=note)):
        response = client.get("/api/notes/note:x/slides/export?format=pdf")
    assert response.status_code == 400


def test_export_returns_the_file_with_a_safe_name(client):
    note = MagicMock(kind="slides", content="deck", title='Slides: "Lecture" 4/5')
    with (
        patch("api.routers.study.Note.get", AsyncMock(return_value=note)),
        patch(
            "api.routers.study.export_deck", AsyncMock(return_value=b"%PDF-1.7")
        ) as export,
    ):
        response = client.get("/api/notes/note:x/slides/export?format=pdf")
    assert response.status_code == 200
    assert response.content == b"%PDF-1.7"
    assert response.headers["content-type"] == "application/pdf"
    assert (
        'filename="Slides Lecture 4 5.pdf"' in response.headers["content-disposition"]
    )
    export.assert_awaited_once_with("deck", "pdf")


def test_theme_is_served_as_css(client):
    response = client.get("/api/study-outputs/slides/theme.css")
    assert response.status_code == 200
    assert "@theme open-notebook" in response.text
    assert response.headers["content-type"].startswith("text/css")


def test_marp_and_browser_lookup_honour_environment(monkeypatch):
    from open_notebook.study import slides

    monkeypatch.setenv("MARP_CLI", "/opt/marp")
    monkeypatch.setenv("MARP_BROWSER_PATH", "/opt/browser")
    assert slides.find_marp() == "/opt/marp"
    assert slides.find_browser() == "/opt/browser"


# ---------------------------------------------------------------------------
# The user's own transformations, run over several sources as a note
# ---------------------------------------------------------------------------


def _transformation_patches(model, default_instructions="Be precise.", quotes=False):
    defaults = MagicMock(transformation_instructions=default_instructions)
    return (
        patch(
            "open_notebook.domain.transformation.DefaultPrompts.get_instance",
            AsyncMock(return_value=defaults),
        ),
        patch.object(gen, "provision_langchain_model", AsyncMock(return_value=model)),
        patch.object(gen, "quoted_citations_enabled", AsyncMock(return_value=quotes)),
    )


@pytest.mark.asyncio
async def test_transformation_runs_over_all_sources_as_a_note():
    model = FakeModel(["```markdown\n- One key point [source:abc]\n```"])
    sources = SOURCES + [
        gen.SourceText(id="source:def", title="Lecture 5", text="Series...")
    ]
    p1, p2, p3 = _transformation_patches(model)
    with p1, p2, p3:
        result = await gen.generate_transformation_note(
            "Key points", "List the key points. {{ 7*7 }}", sources
        )
    # Short free-form output is fine; only the code fence is removed.
    assert result.content == "- One key point [source:abc]"
    assert result.kind == "transformation" and result.data is None
    assert result.title == "Key points: Lecture 4 + 1 more"
    assert result.source_ids == ["source:abc", "source:def"]
    system, human = model.calls[0][0].content, model.calls[0][1].content
    assert "Be precise.\n\nList the key points." in system
    # The prompt is user text: passed as data, never compiled as a template.
    assert "{{ 7*7 }}" in system and "49" not in system
    assert "[source:abc] Lecture 4" in human and "[source:def] Lecture 5" in human


@pytest.mark.asyncio
async def test_transformation_with_an_empty_reply_is_a_clear_error():
    model = FakeModel(["   "])
    p1, p2, p3 = _transformation_patches(model, default_instructions=None)
    with p1, p2, p3, pytest.raises(IncompleteGenerationError, match="Key points"):
        await gen.generate_transformation_note("Key points", "List them.", SOURCES)


def _saved_note_client_call(client, payload, transformation, **patches):
    source = MagicMock(id="source:a", title="Lecture", full_text="text")
    saved = {}

    async def fake_save(self):
        saved["note"] = self
        self.id = "note:new"
        return None

    with (
        patch(
            "api.routers.study.Transformation.get",
            AsyncMock(return_value=transformation),
        ),
        patch(
            "api.routers.study.Notebook.get",
            AsyncMock(return_value=_notebook(["source:a"])),
        ),
        patch("api.routers.study.Source.get", AsyncMock(return_value=source)),
        patch("api.routers.study.Note.save", fake_save),
        patch("api.routers.study.Note.add_to_notebook", AsyncMock()),
        patch("api.routers.study.generate_transformation_note", patches["note"]),
        patch("api.routers.study.generate_study_output", patches["study"]),
    ):
        response = client.post("/api/notebooks/notebook:n/study-outputs", json=payload)
    return response, saved


def test_a_users_transformation_is_saved_as_a_transformation_note(client):
    transformation = MagicMock(
        title="Key points",
        name="key",
        prompt="List them.",
        model_id="model:t",
        output_kind=None,
    )
    result = gen.StudyResult(
        kind="transformation",
        title="Key points: Lecture",
        content="- point",
        data=None,
        source_ids=["source:a"],
    )
    note, study = AsyncMock(return_value=result), AsyncMock()
    response, saved = _saved_note_client_call(
        client,
        {"transformation_id": "transformation:k", "source_ids": ["source:a"]},
        transformation,
        note=note,
        study=study,
    )
    assert response.status_code == 200, response.text
    assert response.json()["kind"] == "transformation"
    assert saved["note"].title == "Key points: Lecture"
    args, kwargs = note.call_args
    assert args[:2] == ("Key points", "List them.") and kwargs["model_id"] == "model:t"
    study.assert_not_awaited()


def test_a_built_in_study_transformation_runs_as_its_kind(client):
    transformation = MagicMock(
        title="FAQ", name="faq", prompt="x", model_id=None, output_kind="faq"
    )
    result = gen.StudyResult(
        kind="faq",
        title="FAQ: Lecture",
        content="### Q",
        data=None,
        source_ids=["source:a"],
    )
    note, study = AsyncMock(), AsyncMock(return_value=result)
    response, _ = _saved_note_client_call(
        client,
        {"transformation_id": "transformation:faq", "source_ids": ["source:a"]},
        transformation,
        note=note,
        study=study,
    )
    assert response.status_code == 200, response.text
    assert study.call_args.args[0] == "faq"
    note.assert_not_awaited()


def test_nothing_chosen_is_refused(client):
    response = client.post(
        "/api/notebooks/notebook:n/study-outputs", json={"source_ids": ["source:a"]}
    )
    assert response.status_code == 400
    assert "Choose what to make" in response.json()["detail"]
