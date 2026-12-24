"""PowerPoint export of slide decks (open_notebook/study/slides.py)."""

import io

import pytest
from pptx import Presentation

from open_notebook.study.outputs import check_slides
from open_notebook.study.slide_math import convert_formula
from open_notebook.study.slides import Paragraph, Table, build_pptx, parse_deck

DECK = r"""---
marp: true
theme: open-notebook
---

<!-- _class: lead -->

# Series

For beginners

<!-- Welcome. -->

---

## Convergence of $S_n$

- It **converges** if $\sum_{k=0}^\infty x^k$ has a limit
  - a detail
- It costs $5 and $10

$$
\frac{1}{2}
+ x
$$

3. three
4. four

<!-- First part.

---

Second part. -->

---

## Table

| A | B |
|---|---|
| one | $x^2$ |
"""

MATH = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
CHOICE = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Choice"
FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"
TEXT = "{http://schemas.openxmlformats.org/drawingml/2006/main}t"


def _open(markdown):
    return Presentation(io.BytesIO(build_pptx(markdown, "Series")))


def _text(element):
    return "".join(t.text or "" for t in element.iter(TEXT))


def test_deck_is_split_like_marp_does():
    title, second, table = parse_deck(DECK)
    assert title.lead and title.notes == ["Welcome."]
    assert not second.lead
    # A rule inside speaker notes doesn't start a slide.
    assert second.notes == ["First part.\n\n---\n\nSecond part."]
    paragraphs = [b for b in second.blocks if isinstance(b, Paragraph)]
    kinds = [(p.kind, p.level, p.number) for p in paragraphs]
    assert kinds == [
        ("bullet", 0, 1),
        ("bullet", 1, 1),
        ("bullet", 0, 1),
        ("math", 0, 1),
        ("number", 0, 3),
        ("number", 0, 4),
    ]
    assert paragraphs[2].spans[0].text == "It costs $5 and $10"
    assert isinstance(table.blocks[0], Table)
    assert len(table.blocks[0].rows) == 2


def test_powerpoint_has_editable_text_and_notes():
    slides = _open(DECK).slides
    assert len(slides) == 3
    assert slides[0].shapes.title.text_frame.text == "Series"
    assert "For beginners" in _text(slides[0].shapes._spTree)
    assert "Second part." in slides[1].notes_slide.notes_text_frame.text
    runs = [r for r in slides[1].element.iter() if r.tag.endswith("}rPr")]
    assert any(r.get("b") == "1" for r in runs)


def test_equations_are_native_with_a_text_copy():
    tree = _open(DECK).slides[1].shapes._spTree
    choices, fallbacks = list(tree.iter(CHOICE)), list(tree.iter(FALLBACK))
    assert len(choices) == len(fallbacks) == 3  # title, bullets, display formula
    assert all(list(c.iter(f"{MATH}oMath")) for c in choices)
    assert not any(list(f.iter(f"{MATH}oMath")) for f in fallbacks)
    assert "Convergence of Sn" in _text(fallbacks[0])


def test_shape_ids_are_unique_apart_from_text_copies():
    for slide in _open(DECK).slides:
        for copy in list(slide.element.iter(FALLBACK)):
            copy.getparent().remove(copy)
        ids = [e.get("id") for e in slide.element.iter() if e.tag.endswith("}cNvPr")]
        assert len(ids) == len(set(ids))


def test_pictures_and_unsafe_links_are_not_followed():
    presentation = _open(
        "# T\n\n![a cell](http://127.0.0.1/x.png) [bad](file:///etc/passwd) "
        "[good](https://example.com)"
    )
    slide = presentation.slides[0]
    targets = [r.target_ref for r in slide.part.rels.values() if r.is_external]
    assert targets == ["https://example.com"]
    assert "a cell" in _text(slide.element)


@pytest.mark.parametrize(
    "markdown", ["", "---", "$$", "# \x00\x0b", "| a |\n|---|", "- \n- ", "<!-- x"]
)
def test_odd_decks_still_open(markdown):
    assert len(_open(markdown).slides) >= 1


def test_long_text_is_made_smaller_to_fit():
    bullets = "\n".join(f"- {'many words ' * 30}" for _ in range(5))
    slide = _open(f"# T\n\n{bullets}").slides[0]
    sizes = {
        int(r.get("sz"))
        for r in slide.placeholders[1]._element.iter()
        if r.tag.endswith("}rPr")
    }
    assert max(sizes) < 2250


def test_generated_decks_export():
    slide = "## Title {}\n- point\n\n<!-- Notes -->"
    deck = check_slides("\n\n---\n\n".join(slide.format(i) for i in range(6)))
    assert len(_open(deck).slides) == 6


@pytest.mark.parametrize(
    "latex, element",
    [
        (r"\frac{a}{b}", "f"),
        (r"x_i^2", "sSubSup"),
        (r"\sum_{i=1}^n i", "nary"),
        (r"\sqrt[3]{x}", "rad"),
        (r"\begin{pmatrix}1&2\\3&4\end{pmatrix}", "m"),
        (r"\begin{aligned}a&=b\\c&=d\end{aligned}", "m"),
        (r"\begin{cases}1&x>0\\0\end{cases}", "d"),
        (r"[0,1)", "d"),
        (r"\vec{v}", "acc"),
        (r"\overline{AB}", "bar"),
        (r"\lim_{x\to 0} x", "limLow"),
    ],
)
def test_formulas_become_equations(latex, element):
    formula = convert_formula(latex)
    assert formula.omml is not None
    assert next(formula.omml.iter(MATH + element), None) is not None


def test_formula_text_keeps_scripts():
    assert convert_formula(r"x_i^2 + \frac12").pieces == (
        ("x", ""),
        ("i", "sub"),
        ("2", "sup"),
        (" + 1/2", ""),
    )


@pytest.mark.parametrize("latex", [r"\ce{H2O}", r"\frac{1}", "{", ""])
def test_formula_that_is_not_understood_stays_text(latex):
    formula = convert_formula(latex)
    assert formula.omml is None
    assert formula.text.strip() == latex
