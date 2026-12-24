"""Slide decks (Marp Markdown) as PowerPoint files, made in Python.

The browser draws the preview and prints the PDF. PowerPoint files are built
here: real titles, bullets, tables and equations that can be edited, with the
speaker notes. Nothing is downloaded: the deck is model-generated, so a picture
in it becomes its description.
"""

from __future__ import annotations

import asyncio
import copy
import io
import re
import unicodedata
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from lxml import etree
from markdown_it import MarkdownIt
from markdown_it.rules_block import StateBlock
from markdown_it.rules_inline import StateInline
from markdown_it.token import Token
from pptx import Presentation
from pptx.oxml.ns import qn
from pptx.util import Emu

from open_notebook.study.slide_math import Formula, M, convert_formula

THEME_PATH = Path(__file__).resolve().parent / "marp" / "open-notebook.css"


def theme_css() -> str:
    return THEME_PATH.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# Markdown to slides
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Span:
    text: str
    bold: bool = False
    italic: bool = False
    code: bool = False
    strike: bool = False
    link: str = ""
    formula: Optional[Formula] = None


@dataclass
class Paragraph:
    # text, bullet, number, heading, quote, code or math
    kind: str
    spans: List[Span]
    level: int = 0
    number: int = 1


@dataclass
class Table:
    rows: List[List[List[Span]]]


@dataclass
class Slide:
    title: List[Span] = field(default_factory=list)
    lead: bool = False
    blocks: List[Union[Paragraph, Table]] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)


def _inline_math(state: StateInline, silent: bool) -> bool:
    source, start = state.src, state.pos
    if source[start] != "$":
        return False
    fence = "$$" if source.startswith("$$", start) else "$"
    begin = start + len(fence)
    end = source.find(fence, begin)
    while end > 0 and source[end - 1] == "\\":
        end = source.find(fence, end + 1)
    if end <= begin or end + len(fence) > state.posMax:
        return False
    after = source[end + 1 : end + 2]
    if fence == "$" and (
        source[begin].isspace() or source[end - 1].isspace() or after.isdigit()
    ):
        return False  # an amount of money, not maths
    if not silent:
        token = state.push("math", "", 0)
        token.content = source[begin:end]
    state.pos = end + len(fence)
    return True


def _block_math(state: StateBlock, start: int, end: int, silent: bool) -> bool:
    def line(number: int) -> str:
        return state.src[
            state.bMarks[number] + state.tShift[number] : state.eMarks[number]
        ].strip()

    if state.is_code_block(start) or not line(start).startswith("$$"):
        return False
    content = [line(start)[2:]]
    last = start
    while not content[-1].endswith("$$"):
        last += 1
        if last >= end:
            return False
        content.append(line(last))
    content[-1] = content[-1][:-2]
    if any("$$" in part for part in content):
        return False
    if not silent:
        token = state.push("math_block", "", 0)
        token.content = "\n".join(content)
        token.map = [start, last + 1]
    state.line = last + 1
    return True


def _parser() -> MarkdownIt:
    parser = MarkdownIt("commonmark").enable(["table", "strikethrough"])
    parser.inline.ruler.before("escape", "math", _inline_math)
    parser.block.ruler.before(
        "fence", "math_block", _block_math, {"alt": ["paragraph", "list", "blockquote"]}
    )
    return parser


_FRONTMATTER = re.compile(
    r"\A\s*---[ \t]*\n(?:[A-Za-z_][\w-]*:.*\n)+---[ \t]*(?:\n|\Z)"
)
_ILLEGAL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")
_COMMENT = re.compile(r"<!--(.*?)-->", re.DOTALL)
_DIRECTIVE = re.compile(
    r"_?(?:class|paginate|header|footer|color|background\w*|theme|style|size|math|"
    r"marp|headingDivider|lang|transition)\s*:"
)


def _read_comment(slide: Slide, comment: str) -> None:
    """A comment holds either Marp settings for the slide or speaker notes."""
    lines = [line.strip() for line in comment.strip().splitlines() if line.strip()]
    if lines and all(_DIRECTIVE.match(line) for line in lines):
        if any(re.match(r"_?class\s*:.*\blead\b", line) for line in lines):
            slide.lead = True
    elif lines:
        slide.notes.append(comment.strip())


