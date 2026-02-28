from __future__ import annotations

from src.schemas import QuestionsPayload

APPROVED_STATUSES = {"approved", "fixed"}


def filter_reviewed_payload(payload: QuestionsPayload) -> QuestionsPayload:
    filtered_questions = [
        question
        for question in payload.questions
        if question.review_status in APPROVED_STATUSES
    ]
    return QuestionsPayload.create(
        file_name=payload.file_name,
        total_pages=payload.total_pages,
        questions=filtered_questions,
    )


def ensure_has_reviewed_questions(payload: QuestionsPayload) -> None:
    if not any(q.review_status in APPROVED_STATUSES for q in payload.questions):
        raise ValueError("Nenhuma questão aprovada/fixada para exportação.")
