"""
Study outputs router.

Endpoints:
- GET /study-outputs/kinds - the study outputs that can be generated
- POST /notebooks/{notebook_id}/study-outputs - generate one over selected
  sources of the notebook and save it as a note
- PUT /notes/{note_id}/quiz-attempts/{attempt_id} - save a run through a quiz,
  after every answer
- GET /notebooks/{notebook_id}/mistakes - mistakes made in the notebook's quizzes
- GET /study-outputs/slides/theme.css - the slide deck theme (for the preview)
- GET /notes/{note_id}/slides/export?format=pdf|pptx - export a slide deck
"""

import re
from typing import List, Literal
from urllib.parse import quote

from fastapi import APIRouter, Path, Query
from fastapi.responses import Response

from api.models import (
    MistakeResponse,
    NoteResponse,
    QuizAttemptRequest,
    QuizAttemptResponse,
    StudyKindResponse,
    StudyOutputRequest,
)
from api.routers.notes import note_response
from open_notebook.database.repository import repo_query
from open_notebook.domain.notebook import Note, Notebook, Source
from open_notebook.domain.transformation import Transformation
from open_notebook.exceptions import InvalidInputError
from open_notebook.study.generate import (
    SourceText,
    generate_study_output,
    generate_transformation_note,
    known_mistakes,
)
from open_notebook.study.mistakes import notebook_mistakes, save_attempt
from open_notebook.study.outputs import KINDS
from open_notebook.study.slides import export_deck, theme_css

router = APIRouter()


@router.get("/study-outputs/kinds", response_model=List[StudyKindResponse])
async def list_study_kinds():
    """List the study outputs, with the transformation that holds each one's instructions."""
    rows = await repo_query(
        "SELECT id, output_kind, created FROM transformation "
        "WHERE output_kind != NONE ORDER BY created ASC"
    )
    by_kind: dict[str, str] = {}
    for row in rows:
        by_kind.setdefault(str(row["output_kind"]), str(row["id"]))
    return [
        StudyKindResponse(
            kind=kind.key,
            label=kind.label,
            structured=kind.structured,
            transformation_id=by_kind.get(kind.key),
        )
        for kind in KINDS.values()
    ]


@router.post("/notebooks/{notebook_id}/study-outputs", response_model=NoteResponse)
async def create_study_output(notebook_id: str, request: StudyOutputRequest):
    """Generate a study output, or run one of the user's transformations, from
    sources in this notebook, and save the result as a note."""
    transformation = None
    kind = request.kind
    if request.transformation_id:
        transformation = await Transformation.get(request.transformation_id)
        # A built-in study transformation runs as its study kind.
        if transformation.output_kind in KINDS:
            kind, transformation = transformation.output_kind, None
    elif kind not in KINDS:
        raise InvalidInputError(
            f"Unknown study output: {kind}" if kind else "Choose what to make."
        )
    notebook = await Notebook.get(notebook_id)
    in_notebook = {str(s.id) for s in await notebook.get_sources()}
    requested = list(dict.fromkeys(request.source_ids))
    outside = [sid for sid in requested if sid not in in_notebook]
    if outside:
        raise InvalidInputError(
            f"These sources are not in this notebook: {', '.join(outside)}"
        )

    sources: List[SourceText] = []
    for source_id in requested:
        source = await Source.get(source_id)
        sources.append(
            SourceText(
                id=str(source.id),
                title=source.title or "Untitled source",
                text=source.full_text or "",
            )
        )

    if transformation is not None:
        result = await generate_transformation_note(
            transformation.title or transformation.name,
            transformation.prompt,
            sources,
            model_id=request.model_id or transformation.model_id,
        )
    else:
        result = await generate_study_output(
            str(kind),
            sources,
            model_id=request.model_id,
            mistakes_to_reuse=(
                await known_mistakes(notebook_id) if kind == "quiz" else ()
            ),
        )
    note = Note(
        title=result.title,
        content=result.content,
        note_type="ai",
        kind=result.kind,
        study_data=result.data,
        source_ids=result.source_ids,
    )
    command_id = await note.save()
    await note.add_to_notebook(notebook_id)
    return note_response(note, command_id)


@router.put(
    "/notes/{note_id}/quiz-attempts/{attempt_id}",
    response_model=List[QuizAttemptResponse],
)
async def save_quiz_attempt(
    note_id: str,
    request: QuizAttemptRequest,
    attempt_id: str = Path(pattern=r"^[A-Za-z0-9_-]{1,64}$"),
):
    """Save the answers given so far in one run; returns the quiz's runs."""
    note = await Note.get(note_id)
    questions = (note.study_data or {}).get("questions")
    if note.kind != "quiz" or not questions:
        raise InvalidInputError("Only quizzes can be answered")
    if len(request.answers) != len(questions):
        raise InvalidInputError(
            f"This quiz has {len(questions)} questions, not {len(request.answers)}"
        )
    answers = [a.model_dump() if a else None for a in request.answers]
    return await save_attempt(note_id, attempt_id, questions, answers)


@router.get("/notebooks/{notebook_id}/mistakes", response_model=List[MistakeResponse])
async def list_mistakes(notebook_id: str):
    """Mistakes made in the notebook's quizzes, the ones to work on first."""
    await Notebook.get(notebook_id)
    return await notebook_mistakes(notebook_id)


@router.get("/study-outputs/slides/theme.css")
async def slides_theme():
    """The Marp theme slide decks use, so the preview matches the export."""
    return Response(content=theme_css(), media_type="text/css")


_MEDIA_TYPES = {
    "pdf": "application/pdf",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
}


@router.get("/notes/{note_id}/slides/export")
async def export_slides(
    note_id: str, format: Literal["pdf", "pptx"] = Query("pdf")
) -> Response:
    """Export a slide deck note to PDF or PowerPoint with Marp CLI."""
    note = await Note.get(note_id)
    if note.kind != "slides" or not note.content:
        raise InvalidInputError("Only slide decks can be exported")
    data = await export_deck(note.content, format)
    title = re.sub(r'[\\/:*?"<>|\s]+', " ", note.title or "slides").strip()
    filename = f"{title[:80] or 'slides'}.{format}"
    ascii_name = filename.encode("ascii", "ignore").decode() or f"slides.{format}"
    return Response(
        content=data,
        media_type=_MEDIA_TYPES[format],
        headers={
            "Content-Disposition": (
                f'attachment; filename="{ascii_name}"; '
                f"filename*=UTF-8''{quote(filename)}"
            )
        },
    )