def _read_html(slide: Slide, html: str) -> str:
    """Take the comments out of raw HTML; what is left shows as text, as in Marp."""
    for comment in _COMMENT.findall(html):
        _read_comment(slide, comment)
    rest = _COMMENT.sub("", html)
    return re.sub(r"<br\s*/?>", "\n", rest, flags=re.IGNORECASE)


def _spans(slide: Slide, tokens: Sequence[Token]) -> List[Span]:
    spans: List[Span] = []
    style = Span("")
    depth = {"strong": 0, "em": 0, "s": 0}
    for token in tokens:
        kind = token.type
        name, _, side = kind.rpartition("_")
        if name in depth:
            depth[name] += 1 if side == "open" else -1
            style = replace(
                style,
                bold=depth["strong"] > 0,
                italic=depth["em"] > 0,
                strike=depth["s"] > 0,
            )
        elif kind == "link_open":
            target = str(token.attrGet("href") or "")
            safe = re.match(r"(?:https?|mailto):", target, re.IGNORECASE)
            style = replace(style, link=target if safe else "")
        elif kind == "link_close":
            style = replace(style, link="")
        elif kind == "math":
            formula = convert_formula(token.content)
            spans.append(replace(style, text=formula.text, formula=formula))
        elif kind == "code_inline":
            spans.append(replace(style, text=token.content, code=True))
        elif kind in ("softbreak", "hardbreak"):
            spans.append(replace(style, text="\n"))
        elif kind == "image":
            if token.content:
                spans.append(replace(style, text=token.content, italic=True))
        elif kind == "html_inline":
            text = _read_html(slide, token.content)
            if text:
                spans.append(replace(style, text=text))
        elif token.content:
            spans.append(replace(style, text=token.content))
    while spans and not spans[-1].text.strip():
        spans.pop()
    return spans


def parse_deck(markdown: str) -> List[Slide]:
    """Read a Marp deck the way Marp does: a horizontal rule starts a slide."""
    text = _ILLEGAL.sub("", markdown.replace("\r\n", "\n").replace("\r", "\n"))
    tokens = _parser().parse(_FRONTMATTER.sub("", text, count=1))
    slides = [Slide()]
    # One entry per open list: [ordered, number of the current item]
    lists: List[List[Any]] = []
    fresh_item = False
    quotes = 0
    table: Optional[Table] = None

    def add(kind: str, spans: List[Span]) -> None:
        nonlocal fresh_item
        if not spans:
            return
        level, number = max(len(lists) - 1, 0), 1
        if lists and kind == "text":
            if fresh_item:
                ordered, count = lists[-1]
                kind, number = ("number", count) if ordered else ("bullet", 1)
            else:
                level = len(lists)  # more text in an item: indented, no bullet
        elif quotes and kind == "text":
            kind = "quote"
        fresh_item = False
        slides[-1].blocks.append(Paragraph(kind, spans, level, number))

    for index, token in enumerate(tokens):
        slide, kind = slides[-1], token.type
        if kind == "hr" and token.level == 0:
            slides.append(Slide())
        elif kind in ("bullet_list_open", "ordered_list_open"):
            start = int(token.attrGet("start") or 1)
            lists.append([kind.startswith("ordered"), start - 1])
        elif kind in ("bullet_list_close", "ordered_list_close"):
            lists.pop()
        elif kind == "list_item_open":
            lists[-1][1] += 1
            fresh_item = True
        elif kind == "blockquote_open":
            quotes += 1
        elif kind == "blockquote_close":
            quotes -= 1
        elif kind == "table_open":
            table = Table([])
            slide.blocks.append(table)
        elif kind == "table_close":
            table = None
        elif kind == "tr_open" and table is not None:
            table.rows.append([])
        elif kind == "inline":
            spans = _spans(slide, token.children or [])
            if table is not None:
                table.rows[-1].append(spans)
            elif tokens[index - 1].type == "heading_open":
                if slide.title:
                    add("heading", spans)
                else:
                    slide.title = spans
            else:
                add("text", spans)
        elif kind in ("fence", "code_block"):
            add("code", [Span(token.content.rstrip("\n"), code=True)])
        elif kind == "math_block":
            formula = convert_formula(token.content)
            add("math", [Span(formula.text, formula=formula)])
        elif kind == "html_block":
            text = _read_html(slide, token.content).strip()
            add("text", [Span(text)] if text else [])
    return [s for s in slides if s.title or s.blocks or s.notes] or [Slide()]


