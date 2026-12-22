"""Study outputs: kinds, structured data, parsing and rendering.

A study output is generated from one or more sources and saved as a note.
Markdown kinds (study guide, FAQ, briefing) are plain Markdown in the note's
content. Structured kinds (flashcards, quiz) are JSON from the model; they are
parsed leniently, validated here, stored on the note as ``study_data``, and
rendered to readable Markdown for the note's content (so they stay searchable
and readable anywhere a note is shown).

Validation errors are short and specific, because they are sent back to the
model on the one retry.
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from pydantic import (
    BaseModel,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)


@dataclass(frozen=True)
class StudyKind:
    key: str
    label: str
    structured: bool
    # Section headings a Markdown output must contain (case-insensitive).
    required_headings: Tuple[str, ...] = ()
    # Minimum number of `###` question headings (FAQ).
    min_questions: int = 0


KINDS: Dict[str, StudyKind] = {
    k.key: k
    for k in (
        StudyKind(
            "study_guide",
            "Study guide",
            False,
            required_headings=("key terms", "short-answer", "essay"),
        ),
        StudyKind("faq", "FAQ", False, min_questions=8),
        StudyKind(
            "briefing",
            "Briefing doc",
            False,
            required_headings=("main argument", "evidence", "open questions"),
        ),
        StudyKind("flashcards", "Flashcards", True),
        StudyKind("quiz", "Quiz", True),
        StudyKind("mindmap", "Mind map", False),
        StudyKind("slides", "Slides", False),
    )
}


class StudyOutputFormatError(ValueError):
    """The model's output doesn't follow the required format."""


# ---------------------------------------------------------------------------
# Structured data
# ---------------------------------------------------------------------------

_SOURCE_ID = re.compile(r"^\[?\s*(source:[A-Za-z0-9_\-]+)\s*\]?$")


def _clean_source(value: Any) -> Optional[str]:
    if not value:
        return None
    match = _SOURCE_ID.match(str(value).strip())
    return match.group(1) if match else None


class Flashcard(BaseModel):
    front: str = Field(min_length=1)
    back: str = Field(min_length=1)
    extra: str = ""
    source: Optional[str] = None
    # Set when quoted citations are on: the supporting quote and whether it
    # was found in the source (open_notebook/utils/citations.py).
    quote: Optional[str] = None
    quote_verified: Optional[bool] = None

    @field_validator("front", "back", "extra", mode="before")
    @classmethod
    def _strip(cls, v: Any) -> str:
        return str(v or "").strip()

    @field_validator("source", mode="before")
    @classmethod
    def _source(cls, v: Any) -> Optional[str]:
        return _clean_source(v)


class FlashcardSet(BaseModel):
    cards: List[Flashcard] = Field(min_length=1)


_OPTION_PREFIX = re.compile(r"^\s*(?:\(?[A-Da-d][\).:]|[1-4][\).:])\s+")


# Kinds of mistake a wrong option can show. A key is "type:subject", except
# "misread", which has no subject, and "confusion:a/b", which has two.
MISTAKE_TYPES = (
    "confusion",
    "gap",
    "partial",
    "misconception",
    "overgen",
    "slip",
    "misread",
)
MAX_CONCEPTS = 3


def _slug(text: str) -> str:
    """Lower case, with one hyphen for each run of anything but letters and digits."""
    kept = (
        c if unicodedata.category(c)[0] in "LMN" else "-"
        for c in unicodedata.normalize("NFKC", text).lower()
    )
    return re.sub(r"-+", "-", "".join(kept)).strip("-")


def clean_mistake_key(value: Any) -> Optional[str]:
    """The key in its one canonical form, or None if it isn't a valid key.

    Quiz.ai counts repeated mistakes by key, so spelling variants of one
    mistake (case, spaces, the order of a confused pair) must become one key.
    """
    if not isinstance(value, str):
        return None
    kind, _, subject = value.partition(":")
    kind = kind.strip().lower()
    if kind not in MISTAKE_TYPES:
        return None
    if kind == "misread":
        return kind
    if kind == "confusion":
        pair = sorted({_slug(part) for part in subject.split("/")} - {""})
        if len(pair) != 2 or subject.count("/") != 1:
            return None
        return f"{kind}:{pair[0]}/{pair[1]}"
    slug = _slug(subject)
    return f"{kind}:{slug}" if slug else None


def clean_mistake(value: Any) -> Optional[Dict[str, str]]:
    """A {"key", "label"} pair, or None if either part is unusable."""
    if not isinstance(value, dict):
        return None
    key = clean_mistake_key(value.get("key"))
    label = value.get("label")
    label = " ".join(label.split()) if isinstance(label, str) else ""
    return {"key": key, "label": label} if key and label else None


class QuizQuestion(BaseModel):
    question: str = Field(min_length=1)
    options: List[str]
    answer: int
    explanation: str = ""
    # What the question tests, most important first, and the mistake behind
    # each option (None for the right one). Extras: bad values are dropped,
    # never an error, so they can't cost a weak model its one retry.
    concepts: List[str] = Field(default_factory=list)
    mistakes: List[Optional[Dict[str, str]]] = Field(default_factory=list)
    source: Optional[str] = None
    quote: Optional[str] = None
    quote_verified: Optional[bool] = None

    @field_validator("concepts", mode="before")
    @classmethod
    def _concepts(cls, v: Any) -> List[str]:
        names: Dict[str, str] = {}
        for item in [v] if isinstance(v, str) else v if isinstance(v, list) else []:
            name = " ".join(item.split()) if isinstance(item, str) else ""
            if name:
                names.setdefault(name.lower(), name)
        return list(names.values())[:MAX_CONCEPTS]

    @field_validator("mistakes", mode="before")
    @classmethod
    def _mistakes(cls, v: Any) -> List[Optional[Dict[str, str]]]:
        return [clean_mistake(item) for item in v] if isinstance(v, list) else []

    @model_validator(mode="after")
    def _align_mistakes(self) -> "QuizQuestion":
        # With another length there is no telling which option each belongs to.
        if len(self.mistakes) != len(self.options):
            self.mistakes = []
            return self
        self.mistakes[self.answer] = None
        if not any(self.mistakes):
            self.mistakes = []
        return self

    @field_validator("question", "explanation", mode="before")
    @classmethod
    def _strip(cls, v: Any) -> str:
        return str(v or "").strip()

    @field_validator("options", mode="before")
    @classmethod
    def _options(cls, v: Any) -> List[str]:
        if not isinstance(v, list):
            raise ValueError("options must be a list of 4 strings")
        options = [_OPTION_PREFIX.sub("", str(o)).strip() for o in v]
        if len(options) != 4 or not all(options):
            raise ValueError("each question needs exactly 4 non-empty options")
        if len({o.lower() for o in options}) != 4:
            raise ValueError("the 4 options must all be different")
        return options

    @field_validator("answer", mode="before")
    @classmethod
    def _answer(cls, v: Any) -> int:
        if isinstance(v, str):
            s = v.strip().upper().strip("().")
            if len(s) == 1 and s in "ABCD":
                return "ABCD".index(s)
            if s.isdigit():
                v = int(s)
        if isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= 3:
            raise ValueError("answer must be the 0-based index (0-3) of the option")
        return v

    @field_validator("source", mode="before")
    @classmethod
    def _source(cls, v: Any) -> Optional[str]:
        return _clean_source(v)


class Quiz(BaseModel):
    questions: List[QuizQuestion] = Field(min_length=1)


# Counts the prompts ask for, and what is accepted (models miscount).
FLASHCARD_RANGE = (10, 30)
FLASHCARD_ACCEPT = (5, 40)
QUIZ_COUNT = 10
QUIZ_ACCEPT = (5, 15)


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------

_FENCE = re.compile(r"```(?:json|JSON)?\s*(.*?)```", re.DOTALL)
_TRAILING_COMMA = re.compile(r",(\s*[}\]])")


def extract_json(text: str) -> Any:
    """Parse the JSON value in a model reply, tolerating fences and chatter."""
    candidates: List[str] = []
    fenced = _FENCE.search(text)
    if fenced:
        candidates.append(fenced.group(1))
    starts = [i for i in (text.find("{"), text.find("[")) if i != -1]
    if starts:
        start = min(starts)
        end = max(text.rfind("}"), text.rfind("]"))
        if end > start:
            candidates.append(text[start : end + 1])
    candidates.append(text)
    for candidate in candidates:
        for attempt in (candidate, _TRAILING_COMMA.sub(r"\1", candidate)):
            try:
                return json.loads(attempt)
            except (json.JSONDecodeError, ValueError):
                continue
    raise StudyOutputFormatError(
        "the reply is not valid JSON (no other text, no code fence; "
        'escape backslashes as \\\\ and quotes as \\")'
    )


def _first_error(error: ValidationError) -> str:
    first = error.errors()[0]
    where = ".".join(str(p) for p in first.get("loc", ()))
    message = str(first.get("msg", "invalid value")).removeprefix("Value error, ")
    return f"{where}: {message}" if where else message


def parse_flashcards(text: str) -> Dict[str, Any]:
    data = extract_json(text)
    if isinstance(data, list):
        data = {"cards": data}
    try:
        cards = FlashcardSet.model_validate(data)
    except ValidationError as e:
        raise StudyOutputFormatError(
            f'flashcards JSON is invalid at {_first_error(e)}; expected {{"cards": '
            '[{"front": "...", "back": "...", "extra": "", "source": "source:..."}]}'
        ) from e
    unique: List[Flashcard] = []
    seen = set()
    for card in cards.cards:
        key = " ".join(card.front.lower().split())
        if key not in seen:
            seen.add(key)
            unique.append(card)
    low, high = FLASHCARD_ACCEPT
    if len(unique) < low:
        raise StudyOutputFormatError(
            f"only {len(unique)} distinct cards; write "
            f"{FLASHCARD_RANGE[0]} to {FLASHCARD_RANGE[1]}"
        )
    return {"cards": [c.model_dump() for c in unique[:high]]}


def parse_quiz(text: str) -> Dict[str, Any]:
    data = extract_json(text)
    if isinstance(data, list):
        data = {"questions": data}
    try:
        quiz = Quiz.model_validate(data)
    except ValidationError as e:
        raise StudyOutputFormatError(
            f'quiz JSON is invalid at {_first_error(e)}; expected {{"questions": '
            '[{"question": "...", "options": ["a", "b", "c", "d"], "answer": 0, '
            '"explanation": "...", "source": "source:..."}]}'
        ) from e
    low, high = QUIZ_ACCEPT
    if len(quiz.questions) < low:
        raise StudyOutputFormatError(
            f"only {len(quiz.questions)} questions; write exactly {QUIZ_COUNT}"
        )
    return {"questions": [q.model_dump() for q in quiz.questions[:high]]}


def check_markdown(kind: StudyKind, text: str) -> str:
    """Validate a Markdown output; returns it trimmed of chatter before it."""
    text = text.strip()
    fenced = re.fullmatch(r"```(?:markdown|md)?\s*(.*?)```", text, re.DOTALL)
    if fenced:
        text = fenced.group(1).strip()
    first_heading = re.search(r"^#{1,3} ", text, re.MULTILINE)
    if first_heading and first_heading.start() > 0:
        preamble = text[: first_heading.start()].strip()
        # Drop a short "Here is your study guide:" line, keep real content.
        if len(preamble) < 200 and "\n" not in preamble:
            text = text[first_heading.start() :]
    if len(text) < 200:
        raise StudyOutputFormatError("the document is too short or empty")
    headings = [h.lower() for h in re.findall(r"^#{1,4} +(.+)$", text, re.MULTILINE)]
    for required in kind.required_headings:
        if not any(required in h for h in headings):
            raise StudyOutputFormatError(
                f"a section heading containing '{required.title()}' is missing"
            )
    if kind.min_questions:
        questions = re.findall(r"^### +.+$", text, re.MULTILINE)
        if len(questions) < kind.min_questions:
            raise StudyOutputFormatError(
                f"only {len(questions)} questions as '### ' headings; "
                f"write {kind.min_questions + 2}"
            )
    return text


# ---------------------------------------------------------------------------
# Mind maps and slide decks (Markdown the app renders)
# ---------------------------------------------------------------------------

_CITATION = re.compile(r"\s*\[(?:source|note|insight|source_insight):[^\]]+\]")
_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)


def _strip_fences(text: str) -> str:
    text = text.strip()
    fenced = re.fullmatch(r"```[a-zA-Z]*\s*(.*?)```", text, re.DOTALL)
    return fenced.group(1).strip() if fenced else text


def check_mindmap(text: str) -> str:
    """A nested outline: one `#` topic, `##` main ideas, bullet details."""
    text = _CITATION.sub("", _strip_fences(text))
    top = re.search(r"^# +\S", text, re.MULTILINE)
    if not top:
        raise StudyOutputFormatError("the outline must start with one '# ' topic line")
    text = text[top.start() :].strip()
    if len(re.findall(r"^# +\S", text, re.MULTILINE)) != 1:
        raise StudyOutputFormatError("use exactly one '# ' line (the topic)")
    ideas = re.findall(r"^## +\S", text, re.MULTILINE)
    if len(ideas) < 3:
        raise StudyOutputFormatError(
            f"only {len(ideas)} '## ' main ideas; write 4 to 8"
        )
    if not re.search(r"^\s*[-*+] +\S", text, re.MULTILINE):
        raise StudyOutputFormatError("add details as '- ' bullets under each main idea")
    return text


SLIDE_RANGE = (5, 25)
MAX_BULLETS = 5
DECK_FRONTMATTER = (
    "---\nmarp: true\ntheme: open-notebook\npaginate: true\nmath: mathjax\n---"
)


def split_slides(text: str) -> List[str]:
    """Slides of a Marp deck (frontmatter removed)."""
    text = _strip_fences(text)
    text = re.sub(r"\A---\s*\n(?:[A-Za-z_][\w-]*:.*\n)+---\s*\n", "", text + "\n")
    slides = re.split(r"^---\s*$", text, flags=re.MULTILINE)
    return [s.strip() for s in slides if s.strip()]


def check_slides(text: str) -> str:
    """Validate a Marp deck and give it Open Notebook's frontmatter and theme."""
    slides = split_slides(text)
    low, high = SLIDE_RANGE
    if not low <= len(slides) <= high:
        raise StudyOutputFormatError(
            f"{len(slides)} slides; write about 10, separated by lines with only ---"
        )
    cleaned: List[str] = []
    with_notes = 0
    for number, slide in enumerate(slides, 1):
        visible = _COMMENT.sub("", slide)
        if not re.search(r"^#{1,3} +\S", visible, re.MULTILINE):
            raise StudyOutputFormatError(f"slide {number} has no '# ' title")
        bullets = re.findall(r"^ ?(?:[-*+]|\d+\.) +\S", visible, re.MULTILINE)
        if len(bullets) > MAX_BULLETS:
            raise StudyOutputFormatError(
                f"slide {number} has {len(bullets)} bullet points; at most {MAX_BULLETS}"
            )
        if "<!--" in slide:
            with_notes += 1
        # Citations belong in the speaker notes, not on the slide.
        parts = re.split(r"(<!--.*?-->)", slide, flags=re.DOTALL)
        cleaned.append(
            "".join(
                part if part.startswith("<!--") else _CITATION.sub("", part)
                for part in parts
            ).strip()
        )
    if with_notes < max(1, round(len(slides) * 0.6)):
        raise StudyOutputFormatError(
            "speaker notes are missing: put them in an HTML comment "
            "<!-- like this --> at the end of each slide"
        )
    if "_class:" not in cleaned[0]:
        cleaned[0] = "<!-- _class: lead -->\n\n" + cleaned[0]
    return DECK_FRONTMATTER + "\n\n" + "\n\n---\n\n".join(cleaned) + "\n"


