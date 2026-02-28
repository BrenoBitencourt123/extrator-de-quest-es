from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.exporters import pages_to_txt, payload_to_json
from src.image_extractor import extract_question_images, save_question_images
from src.pdf_reader import read_pdf_pages
from src.question_parser import extract_questions
from src.schemas import QuestionsPayload


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyze ENEM PDF and extract questions.")
    parser.add_argument("pdf_path", help="Path to PDF file.")
    parser.add_argument(
        "--output-dir",
        default="outputs",
        help="Directory to save txt/json/images.",
    )
    args = parser.parse_args()

    pdf_path = Path(args.pdf_path)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    file_bytes = pdf_path.read_bytes()
    pages = read_pdf_pages(file_bytes)
    questions = extract_questions(pages)
    payload = QuestionsPayload.create(pdf_path.name, len(pages), questions)

    allowed = {q.question_number for q in questions if q.question_number is not None}
    images_by_question = extract_question_images(file_bytes, allowed_questions=allowed)
    saved_images = save_question_images(images_by_question, output_dir / "images")

    (output_dir / "extracted_text.txt").write_text(pages_to_txt(pages), encoding="utf-8")
    (output_dir / "questions.json").write_text(payload_to_json(payload), encoding="utf-8")

    print(f"PDF: {pdf_path}")
    print(f"Pages: {len(pages)}")
    print(f"Questions: {len(questions)}")
    print(f"Images: {len(saved_images)}")
    print(f"Output dir: {output_dir.resolve()}")


if __name__ == "__main__":
    main()
