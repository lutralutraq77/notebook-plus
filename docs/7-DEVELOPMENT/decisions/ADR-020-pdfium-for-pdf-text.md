# ADR-020: PDFium reads PDF text in place of content-core's pdfplumber step

- **Status**: Accepted
- **Date**: 2026-12
- **Related**: [ADR-002](ADR-002-external-libraries.md)

## Context

content-core reads PDFs with pdfplumber, which parses pages in Python. A 98-page paper took 25 seconds and 1.35 GB of memory. It also read two-column pages line by line across both columns, ran words together in small print and reversed Arabic. This happened on every PDF import, also when a model then transcribed the pages.

PDFium (`pypdfium2`) is already installed, because pdfplumber depends on it and PDF transcription uses it. It reads the same paper's text in half a second, column by column.

## Decision

**`open_notebook/utils/pdf_text.py` replaces content-core's `extract_pdf_file` with a PDFium one when `open_notebook/graphs/source.py` is imported.**

- pdfplumber's table search needs only ruled lines. It gets them from PDFium, and PDFium reads the text in each cell it finds, so pdfplumber never parses the page.
- The text goes through content-core's own `clean_pdf_text()`, as before.
- PDFium is not thread-safe, so every use of it, transcription included, holds `PDFIUM_LOCK`.

## Alternatives considered

- **A change in content-core**, where ADR-002 puts extraction: the right place in the long run, but it needs a release of a library this fork doesn't control. If content-core moves to PDFium, delete the replacement.
- **Reading PDFs before calling content-core**: it would need its own copy of the file detection, the Docling choice and the guarded download of linked PDFs.
- **pdfplumber for the pages with lines on them**: half the pages of that paper, because charts have lines too.
- **PDFium without tables**: simpler, but a table's rows and columns would be lost.

## Consequences

- The replacement depends on the name `content_core.extraction.extract_pdf_file`. `tests/test_pdf_text.py` runs a PDF through `extract_content()` and fails if an update moves it.
- The table search uses functions of `pdfplumber.table` directly; the same tests cover them. Tables without ruled lines stay plain text, as before.
- PDFium follows the order in which a PDF draws its text, which in rare files isn't the reading order.
- Fonts without a Unicode table give no text (pdfplumber gave `(cid:12)` codes). The worker log names those pages; transcription can read them.
