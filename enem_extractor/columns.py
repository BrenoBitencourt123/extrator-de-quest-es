"""
Etapa B — Column Split
Detecta o ponto de divisão entre as duas colunas da página do ENEM.

Estratégia:
1. Usa posições x dos blocos de texto do PyMuPDF (quando disponível).
2. Fallback: projeção vertical com OpenCV.

Retorna col_info por página:
  {
    "split_x": int,       # x em pixels onde colunas se dividem
    "left": (x, y, w, h), # bbox da coluna esquerda (px)
    "right": (x, y, w, h),# bbox da coluna direita  (px)
    "header_h": int,       # altura do header a pular
    "footer_y": int,       # y a partir do qual começa o rodapé
  }
"""
from __future__ import annotations

import logging
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)

# Frações da página para header/footer do ENEM
_HEADER_FRAC = 0.04
_FOOTER_FRAC = 0.97
# Margem horizontal interna das colunas
_COL_MARGIN_FRAC = 0.01


def detect_column_info(
    page_data: dict[str, Any],
    force_split_x: int | None = None,
) -> dict:
    """
    Detecta a divisão de colunas para uma página.

    force_split_x: se informado, usa diretamente sem detectar.
    """
    width_px = page_data["width_px"]
    height_px = page_data["height_px"]
    scale = page_data["scale"]
    text_dict = page_data["text_dict"]
    image = page_data["image"]

    header_h = int(height_px * _HEADER_FRAC)
    footer_y = int(height_px * _FOOTER_FRAC)
    margin = int(width_px * _COL_MARGIN_FRAC)

    if force_split_x is not None:
        split_x = force_split_x
    else:
        split_x = _detect_split_x(
            text_dict, scale, width_px, height_px, header_h, footer_y, image
        )

    left_bbox = (margin, header_h, split_x - margin, footer_y - header_h)
    right_bbox = (split_x, header_h, width_px - split_x - margin, footer_y - header_h)

    logger.debug(
        f"[columns] split_x={split_x} | "
        f"left=[{margin},{header_h}]->[{split_x},{footer_y}] | "
        f"right=[{split_x},{header_h}]->[{width_px},{footer_y}]"
    )
    return {
        "split_x": split_x,
        "left": left_bbox,
        "right": right_bbox,
        "header_h": header_h,
        "footer_y": footer_y,
    }


def _detect_split_x(
    text_dict: dict,
    scale: float,
    width_px: int,
    height_px: int,
    header_h: int,
    footer_y: int,
    image: np.ndarray,
) -> int:
    """Detecta x de divisão usando texto e, se falhar, OpenCV."""
    # --- Método 1: posições X dos blocos de texto ---
    split_x = _split_from_text_blocks(
        text_dict, scale, width_px, header_h, footer_y
    )
    if split_x is not None:
        return split_x

    # --- Método 2: projeção vertical com OpenCV ---
    logger.debug("[columns] fallback: projeção vertical OpenCV")
    return _split_from_projection(image, width_px, height_px, header_h, footer_y)


def _split_from_text_blocks(
    text_dict: dict,
    scale: float,
    width_px: int,
    header_h: int,
    footer_y: int,
) -> int | None:
    """
    Encontra o gap horizontal localizando a borda direita da coluna esquerda
    e a borda esquerda da coluna direita, retornando o ponto médio entre elas.
    """
    page_mid = width_px / 2
    left_x1_vals: list[float] = []   # bordas direitas de blocos na coluna esquerda
    right_x0_vals: list[float] = []  # bordas esquerdas de blocos na coluna direita

    for block in text_dict.get("blocks", []):
        if block.get("type") != 0:
            continue
        bbox = block.get("bbox")
        if not bbox:
            continue
        bx0 = bbox[0] * scale
        by0 = bbox[1] * scale
        bx1 = bbox[2] * scale
        by1 = bbox[3] * scale

        if by0 < header_h or by1 > footer_y:
            continue

        cx = (bx0 + bx1) / 2
        if cx < page_mid:
            left_x1_vals.append(bx1)
        else:
            right_x0_vals.append(bx0)

    if not left_x1_vals or not right_x0_vals:
        return None

    left_x1_max = max(left_x1_vals)
    right_x0_min = min(right_x0_vals)

    if right_x0_min <= left_x1_max:
        # Colunas parecem se sobrepor — fall back para projeção
        logger.debug(
            f"[columns] gap inválido: left_x1={left_x1_max:.0f} >= right_x0={right_x0_min:.0f}"
        )
        return None

    split_x = int((left_x1_max + right_x0_min) / 2)

    # Sanity check: split deve estar entre 30% e 70% da largura da página
    if not (width_px * 0.30 < split_x < width_px * 0.70):
        logger.debug(
            f"[columns] split_x={split_x} fora do intervalo 30-70% da página ({width_px}px)"
        )
        return width_px // 2

    return split_x


def _split_from_projection(
    image: np.ndarray,
    width_px: int,
    height_px: int,
    header_h: int,
    footer_y: int,
) -> int:
    """Projeção vertical da tinta para achar o gap entre colunas."""
    import cv2

    content = image[header_h:footer_y, :]
    gray = cv2.cvtColor(content, cv2.COLOR_RGB2GRAY)
    _, binary = cv2.threshold(gray, 200, 255, cv2.THRESH_BINARY)
    inv = cv2.bitwise_not(binary)

    # Soma de tinta por coluna
    proj = np.sum(inv, axis=0).astype(float)

    # Suavizar
    kernel = np.ones(30) / 30
    proj = np.convolve(proj, kernel, mode="same")

    # Buscar mínimo no terço central
    lo = width_px // 4
    hi = 3 * width_px // 4
    sub = proj[lo:hi]
    split_x = lo + int(np.argmin(sub))

    return split_x


def get_col_bbox(col_info: dict, col: int) -> tuple[int, int, int, int]:
    """Retorna (x, y, w, h) da coluna 0 (esquerda) ou 1 (direita)."""
    return col_info["left"] if col == 0 else col_info["right"]


def col_for_x(x_px: int, split_x: int) -> int:
    """Retorna 0 (esquerda) ou 1 (direita) dado um x em pixels."""
    return 0 if x_px < split_x else 1
