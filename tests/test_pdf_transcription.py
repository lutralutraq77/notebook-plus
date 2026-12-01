"""PDF transcription: pages read by a model that sees images, checked against the plain text."""

import base64
import os
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, HumanMessage

from open_notebook.ai import pdf_transcription as pt
from open_notebook.ai.claude_code import _with_images, images_in
from open_notebook.exceptions import ConfigurationError, InvalidInputError

PLAIN = (
    "Theorem 4.5 Every convergent sequence is bounded. Proof: with there is such that"
)
GOOD = (
    "**Theorem 4.5** Every convergent sequence is bounded. Proof: with $\\varepsilon = 1$ "
    "there is $N$ such that $|a_n| < |L| + 1$."
)


def test_a_transcription_must_keep_the_page_words_and_add_few():
    assert pt.page_matches(PLAIN, GOOD)
    assert not pt.page_matches(
        PLAIN, "**Theorem 4.5** Every sequence."
    )  # words missing
    invented = (
        GOOD + " Moreover monotone subsequences always exist everywhere necessarily."
    )
    assert not pt.page_matches(PLAIN, invented)  # words the page doesn't have
    # A page with no extractable text (formulas only, or scanned) takes any reply.
    assert pt.page_matches("", "$$x^2$$")
    assert not pt.page_matches("", "  ")


def _blank_pdf(path: str, pages: int) -> None:
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument.new()
    for _ in range(pages):
        pdf.new_page(200, 200)
    pdf.save(path)
    pdf.close()


def test_pages_are_rendered_to_png_and_long_pdfs_refused(tmp_path):
    small = str(tmp_path / "small.pdf")
    _blank_pdf(small, 2)
    pages = pt.load_pages(small)
    assert len(pages) == 2 and pages[0][1].startswith(b"\x89PNG")

    big = str(tmp_path / "big.pdf")
    _blank_pdf(big, pt.MAX_PAGES + 1)
    with pytest.raises(InvalidInputError, match="limited to"):
        pt.load_pages(big)


class FakeChat:
    def __init__(self, replies):
        self.replies = replies
        self.messages = []

    async def ainvoke(self, messages):
        self.messages.append(messages)
        page = int(messages[1].content[0]["text"].split()[1])
        return AIMessage(content=self.replies[page])


@pytest.mark.asyncio
async def test_each_page_is_sent_as_an_image_and_a_misread_page_keeps_its_plain_text():
    chat = FakeChat(
        {1: f"```markdown\n{GOOD}\n```", 2: "Something else entirely about cats."}
    )
    model = MagicMock(to_langchain=MagicMock(return_value=chat))
    with (
        patch(
            "open_notebook.ai.models.model_manager.get_model",
            AsyncMock(return_value=model),
        ),
        patch.object(
            pt,
            "load_pages",
            return_value=[(PLAIN, b"png1"), ("Page two words here", b"png2")],
        ),
    ):
        result = await pt.transcribe_pdf("lecture.pdf", "model:claude")

    assert result.pages == 2 and result.plain_pages == [2]
    assert result.text == GOOD + "\n\nPage two words here"
    image = chat.messages[0][1].content[1]["image_url"]["url"]
    assert image == "data:image/png;base64," + base64.b64encode(b"png1").decode()


@pytest.mark.asyncio
async def test_the_model_must_be_a_language_model():
    with (
        patch(
            "open_notebook.ai.models.model_manager.get_model",
            AsyncMock(return_value=None),
        ),
        pytest.raises(ConfigurationError),
    ):
        await pt.transcribe_pdf("lecture.pdf", "model:missing")


@pytest.mark.asyncio
async def test_claude_code_receives_the_page_as_an_image_block():
    message = pt.page_message(1, 3, b"png")
    blocks = images_in([HumanMessage(content="earlier"), message])
    assert blocks == [
        {
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": "image/png",
                "data": base64.b64encode(b"png").decode(),
            },
        }
    ]
    assert images_in([HumanMessage(content="text only")]) == []
    sent = [item async for item in _with_images("Page 1 of 3.", blocks)]
    assert sent[0]["message"]["content"] == [
        {"type": "text", "text": "Page 1 of 3."},
        *blocks,
    ]


