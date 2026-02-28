"""
Etapa A — Render
Renderiza cada página do PDF em imagem numpy RGB.
Extrai texto com bboxes e imagens embutidas via PyMuPDF.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)


def render_pages(pdf_path: str | Path, dpi: int = 350) -> list[dict[str, Any]]:
    """
    Renderiza cada página do PDF em array numpy (RGB).

    Retorna lista de page_data com:
      - page_num: int (1-indexed)
      - image: np.ndarray shape (H, W, 3) RGB
      - width_px, height_px: int
      - scale: float = dpi/72  (fator pt → px)
      - dpi: int
      - text_dict: dict PyMuPDF (blocos de texto com bboxes em pontos)
      - embedded_images: list[dict] cada {'bbox_px': (x0,y0,x1,y1), 'xref': int}
    """
    import fitz

    pdf_path = Path(pdf_path)
    logger.info(f"[render] Abrindo PDF: {pdf_path.name}")

    doc = fitz.open(str(pdf_path))
    mat = fitz.Matrix(dpi / 72, dpi / 72)
    scale = dpi / 72
    pages: list[dict[str, Any]] = []

    for page_idx, page in enumerate(doc):
        page_num = page_idx + 1

        # --- Renderizar em imagem RGB ---
        pix = page.get_pixmap(matrix=mat, alpha=False)
        img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(
            pix.height, pix.width, 3
        ).copy()

        # --- Extrair texto com bboxes (em pontos PDF, origin top-left) ---
        flags = fitz.TEXT_PRESERVE_WHITESPACE | fitz.TEXT_PRESERVE_SPANS
        text_dict = page.get_text("dict", flags=flags)

        # --- Extrair imagens embutidas no PDF ---
        embedded_images: list[dict] = []
        for img_info in page.get_images(full=True):
            xref = img_info[0]
            try:
                rects = page.get_image_rects(xref)
                for rect in rects:
                    if rect.is_empty or rect.is_infinite:
                        continue
                    x0 = int(rect.x0 * scale)
                    y0 = int(rect.y0 * scale)
                    x1 = int(rect.x1 * scale)
                    y1 = int(rect.y1 * scale)
                    if x1 > x0 + 5 and y1 > y0 + 5:
                        embedded_images.append(
                            {
                                "xref": xref,
                                "bbox_px": (x0, y0, x1, y1),
                            }
                        )
            except Exception:
                pass

        page_data: dict[str, Any] = {
            "page_num": page_num,
            "image": img,
            "width_px": pix.width,
            "height_px": pix.height,
            "scale": scale,
            "dpi": dpi,
            "text_dict": text_dict,
            "embedded_images": embedded_images,
        }
        pages.append(page_data)
        logger.debug(
            f"[render] Página {page_num}: {pix.width}×{pix.height}px | "
            f"text_blocks={len(text_dict.get('blocks', []))} | "
            f"embedded_imgs={len(embedded_images)}"
        )

    doc.close()
    logger.info(f"[render] {len(pages)} página(s) renderizada(s) a {dpi} DPI")
    return pages