# ---------------------------------------------------------------------------
# Measuring (all in pixels of the 1280 x 720 slide the preview uses)
# ---------------------------------------------------------------------------

WIDTH, HEIGHT = 1280, 720
LEFT, TOP, BOTTOM = 84, 56, 652
INNER = WIDTH - 2 * LEFT
INDENT = 36
LINE = 1.25
CODE_PADDING = 14
CELL_PADDING = 10
EMU_PER_PIXEL = 9525
MIN_SCALE = 0.4

# Font size and the space before a paragraph, as a share of that size
_SIZES: Dict[str, Tuple[float, float]] = {
    "text": (30, 0.35),
    "bullet": (30, 0.35),
    "number": (30, 0.35),
    "heading": (36, 0.5),
    "quote": (30, 0.5),
    "code": (24, 0.0),
    "math": (30, 0.5),
    "lead": (32, 0.35),
}


def _char_width(char: str) -> float:
    """Width of a character in Arial, as a share of the font size (roughly)."""
    if char in "iljtfrI.,:;'|!()[]/ ":
        return 0.31
    if unicodedata.east_asian_width(char) in "WF":
        return 1.0
    if unicodedata.combining(char):
        return 0.0
    if char in "mwMW@%—":
        return 0.88
    return 0.68 if char.isupper() else 0.55


