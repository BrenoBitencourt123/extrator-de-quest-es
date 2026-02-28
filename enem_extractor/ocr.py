"""
Etapa G — OCR
Extrai texto de cada região (stem e alternativas).

Para PDFs digitais: usa os text_lines já coletados pelo PyMuPDF (sem OCR).
Para PDFs escaneados ou regiões sem texto: usa pytesseract como fallback.

Normaliza o texto ao final.
"""
from __future__ import annotations

import logging
from typing import Any

import numpy as np

from .models import BlockContent, PageRect
from .options import BlockRegion
from .utils.text_utils import clean_option_text, join_lines, normalize_text

logger = logging.getLogger(__name__)


def extract_text_for_region(
    region: BlockRegion,
    role: str,  # "stem" | "A" | "B" | "C" | "D" | "E"
    pages: list[dict[str, Any]],
    use_ocr_fallback: bool = False,
) -> str:
    """
    Extrai texto da região usando os text_lines do PyMuPDF.
    Se não houver texto e use_ocr_fallback=True, roda pytesseract.
    """
    # --- Texto direto do PyMuPDF ---
    if region.text_lines:
        lines_text = [tl.text for tl in region.text_lines]
        raw = "\n".join(lines_text)
        text = normalize_text(raw)

        # Remover marcador da alternativa do início
        if role in {"A", "B", "C", "D", "E"}:
            text = clean_option_text(text, role)

        if text.strip():
            return text

    # --- Fallback OCR ---
    if use_ocr_fallback:
        text = _ocr_region(region, pages)
        if role in {"A", "B", "C", "D", "E"}:
            text = clean_option_text(text, role)
        return text

    return ""


def _ocr_region(region: BlockRegion, pages: list[dict[str, Any]]) -> str:
    """Roda pytesseract na região e retorna texto normalizado."""
    try:
        import pytesseract
        import cv2
    except ImportError:
        logger.warning("[ocr] pytesseract não disponível")
        return ""

    page_img = pages[region.page - 1]["image"]
    h, w = page_img.shape[:2]

    x0 = max(0, region.col_x_start)
    x1 = min(w, region.col_x_end)
    y0 = max(0, region.y_start)
    y1 = min(h, region.y_end)

    if x0 >= x1 or y0 >= y1:
        return ""

    crop = page_img[y0:y1, x0:x1]
    gray = cv2.cvtColor(crop, cv2.COLOR_RGB2GRAY)
    _, binary = cv2.threshold(gray, 180, 255, cv2.THRESH_BINARY)

    text = pytesseract.image_to_string(
        binary,
        lang="por",
        config="--psm 6 --oem 3",
    )
    return normalize_text(text)


def build_block_content(
    region: BlockRegion,
    role: str,
    pages: list[dict[str, Any]],
    image_assets: list[Any],  # list[ImageAsset]
    use_ocr_fallback: bool = False,
) -> BlockContent:
    """
    Constrói um BlockContent (texto + imagens) para stem ou alternativa.
    """
    text = extract_text_for_region(region, role, pages, use_ocr_fallback)

    return BlockContent(
        text=text,
        images=image_assets,
        bbox=region.page_rect,
    )
