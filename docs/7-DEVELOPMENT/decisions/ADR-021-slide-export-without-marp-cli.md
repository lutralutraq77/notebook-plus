# ADR-021: Slides are printed by the browser and built as PowerPoint in Python

- **Status**: Accepted
- **Date**: 2026-12-24
- **Related**: [ADR-019](ADR-019-api-serves-the-interface.md), `open_notebook/study/slides.py`, `frontend/src/lib/study/slides-print.ts`

## Context

Slide decks were exported with Marp CLI, which needs Node.js and a Chrome-family browser. Since ADR-019 the app carries no Node.js, so export only worked for people who installed both themselves.

## Decision

- **PDF**: the browser that shows the preview prints the deck, one slide per page. The Linux desktop window answers the print request by saving the PDF without a dialog.
- **PowerPoint**: the API builds the file with python-pptx and markdown-it-py, which were already installed. Formulas go through latex2mathml (new, 80 KB, no dependencies) to native equations, each with a plain-text copy for programs that can't read them.

## Alternatives considered

- **Marp's standalone program**: no Node.js, but another large download per platform, and it still needs a Chrome-family browser.
- **A PDF library in Python**: a one-click PDF, but it would need its own fonts for every script and its own maths layout, and would not match the preview.
- **One picture per slide in PowerPoint**, as Marp did: matches the preview, but can't be edited.

## Consequences

- The PDF takes one more click in a browser (**Save as PDF**).
- The PowerPoint layout is written separately from the CSS theme: a change to `open-notebook.css` needs the same change in `slides.py`.
- Text heights are estimated, because the server has no fonts to measure with. Text that is too long is made smaller; PowerPoint adjusts it again when it is edited.
