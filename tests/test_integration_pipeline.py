import fitz

from src.exporters import pages_to_txt, payload_to_json
from src.pdf_reader import read_pdf_pages
from src.question_parser import extract_questions
from src.schemas import QuestionsPayload


def _build_integration_pdf() -> bytes:
    doc = fitz.open()
    page1 = doc.new_page()
    page1.insert_text(
        (72, 72),
        (
            "Questao 01\n"
            "Qual e a capital do Brasil?\n"
            "A Rio de Janeiro\n"
            "B Brasilia\n"
            "C Sao Paulo\n"
            "D Salvador\n"
            "E Curitiba\n"
        ),
    )
    page2 = doc.new_page()
    page2.insert_text(
        (72, 72),
        (
            "Questao 02\n"
            "Quanto e 2 + 2?\n"
            "A 2\n"
            "B 3\n"
            "C 4\n"
            "D 5\n"
            "E 6\n"
        ),
    )
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def test_full_pipeline_runs_and_generates_outputs() -> None:
    pdf_bytes = _build_integration_pdf()

    pages = read_pdf_pages(pdf_bytes)
    questions = extract_questions(pages)
    payload = QuestionsPayload.create("enem.pdf", len(pages), questions)
    txt_output = pages_to_txt(pages)
    json_output = payload_to_json(payload)

    assert len(pages) > 0
    assert len(questions) == 2
    assert "===== PAGE 1 =====" in txt_output
    assert '"total_pages": 2' in json_output
