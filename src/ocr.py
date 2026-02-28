from __future__ import annotations

import io

from PIL import Image

from src.schemas import PageExtraction

try:
    import pytesseract
except Exception:  # pragma: no cover - optional dependency
    pytesseract = None


def is_tesseract_available() -> bool:
    return pytesseract is not None


def ocr_image_text(
    image_bytes: bytes,
    *,
    lang: str = "por+eng",
    psm: int = 6,
) -> tuple[str, float]:
    if pytesseract is None:
        return "", 0.0

    image = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    config = f"--psm {psm}"

    text = pytesseract.image_to_string(image, lang=lang, config=config) or ""
    data = pytesseract.image_to_data(
        image,
        lang=lang,
        config=config,
        output_type=pytesseract.Output.DICT,
    )
    confidences: list[float] = []
    for conf in data.get("conf", []):
        try:
            value = float(conf)
        except (TypeError, ValueError):
            continue
        if value >= 0:
            confidences.append(value)

    mean_conf = (sum(confidences) / len(confidences) / 100.0) if confidences else 0.0
    return text.strip(), round(max(0.0, min(1.0, mean_conf)), 2)


def ocr_pages(
    images: list[bytes],
    *,
    lang: str = "por+eng",
    psm: int = 6,
) -> tuple[list[PageExtraction], float]:
    pages: list[PageExtraction] = []
    per_page_conf: list[float] = []

    for idx, image_bytes in enumerate(images, start=1):
        text, conf = ocr_image_text(image_bytes, lang=lang, psm=psm)
        pages.append(
            PageExtraction(
                page_number=idx,
                text=text,
                char_count=len(text),
            )
        )
        per_page_conf.append(conf)

    avg_conf = (sum(per_page_conf) / len(per_page_conf)) if per_page_conf else 0.0
    return pages, round(avg_conf, 2)
