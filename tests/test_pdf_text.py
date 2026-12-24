"""PDF text and ruled tables are read with PDFium."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import pytest
from content_core import FileOperationError, extract_content

import open_notebook.graphs.source  # noqa: F401  (puts the PDFium reader in place)
from open_notebook.utils import pdf_text


def _pdf(path: Path, *pages: str, rotate: int = 0) -> str:
    """A PDF whose pages have these content streams, with Helvetica as /F."""
    count = len(pages)
    kids = " ".join(f"{4 + 2 * i} 0 R" for i in range(count))
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{kids}] /Count {count} >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    for i, stream in enumerate(pages):
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /Rotate {rotate} /MediaBox [0 0 600 800] "
            f"/Resources << /Font << /F 3 0 R >> >> /Contents {5 + 2 * i} 0 R >>"
        )
        objects.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")
    data = "%PDF-1.4\n"
    offsets = []
    for number, body in enumerate(objects, 1):
        offsets.append(len(data))
        data += f"{number} 0 obj\n{body}\nendobj\n"
    xref = len(data)
    data += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n"
    data += "".join(f"{offset:010} 00000 n \n" for offset in offsets)
    data += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
    data += f"startxref\n{xref}\n%%EOF\n"
    path.write_bytes(data.encode("latin-1"))
    return str(path)


def _text(x: int, y: int, text: str) -> str:
    return f"BT /F 10 Tf {x} {y} Td ({text}) Tj ET\n"


def _grid(xs: list[int], ys: list[int]) -> str:
    lines = [f"{x} {ys[0]} m {x} {ys[-1]} l S\n" for x in xs]
    lines += [f"{xs[0]} {y} m {xs[-1]} {y} l S\n" for y in ys]
    return "".join(lines)


TABLE = (
    _text(50, 700, "Results")
    + _grid([50, 150, 250], [600, 620, 640])
    + _text(55, 625, "Phase")
    + _text(155, 625, "Minutes")
    + _text(55, 605, "Prophase")
    + _text(155, 605, "36")
)


@pytest.mark.asyncio
async def test_content_core_reads_pdfs_with_pdfium(tmp_path):
    path = _pdf(tmp_path / "a.pdf", _text(50, 700, "First"), _text(50, 700, "Second"))
    with patch.object(
        pdf_text, "extract_pdf_text", wraps=pdf_text.extract_pdf_text
    ) as reader:
        result = await extract_content(file_path=path)
    reader.assert_called_once_with(path)
    assert result.content == "First\n\nSecond"
    assert result.identified_type == "application/pdf"


def test_columns_are_read_one_after_the_other(tmp_path):
    left = _text(50, 700, "left one") + _text(50, 688, "left two")
    right = _text(320, 700, "right one") + _text(320, 688, "right two")
    text = pdf_text.extract_pdf_text(_pdf(tmp_path / "columns.pdf", left + right))
    assert text.split() == "left one left two right one right two".split()


def test_a_word_hyphenated_over_two_lines_is_joined(tmp_path):
    page = _text(50, 700, "a dynamically com-") + _text(50, 688, "piled language")
    text = pdf_text.extract_pdf_text(_pdf(tmp_path / "hyphen.pdf", page))
    assert "compiled language" in " ".join(text.split())


MARKDOWN = "| Phase | Minutes |\n| --- | --- |\n| Prophase | 36 |"


def test_ruled_tables_become_markdown(tmp_path):
    path = _pdf(tmp_path / "table.pdf", _text(50, 700, "No table here"), TABLE)
    text = pdf_text.extract_pdf_text(path)
    assert "[Table 1 from page 2]\n" + MARKDOWN in text
    assert text.count("[Table") == 1


@pytest.mark.parametrize(
    "rotate, matrix",
    [(90, "0 1 -1 0 600 0"), (180, "-1 0 0 -1 600 800"), (270, "0 -1 1 0 0 800")],
)
def test_tables_on_turned_pages_keep_their_rows_and_columns(tmp_path, rotate, matrix):
    # Drawn turned, so that it is upright once the page is displayed turned.
    page = f"q {matrix} cm\n{TABLE}Q\n"
    text = pdf_text.extract_pdf_text(_pdf(tmp_path / "t.pdf", page, rotate=rotate))
    assert MARKDOWN in text


def test_a_drawing_with_too_many_lines_is_skipped(tmp_path):
    path = _pdf(tmp_path / "table.pdf", TABLE)
    with patch.object(pdf_text, "_MAX_LINES", 3):
        assert "[Table" not in pdf_text.extract_pdf_text(path)


def test_a_frame_around_text_is_not_a_table(tmp_path):
    page = _grid([40, 240], [690, 720]) + _text(50, 700, "Note")
    assert pdf_text.extract_pdf_text(_pdf(tmp_path / "frame.pdf", page)) == "Note"


def test_a_failed_table_search_keeps_the_text(tmp_path):
    path = _pdf(tmp_path / "table.pdf", TABLE)
    with patch("pdfplumber.table.merge_edges", side_effect=ValueError("broken")):
        text = pdf_text.extract_pdf_text(path)
    assert "Prophase" in text and "[Table" not in text


def test_pages_in_an_undecodable_font_are_recognised():
    assert pdf_text._is_unreadable("\x04\x05\x06 \x07\x08 a")
    assert not pdf_text._is_unreadable("Plain text\r\nwith lines")
    assert not pdf_text._is_unreadable("")


def test_pdfs_can_be_read_at_the_same_time(tmp_path):
    path = _pdf(tmp_path / "t.pdf", *[_text(50, 700, f"Page {i}") for i in range(20)])
    with ThreadPoolExecutor(8) as pool:
        results = set(pool.map(pdf_text.extract_pdf_text, [path] * 40))
    assert len(results) == 1


@pytest.mark.asyncio
async def test_a_broken_pdf_raises_content_cores_error(tmp_path):
    path = tmp_path / "broken.pdf"
    path.write_bytes(b"%PDF-1.4\nnot a pdf")
    with pytest.raises(FileOperationError):
        await extract_content(file_path=str(path))


def test_a_table_inside_a_scaled_figure_is_found(tmp_path):
    import pypdfium2 as pdfium

    source = pdfium.PdfDocument(_pdf(tmp_path / "table.pdf", TABLE))
    pdf = pdfium.PdfDocument.new()
    page = pdf.new_page(600, 800)
    figure = source.page_as_xobject(0, pdf).as_pageobject()
    figure.set_matrix(pdfium.PdfMatrix().scale(0.5, 0.5).translate(100, 100))
    page.insert_obj(figure)
    page.gen_content()
    path = str(tmp_path / "figure.pdf")
    pdf.save(path)
    pdf.close()
    source.close()
    assert MARKDOWN in pdf_text.extract_pdf_text(path)
