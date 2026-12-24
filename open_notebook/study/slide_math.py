"""LaTeX formulas as native PowerPoint equations (Office Math, OMML).

latex2mathml reads the LaTeX; this module turns its MathML into OMML, and into
a plain Unicode line for programs that don't show PowerPoint equations.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from html import unescape
from typing import Iterable, List, Optional, Sequence, Tuple
from xml.etree.ElementTree import Element

from latex2mathml.converter import convert_to_element
from loguru import logger
from lxml import etree

M = "http://schemas.openxmlformats.org/officeDocument/2006/math"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"

_NARY = set("∑∏∐∫∬∭∮∯∰⋃⋂⋁⋀⨁⨂")
_INTEGRALS = set("∫∬∭∮∯∰")
_RELATIONS = set("=≠<>≤≥≈≡∼≃≅∝→←↔⇒⇐⇔⟹⟸⟺∈∉⊂⊆⊃⊇,;")
_OPEN, _CLOSE = set("([{⟨⌊⌈"), set(")]}⟩⌋⌉")
_SAME = set("|∥‖")
# MathML's stand-alone accents, and the combining characters OMML wants.
_ACCENTS = {
    "^": "\u0302",
    "ˆ": "\u0302",
    "~": "\u0303",
    "˜": "\u0303",
    "∼": "\u0303",
    "˙": "\u0307",
    "¨": "\u0308",
    "→": "\u20d7",
    "ˇ": "\u030c",
    "´": "\u0301",
    "`": "\u0300",
    "˘": "\u0306",
}
_BARS = set("¯‾―_\u0305\u0332")
_BRACES = set("⏞⏟")
_FUNCTIONS = set(
    "sin cos tan cot sec csc sinh cosh tanh coth arcsin arccos arctan ln log lg "
    "exp lim max min sup inf det dim ker deg gcd arg hom Pr limsup liminf".split()
)
# Marks in the plain line: start of a subscript, of a superscript, and the end
_SUB, _SUP, _END = "\ue001", "\ue002", "\ue000"
# Zero-width space: PowerPoint draws a dotted box for an empty argument.
_EMPTY = "\u200b"


@dataclass(frozen=True)
class Formula:
    """One formula: its equation (None if the LaTeX isn't understood) and its text."""

    omml: Optional[etree._Element]
    # The same on one line, in pieces: text and "", "sub" or "sup"
    pieces: Tuple[Tuple[str, str], ...]
    # Height in lines of text, to leave enough room on the slide.
    lines: float

    @property
    def text(self) -> str:
        return "".join(text for text, _ in self.pieces)


# ---------------------------------------------------------------------------
# MathML helpers
# ---------------------------------------------------------------------------


def _text(node: Element) -> str:
    # latex2mathml leaves symbols as character references.
    return unescape(node.text or "").replace("\xa0", " ")


def _flat(nodes: Iterable[Element]) -> List[Element]:
    """Children with the grouping that has no meaning of its own removed."""
    result: List[Element] = []
    for node in nodes:
        if node.tag in ("mrow", "mstyle", "mpadded", "math", "mphantom"):
            children = _flat(node)
            # \left( ... \right) stays one unit so it can grow with its content.
            if children and children[0].get("form") == "prefix":
                group = Element("fenced")
                group.extend(children)
                result.append(group)
            else:
                result.extend(children)
        else:
            result.append(node)
    return result


def _operator(node: Optional[Element]) -> str:
    """The symbol of an operator, also when it is the only thing in a group."""
    if node is None:
        return ""
    flat = _flat([node])
    return _text(flat[0]).strip() if len(flat) == 1 and flat[0].tag == "mo" else ""


def _is_nary(node: Element) -> bool:
    if node.tag in ("munder", "mover", "munderover", "msub", "msup", "msubsup"):
        return _operator(node[0]) in _NARY
    return _operator(node) in _NARY


# ---------------------------------------------------------------------------
# MathML to OMML
# ---------------------------------------------------------------------------


def _m(tag: str, *children: etree._Element, **attributes: str) -> etree._Element:
    node = etree.Element(f"{{{M}}}{tag}")
    for key, value in attributes.items():
        node.set(f"{{{M}}}{key}", value)
    node.extend(children)
    return node


def _run(text: str, upright: bool = False) -> etree._Element:
    run = _m("r")
    if upright:
        run.append(_m("rPr", _m("sty", val="p")))
    properties = etree.SubElement(run, f"{{{A}}}rPr", lang="en-US")
    properties.set("i", "0" if upright else "1")
    etree.SubElement(properties, f"{{{A}}}latin", typeface="Cambria Math")
    content = _m("t")
    content.text = text
    run.append(content)
    return run


def _argument(tag: str, nodes: Iterable[Element]) -> etree._Element:
    children = _omml(_flat(nodes))
    return _m(tag, *(children or [_run(_EMPTY)]))


def _token(node: Element, following: Optional[Element]) -> etree._Element:
    text = _text(node)
    if node.tag == "mtext":
        return _run(text, upright=True)
    text = text.strip()
    if len(text) > 1 and text.isalpha():
        # A function name needs a gap before its argument, unless that is "(".
        gap = following is not None and _operator(following) not in {"(", "[", "\u2061"}
        return _run(text + ("\u2009" if gap else ""), upright=True)
    return _run(text, upright=node.tag == "mn")


def _delimited(
    opening: str, closing: str, content: Sequence[Element]
) -> etree._Element:
    properties = _m("dPr", _m("begChr", val=opening), _m("endChr", val=closing))
    return _m("d", properties, _argument("e", content))


def _fenced(node: Element) -> etree._Element:
    children = list(node)
    opening, content, closing = _text(children[0]).strip(), children[1:], ""
    if content and content[-1].get("form") == "postfix":
        closing = _text(content.pop()).strip()
    return _delimited(opening.strip("."), closing.strip("."), content)


def _table(node: Element) -> etree._Element:
    rows = [list(row) for row in node]
    width = max((len(row) for row in rows), default=1)
    columns = _m("mcs")
    for index in range(width):
        cell = next((row[index] for row in rows if index < len(row)), None)
        align = cell.get("columnalign", "center") if cell is not None else "center"
        align = align if align in ("left", "right") else "center"
        columns.append(
            _m("mc", _m("mcPr", _m("count", val="1"), _m("mcJc", val=align)))
        )
    matrix = _m("m", _m("mPr", _m("plcHide", val="1"), columns))
    for row in rows:
        cells = [_argument("e", cell) for cell in row]
        cells += [_argument("e", []) for _ in range(width - len(row))]
        matrix.append(_m("mr", *cells))
    return matrix


def _nary(node: Element, operand: Sequence[Element]) -> etree._Element:
    symbol = _operator(node[0] if len(node) else node)
    lower: List[Element] = []
    upper: List[Element] = []
    if node.tag in ("munder", "msub"):
        lower = [node[1]]
    elif node.tag in ("mover", "msup"):
        upper = [node[1]]
    elif node.tag in ("munderover", "msubsup"):
        lower, upper = [node[1]], [node[2]]
    side = symbol in _INTEGRALS and not node.tag.startswith("mu")
    properties = _m(
        "naryPr",
        _m("chr", val=symbol),
        _m("limLoc", val="subSup" if side else "undOvr"),
        _m("subHide", val="0" if lower else "1"),
        _m("supHide", val="0" if upper else "1"),
    )
    return _m(
        "nary",
        properties,
        _argument("sub", lower),
        _argument("sup", upper),
        _argument("e", operand),
    )


def _over_under(node: Element) -> etree._Element:
    """munder, mover and munderover that aren't sums or integrals."""
    base = [node[0]]
    if node.tag == "munderover":
        lower = _m("limLow", _argument("e", base), _argument("lim", [node[1]]))
        return _m("limUpp", _m("e", lower), _argument("lim", [node[2]]))
    mark = _operator(node[1])
    above = node.tag == "mover"
    if mark in _BARS:
        position = _m("barPr", _m("pos", val="top" if above else "bot"))
        return _m("bar", position, _argument("e", base))
    if above and mark in _ACCENTS:
        accent = _m("accPr", _m("chr", val=_ACCENTS[mark]))
        return _m("acc", accent, _argument("e", base))
    if mark in _BRACES:
        properties = _m(
            "groupChrPr",
            _m("chr", val=mark),
            _m("pos", val="top" if above else "bot"),
            _m("vertJc", val="bot" if above else "top"),
        )
        return _m("groupChr", properties, _argument("e", base))
    tag = "limUpp" if above else "limLow"
    return _m(tag, _argument("e", base), _argument("lim", [node[1]]))


def _closing(nodes: Sequence[Element], start: int) -> Optional[int]:
    """Index of the bracket that closes the one at `start`.

    Any closing bracket counts, so that [0, 1) is found too. Bars open and
    close with the same sign, so they pair with the next one.
    """
    opening = _operator(nodes[start])
    depth = 0
    for index in range(start, len(nodes)):
        symbol = _operator(nodes[index])
        if opening in _SAME:
            if index > start and symbol == opening:
                return index
        elif symbol in _OPEN:
            depth += 1
        elif symbol in _CLOSE:
            depth -= 1
            if depth == 0:
                return index
    return None


def _omml(nodes: Sequence[Element]) -> List[etree._Element]:
    result: List[etree._Element] = []
    index = 0
    while index < len(nodes):
        node = nodes[index]
        following = nodes[index + 1] if index + 1 < len(nodes) else None
        index += 1
        tag = node.tag
        if _is_nary(node):
            # The operand runs up to the next relation: sum of ... = ...
            end = index
            while end < len(nodes) and _operator(nodes[end]) not in _RELATIONS:
                end += 1
            result.append(_nary(node, nodes[index:end]))
            index = end
        elif tag == "mo" and _operator(node) in _SAME | _OPEN:
            close = _closing(nodes, index - 1)
            if close is None or close == index:
                result.append(_token(node, following))
            else:
                result.append(
                    _delimited(
                        _operator(node), _operator(nodes[close]), nodes[index:close]
                    )
                )
                index = close + 1
        elif tag in ("mi", "mn", "mo", "mtext", "ms"):
            if _text(node):
                result.append(_token(node, following))
        elif tag == "mspace":
            result.append(_run(" ", upright=True))
        elif tag == "fenced":
            result.append(_fenced(node))
        elif tag == "mfrac":
            fraction = _m("f")
            if node.get("linethickness") == "0":
                fraction.append(_m("fPr", _m("type", val="noBar")))
            fraction.append(_argument("num", [node[0]]))
            fraction.append(_argument("den", [node[1]]))
            result.append(fraction)
        elif tag == "msqrt":
            hidden = _m("radPr", _m("degHide", val="1"))
            result.append(_m("rad", hidden, _m("deg"), _argument("e", node)))
        elif tag == "mroot":
            result.append(
                _m("rad", _argument("deg", [node[1]]), _argument("e", [node[0]]))
            )
        elif tag in ("msub", "msup", "msubsup"):
            if tag == "msub" and _operator(node[0]) in _FUNCTIONS:
                # lim, max and the like carry their condition underneath.
                result.append(
                    _m("limLow", _argument("e", [node[0]]), _argument("lim", [node[1]]))
                )
                result.append(_run("\u2009", upright=True))
                continue
            shape = {"msub": "sSub", "msup": "sSup", "msubsup": "sSubSup"}[tag]
            script = _m(shape, _argument("e", [node[0]]))
            if tag != "msup":
                script.append(_argument("sub", [node[1]]))
            if tag != "msub":
                script.append(_argument("sup", [node[-1]]))
            result.append(script)
        elif tag in ("munder", "mover", "munderover"):
            result.append(_over_under(node))
        elif tag == "mtable":
            result.append(_table(node))
        elif tag == "menclose":
            result.extend(_omml(_flat(node)))
        else:
            raise ValueError(f"unsupported MathML element <{tag}>")
    return result


# ---------------------------------------------------------------------------
# MathML to one line of text
# ---------------------------------------------------------------------------


def _script(mark: str, node: Element) -> str:
    return f"{mark}{_plain([node]).strip()}{_END}"


def _pieces(line: str) -> Tuple[Tuple[str, str], ...]:
    pieces: List[Tuple[str, str]] = []
    open_marks: List[str] = []
    for part in re.split(f"([{_SUB}{_SUP}{_END}])", line):
        if part == _END:
            open_marks.pop()
        elif part in (_SUB, _SUP):
            open_marks.append("sub" if part == _SUB else "sup")
        elif part:
            # A script on a script stays at the first one's height.
            pieces.append((part, open_marks[0] if open_marks else ""))
    return tuple(pieces)


def _group(text: str) -> str:
    return text if re.fullmatch(rf"[\w.{_SUB}{_SUP}{_END}]+", text) else f"({text})"


def _plain(nodes: Iterable[Element]) -> str:
    parts: List[str] = []
    for node in _flat(nodes):
        tag = node.tag
        if tag in ("mi", "mn", "mo", "mtext", "ms"):
            text = _text(node)
            symbol = text.strip()
            if tag == "mo" and symbol in _RELATIONS | set("+−±×·") | {"-"}:
                text = f"{symbol} " if symbol in ",;" else f" {symbol} "
            elif symbol in _FUNCTIONS:
                text = f"{symbol} "
            parts.append(text)
        elif tag == "mspace":
            parts.append(" ")
        elif tag == "mfrac":
            top, bottom = _plain([node[0]]), _plain([node[1]])
            if node.get("linethickness") == "0":
                parts.append(f"{top} over {bottom}")
            else:
                parts.append(f"{_group(top)}/{_group(bottom)}")
        elif tag == "msqrt":
            parts.append(f"√{_group(_plain(node))}")
        elif tag == "mroot":
            parts.append(f"{_script(_SUP, node[1])}√{_group(_plain([node[0]]))}")
        elif tag in ("msub", "msup", "msubsup", "munder", "mover", "munderover"):
            base = _plain([node[0]]).strip()
            over = tag in ("msup", "mover")
            mark = _operator(node[1])
            if over and mark in _ACCENTS and tag == "mover":
                parts.append(base + _ACCENTS[mark])
                continue
            if mark in _BARS | _BRACES:
                parts.append(base + ("\u0305" if len(base) == 1 else ""))
                continue
            if not over:
                base += _script(_SUB, node[1])
            if over or len(node) == 3:
                base += _script(_SUP, node[-1])
            spaced = _is_nary(node) or _plain([node[0]]).strip() in _FUNCTIONS
            parts.append(base + (" " if spaced else ""))
        elif tag == "mtable":
            rows = [", ".join(_plain(cell).strip() for cell in row) for row in node]
            parts.append("; ".join(rows))
        else:
            parts.append(_plain(node))
    return re.sub(r" {2,}", " ", "".join(parts))


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

_ALIGNED = re.compile(
    r"\\(begin|end)\{(?:aligned|align\*?|split|gathered|gather\*?|eqnarray\*?)\}"
)


def _height(nodes: Iterable[Element]) -> float:
    """Rough height in lines of text."""
    height = 1.0
    for node in nodes:
        if node.tag == "mtable":
            own = sum(max(1.2, _height(row.iter())) for row in node)
        elif node.tag == "mfrac":
            own = _height(node[0].iter()) + _height(node[1].iter())
        elif node.tag in ("munder", "mover", "munderover") and _is_nary(node):
            own = 2.4
        elif _is_nary(node) or node.tag in ("munder", "munderover"):
            own = 1.7
        else:
            own = 1.0
        height = max(height, own)
    return height


def convert_formula(latex: str) -> Formula:
    """Convert one formula. LaTeX that isn't understood is kept as text."""
    latex = latex.strip()
    try:
        source = _ALIGNED.sub(
            lambda m: r"\begin{array}{rl}" if m[1] == "begin" else r"\end{array}", latex
        )
        root = convert_to_element(source)
        for node in root.iter():
            # An unknown command comes through as an identifier such as "\ce".
            if (node.text or "").lstrip().startswith("\\") and node.tag != "mtext":
                raise ValueError(f"unknown command {node.text}")
        nodes = _flat([root])
        equation = _m("oMath", *_omml(nodes))
        pieces = _pieces(_plain(nodes).strip())
        if not len(equation) or not pieces:
            raise ValueError("nothing to show")
        return Formula(equation, pieces, _height(root.iter()))
    except Exception as e:  # any parser failure: the slide still needs its text
        logger.debug(f"Formula kept as text: {type(e).__name__}: {e}")
        return Formula(None, ((latex or " ", ""),), 1.0)
