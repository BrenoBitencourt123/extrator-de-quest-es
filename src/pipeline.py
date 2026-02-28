from __future__ import annotations

from collections.abc import Callable

from src.ingest import resolve_source_type
from src.image_extractor import extract_question_images
from src.ocr import is_tesseract_available, ocr_pages
from src.pdf_reader import read_pdf_pages
from src.preprocess import preprocess_image_bytes, render_pdf_pages
from src.question_parser import extract_questions
from src.reprocess import merge_reprocessed_questions
from src.review import build_review_queue
from src.schemas import (
    ExtractionJob,
    ExtractedQuestion,
    QuestionImage,
    QuestionsPayload,
)
from src.segment import segment_questions
from src.validate import validate_questions


def run_pipeline(
    file_bytes: bytes,
    file_name: str,
    upload_fn: Callable[[int, int, bytes], str] | None = None,
) -> QuestionsPayload:
    """Executa o pipeline completo de extração: texto + imagens + upload opcional.

    Args:
        file_bytes: Conteúdo binário do PDF.
        file_name: Nome do arquivo (usado no payload de saída).
        upload_fn: Função opcional de upload. Recebe (question_number, img_index, img_bytes)
                   e retorna a URL pública da imagem. Erros são logados e não interrompem
                   o pipeline.

    Returns:
        QuestionsPayload com todas as questões e imagens associadas.
    """
    pages = read_pdf_pages(file_bytes)
    questions = extract_questions(pages)

    allowed_questions = {
        q.question_number for q in questions if q.question_number is not None
    }
    images_by_question = extract_question_images(
        file_bytes=file_bytes,
        allowed_questions=allowed_questions or None,
    )

    for question in questions:
        if question.question_number is None:
            continue

        raw_images = images_by_question.get(question.question_number, [])
        if not raw_images:
            continue

        # Imagens de questões com alternativas ficam entre enunciado e opções
        position = "after_statement" if question.alternatives else "body"

        question_images: list[QuestionImage] = []
        for idx, (_ext, img_bytes) in enumerate(raw_images, start=1):
            url = ""
            if upload_fn is not None:
                try:
                    url = upload_fn(question.question_number, idx, img_bytes)
                except Exception as exc:
                    print(
                        f"Aviso: falha no upload — questão {question.question_number}, "
                        f"imagem {idx}: {exc}"
                    )
            question_images.append(QuestionImage(url=url, position=position))

        question.images = question_images

    return QuestionsPayload.create(
        file_name=file_name,
        total_pages=len(pages),
        questions=questions,
    )


def run_staged_pipeline(
    *,
    job_id: str,
    file_name: str,
    source_type: str,
    pdf_bytes: bytes | None = None,
    screenshot_bytes: list[bytes] | None = None,
    exam_id: str | None = None,
) -> tuple[ExtractionJob, QuestionsPayload, dict[int, list[tuple[str, bytes]]]]:
    screenshot_bytes = screenshot_bytes or []
    effective_source = resolve_source_type(
        source_type,
        has_pdf=bool(pdf_bytes),
        screenshot_count=len(screenshot_bytes),
    )

    audit: dict[str, str | int | float | dict] = {
        "source_type": effective_source,
        "screenshot_count": len(screenshot_bytes),
    }

    if effective_source == "pdf":
        if not pdf_bytes:
            raise ValueError("source_type=pdf requer arquivo PDF.")
        native_pages = read_pdf_pages(pdf_bytes)
        native_char_total = sum(page.char_count for page in native_pages)
        needs_ocr_fallback = native_char_total < 100 or any(page.char_count == 0 for page in native_pages)

        if needs_ocr_fallback and is_tesseract_available():
            rendered_pages = render_pdf_pages(pdf_bytes, dpi=200)
            preprocessed = [preprocess_image_bytes(page) for page in rendered_pages]
            pages, ocr_conf = ocr_pages(preprocessed, psm=6)
            extraction_source = "pdf_ocr"
            audit["ocr_avg_confidence"] = ocr_conf
        else:
            pages = native_pages
            extraction_source = "pdf_native"
    else:
        preprocessed = [preprocess_image_bytes(image) for image in screenshot_bytes]
        pages, ocr_conf = ocr_pages(preprocessed, psm=6)
        extraction_source = "ocr"
        audit["ocr_avg_confidence"] = ocr_conf

    questions = segment_questions(
        pages,
        source_type=effective_source,
        extraction_source=extraction_source,
    )
    for question in questions:
        question.pass_number = 1

    questions = validate_questions(questions)

    if effective_source == "pdf" and pdf_bytes:
        allowed_questions = {q.question_number for q in questions if q.question_number is not None}
        images_by_question = extract_question_images(
            file_bytes=pdf_bytes,
            allowed_questions=allowed_questions or None,
        )
    else:
        images_by_question = {}

    if is_tesseract_available() and any(q.confidence_score < 0.75 for q in questions):
        if effective_source == "pdf" and pdf_bytes:
            pass2_images = [preprocess_image_bytes(page) for page in render_pdf_pages(pdf_bytes, dpi=240)]
        else:
            pass2_images = [preprocess_image_bytes(image) for image in screenshot_bytes]
        pass2_pages, ocr_conf_pass2 = ocr_pages(pass2_images, psm=4)
        pass2_questions = validate_questions(
            segment_questions(
                pass2_pages,
                source_type=effective_source,
                extraction_source="ocr_pass2",
            )
        )
        for question in pass2_questions:
            question.pass_number = 2

        questions, replaced = merge_reprocessed_questions(questions, pass2_questions)
        audit["reprocess_replaced"] = replaced
        audit["ocr_pass2_avg_confidence"] = ocr_conf_pass2

    payload = QuestionsPayload.create(
        file_name=file_name,
        total_pages=len(pages),
        questions=questions,
    )
    review_queue = build_review_queue(job_id, questions)

    total_errors = sum(len(question.validation_errors) for question in questions)
    avg_conf = round(
        (sum(question.confidence_score for question in questions) / len(questions)) if questions else 0.0,
        2,
    )

    job = ExtractionJob(
        job_id=job_id,
        source_type=effective_source,
        exam_id=exam_id,
        created_at=payload.processed_at,
        updated_at=payload.processed_at,
        current_pass=max((question.pass_number for question in questions), default=1),
        status="needs_review",
        questions=questions,
        review_queue=review_queue,
        metrics={
            "total_questions": len(questions),
            "total_errors": total_errors,
            "avg_confidence": avg_conf,
        },
        audit=audit,
    )
    return job, payload, images_by_question
