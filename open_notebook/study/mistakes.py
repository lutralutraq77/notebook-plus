"""Quiz answers and the mistakes that keep coming back.

Answers live on the quiz note, in ``study_data.attempts``: one entry per run
through the quiz, holding for each question the option chosen and how sure the
student was. Mistakes are counted from them on every read, never stored, so
deleting a quiz also takes its answers out of the count.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional, Sequence, Set

from open_notebook.database.repository import ensure_record_id, repo_query
from open_notebook.study.outputs import clean_mistake

Confidence = Literal["guess", "fairly", "certain"]

# Runs kept per quiz; the oldest go first.
MAX_ATTEMPTS = 20
# Made this often, a mistake is recurring.
RECURRING_TIMES = 2
# Later runs without the mistake (guesses don't count) that put it behind you.
RESOLVED_RUNS = 2
# Missed questions shown for each mistake, latest first.
MAX_QUESTIONS = 5


async def save_attempt(
    note_id: str,
    attempt_id: str,
    questions: Sequence[Dict[str, Any]],
    answers: Sequence[Optional[Dict[str, Any]]],
) -> List[Dict[str, Any]]:
    """Add a run to the quiz, or replace it when saved before; returns all runs.

    One UPDATE of the attempts alone: it can't undo another change to the note,
    and the note is not embedded again for every answer.
    """
    attempt = {
        "id": attempt_id,
        "at": datetime.now(timezone.utc).isoformat(),
        "score": sum(
            1 for q, a in zip(questions, answers) if a and a["choice"] == q["answer"]
        ),
        "total": len(questions),
        "answers": list(answers),
    }
    rows: List[Any] = await repo_query(
        "UPDATE $note SET study_data.attempts = array::slice(array::append("
        "(study_data.attempts ?? [])[WHERE id != $attempt.id], $attempt), $keep) "
        "RETURN VALUE study_data.attempts",
        {
            "note": ensure_record_id(note_id),
            "attempt": attempt,
            "keep": -MAX_ATTEMPTS,
        },
    )
    return rows[0] if rows else []


async def notebook_mistakes(notebook_id: str) -> List[Dict[str, Any]]:
    quizzes = await repo_query(
        "SELECT in.id AS id, in.title AS title, in.study_data AS study_data "
        "FROM artifact WHERE out = $id AND in.kind = 'quiz'",
        {"id": ensure_record_id(notebook_id)},
    )
    return count_mistakes(quizzes)


def count_mistakes(quizzes: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Every mistake made in the quizzes, the ones to work on first.

    A wrong option without a named mistake (older quizzes, weaker models)
    counts as its own mistake, "missed this question", so that missing the
    same question again still shows.
    """
    runs = [
        (str(attempt.get("at") or ""), quiz, attempt["answers"])
        for quiz in quizzes
        for attempt in (quiz.get("study_data") or {}).get("attempts") or []
        if attempt.get("answers")
    ]
    runs.sort(key=lambda run: run[0])

    found: Dict[str, Dict[str, Any]] = {}
    for at, quiz, answers in runs:
        made: Set[str] = set()
        avoided: Set[str] = set()
        questions = quiz["study_data"].get("questions") or []
        for index, (question, answer) in enumerate(zip(questions, answers)):
            if not answer:
                continue
            choice, confidence = answer["choice"], answer.get("confidence")
            named = [clean_mistake(m) for m in question.get("mistakes") or []]
            question_key = f"question:{quiz['id']}/{index}"
            if choice == question["answer"]:
                if confidence != "guess":
                    avoided.update({m["key"] for m in named if m}, {question_key})
                continue

            mistake = named[choice] if choice < len(named) else None
            key = mistake["key"] if mistake else question_key
            made.add(key)
            entry = found.setdefault(
                key, {"key": key, "times": 0, "certain": 0, "questions": []}
            )
            entry["label"] = mistake["label"] if mistake else None
            entry["times"] += 1
            entry["certain"] += confidence == "certain"
            entry["last_at"] = at
            entry["clean_runs"] = 0
            missed = {
                "note_id": str(quiz["id"]),
                "note_title": quiz.get("title"),
                "question": question["question"],
                "chosen": question["options"][choice],
                "answer": question["options"][question["answer"]],
            }
            others = [
                q
                for q in entry["questions"]
                if (q["note_id"], q["question"])
                != (missed["note_id"], missed["question"])
            ]
            entry["questions"] = [missed, *others][:MAX_QUESTIONS]
        for key in avoided - made:
            if key in found:
                found[key]["clean_runs"] += 1

    for entry in found.values():
        if entry.pop("clean_runs") >= RESOLVED_RUNS:
            entry["status"] = "resolved"
        elif entry["times"] >= RECURRING_TIMES:
            entry["status"] = "recurring"
        else:
            entry["status"] = "once"
    order = ("recurring", "once", "resolved")
    ranked = sorted(found.values(), key=lambda e: e["last_at"], reverse=True)
    ranked.sort(key=lambda e: (order.index(e["status"]), -e["times"], -e["certain"]))
    return ranked
