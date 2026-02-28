from __future__ import annotations

from src.schemas import Alternative, ExtractedQuestion, ReviewTask


def build_review_queue(job_id: str, questions: list[ExtractedQuestion]) -> list[ReviewTask]:
    tasks: list[ReviewTask] = []
    for question in questions:
        reasons = [*question.validation_errors, *question.warnings]
        tasks.append(
            ReviewTask(
                job_id=job_id,
                question_number=question.question_number,
                status=question.review_status,
                confidence_score=question.confidence_score,
                reasons=reasons,
                pass_number=question.pass_number,
                extraction_source=question.extraction_source,
            )
        )
    return tasks


def apply_review_status(
    questions: list[ExtractedQuestion],
    *,
    question_number: int,
    status: str,
    statement: str | None = None,
    alternatives: list[tuple[str, str]] | None = None,
) -> bool:
    for question in questions:
        if question.question_number != question_number:
            continue
        if statement is not None:
            question.statement = statement
        if alternatives is not None:
            question.alternatives = [
                Alternative(label=label, text=text) for label, text in alternatives
            ]
        question.review_status = status  # type: ignore[assignment]
        return True
    return False
