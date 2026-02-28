from __future__ import annotations

import re
from io import BytesIO

import fitz

from src.schemas import PageExtraction


def normalize_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def read_pdf_pages(file_bytes: bytes) -> list[PageExtraction]:
    if not file_bytes:
        raise ValueError("Arquivo PDF vazio.")

    pages: list[PageExtraction] = []

    try:
        doc = fitz.open(stream=BytesIO(file_bytes), filetype="pdf")
    except Exception as exc:  # pragma: no cover - defensive guard
        raise ValueError("Falha ao abrir o PDF.") from exc

    with doc:
        for idx, page in enumerate(doc, start=1):
            raw_text = page.get_text("text") or ""
            clean_text = normalize_text(raw_text)
            pages.append(
                PageExtraction(
                    page_number=idx,
                    text=clean_text,
                    char_count=len(clean_text),
                )
            )

    return pages