@pytest.mark.asyncio
async def test_new_pdfs_are_transcribed_while_processing_and_failures_keep_the_text():
    from open_notebook.graphs import source as graph

    processed = SimpleNamespace(
        content="plain", model_copy=lambda update: SimpleNamespace(**update)
    )
    settings = SimpleNamespace(pdf_transcription_model="model:claude")
    result = pt.TranscriptionResult(text="$a_n$ transcribed", pages=1)
    with patch(
        "open_notebook.graphs.source.ContentSettings.get_instance",
        AsyncMock(return_value=settings),
    ):
        with patch.object(pt, "transcribe_pdf", AsyncMock(return_value=result)):
            assert (
                await graph._transcribe_if_enabled("x.pdf", processed)
            ).content == "$a_n$ transcribed"
        with patch.object(
            pt, "transcribe_pdf", AsyncMock(side_effect=RuntimeError("plan limit"))
        ):
            assert (
                await graph._transcribe_if_enabled("x.pdf", processed)
            ).content == "plain"
    off = SimpleNamespace(pdf_transcription_model=None)
    with patch(
        "open_notebook.graphs.source.ContentSettings.get_instance",
        AsyncMock(return_value=off),
    ):
        assert (await graph._transcribe_if_enabled("x.pdf", processed)) is processed


@pytest.mark.asyncio
async def test_transcribing_an_existing_source_replaces_its_text_and_re_embeds(
    tmp_path,
):
    from commands import source_commands as sc

    pdf = tmp_path / "lecture.pdf"
    pdf.write_bytes(b"%PDF")
    source = SimpleNamespace(
        id="source:s",
        asset=SimpleNamespace(file_path=str(pdf)),
        full_text="plain",
        save=AsyncMock(),
        vectorize=AsyncMock(),
    )
    result = pt.TranscriptionResult(text="$a_n$ transcribed", pages=3, plain_pages=[2])
    with (
        patch.object(sc.Source, "get", AsyncMock(return_value=source)),
        patch(
            "open_notebook.domain.content_settings.ContentSettings.get_instance",
            AsyncMock(
                return_value=SimpleNamespace(pdf_transcription_model="model:claude")
            ),
        ),
        patch.object(pt, "transcribe_pdf", AsyncMock(return_value=result)),
        patch(
            "open_notebook.ai.models.model_manager.get_embedding_model",
            AsyncMock(return_value=object()),
        ),
    ):
        output = await sc.transcribe_source_command(
            sc.TranscribeSourceInput(source_id="source:s")
        )
    assert output.pages == 3 and output.plain_pages == [2]
    assert source.full_text == "$a_n$ transcribed"
    source.save.assert_awaited_once()
    source.vectorize.assert_awaited_once()


@pytest.fixture
def client() -> TestClient:
    from api.main import app

    return TestClient(app)


@pytest.mark.parametrize(
    "file_path,exists,model,status",
    [
        ("notes.docx", True, "model:claude", 400),
        ("lecture.pdf", False, "model:claude", 400),
        ("lecture.pdf", True, None, 422),
        ("lecture.pdf", True, "model:claude", 202),
    ],
)
def test_transcribe_endpoint(client, file_path, exists, model, status):
    source = SimpleNamespace(asset=SimpleNamespace(file_path=file_path))
    with (
        patch("api.routers.sources.Source.get", AsyncMock(return_value=source)),
        patch.object(os.path, "exists", return_value=exists),
        patch(
            "api.routers.sources.ContentSettings.get_instance",
            AsyncMock(return_value=SimpleNamespace(pdf_transcription_model=model)),
        ),
        patch("api.routers.sources.submit_command", return_value="command:t") as submit,
    ):
        response = client.post("/api/sources/source:s/transcribe")
    assert response.status_code == status, response.text
    if status == 202:
        assert response.json()["command_id"] == "command:t"
        submit.assert_called_once_with(
            "open_notebook", "transcribe_source", {"source_id": "source:s"}
        )
