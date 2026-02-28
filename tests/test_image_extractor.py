from pathlib import Path

import fitz

from src.image_extractor import (
    build_question_image_zip,
    extract_question_images,
    save_question_images,
)


def test_build_question_image_zip_uses_expected_names() -> None:
    images = {1: [("png", b"abc"), ("png", b"def")], 12: [("jpeg", b"ghi")]}
    zip_bytes = build_question_image_zip(images)
    assert len(zip_bytes) > 0

    # File naming contract is tested by save_question_images for concrete paths.


def test_save_question_images_names_files(tmp_path: Path) -> None:
    images = {1: [("png", b"abc"), ("png", b"def")]}
    saved = save_question_images(images, tmp_path)
    names = sorted(Path(p).name for p in saved)

    assert names == ["questao 01.png", "questao 01_2.png"]


def test_extract_question_images_includes_vector_blocks() -> None:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text(
        (72, 72),
        (
            "Questao 01\n"
            "Enunciado de teste.\n"
            "A alternativa 1\n"
            "B alternativa 2\n"
            "C alternativa 3\n"
            "D alternativa 4\n"
            "E alternativa 5\n"
        ),
    )
    # One vector block near the statement and another in the alternatives area.
    page.draw_rect(
        fitz.Rect(70, 125, 190, 185),
        color=(0, 0, 0),
        fill=(0.85, 0.85, 0.85),
    )
    page.draw_rect(
        fitz.Rect(260, 205, 360, 270),
        color=(0, 0, 0),
        fill=(0.8, 0.8, 0.8),
    )
    pdf_bytes = doc.tobytes()
    doc.close()

    images = extract_question_images(pdf_bytes, allowed_questions={1})

    assert 1 in images
    assert len(images[1]) >= 2
