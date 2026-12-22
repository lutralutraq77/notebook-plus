"""Quiz answers with confidence, and the mistakes counted from them."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from open_notebook.study import mistakes as m

MIX = {"key": "confusion:affect/effect", "label": "You mix up affect and effect"}


def question(text="Q?", mistakes=(None, MIX, None, None)):
    return {
        "question": text,
        "options": ["right", "mixed up", "wrong", "also wrong"],
        "answer": 0,
        "mistakes": list(mistakes),
    }


def said(choice, confidence="fairly"):
    return {"choice": choice, "confidence": confidence}


def quiz(*runs, note_id="note:a", questions=None):
    """A quiz with one run per (time, answers) pair."""
    return {
        "id": note_id,
        "title": f"Quiz {note_id}",
        "study_data": {
            "questions": questions or [question()],
            "attempts": [{"at": at, "answers": answers} for at, answers in runs],
        },
    }


def test_the_same_mistake_is_counted_across_quizzes():
    [entry] = m.count_mistakes(
        [
            quiz(("2026-01-02", [said(1, "certain")])),
            quiz(("2026-01-01", [said(1)]), note_id="note:b"),
        ]
    )
    assert entry["key"] == MIX["key"]
    assert entry["label"] == MIX["label"]
    assert entry["status"] == "recurring"
    assert (entry["times"], entry["certain"]) == (2, 1)
    assert entry["last_at"] == "2026-01-02"
    assert [q["note_id"] for q in entry["questions"]] == ["note:a", "note:b"]
    assert entry["questions"][0]["chosen"] == "mixed up"
    assert entry["questions"][0]["answer"] == "right"


def test_a_question_missed_twice_is_listed_once():
    [entry] = m.count_mistakes([quiz(("1", [said(1)]), ("2", [said(1)]))])
    assert entry["times"] == 2
    assert len(entry["questions"]) == 1


def test_a_wrong_option_without_a_mistake_counts_by_question():
    old = question(mistakes=())
    entries = m.count_mistakes(
        [quiz(("1", [said(1), said(2)]), ("2", [said(3), None]), questions=[old, old])]
    )
    assert [(e["label"], e["status"], e["times"]) for e in entries] == [
        (None, "recurring", 2),
        (None, "once", 1),
    ]


@pytest.mark.parametrize(
    "later, status",
    [
        ([said(0)], "recurring"),
        ([said(0), said(0, "certain")], "resolved"),
        # A lucky guess is no proof.
        ([said(0), said(0, "guess")], "recurring"),
        # Another wrong answer isn't either, and a relapse starts over.
        ([said(0), said(2)], "recurring"),
        ([said(0), said(1), said(0)], "recurring"),
    ],
)
def test_right_answers_put_a_mistake_behind_you(later, status):
    answers = [said(1), said(1), *later]
    runs = [(str(i), [a]) for i, a in enumerate(answers)]
    entries = {e["key"]: e for e in m.count_mistakes([quiz(*runs)])}
    assert entries[MIX["key"]]["status"] == status


def test_a_run_that_makes_the_mistake_is_not_a_clean_one():
    two = [question("Q1"), question("Q2")]
    runs = [(str(i), [said(1), said(0)]) for i in range(3)]
    [entry] = m.count_mistakes([quiz(*runs, questions=two)])
    assert (entry["status"], entry["times"]) == ("recurring", 3)


def test_order_is_what_to_work_on_first():
    keys = ["gap:once", "gap:often", "gap:sure", "gap:past"]
    named = [
        question(k, [None, {"key": k, "label": f"You miss {k}"}, None, None])
        for k in keys
    ]
    runs = [
        ("1", [said(1), said(1), said(1, "certain"), said(1)]),
        ("2", [None, said(1), said(1), said(0)]),
        ("3", [None, None, None, said(0)]),
    ]
    entries = m.count_mistakes([quiz(*runs, questions=named)])
    assert [e["key"] for e in entries] == [
        "gap:sure",
        "gap:often",
        "gap:once",
        "gap:past",
    ]


def test_scores_saved_before_answers_were_recorded_are_ignored():
    old = quiz()
    old["study_data"]["attempts"] = [{"score": 3, "total": 10, "at": "1"}]
    assert m.count_mistakes([old, {"id": "note:x", "study_data": None}]) == []


@pytest.fixture
def client():
    from fastapi.testclient import TestClient

    from api.main import app

    return TestClient(app)


def put(client, note, answers, attempt="run-1"):
    with patch("api.routers.study.Note.get", AsyncMock(return_value=note)):
        return client.put(
            f"/api/notes/note:a/quiz-attempts/{attempt}", json={"answers": answers}
        )


def test_saving_a_run_scores_it_and_keeps_unanswered_questions(client):
    note = MagicMock(kind="quiz", study_data={"questions": [question()] * 3})

    async def stored(query, params):
        return [[params["attempt"]]]

    with patch.object(m, "repo_query", stored):
        response = put(client, note, [said(0), said(1, "guess"), None])
    assert response.status_code == 200, response.text
    [attempt] = response.json()
    assert (attempt["id"], attempt["score"], attempt["total"]) == ("run-1", 1, 3)
    assert attempt["answers"] == [said(0), said(1, "guess"), None]


@pytest.mark.parametrize(
    "kind, answers, attempt, status",
    [
        ("flashcards", [said(0)], "run-1", 400),
        ("quiz", [said(0), said(0)], "run-1", 400),
        ("quiz", [said(4)], "run-1", 422),
        ("quiz", [said(0, "maybe")], "run-1", 422),
        ("quiz", [said(0)], "bad id", 422),
    ],
)
def test_bad_runs_are_refused(client, kind, answers, attempt, status):
    note = MagicMock(kind=kind, study_data={"questions": [question()]})
    assert put(client, note, answers, attempt).status_code == status
