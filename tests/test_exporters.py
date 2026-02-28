import json

from src.exporters import pages_to_txt, payload_to_json
from src.schemas import ExtractedQuestion, PageExtraction, QuestionsPayload


def test_pages_to_txt_contains_page_delimiters() -> None:
    pages = [
        PageExtraction(page_number=1, text="Texto 1", char_count=7),
        PageExtraction(page_number=2, text="Texto 2", char_count=7),
    ]

    output = pages_to_txt(pages)

    assert "===== PAGE 1 =====" in output
    assert "===== PAGE 2 =====" in output


def test_payload_to_json_is_valid_schema() -> None:
    question = ExtractedQuestion(
        question_number=1,
        statement="Enunciado",
        alternatives=[],
        source_pages=[1],
        raw_block="1. Enunciado",
        confidence=0.8,
    )
    payload = QuestionsPayload.create(
        file_name="prova.pdf",
        total_pages=1,
        questions=[question],
    )

    output = payload_to_json(payload)
    data = json.loads(output)

    assert data["file_name"] == "prova.pdf"
    assert data["total_questions"] == 1
    assert data["questions"][0]["question_number"] == 1

