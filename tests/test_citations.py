"""Quoted citations: quote matching, annotation, and where it runs."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from open_notebook.utils import citations
from open_notebook.utils.citations import CITATION, annotate_citations, find_quote

SOURCE = (
    "Definition 4.1. A sequence (a_n) converges to a limit L if for every\n"
    "epsilon > 0 there exists N such that |a_n - L| < epsilon for all n >= N.\n"
    "The definition never requires a_n to equal L. “Bounded” means one M\n"
    "works for every n — not one M per n."
)

# ---------------------------------------------------------------------------
# find_quote
# ---------------------------------------------------------------------------


def test_exact_quote_returns_the_source_wording():
    assert (
        find_quote("The definition never requires a_n to equal L", SOURCE)
        == "The definition never requires a_n to equal L"
    )


def test_case_and_whitespace_do_not_matter():
    assert find_quote("converges to a LIMIT L if for every   epsilon > 0", SOURCE) == (
        "converges to a limit L if for every epsilon > 0"
    )


def test_typographic_quotes_and_dashes_match_plain_ones():
    assert find_quote(
        '"Bounded" means one M works for every n - not one M per n', SOURCE
    ) == ("'Bounded' means one M works for every n — not one M per n")


def test_punctuation_differences_are_allowed():
    assert find_quote("Definition 4.1: A sequence (a_n) converges to a limit L", SOURCE)


def test_paraphrase_is_not_found():
    assert find_quote("the limit has to be equal to every term a_n", SOURCE) is None


def test_very_short_quotes_do_not_count():
    assert find_quote("limit L", SOURCE) is None


def test_ellipsis_matches_parts_in_order():
    excerpt = find_quote("A sequence (a_n) converges ... for all n >= N", SOURCE)
    assert excerpt is not None
    assert excerpt.startswith("A sequence") and excerpt.endswith("n >= N")
    assert find_quote("for all n >= N ... A sequence (a_n) converges", SOURCE) is None


# ---------------------------------------------------------------------------
# annotate_citations
# ---------------------------------------------------------------------------


async def _loader(item_type, item_id):
    return {("source", "abc"): SOURCE}.get((item_type, item_id))


@pytest.mark.asyncio
async def test_annotation_marks_each_citation():
    text = (
        'Limits need not be attained [source:abc "the definition never requires '
        'a_n to equal L"]. Every bounded sequence converges [source:abc "every '
        'bounded sequence converges to a limit"]. See also [source:abc].'
    )
    out, stats = await annotate_citations(text, _loader)
    assert '[source:abc "The definition never requires a_n to equal L" verified]' in out
    assert (
        '[source:abc "every bounded sequence converges to a limit" unverified]' in out
    )
    assert "[source:abc unverified]" in out
    assert (stats.total, stats.verified, stats.unverified) == (3, 1, 2)


@pytest.mark.asyncio
async def test_unknown_items_and_aliases():
    out, stats = await annotate_citations(
        '[insight:zzz "words that are long enough here"] and [source:missing]',
        _loader,
    )
    assert '[source_insight:zzz "words that are long enough here" unverified]' in out
    assert "[source:missing unverified]" in out
    assert stats.verified == 0


@pytest.mark.asyncio
async def test_bare_citations_can_be_left_alone():
    out, stats = await annotate_citations(
        "Plain [source:abc].", _loader, mark_bare=False
    )
    assert out == "Plain [source:abc]."
    assert stats.total == 0


@pytest.mark.asyncio
async def test_annotation_is_rechecked_and_idempotent():
    once, _ = await annotate_citations(
        '[source:abc "for every epsilon > 0 there exists N"]', _loader
    )
    twice, _ = await annotate_citations(once, _loader)
    assert once == twice
    faked, _ = await annotate_citations(
        '[source:abc "something the source never says at all" verified]', _loader
    )
    assert faked.endswith("unverified]")


def test_marker_grammar_accepts_typographic_quotes():
    match = CITATION.search("[source:abc “some words here” verified]")
    assert match and match["quote"] == "some words here"
    assert match["status"] == "verified"


@pytest.mark.asyncio
async def test_setting_is_read_without_the_settings_singleton():
    with patch(
        "open_notebook.database.repository.repo_query",
        AsyncMock(return_value=[{"quoted_citations": True}]),
    ):
        assert await citations.quoted_citations_enabled() is True
    with patch(
        "open_notebook.database.repository.repo_query",
        AsyncMock(side_effect=RuntimeError("no database")),
    ):
        assert await citations.quoted_citations_enabled() is False


# ---------------------------------------------------------------------------
# Where it runs
# ---------------------------------------------------------------------------


def test_notebook_chat_annotates_answers_when_enabled():
    from open_notebook.graphs import chat

    model = MagicMock()
    model.invoke.return_value = AIMessage(
        content='It need not be attained [source:abc "The definition never '
        'requires a_n to equal L"].'
    )
    state = {"messages": [HumanMessage(content="Must a_n equal L?")]}
    with (
        patch.object(chat, "quoted_citations_enabled", AsyncMock(return_value=True)),
        patch.object(chat, "provision_langchain_model", AsyncMock(return_value=model)),
        patch.object(citations, "load_item_text", _loader),
        patch(
            "open_notebook.graphs.chat.annotate_citations",
            lambda text: annotate_citations(text, _loader),
        ),
    ):
        result = chat.call_model_with_messages(state, {"configurable": {}})  # type: ignore[arg-type]
    assert result["messages"].content.endswith("equal L" + '" verified].')
    system_prompt = model.invoke.call_args[0][0][0].content
    assert "word for word" in system_prompt


@pytest.mark.asyncio
async def test_study_flashcards_get_verified_quotes():
    from open_notebook.study.generate import SourceText, verify_quotes

    data: dict = {
        "cards": [
            {
                "front": "Must a_n equal L?",
                "back": "No",
                "extra": "",
                "source": "source:abc",
                "quote": "the definition never requires a_n to equal L",
            },
            {
                "front": "Is every bounded sequence convergent?",
                "back": "No",
                "extra": "",
                "source": "source:abc",
                "quote": "every bounded sequence is convergent obviously",
            },
        ]
    }
    content, checked = await verify_quotes(
        "flashcards", "", data, [SourceText(id="source:abc", title="L4", text=SOURCE)]
    )
    assert checked is not None
    assert checked["cards"][0]["quote_verified"] is True
    assert (
        checked["cards"][0]["quote"] == "The definition never requires a_n to equal L"
    )
    assert checked["cards"][1]["quote_verified"] is False
    assert (
        '[source:abc "The definition never requires a_n to equal L" verified]'
        in content
    )
    assert "unverified]" in content


def test_pdf_subscript_lines_are_skipped_but_kept_in_the_excerpt():
    pdf_text = (
        "Definition 4.1. A sequence (a) converges to a limit L if for every "
        "epsilon > 0 there exists N such\nn\nthat |a - L| < epsilon for all n >= N."
    )
    excerpt = find_quote("there exists N such that |a - L| < epsilon", pdf_text)
    assert excerpt == "there exists N such n that |a - L| < epsilon"
    # Real words are never skipped.
    assert find_quote("there exists N such that it converges", pdf_text) is None


@pytest.mark.parametrize(
    "template,data",
    [
        ("chat/system", {"context": "x"}),
        ("source_chat/system", {"context": "x"}),
        ("ask/final_answer", {"question": "q", "answers": []}),
        ("study/generate", {"instructions": "x", "kind": "study_guide"}),
    ],
)
def test_quote_prompts_say_citations_must_not_stand_in_for_words(template, data):
    """Quotes show as small numbers, so a sentence must read fully without them."""
    from ai_prompter import Prompter

    on = Prompter(prompt_template=template).render(
        data={**data, "quote_citations": True}
    )
    off = Prompter(prompt_template=template).render(
        data={**data, "quote_citations": False}
    )
    assert "small number" in on
    assert "small number" not in off