def _line_count(spans: Sequence[Span], size: float, width: float) -> float:
    """Height of a paragraph in lines, wrapped at spaces like a word processor."""
    total = 0.0
    text = "".join(span.text for span in spans)
    bold = 1.07 if spans and all(span.bold for span in spans) else 1.0
    code = all(span.code for span in spans)
    for line in text.split("\n"):
        lines, used = 1, 0.0
        for word in re.findall(r"\S+\s*|\s+", line):
            wide = sum(0.6 if code else _char_width(c) for c in word) * size * bold
            if used and used + wide > width:
                lines, used = lines + 1, 0.0
            if wide > width:
                lines += int((used + wide) // width)
                wide = (used + wide) % width
                used = 0.0
            used += wide
        total += lines
    tall = max((s.formula.lines for s in spans if s.formula), default=1.0)
    return total + max(0.0, tall - 1.0)


def _paragraph_height(paragraph: Paragraph, scale: float, width: float) -> float:
    base, before = _SIZES[paragraph.kind]
    size = base * scale
    if paragraph.kind in ("bullet", "number"):
        width -= INDENT * (paragraph.level + 1)
    else:
        width -= INDENT * paragraph.level
    if paragraph.kind == "code":
        width -= 2 * CODE_PADDING
    return (
        _line_count(paragraph.spans, size, max(width, 60)) * size * LINE + before * size
    )


def _table_layout(table: Table, scale: float) -> Tuple[List[float], List[float]]:
    """Column widths and row heights."""
    size = _SIZES["text"][0] * 0.8 * scale
    columns = max(len(row) for row in table.rows)
    wanted = [40.0] * columns
    for row in table.rows:
        for index, cell in enumerate(row):
            text = "".join(span.text for span in cell)
            longest = max((sum(map(_char_width, p)) for p in text.split("\n")))
            wanted[index] = max(
                wanted[index], longest * size * 1.1 + 2 * CELL_PADDING + 4
            )
    total = sum(wanted)
    if total > INNER:
        # Narrow columns keep their width; the wide ones share what is left.
        fair = INNER / columns
        narrow = sum(w for w in wanted if w <= fair)
        wide = sum(w for w in wanted if w > fair)
        wanted = [
            w if w <= fair else max(60.0, w * (INNER - narrow) / wide) for w in wanted
        ]
        wanted = [w * INNER / sum(wanted) for w in wanted]
    heights = []
    for row in table.rows:
        lines = [
            _line_count(cell, size, max(wanted[i] - 2 * CELL_PADDING, 20))
            for i, cell in enumerate(row)
        ]
        heights.append(max(lines, default=1) * size * LINE + CELL_PADDING)
    return wanted, heights


# Neighbouring paragraphs share a text box; the rest have their own.
_OWN_BOX = ("code", "math")
Group = Union[List[Paragraph], Table]


def _groups(blocks: Sequence[Union[Paragraph, Table]]) -> List[Group]:
    groups: List[Group] = []
    for block in blocks:
        if isinstance(block, Table):
            if block.rows and any(block.rows):
                groups.append(block)
        elif (
            groups
            and isinstance(groups[-1], list)
            and block.kind not in _OWN_BOX
            and groups[-1][-1].kind not in _OWN_BOX
        ):
            groups[-1].append(block)
        else:
            groups.append([block])
    return groups


GAP = 14


def _group_height(group: Group, scale: float) -> float:
    if isinstance(group, Table):
        return sum(_table_layout(group, scale)[1])
    height = sum(_paragraph_height(p, scale, INNER) for p in group)
    return height + (2 * CODE_PADDING if group[0].kind == "code" else 0)


def _fit(groups: Sequence[Group], available: float) -> float:
    """The largest text scale at which everything fits."""
    scale = 1.0
    while scale > MIN_SCALE:
        needed = sum(_group_height(g, scale) + GAP * scale for g in groups)
        if needed <= available:
            break
        scale -= 0.05
    return scale


# ---------------------------------------------------------------------------
# Slides to PowerPoint
# ---------------------------------------------------------------------------

A14 = "http://schemas.microsoft.com/office/drawing/2010/main"
MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"
_COLOURS = {
    "dk1": "1D2621",
    "lt1": "FBFAF6",
    "dk2": "234A37",
    "lt2": "ECEAE2",
    "accent1": "5B8F6F",
    "accent2": "46524B",
    "hlink": "2F6B4C",
    "folHlink": "46524B",
}
FONT, CODE_FONT = "Arial", "Courier New"


def _emu(pixels: float) -> Emu:
    return Emu(int(round(pixels * EMU_PER_PIXEL)))


def _points(pixels: float) -> str:
    """Font size attribute: hundredths of a point."""
    return str(int(round(pixels * 0.75 * 2)) * 50)


def _sub(parent: Any, tag: str, **attributes: str) -> Any:
    return etree.SubElement(parent, qn(tag), **attributes)


def _fill(parent: Any, colour: str) -> None:
    _sub(_sub(parent, "a:solidFill"), "a:schemeClr", val=colour)


def _style_template(presentation: Any) -> None:
    """Give python-pptx's built-in 4:3 template our size, colours and type."""
    presentation.slide_width = _emu(WIDTH)
    presentation.slide_height = _emu(HEIGHT)
    master = presentation.slide_master
    for owner in (master, *master.slide_layouts):
        for element in owner.element.iter(qn("a:off"), qn("a:ext")):
            for name in ("x", "cx"):
                if element.get(name):
                    element.set(name, str(int(element.get(name)) * 4 // 3))

    theme = next(
        r.target_part for r in master.part.rels.values() if "theme" in r.reltype
    )
    root = etree.fromstring(theme.blob)
    for name, colour in _COLOURS.items():
        for element in root.iter(qn(f"a:{name}")):
            for child in list(element):
                element.remove(child)
            _sub(element, "a:srgbClr", val=colour)
    for scheme in root.iter(qn("a:majorFont"), qn("a:minorFont")):
        scheme.find(qn("a:latin")).set("typeface", FONT)
    theme._blob = etree.tostring(
        root, xml_declaration=True, encoding="UTF-8", standalone=True
    )

    styles = master.element.find(qn("p:txStyles"))
    title = styles.find(qn("p:titleStyle")).find(qn("a:lvl1pPr"))
    title.set("algn", "l")
    run = title.find(qn("a:defRPr"))
    run.set("sz", _points(44))
    run.set("b", "1")
    run.find(qn("a:solidFill")).find(qn("a:schemeClr")).set("val", "tx2")
    for level in range(1, 10):
        body = styles.find(qn("p:bodyStyle")).find(qn(f"a:lvl{level}pPr"))
        body.set("marL", str(_emu(INDENT * level)))
        body.set("indent", str(-_emu(INDENT)))
        for old in body.findall(qn("a:buFont")) + body.findall(qn("a:buChar")):
            body.remove(old)
        run = body.find(qn("a:defRPr"))
        run.set("sz", _points(_SIZES["text"][0]))
        colour = etree.Element(qn("a:buClr"))
        _sub(colour, "a:schemeClr", val="accent1")
        font = etree.Element(qn("a:buFont"), typeface=FONT)
        character = etree.Element(qn("a:buChar"), char="•")
        for element in (colour, font, character):
            run.addprevious(element)


class _Writer:
    """Fills one slide's shapes."""

    def __init__(self, slide: Any):
        self.slide = slide
        # The plain text of every equation, in document order, per shape
        self.fallbacks: List[Formula] = []

    def spans(
        self,
        paragraph: Any,
        spans: Sequence[Span],
        size: Optional[float],
        colour: str = "",
        bold: Optional[bool] = None,
        display: bool = False,
    ) -> None:
        for span in spans:
            if span.formula is not None and span.formula.omml is not None:
                self.equation(paragraph, span.formula, size, colour, display)
                continue
            for index, text in enumerate(span.text.split("\n")):
                if index:
                    _sub(paragraph, "a:br")
                if text:
                    self.run(paragraph, replace(span, text=text), size, colour, bold)

    def run(
        self,
        paragraph: Any,
        span: Span,
        size: Optional[float],
        colour: str,
        bold: Optional[bool],
    ) -> None:
        run = _sub(paragraph, "a:r")
        properties = _sub(run, "a:rPr", lang="en-US")
        if size:
            properties.set("sz", _points(size))
        if span.bold or bold:
            properties.set("b", "1")
        if span.italic:
            properties.set("i", "1")
        if span.strike:
            properties.set("strike", "sngStrike")
        if colour or span.bold:
            _fill(properties, colour or "tx2")
        if span.code:
            _sub(properties, "a:latin", typeface=CODE_FONT)
            _sub(properties, "a:cs", typeface=CODE_FONT)
        if span.link:
            relation = self.slide.part.relate_to(
                span.link,
                "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink",
                is_external=True,
            )
            _sub(properties, "a:hlinkClick").set(qn("r:id"), relation)
        _sub(run, "a:t").text = span.text

    def equation(
        self,
        paragraph: Any,
        formula: Formula,
        size: Optional[float],
        colour: str,
        display: bool,
    ) -> None:
        holder = etree.SubElement(paragraph, f"{{{A14}}}m", nsmap={"a14": A14, "m": M})
        parent = holder
        if display:
            parent = etree.SubElement(holder, f"{{{M}}}oMathPara")
            properties = etree.SubElement(parent, f"{{{M}}}oMathParaPr")
            etree.SubElement(properties, f"{{{M}}}jc").set(f"{{{M}}}val", "center")
        equation: Any = copy.deepcopy(formula.omml)
        parent.append(equation)
        for properties in equation.iter(qn("a:rPr")):
            if size:
                properties.set("sz", _points(size))
            if colour:
                _fill(properties, colour)
                properties.insert(0, properties[-1])
        self.fallbacks.append(formula)

    def finish(self, element: Any) -> None:
        """Pair a shape that has equations with a copy that has them as text.

        PowerPoint only reads equations inside such a pair, and programs that
        don't know them show the copy.
        """
        formulas, self.fallbacks = self.fallbacks, []
        if not formulas:
            return
        plain = copy.deepcopy(element)
        for holder, formula in zip(list(plain.iter(f"{{{A14}}}m")), formulas):
            source = holder.find(f".//{qn('a:rPr')}")
            for text, script in formula.pieces:
                run = etree.Element(qn("a:r"))
                properties = _sub(run, "a:rPr", lang="en-US")
                if source is not None:
                    if source.get("sz"):
                        properties.set("sz", source.get("sz"))
                    for fill in source.findall(qn("a:solidFill")):
                        properties.append(copy.deepcopy(fill))
                if script:
                    properties.set("baseline", "30000" if script == "sup" else "-25000")
                _sub(run, "a:t").text = text
                holder.addprevious(run)
            holder.getparent().remove(holder)
        pair = etree.Element(f"{{{MC}}}AlternateContent", nsmap={"mc": MC})
        element.getparent().replace(element, pair)
        choice = etree.SubElement(pair, f"{{{MC}}}Choice", nsmap={"a14": A14})
        choice.set("Requires", "a14")
        choice.append(element)
        etree.SubElement(pair, f"{{{MC}}}Fallback").append(plain)

    def text_body(self, shape: Any, anchor: str = "t", padding: float = 0) -> Any:
        body = shape._element.txBody
        properties = body.find(qn("a:bodyPr"))
        for child in list(properties):
            properties.remove(child)
        properties.set("wrap", "square")
        properties.set("anchor", anchor)
        for side in ("lIns", "tIns", "rIns", "bIns"):
            properties.set(side, str(_emu(padding)))
        _sub(properties, "a:normAutofit")
        for paragraph in body.findall(qn("a:p")):
            body.remove(paragraph)
        return body


def _place(shape: Any, top: float, height: float) -> None:
    shape.left, shape.top = _emu(LEFT), _emu(top)
    shape.width, shape.height = _emu(INNER), _emu(height)


def _spacing(properties: Any, before: float) -> None:
    line = _sub(properties, "a:lnSpc")
    _sub(line, "a:spcPct", val="100000")
    space = _sub(properties, "a:spcBef")
    _sub(space, "a:spcPts", val=_points(before))


def _write_paragraphs(
    writer: _Writer,
    body: Any,
    paragraphs: Sequence[Paragraph],
    scale: float,
    lead: bool,
) -> None:
    previous: Optional[Paragraph] = None
    starts: Dict[int, int] = {}
    for item in paragraphs:
        size, before = _SIZES["lead" if lead and item.kind == "text" else item.kind]
        size *= scale
        paragraph = _sub(body, "a:p")
        properties = _sub(paragraph, "a:pPr")
        if item.kind in ("bullet", "number"):
            properties.set("lvl", str(min(item.level, 8)))
            properties.set("marL", str(_emu(INDENT * (item.level + 1))))
            properties.set("indent", str(-_emu(INDENT)))
        else:
            properties.set("marL", str(_emu(INDENT * item.level)))
            properties.set("indent", "0")
        properties.set("algn", "ctr" if item.kind == "math" else "l")
        _spacing(properties, 0 if previous is None else before * size)
        if item.kind == "number":
            # PowerPoint counts by itself; a list that was interrupted by other
            # text has to be told where to go on.
            goes_on = previous is not None and previous.kind in ("number", "bullet")
            if item.number == 1 or not goes_on or item.level not in starts:
                starts[item.level] = item.number
            colour = _sub(properties, "a:buClr")
            _sub(colour, "a:schemeClr", val="accent1")
            _sub(properties, "a:buFont", typeface="+mj-lt")
            numbering = _sub(properties, "a:buAutoNum", type="arabicPeriod")
            if starts[item.level] > 1:
                numbering.set("startAt", str(starts[item.level]))
        elif item.kind == "bullet":
            colour = _sub(properties, "a:buClr")
            _sub(colour, "a:schemeClr", val="accent1")
            _sub(properties, "a:buFont", typeface=FONT)
            _sub(properties, "a:buChar", char="•")
        else:
            _sub(properties, "a:buNone")
        colour_name = ""
        if item.kind == "heading":
            colour_name = "tx2"
        elif item.kind == "quote" or lead:
            colour_name = "accent2"
        writer.spans(
            paragraph,
            item.spans,
            size,
            colour_name,
            bold=item.kind == "heading",
            display=item.kind == "math",
        )
        previous = item


def _write_table(writer: _Writer, table: Table, top: float, scale: float) -> None:
    widths, heights = _table_layout(table, scale)
    size = _SIZES["text"][0] * 0.8 * scale
    frame = writer.slide.shapes.add_table(
        len(table.rows),
        len(widths),
        _emu(LEFT),
        _emu(top),
        _emu(sum(widths)),
        _emu(sum(heights)),
    )
    grid = frame.table
    for index, width in enumerate(widths):
        grid.columns[index].width = _emu(width)
    for row_index, row in enumerate(table.rows):
        grid.rows[row_index].height = _emu(heights[row_index])
        for column in range(len(widths)):
            cell = grid.cell(row_index, column)
            cell.margin_left = cell.margin_right = _emu(CELL_PADDING)
            cell.margin_top = cell.margin_bottom = _emu(CELL_PADDING / 2)
            body = cell._tc.txBody
            for paragraph in body.findall(qn("a:p")):
                body.remove(paragraph)
            paragraph = _sub(body, "a:p")
            header = row_index == 0
            writer.spans(
                paragraph,
                row[column] if column < len(row) else [],
                size,
                "bg1" if header else "tx1",
                bold=header,
            )
    writer.finish(frame._element)


def _write_slide(presentation: Any, content: Slide) -> None:
    layout = presentation.slide_layouts[0 if content.lead else 1]
    slide = presentation.slides.add_slide(layout)
    writer = _Writer(slide)
    title, body_shape = slide.placeholders[0], slide.placeholders[1]
    groups = _groups(content.blocks)

    title_size = 64.0 if content.lead else 44.0
    while title_size > 28 and _line_count(content.title, title_size * 1.07, INNER) > 2:
        title_size -= 4
    title_height = 0.0
    if content.title:
        lines = _line_count(content.title, title_size * 1.07, INNER)
        title_height = lines * title_size * LINE + 6

    # The line under the title, and the space around it
    rule = 28.0 if content.title else 0.0
    available = BOTTOM - TOP - title_height - rule
    scale = _fit(groups, available)
    top = float(TOP)
    if content.lead:
        used = sum(_group_height(g, scale) + GAP * scale for g in groups)
        top += max(0.0, (available - used) / 2)

    if content.title:
        _place(title, top, title_height)
        paragraph = _sub(writer.text_body(title, anchor="b"), "a:p")
        properties = _sub(paragraph, "a:pPr", algn="l")
        _spacing(properties, 0)
        writer.spans(paragraph, content.title, title_size, "tx2", bold=True)
        writer.finish(title._element)
        top += title_height + 6
        line = slide.shapes.add_connector(
            1, _emu(LEFT), _emu(top), _emu(LEFT + INNER), _emu(top)
        )
        line.name = "Title line"
        line._element.remove(line._element.find(qn("p:style")))  # has a shadow
        line.line.width = _emu(5 if content.lead else 3)
        _fill(line.line._get_or_add_ln(), "accent1")
        top += rule - 6
    else:
        title._element.getparent().remove(title._element)

    body_used = False
    for group in groups:
        height = _group_height(group, scale)
        if isinstance(group, Table):
            _write_table(writer, group, top, scale)
        else:
            code = group[0].kind == "code"
            if group[0].kind in _OWN_BOX or body_used:
                shape = slide.shapes.add_textbox(0, 0, 0, 0)
            else:
                shape, body_used = body_shape, True
            _place(shape, top, height)
            body = writer.text_body(shape, padding=CODE_PADDING if code else 0)
            if code:
                shape.fill.solid()
                shape.fill.fore_color.theme_color = 16  # MSO_THEME_COLOR.BACKGROUND_2
            _write_paragraphs(writer, body, group, scale, content.lead)
            writer.finish(shape._element)
        top += height + GAP * scale
    if not body_used:
        body_shape._element.getparent().remove(body_shape._element)

    _page_number(slide)
    if content.notes:
        slide.notes_slide.notes_text_frame.text = "\n\n".join(content.notes)


def _page_number(slide: Any) -> None:
    box = slide.shapes.add_textbox(
        _emu(WIDTH - LEFT - 100), _emu(HEIGHT - 52), _emu(100), _emu(28)
    )
    box.name = "Slide number"
    properties = box._element.nvSpPr.find(qn("p:nvPr"))
    _sub(properties, "p:ph", type="sldNum", sz="quarter", idx="12")
    paragraph = box._element.txBody.find(qn("a:p"))
    _sub(paragraph, "a:pPr", algn="r")
    number = _sub(
        paragraph, "a:fld", id="{B6F15528-21DE-4FAA-801E-634DDDAF4B2B}", type="slidenum"
    )
    run = _sub(number, "a:rPr", lang="en-US", sz=_points(18))
    _fill(run, "accent2")
    _sub(number, "a:t").text = str(
        slide.part.package.presentation_part.presentation.slides.index(slide) + 1
    )


def build_pptx(markdown: str, title: str = "") -> bytes:
    presentation = Presentation()
    _style_template(presentation)
    for slide in parse_deck(markdown):
        _write_slide(presentation, slide)
    properties = presentation.core_properties
    properties.title = _ILLEGAL.sub("", title)[:255]
    properties.author = properties.last_modified_by = "Notebook+"
    output = io.BytesIO()
    presentation.save(output)
    return output.getvalue()


async def export_pptx(markdown: str, title: str = "") -> bytes:
    """A slide deck as an editable PowerPoint file."""
    return await asyncio.to_thread(build_pptx, markdown, title)
