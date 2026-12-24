"""
Read the text of a PDF with PDFium.

content-core reads PDFs with pdfplumber, which is written in Python: about a
quarter of a second and 14 MB of memory per page, with columns mixed line by
line and words run together in tightly set text. PDFium (pypdfium2, which
pdfplumber already depends on) reads a page in milliseconds, column by column.

PDFium has no notion of tables. pdfplumber's table search works on ruled lines
alone, so it gets the lines, and the text of the cells it finds, from PDFium.

See docs/7-DEVELOPMENT/decisions/ADR-020-pdfium-for-pdf-text.md.
"""

import asyncio
import ctypes
import threading
import unicodedata
from typing import Any, List, Optional

import content_core.extraction
from content_core.common import ExtractionOutput
from content_core.common.exceptions import FileOperationError
from content_core.config import ContentCoreConfig
from content_core.processors.document.pdf import (
    clean_pdf_text,
    convert_table_to_markdown,
)
from loguru import logger

# PDFium is not thread-safe, not even across documents. Hold this around every
# use of pypdfium2, including closing.
PDFIUM_LOCK = threading.Lock()

# pdfplumber's defaults, in points: how far apart lines may be and still be one
# line or meet, and the shortest line that counts (before and after joining the
# pieces of dashed lines).
_TOLERANCE = 3
_MIN_PIECE = 1
_MIN_LINE = 3
# Points a line may lean and still count as horizontal or vertical.
_STRAIGHT = 0.5
# Pages with more lines than this are drawings or maps, and slow to search.
_MAX_LINES = 2000


def page_text(page: Any) -> str:
    """A page's text, in reading order. Call with PDFIUM_LOCK held."""
    return _clean(page.get_textpage().get_text_range())


def _clean(text: str) -> str:
    # PDFium marks a word hyphenated over two lines with U+FFFE and leaves out
    # the line break.
    return text.replace("\ufffe", "").replace("\r\n", "\n")


def _is_unreadable(text: str) -> bool:
    """Whether over a quarter of the text is control characters: letters of a
    font without a Unicode table, which cleaning then removes."""
    letters = [c for c in text if not c.isspace()]
    control = sum(1 for c in letters if unicodedata.category(c) == "Cc")
    return control > len(letters) / 4


def _turn(x: float, y: float, quarters: int) -> tuple[float, float]:
    """A point after turning the page clockwise by this many quarter turns."""
    for _ in range(quarters % 4):
        x, y = y, -x
    return x, y


def _ruled_lines(page: Any) -> List[dict]:
    """The horizontal and vertical lines drawn on a page, as pdfplumber edges.

    Edges are as the page is displayed (it may be turned) and measured from the
    top, so the top is y negated.
    """
    import pypdfium2.raw as pdfium_c

    lines: List[dict] = []
    quarters = page.get_rotation() // 90
    x, y = ctypes.c_float(), ctypes.c_float()
    for path in page.get_objects(filter=[pdfium_c.FPDF_PAGEOBJ_PATH]):
        matrix = path.get_matrix()
        container = path.container
        while container is not None:  # drawn inside a figure with its own scale
            matrix = matrix.multiply(container.get_matrix())
            container = container.container
        previous = start = None
        for i in range(pdfium_c.FPDFPath_CountSegments(path)):
            segment = pdfium_c.FPDFPath_GetPathSegment(path, i)
            pdfium_c.FPDFPathSegment_GetPoint(segment, x, y)
            at_x, at_y = matrix.on_point(x.value, y.value)
            point = _turn(at_x, at_y, quarters)
            kind = pdfium_c.FPDFPathSegment_GetType(segment)
            drawn = []
            if kind == pdfium_c.FPDF_SEGMENT_MOVETO:
                start = point
            elif kind == pdfium_c.FPDF_SEGMENT_LINETO and previous:
                drawn.append((previous, point))
            if pdfium_c.FPDFPathSegment_GetClose(segment) and start:
                drawn.append((point, start))
            for (x0, y0), (x1, y1) in drawn:
                width, height = abs(x1 - x0), abs(y1 - y0)
                if height <= _STRAIGHT and width >= _MIN_PIECE:
                    orientation = "h"
                elif width <= _STRAIGHT and height >= _MIN_PIECE:
                    orientation = "v"
                else:
                    continue
                lines.append(
                    {
                        "orientation": orientation,
                        "x0": min(x0, x1),
                        "x1": max(x0, x1),
                        "top": -max(y0, y1),
                        "bottom": -min(y0, y1),
                        "width": width,
                        "height": height,
                    }
                )
            if len(lines) > _MAX_LINES:
                return []
            previous = point
    return lines


