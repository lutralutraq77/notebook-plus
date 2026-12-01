"""PDF transcription: pages read by a model that sees images, checked against the plain text."""

import base64
import ctypes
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


def _pdf(path: str, *pages: set) -> None:
    """A PDF whose pages hold typed "text", pen "strokes" (handwriting drawn
    as paths), an "image" (a scan) and/or an invisible "ocr" text layer."""
    import pypdfium2 as pdfium
    import pypdfium2.raw as c
    from PIL import Image

    pdf = pdfium.PdfDocument.new()
    for parts in pages:
        page = pdf.new_page(200, 200)
        if "strokes" in parts:
            stroke = c.FPDFPageObj_CreateNewPath(20, 20)
            c.FPDFPath_LineTo(stroke, 180, 180)
            c.FPDFPath_SetDrawMode(stroke, c.FPDF_FILLMODE_NONE, True)
            c.FPDFPage_InsertObject(page.raw, stroke)
        if "image" in parts:
            image = pdfium.PdfImage.new(pdf)
            image.set_bitmap(
                pdfium.PdfBitmap.from_pil(Image.new("RGB", (20, 20), "white"))
            )
            image.set_matrix(pdfium.PdfMatrix().scale(200, 200))
            page.insert_obj(image)
        for kind in ("text", "ocr"):
            if kind in parts:
                text = c.FPDFPageObj_NewTextObj(pdf.raw, b"Helvetica", 12)
                data = f"Eigenvectors {kind}\x00".encode("utf-16-le")
                c.FPDFText_SetText(
                    text, ctypes.cast(ctypes.c_char_p(data), c.FPDF_WIDESTRING)
                )
                if kind == "ocr":
                    c.FPDFTextObj_SetTextRenderMode(
                        text, c.FPDF_TEXTRENDERMODE_INVISIBLE
                    )
                c.FPDFPageObj_Transform(text, 1, 0, 0, 1, 20, 100)
                c.FPDFPage_InsertObject(page.raw, text)
        page.gen_content()
    pdf.save(path)
    pdf.close()


def test_scanned_and_handwritten_pages_are_found(tmp_path):
    path = str(tmp_path / "mixed.pdf")
    # typed, pen strokes, scan with OCR layer, blank, typed with a picture
    _pdf(path, {"text"}, {"strokes"}, {"image", "ocr"}, set(), {"text", "image"})
    pages = pt.load_pages(path)
    assert [p.scanned for p in pages] == [False, True, True, False, False]
    assert all(p.png.startswith(b"\x89PNG") for p in pages)
    assert pages[0].plain == "Eigenvectors text"
    assert pages[2].plain == "Eigenvectors ocr"  # the OCR guess, kept as fallback


@pytest.mark.asyncio
async def test_the_setting_picks_the_model_and_is_on_by_default():
    from open_notebook.domain.content_settings import ContentSettings

    assert ContentSettings.model_fields["pdf_transcription_model"].default == (
        pt.DEFAULT_MODEL
    )
    defaults = SimpleNamespace(
        default_transformation_model="model:sonnet", default_chat_model="model:opus"
    )

    async def resolve(value):
        return await pt.transcription_model_id(
            SimpleNamespace(pdf_transcription_model=value)
        )

    with patch(
        "open_notebook.ai.models.model_manager.get_defaults",
        AsyncMock(return_value=defaults),
    ):
        assert await resolve("model:chosen") == "model:chosen"
        assert await resolve(None) is None  # Off
        assert await resolve("") is None
        assert await resolve("default") == "model:sonnet"
        defaults.default_transformation_model = None
        assert await resolve("default") == "model:opus"
        defaults.default_chat_model = None
        assert await resolve("default") is None


def test_pages_are_rendered_to_png_and_long_pdfs_refused(tmp_path):
    small = str(tmp_path / "small.pdf")
    _blank_pdf(small, 2)
    pages = pt.load_pages(small)
    assert len(pages) == 2 and pages[0].png.startswith(b"\x89PNG")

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
            return_value=[
                pt.Page(PLAIN, b"png1"),
                pt.Page("Page two words here", b"png2"),
            ],
        ),
    ):
        result = await pt.transcribe_pdf("lecture.pdf", "model:claude")

    assert result.pages == 2 and result.plain_pages == [2]
    assert result.text == GOOD + "\n\nPage two words here"
    image = chat.messages[0][1].content[1]["image_url"]["url"]
    assert image == "data:image/png;base64," + base64.b64encode(b"png1").decode()


