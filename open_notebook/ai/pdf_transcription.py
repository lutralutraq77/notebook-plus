"""
Transcribe a PDF page by page with a model that reads images.

PDF text extraction loses maths layout (subscripts end up on their own lines),
so quotes and answers built on it read badly. Each page is rendered to an
image (pypdfium2, no PyTorch) and sent to the transcription model chosen in
Settings → Content Processing, which returns Markdown with LaTeX. A page is
only used when its words match the page's plain extracted text; otherwise the
plain text is kept for that page, so a misread can't replace the source.

Scanned and handwritten pages (a picture or pen strokes, with no text or only
an invisible OCR layer) have no trustworthy text to check against, so any
reply is used for them.

The setting is on by default ("default": the default transformation model);
Off (unset) transcribes nothing.
"""

import asyncio
import base64
import io
import re
import time
from dataclasses import dataclass, field
from typing import Any, List, Optional

from ai_prompter import Prompter
from langchain_core.messages import HumanMessage, SystemMessage
from loguru import logger

from open_notebook.exceptions import (
    ConfigurationError,
    InvalidInputError,
    OpenNotebookError,
)
from open_notebook.utils import clean_thinking_content
from open_notebook.utils.error_classifier import classify_error
from open_notebook.utils.pdf_text import PDFIUM_LOCK, page_text
from open_notebook.utils.text_utils import extract_text_content

# Pages above this are refused: a long book would take hours and much usage.
MAX_PAGES = 200
# Pages sent to the model at the same time.
CONCURRENCY = 3
# A transcription is used when it contains this share of the page's words and
# adds at most this share of its own (LaTeX commands don't count).
MIN_COVERAGE = 0.85
MAX_ADDED = 0.25
_RENDER_SCALE = 2.0  # 144 dpi: small text and subscripts stay legible
# PDF text render modes that draw nothing: 3 = invisible (the OCR layer over a
# scan), 7 = clip only.
_INVISIBLE_TEXT = (3, 7)


@dataclass
class TranscriptionResult:
    text: str
    pages: int
    plain_pages: List[int] = field(default_factory=list)  # 1-based, kept as plain text
    seconds: float = 0.0


def _words(text: str, latex: bool = False) -> List[str]:
    if latex:
        text = re.sub(r"\\[A-Za-z]+", " ", text)
    return re.findall(r"[a-z]{3,}", text.lower())


def page_matches(plain: str, transcribed: str) -> bool:
    """Whether a transcription keeps the page's words and adds few of its own."""
    plain_words = set(_words(plain))
    if not plain_words:
        # Nothing to compare (a scanned page or one made of formulas): accept a
        # reply that isn't empty.
        return bool(transcribed.strip())
    words = set(_words(transcribed, latex=True))
    coverage = len(plain_words & words) / len(plain_words)
    added = len(words - plain_words) / max(1, len(words))
    return coverage >= MIN_COVERAGE and added <= MAX_ADDED


@dataclass
class Page:
    plain: str  # the page's extracted text (a scan's OCR layer, if any)
    png: bytes
    scanned: bool = False  # drawn, with no visible text


def is_scanned(page: Any) -> bool:
    """Whether a page is drawn (a scan, a photo, pen strokes) with no visible
    text. Its extracted text is then empty or an OCR guess, so the text can't
    be trusted."""
    import pypdfium2.raw as pdfium_c

    drawn = False
    for obj in page.get_objects():
        if obj.type != pdfium_c.FPDF_PAGEOBJ_TEXT:
            drawn = True
        elif pdfium_c.FPDFTextObj_GetTextRenderMode(obj.raw) not in _INVISIBLE_TEXT:
            return False
    return drawn


def _open(path: str) -> Any:
    import pypdfium2 as pdfium

    try:
        return pdfium.PdfDocument(path)
    except Exception as e:
        raise InvalidInputError(f"This PDF can't be read: {e}") from e


def load_pages(path: str) -> List[Page]:
    """Each page's plain text, a PNG image of it, and whether it is scanned."""
    with PDFIUM_LOCK:
        return _load_pages(path)


def _load_pages(path: str) -> List[Page]:
    pdf = _open(path)
    try:
        if len(pdf) > MAX_PAGES:
            raise InvalidInputError(
                f"This PDF has {len(pdf)} pages; transcription is limited to {MAX_PAGES}."
            )
        pages = []
        for page in pdf:
            text = page_text(page)
            image = page.render(scale=_RENDER_SCALE).to_pil()
            buffer = io.BytesIO()
            image.save(buffer, format="PNG", optimize=True)
            pages.append(Page(text, buffer.getvalue(), is_scanned(page)))
        return pages
    finally:
        pdf.close()


def page_message(number: int, total: int, png: bytes) -> HumanMessage:
    data = base64.b64encode(png).decode("ascii")
    return HumanMessage(
        content=[
            {"type": "text", "text": f"Page {number} of {total}."},
            {
                "type": "image_url",
                "image_url": {"url": f"data:image/png;base64,{data}"},
            },
        ]
    )


def _clean(reply: Any) -> str:
    text = clean_thinking_content(extract_text_content(reply)).strip()
    fenced = re.fullmatch(r"```(?:markdown|md)?\s*(.*?)```", text, re.DOTALL)
    return (fenced.group(1) if fenced else text).strip()


async def transcribe_pdf(path: str, model_id: str) -> TranscriptionResult:
    from open_notebook.ai.models import model_manager

    started = time.monotonic()
    model = await model_manager.get_model(model_id)
    if model is None or not hasattr(model, "to_langchain"):
        raise ConfigurationError(
            "The transcription model must be a language model that reads images."
        )
    chat = model.to_langchain()
    system = Prompter(prompt_template="transcription/page").render(data={})
    pages = await asyncio.to_thread(load_pages, path)
    total = len(pages)
    if total == 0:
        raise InvalidInputError("This PDF has no pages.")
    limit = asyncio.Semaphore(CONCURRENCY)

    async def transcribe(number: int, page: Page) -> tuple[str, bool]:
        async with limit:
            try:
                response = await chat.ainvoke(
                    [
                        SystemMessage(content=system),
                        page_message(number, total, page.png),
                    ]
                )
            except OpenNotebookError:
                raise
            except Exception as e:
                error_class, message = classify_error(e)
                raise error_class(message) from e
        text = _clean(response.content)
        # A scan's own text is empty or an OCR guess: nothing to check against.
        if page_matches("" if page.scanned else page.plain, text):
            return text, False
        logger.info(
            f"Transcribed page {number} doesn't match its text; keeping the plain text"
        )
        return page.plain.strip(), True

    results = await asyncio.gather(
        *(transcribe(i + 1, page) for i, page in enumerate(pages))
    )
    return TranscriptionResult(
        text="\n\n".join(text for text, _ in results if text),
        pages=total,
        plain_pages=[i + 1 for i, (_, plain) in enumerate(results) if plain],
        seconds=time.monotonic() - started,
    )


# The setting's value for "the default transformation model" (its default).
DEFAULT_MODEL = "default"


async def transcription_model_id(settings: Any) -> Optional[str]:
    """The model that transcribes PDFs: the one chosen in Settings → Content
    Processing, the default transformation (then chat) model for "default",
    or None when transcription is Off."""
    from open_notebook.ai.models import model_manager

    value = getattr(settings, "pdf_transcription_model", None)
    if not value:
        return None
    if value != DEFAULT_MODEL:
        return str(value)
    defaults = await model_manager.get_defaults()
    model_id = defaults.default_transformation_model or defaults.default_chat_model
    return str(model_id) if model_id else None