def _is_table(table: List[List[Optional[str]]]) -> bool:
    """Whether a table adds structure: a frame around text or an empty grid
    (a chart) doesn't."""
    if len(table) < 2 or len(table[0]) < 2:
        return False
    return sum(1 for row in table for cell in row if cell) >= 2


def page_tables(page: Any) -> List[List[List[Optional[str]]]]:
    """The tables with ruled lines on a page. Call with PDFIUM_LOCK held."""
    lines = _ruled_lines(page)
    # Two rows of two cells take three lines in each direction.
    if min(sum(1 for e in lines if e["orientation"] == o) for o in "hv") < 3:
        return []
    from pdfplumber import table as plumber

    edges = plumber.merge_edges(lines, *[_TOLERANCE] * 4)
    edges = [e for e in edges if max(e["width"], e["height"]) >= _MIN_LINE]
    cells = plumber.intersections_to_cells(
        plumber.edges_to_intersections(edges, _TOLERANCE, _TOLERANCE)
    )
    textpage = page.get_textpage()

    def cell_text(cell: Any) -> Optional[str]:
        if cell is None:
            return None
        x0, top, x1, bottom = cell
        # PDFium includes letters that only touch the edge.
        dx, dy = min(1, (x1 - x0) / 4), min(1, (bottom - top) / 4)
        back = -page.get_rotation() // 90
        ax, ay = _turn(x0 + dx, -bottom + dy, back)
        bx, by = _turn(x1 - dx, -top - dy, back)
        text = textpage.get_text_bounded(
            min(ax, bx), min(ay, by), max(ax, bx), max(ay, by)
        )
        return _clean(text).strip()

    tables = []
    for found in plumber.cells_to_tables(cells):
        rows = [
            [cell_text(cell) for cell in row.cells]
            for row in plumber.Table(page, found).rows
        ]
        if _is_table(rows):
            tables.append(rows)
    return tables


def _tables_markdown(page: Any, number: int) -> str:
    try:
        tables = page_tables(page)
    except Exception as e:
        logger.debug(f"Table extraction failed on page {number}: {e}")
        return ""
    return "".join(
        f"\n\n[Table {i} from page {number}]\n{convert_table_to_markdown(table)}\n"
        for i, table in enumerate(tables, 1)
    )


def extract_pdf_text(path: str) -> str:
    """The whole PDF's text, with each page's tables after its text."""
    import pypdfium2 as pdfium

    texts: List[str] = []
    unreadable: List[int] = []
    with PDFIUM_LOCK:
        pdf = pdfium.PdfDocument(path)
        try:
            for number, page in enumerate(pdf, 1):
                text = page_text(page)
                if _is_unreadable(text):
                    unreadable.append(number)
                texts.append(text + _tables_markdown(page, number))
                page.close()
        finally:
            pdf.close()
    if unreadable:
        logger.warning(
            f"The fonts on pages {unreadable} don't say which letters they show, "
            "so most of their text can't be read without transcription"
        )
    return clean_pdf_text("\n\n".join(texts))


async def extract_pdf_file(
    file_path: str, config: ContentCoreConfig
) -> ExtractionOutput:
    """Stands in for content-core's function of the same name."""
    try:
        text = await asyncio.to_thread(extract_pdf_text, file_path)
    except FileNotFoundError:
        raise
    except Exception as e:
        raise FileOperationError(f"PDF extraction failed for {file_path}: {e}") from e
    return ExtractionOutput(
        content=text, source_type="file", identified_type="application/pdf"
    )


def use_pdfium_for_pdfs() -> None:
    """Make content-core read PDFs, uploaded or linked, with PDFium.

    Replacing its PDF step, instead of calling ours before it, keeps its file
    detection, its Docling choice and its guarded download of linked PDFs.
    """
    setattr(content_core.extraction, "extract_pdf_file", extract_pdf_file)
