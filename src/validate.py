from __future__ import annotations

from src.schemas import ExtractedQuestion

EXPECTED_LABELS = ["A", "B", "C", "D", "E"]


def _ordered_labels(question: ExtractedQuestion) -> list[str]:
    return [alt.label for alt in question.alternatives]


def validate_questions(
    questions: list[ExtractedQuestion],
) -> list[ExtractedQuestion]:
    seen_numbers: set[int] = set()

    for question in questions:
        errors: list[str] = []
        warnings: list[str] = []

        if question.question_number is None:
            errors.append("missing_question_number")
        elif question.question_number in seen_numbers:
            errors.append("duplicate_question_number")
        else:
            seen_numbers.add(question.question_number)

        if not question.statement.strip():
            errors.append("empty_statement")

        labels = _ordered_labels(question)
        if not labels:
            errors.append("missing_alternatives:A,B,C,D,E")
        if labels and labels != sorted(labels):
            errors.append("alternatives_out_of_order")
        if labels and len(labels) != len(set(labels)):
            errors.append("duplicate_alternative_label")
        if labels and labels != EXPECTED_LABELS:
            missing = [label for label in EXPECTED_LABELS if label not in labels]
            if missing:
                errors.append(f"missing_alternatives:{','.join(missing)}")

        if not question.source_pages:
            warnings.append("missing_source_pages")

        score = question.confidence if question.confidence > 0 else 0.5
        score -= 0.25 * len(errors)
        score -= 0.05 * len(warnings)
        score = max(0.0, min(1.0, score))

        question.validation_errors = errors
        question.warnings = warnings
        question.confidence_score = round(score, 2)
        question.review_status = "pending"

    return questions
