"""
Study outputs router.

Endpoints:
- GET /study-outputs/kinds - the study outputs that can be generated
- POST /notebooks/{notebook_id}/study-outputs - generate one over selected
  sources of the notebook and save it as a note
"""

from typing import List

from fastapi import APIRouter

from api.models import NoteResponse, StudyKindResponse, StudyOutputRequest
from api.routers.notes import note_response
from open_notebook.database.repository import repo_query
from open_notebook.domain.notebook import Note, Notebook, Source
from open_notebook.exceptions import InvalidInputError
from open_notebook.study.generate import SourceText, generate_study_output
from open_notebook.study.outputs import KINDS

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
    """Generate a study output from sources in this notebook and save it as a note."""
    if request.kind not in KINDS:
        raise InvalidInputError(f"Unknown study output: {request.kind}")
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

    result = await generate_study_output(
        request.kind, sources, model_id=request.model_id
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