def parse_output(kind_key: str, text: str) -> Tuple[str, Optional[Dict[str, Any]]]:
    """Validate a model reply. Returns (Markdown content, structured data)."""
    kind = KINDS[kind_key]
    if kind_key == "mindmap":
        return check_mindmap(text), None
    if kind_key == "slides":
        return check_slides(text), None
    if kind_key == "flashcards":
        data = parse_flashcards(text)
        return render_flashcards(data), data
    if kind_key == "quiz":
        data = parse_quiz(text)
        return render_quiz(data), data
    return check_markdown(kind, text), None


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------


def _cite(item: Dict[str, Any]) -> str:
    source = item.get("source")
    if not source:
        return ""
    if item.get("quote_verified") is None:
        return f" [{source}]"
    status = "verified" if item["quote_verified"] else "unverified"
    quote = str(item.get("quote") or "").replace('"', "'").strip()
    return f' [{source} "{quote}" {status}]' if quote else f" [{source} {status}]"


def render_flashcards(data: Dict[str, Any]) -> str:
    lines: List[str] = []
    for i, card in enumerate(data.get("cards", []), 1):
        lines.append(f"### {i}. {card['front']}")
        lines.append("")
        lines.append(f"{card['back']}{_cite(card)}")
        if card.get("extra"):
            lines.append("")
            lines.append(f"*{card['extra']}*")
        lines.append("")
    return "\n".join(lines).strip()


def render_quiz(data: Dict[str, Any]) -> str:
    lines: List[str] = []
    for i, q in enumerate(data.get("questions", []), 1):
        lines.append(f"### {i}. {q['question']}")
        lines.append("")
        for j, option in enumerate(q["options"]):
            lines.append(f"- {'ABCD'[j]}. {option}")
        lines.append("")
        answer = q["answer"]
        lines.append(
            f"**Answer: {'ABCD'[answer]}.** {q.get('explanation', '')}"
            f"{_cite(q)}".rstrip()
        )
        lines.append("")
    return "\n".join(lines).strip()
