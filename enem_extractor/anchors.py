"""
Etapa C — Anchor Detection
Encontra padrões 'Questão N' no PDF para marcar início de cada questão.

Usa PyMuPDF text extraction (principal).
Fallback: pytesseract (opcional, para PDFs escaneados).
"""
from __future__ import annotations

import logging
import re
from typing import Any

from .models import Anchor, Rect
from .columns import col_for_x

logger = logging.getLogger(__name__)

# Aceita "Questão 91", "Questao 91", "QUESTÃO 91" etc.
_ANCHOR_RE = re.compile(r"Quest[aã]o\s+(\d{1,3})", re.IGNORECASE)


def find_anchors(
    pages: list[dict[str, Any]],
    col_infos: list[dict],
    use_ocr_fallback: bool = False,
) -> list[Anchor]:
    """
    Encontra todas as âncoras de questão em todas as páginas.
    Retorna lista ordenada por (page, col, y).
    """
    anchors: list[Anchor] = []

    for page_data, col_info in zip(pages, col_infos):
        page_num = page_data["page_num"]
        scale = page_data["scale"]
        text_dict = page_data["text_dict"]
        header_h = col_info["header_h"]
        footer_y = col_info["footer_y"]
        split_x = col_info["split_x"]

        found = _anchors_from_text_dict(
            text_dict, page_num, scale, split_x, header_h, footer_y
        )

        # Fallback OCR apenas se habilitado explicitamente (para PDFs escaneados)
        if not found and use_ocr_fallback:
            logger.debug(
                f"[anchors] Página {page_num}: sem âncoras via texto, tentando OCR..."
            )
            found = _anchors_from_ocr(
                page_data["image"], page_num, col_info
            )

        anchors.extend(found)

    anchors = _dedup_anchors(anchors)
    anchors.sort(key=lambda a: (a.page, a.col, a.y_page))
    logger.info(f"[anchors] {len(anchors)} âncora(s) encontrada(s)")
    return anchors


def _anchors_from_text_dict(
    text_dict: dict,
    page_num: int,
    scale: float,
    split_x: int,
    header_h: int,
    footer_y: int,
) -> list[Anchor]:
    """Extrai âncoras a partir do dict de texto do PyMuPDF."""
    anchors: list[Anchor] = []

    for block in text_dict.get("blocks", []):
        if block.get("type") != 0:
            continue

        for line in block.get("lines", []):
            # Reconstruir texto da linha
            line_text = "".join(
                span["text"] for span in line.get("spans", [])
            )
            match = _ANCHOR_RE.search(line_text)
            if not match:
                continue

            q_num = int(match.group(1))

            # Converter bbox para pixels
            bbox = line.get("bbox")
            if not bbox:
                continue

            x0 = int(bbox[0] * scale)
            y0 = int(bbox[1] * scale)
            x1 = int(bbox[2] * scale)
            y1 = int(bbox[3] * scale)

            # Ignorar header/footer
            if y0 < header_h or y0 > footer_y:
                continue

            col = col_for_x(x0, split_x)
            rect = Rect(x0, y0, x1 - x0, y1 - y0)

            anchor = Anchor(
                question_number=q_num,
                page=page_num,
                col=col,
                y_page=y0,
                x_page=x0,
                bbox_page=rect,
            )
            anchors.append(anchor)
            logger.debug(
                f"[anchors] Q{q_num} | página {page_num} | col {col} | y={y0}"
            )

    return anchors


def _anchors_from_ocr(
    image: "np.ndarray",  # noqa: F821
    page_num: int,
    col_info: dict,
) -> list[Anchor]:
    """
    Fallback: encontra âncoras via pytesseract.
    Roda OCR na página inteira e busca padrão.
    """
    try:
        import pytesseract
        import numpy as np
    except ImportError:
        logger.warning("[anchors/ocr] pytesseract não disponível")
        return []

    import cv2

    gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
    # Binarizar para melhorar OCR
    _, binary = cv2.threshold(gray, 180, 255, cv2.THRESH_BINARY)

    data = pytesseract.image_to_data(
        binary,
        lang="por",
        config="--psm 3 --oem 3",
        output_type=pytesseract.Output.DICT,
    )

    anchors: list[Anchor] = []
    n = len(data["text"])
    split_x = col_info["split_x"]
    header_h = col_info["header_h"]
    footer_y = col_info["footer_y"]

    # Agrupar palavras por linha e buscar padrão
    line_groups: dict[tuple, list[int]] = {}
    for i in range(n):
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        line_groups.setdefault(key, []).append(i)

    for indices in line_groups.values():
        line_text = " ".join(
            data["text"][i] for i in indices if data["text"][i].strip()
        )
        match = _ANCHOR_RE.search(line_text)
        if not match:
            continue

        q_num = int(match.group(1))
        # Bbox da primeira palavra do grupo
        first = indices[0]
        x = data["left"][first]
        y = data["top"][first]
        w = data["width"][first]
        h = data["height"][first]

        if y < header_h or y > footer_y:
            continue

        col = col_for_x(x, split_x)
        rect = Rect(x, y, w, h)
        anchors.append(
            Anchor(
                question_number=q_num,
                page=page_num,
                col=col,
                y_page=y,
                x_page=x,
                bbox_page=rect,
            )
        )
        logger.debug(f"[anchors/ocr] Q{q_num} | página {page_num} | col {col}")

    return anchors


def _dedup_anchors(anchors: list[Anchor]) -> list[Anchor]:
    """Remove âncoras duplicadas (mesmo número de questão)."""
    seen: dict[int, Anchor] = {}
    for a in anchors:
        if a.question_number not in seen:
            seen[a.question_number] = a
        else:
            # Manter a que aparece primeiro na ordem de leitura
            existing = seen[a.question_number]
            if (a.page, a.col, a.y_page) < (existing.page, existing.col, existing.y_page):
                seen[a.question_number] = a
    return list(seen.values())
