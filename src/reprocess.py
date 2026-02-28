from __future__ import annotations

from src.schemas import ExtractedQuestion


def is_low_confidence(question: ExtractedQuestion, threshold: float = 0.75) -> bool:
    return bool(question.validation_errors) or question.confidence_score < threshold


def merge_reprocessed_questions(
    original: list[ExtractedQuestion],
    reprocessed: list[ExtractedQuestion],
    *,
    threshold: float = 0.75,
) -> tuple[list[ExtractedQuestion], int]:
    reprocessed_by_number = {
        q.question_number: q for q in reprocessed if q.question_number is not None
    }
    replaced = 0
    merged: list[ExtractedQuestion] = []

    for item in original:
        candidate = None
        if item.question_number is not None:
            candidate = reprocessed_by_number.get(item.question_number)

        should_try_replace = is_low_confidence(item, threshold=threshold) and candidate is not None
        if should_try_replace and candidate and candidate.confidence_score >= item.confidence_score:
            candidate.pass1_confidence = item.confidence_score
            candidate.pass2_confidence = candidate.confidence_score
            candidate.pass_number = max(item.pass_number, candidate.pass_number, 2)
            candidate.warnings = list(candidate.warnings) + ["reprocessed_from_pass1"]
            merged.append(candidate)
            replaced += 1
            continue

        merged.append(item)

    return merged, replaced
