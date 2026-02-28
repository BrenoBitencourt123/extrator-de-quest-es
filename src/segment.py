from __future__ import annotations

import re

from src.question_parser import extract_questions
from src.schemas import Alternative, ExtractedQuestion, PageExtraction

_QUESTION_NO_RE = re.compile(r"(?:q(?:uest[aã]o)?\.?\s*)(\d{1,3})", re.IGNORECASE)
_ALT_RE = re.compile(r"^\s*([A-E])\s*[\)\.\-:]?\s+(.+)$")


def _fallback_single_question(page: PageExtraction) -> ExtractedQuestion:
    lines = [line.strip() for line in page.text.splitlines() if line.strip()]
    number: int | None = None
    alternatives: list[Alternative] = []
    statement_lines: list[str] = []
    reading_alternatives = False
    current_alt: Alternative | None = None

    for line in lines:
        if number is None:
            match_number = _QUESTION_NO_RE.search(line)
            if match_number:
                number = int(match_number.group(1))
                continue

        match_alt = _ALT_RE.match(line)
        if match_alt:
            reading_alternatives = True
            current_alt = Alternative(label=match_alt.group(1), text=match_alt.group(2).strip())
            alternatives.append(current_alt)
            continue

        if reading_alternatives and current_alt is not None:
            current_alt.text = f"{current_alt.text} {line}".strip()
        else:
            statement_lines.append(line)

    statement = " ".join(statement_lines).strip() or page.text.strip()
    raw_block = page.text.strip()
    confidence = 0.65 if number is not None else 0.45

    return ExtractedQuestion(
        question_number=number,
        statement=statement,
        alternatives=alternatives,
        source_pages=[page.page_number],
        raw_block=raw_block,
        confidence=confidence,
        confidence_score=confidence,
        extraction_source="ocr",
    )


def segment_questions(
    pages: list[PageExtraction],
    *,
    source_type: str,
    extraction_source: str,
) -> list[ExtractedQuestion]:
    questions = extract_questions(pages)

    if not questions and source_type == "screenshot":
        questions = [_fallback_single_question(page) for page in pages if page.text.strip()]

    for question in questions:
        question.extraction_source = extraction_source
        if question.confidence_score <= 0:
            question.confidence_score = question.confidence

    return questions