@pytest.mark.asyncio
async def test_a_scanned_page_takes_the_reading_over_its_ocr_noise():
    reading = "## Eigenvectors\n\nLet $T \\in \\mathcal{L}(V)$."
    chat = FakeChat({1: reading, 2: "$$Tv = \\lambda v$$"})
    model = MagicMock(to_langchain=MagicMock(return_value=chat))
    with (
        patch(
            "open_notebook.ai.models.model_manager.get_model",
            AsyncMock(return_value=model),
        ),
        patch.object(
            pt,
            "load_pages",
            return_value=[
                pt.Page("Ss Eiger L Veebors @D", b"png1", scanned=True),
                pt.Page("", b"png2", scanned=True),  # pen strokes, no text
            ],
        ),
    ):
        result = await pt.transcribe_pdf("notes.pdf", "model:claude")

    assert result.plain_pages == []
    assert result.text == f"{reading}\n\n$$Tv = \\lambda v$$"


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
            read, error = await graph._transcribe_if_enabled("x.pdf", processed)
            assert read.content == "$a_n$ transcribed" and error is None
        failure = RuntimeError("plan limit")
        with patch.object(pt, "transcribe_pdf", AsyncMock(side_effect=failure)):
            read, error = await graph._transcribe_if_enabled("x.pdf", processed)
            assert read.content == "plain" and error is failure
    off = SimpleNamespace(pdf_transcription_model=None)
    with (
        patch(
            "open_notebook.graphs.source.ContentSettings.get_instance",
            AsyncMock(return_value=off),
        ),
        patch.object(pt, "transcribe_pdf", AsyncMock()) as transcribe,
    ):
        # Off: nothing is transcribed.
        assert await graph._transcribe_if_enabled("x.pdf", processed) == (
            processed,
            None,
        )
        transcribe.assert_not_called()


@pytest.mark.asyncio
async def test_by_default_new_pdfs_are_read_by_the_default_transformation_model():
    from open_notebook.graphs import source as graph

    empty = SimpleNamespace(
        content="", model_copy=lambda update: SimpleNamespace(**update)
    )
    settings = SimpleNamespace(pdf_transcription_model="default")
    defaults = SimpleNamespace(
        default_transformation_model="model:sonnet", default_chat_model="model:opus"
    )
    result = pt.TranscriptionResult(text="## Eigenvectors", pages=2)
    with (
        patch(
            "open_notebook.graphs.source.ContentSettings.get_instance",
            AsyncMock(return_value=settings),
        ),
        patch(
            "open_notebook.ai.models.model_manager.get_defaults",
            AsyncMock(return_value=defaults),
        ),
        patch.object(pt, "transcribe_pdf", AsyncMock(return_value=result)) as read,
    ):
        processed, error = await graph._transcribe_if_enabled("notes.pdf", empty)
    read.assert_awaited_once_with("notes.pdf", "model:sonnet")
    assert processed.content == "## Eigenvectors" and error is None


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
    "file_path,exists,model,default,status",
    [
        ("notes.docx", True, "model:claude", None, 400),
        ("lecture.pdf", False, "model:claude", None, 400),
        ("lecture.pdf", True, None, "model:sonnet", 422),  # Off
        ("lecture.pdf", True, "default", None, 422),  # no default model set
        ("lecture.pdf", True, "default", "model:sonnet", 202),
        ("lecture.pdf", True, "model:claude", None, 202),
    ],
)
def test_transcribe_endpoint(client, file_path, exists, model, default, status):
    source = SimpleNamespace(asset=SimpleNamespace(file_path=file_path))
    defaults = SimpleNamespace(
        default_transformation_model=default, default_chat_model=None
    )
    with (
        patch("api.routers.sources.Source.get", AsyncMock(return_value=source)),
        patch.object(os.path, "exists", return_value=exists),
        patch(
            "api.routers.sources.ContentSettings.get_instance",
            AsyncMock(return_value=SimpleNamespace(pdf_transcription_model=model)),
        ),
        patch(
            "open_notebook.ai.models.model_manager.get_defaults",
            AsyncMock(return_value=defaults),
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
