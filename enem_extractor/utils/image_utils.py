"""Utilitários para manipulação e salvamento de imagens."""
from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from ..models import Rect


def crop_image(page_img: np.ndarray, rect: "Rect") -> np.ndarray:
    """
    Recorta uma região da imagem da página, com clipping seguro.
    page_img: array RGB HxWx3
    """
    h, w = page_img.shape[:2]
    x = max(0, rect.x)
    y = max(0, rect.y)
    x2 = min(w, rect.x2)
    y2 = min(h, rect.y2)
    if x >= x2 or y >= y2:
        return np.ones((10, 10, 3), dtype=np.uint8) * 255  # imagem branca vazia
    return page_img[y:y2, x:x2].copy()


def save_image(img: np.ndarray, path: Path, fmt: str = "webp") -> None:
    """Salva imagem numpy (RGB) como webp ou png."""
    from PIL import Image

    path.parent.mkdir(parents=True, exist_ok=True)
    pil_img = Image.fromarray(img, mode="RGB")
    if fmt == "webp":
        pil_img.save(str(path), format="WEBP", quality=90)
    else:
        pil_img.save(str(path), format="PNG")


def draw_debug_overlay(
    block_img: np.ndarray,
    stem_rect: "Rect | None",
    option_rects: dict[str, "Rect | None"],
    image_rects: list["Rect"],
    block_y_offset: int = 0,
) -> np.ndarray:
    """
    Desenha overlay de debug sobre o bloco da questão.
    Stem = verde, Alternativas = azul, Imagens = vermelho.
    """
    import cv2

    overlay = block_img.copy()
    # Converter RGB -> BGR para OpenCV
    bgr = cv2.cvtColor(overlay, cv2.COLOR_RGB2BGR)

    def draw_rect(r: "Rect", color: tuple, label: str) -> None:
        if r is None:
            return
        y_off = -block_y_offset
        pt1 = (r.x, r.y + y_off)
        pt2 = (r.x2, r.y2 + y_off)
        # Clipping
        h, w = bgr.shape[:2]
        pt1 = (max(0, pt1[0]), max(0, pt1[1]))
        pt2 = (min(w, pt2[0]), min(h, pt2[1]))
        if pt1[0] >= pt2[0] or pt1[1] >= pt2[1]:
            return
        cv2.rectangle(bgr, pt1, pt2, color, 2)
        cv2.putText(
            bgr, label, (pt1[0] + 2, pt1[1] + 16),
            cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1,
        )

    if stem_rect:
        draw_rect(stem_rect, (0, 200, 0), "stem")
    for letter, r in option_rects.items():
        if r:
            draw_rect(r, (200, 0, 0), letter)
    for r in image_rects:
        draw_rect(r, (0, 0, 200), "img")

    return cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
