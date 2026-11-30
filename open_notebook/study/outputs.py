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
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from pydantic import BaseModel, Field, ValidationError, field_validator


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


class QuizQuestion(BaseModel):
    question: str = Field(min_length=1)
    options: List[str]
    answer: int
    explanation: str = ""
    source: Optional[str] = None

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


def parse_output(kind_key: str, text: str) -> Tuple[str, Optional[Dict[str, Any]]]:
    """Validate a model reply. Returns (Markdown content, structured data)."""
    kind = KINDS[kind_key]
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


def _cite(source: Optional[str]) -> str:
    return f" [{source}]" if source else ""


def render_flashcards(data: Dict[str, Any]) -> str:
    lines: List[str] = []
    for i, card in enumerate(data.get("cards", []), 1):
        lines.append(f"### {i}. {card['front']}")
        lines.append("")
        lines.append(f"{card['back']}{_cite(card.get('source'))}")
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
            f"{_cite(q.get('source'))}".rstrip()
        )
        lines.append("")
    return "\n".join(lines).strip()
