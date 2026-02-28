import fitz

from src.pipeline import run_staged_pipeline


def _build_pdf_with_one_question() -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text(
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
    data = doc.tobytes()
    doc.close()
    return data


def test_staged_pipeline_pdf_builds_review_queue() -> None:
    pdf_bytes = _build_pdf_with_one_question()

    job, payload, images = run_staged_pipeline(
        job_id="job-test-1",
        file_name="test.pdf",
        source_type="pdf",
        pdf_bytes=pdf_bytes,
    )

    assert payload.total_questions == 1
    assert len(job.review_queue) == 1
    assert job.review_queue[0].status == "pending"
    assert images == {} or 1 in images


def test_staged_pipeline_marks_validation_errors_for_missing_alternatives() -> None:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Questao 01\nTexto curto\nA op1\nB op2\n")
    pdf_bytes = doc.tobytes()
    doc.close()

    job, _, _ = run_staged_pipeline(
        job_id="job-test-2",
        file_name="broken.pdf",
        source_type="pdf",
        pdf_bytes=pdf_bytes,
    )

    assert len(job.questions) == 1
    assert job.questions[0].validation_errors
