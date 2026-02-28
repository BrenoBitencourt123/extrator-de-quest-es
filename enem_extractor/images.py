"""
Etapa F — Detect & Assign Images
Detecta regiões de imagem/figura dentro de cada bloco de questão
e as atribui ao stem ou à alternativa correta.

Fontes de imagens:
1. Imagens embutidas no PDF (via PyMuPDF).
2. Regiões visuais detectadas pelo OpenCV (figuras, tabelas, tirinhas).

Regras de atribuição:
- Se bbox da imagem está dentro do bbox do stem → stem.images
- Se está dentro do bbox de uma alternativa → options[X].images
- Se "órfão" (fora de ambos) → issue orphan_image
"""
from __future__ import annotations

import logging
from typing import Any

import numpy as np

from .models import ImageAsset, PageRect, Rect
from .options import BlockRegion
from .utils.bbox_utils import assign_rect_to_regions, filter_small_rects, merge_nearby_rects

logger = logging.getLogger(__name__)

# Área mínima de uma imagem válida (px² a 350 DPI)
# 350 DPI → 1 polegada = 350px. Uma figura pequena tem ~1.5" × 1" = 525×350 ≈ 180k px²
# Reduzimos para 30k para não perder figuras pequenas mas eliminar letras/palavras isoladas
_MIN_IMAGE_AREA = 30000
# Altura mínima (px) — elimina linhas de texto horizontais e separadores
_MIN_IMAGE_HEIGHT = 50
# Gap máximo para fundir imagens próximas
_MERGE_GAP = 25


def detect_and_assign_images(
    regions: dict[str, BlockRegion],
    block_segments: list[Any],  # list[QuestionSegment]
    pages: list[dict[str, Any]],
) -> tuple[dict[str, list[Rect]], list[str]]:
    """
    Detecta imagens no bloco e as atribui a stem/alternativas.

    Retorna:
      assigned: dict {"stem": [Rect, ...], "A": [...], ...}
      issues: list de strings
    """
    assigned: dict[str, list[Rect]] = {key: [] for key in regions}
    issues: list[str] = []

    # Coletar todas as imagens candidatas no bloco
    image_rects: list[tuple[Rect, int, int]] = []  # (rect, page, col)

    for seg in block_segments:
        page_data = pages[seg.page - 1]

        # 1. Imagens embutidas no PDF
        for emb in page_data["embedded_images"]:
            x0, y0, x1, y1 = emb["bbox_px"]
            # Filtrar pelo escopo do segmento
            if not _in_segment(x0, y0, x1, y1, seg):
                continue
            r = Rect(x0, y0, x1 - x0, y1 - y0)
            if r.area >= _MIN_IMAGE_AREA:
                image_rects.append((r, seg.page, seg.col))

        # 2. Regiões visuais (OpenCV)
        visual = _detect_visual_regions(page_data["image"], seg)
        for r in visual:
            image_rects.append((r, seg.page, seg.col))

    if not image_rects:
        return assigned, issues

    # Fundir rects próximas (mesma página/col)
    merged = _merge_image_rects(image_rects)

    # Construir bboxes de stem e opções
    stem_rect = regions["stem"].rect_page if "stem" in regions else None
    option_rects = {
        letter: regions[letter].rect_page
        for letter in ["A", "B", "C", "D", "E"]
        if letter in regions
    }

    # Atribuir cada imagem
    orphans: list[Rect] = []
    for rect in merged:
        target = assign_rect_to_regions(rect, stem_rect, option_rects)
        if target is not None:
            assigned.setdefault(target, []).append(rect)
        else:
            orphans.append(rect)

    if orphans:
        issues.append(f"orphan_image: {len(orphans)} imagem(ns) não atribuída(s)")
        logger.debug(f"[images] {len(orphans)} imagem(ns) órfã(s) no bloco")

    total = sum(len(v) for v in assigned.values())
    logger.debug(
        f"[images] {total} imagem(ns) atribuída(s) | "
        f"stem={len(assigned.get('stem', []))} | orphans={len(orphans)}"
    )
    return assigned, issues


def _in_segment(
    x0: int, y0: int, x1: int, y1: int,
    seg: Any,  # QuestionSegment
) -> bool:
    """Verifica se um bbox está dentro de um segmento."""
    cx = (x0 + x1) // 2
    cy = (y0 + y1) // 2
    return (
        seg.col_x_start <= cx <= seg.col_x_end
        and seg.y_start <= cy <= seg.y_end
    )


def _merge_image_rects(
    image_rects: list[tuple[Rect, int, int]],
) -> list[Rect]:
    """Funde rects de imagem que estão próximas dentro do mesmo page/col."""
    # Agrupar por (page, col)
    groups: dict[tuple, list[Rect]] = {}
    for rect, page, col in image_rects:
        key = (page, col)
        groups.setdefault(key, []).append(rect)

    result: list[Rect] = []
    for rects in groups.values():
        merged = merge_nearby_rects(rects, max_dist=_MERGE_GAP)
        filtered = filter_small_rects(merged, min_area=_MIN_IMAGE_AREA)
        result.extend(filtered)

    return result


def _detect_visual_regions(
    page_img: np.ndarray,
    seg: Any,  # QuestionSegment
) -> list[Rect]:
    """
    Detecta regiões visuais (figuras, tabelas) usando OpenCV.
    Procura por "ilhas" de conteúdo com baixa densidade textual.
    """
    try:
        import cv2
    except ImportError:
        return []

    h, w = page_img.shape[:2]

    # Recortar o segmento
    x0 = max(0, seg.col_x_start)
    x1 = min(w, seg.col_x_end)
    y0 = max(0, seg.y_start)
    y1 = min(h, seg.y_end)

    if x0 >= x1 or y0 >= y1:
        return []

    crop = page_img[y0:y1, x0:x1]
    if crop.size == 0:
        return []

    gray = cv2.cvtColor(crop, cv2.COLOR_RGB2GRAY)

    # Binarizar
    _, binary = cv2.threshold(gray, 200, 255, cv2.THRESH_BINARY)
    inv = cv2.bitwise_not(binary)

    # Morfologia: closing para unir componentes próximos
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (15, 8))
    closed = cv2.morphologyEx(inv, cv2.MORPH_CLOSE, kernel)

    # Dilate para conectar fragmentos de imagem
    kernel2 = cv2.getStructuringElement(cv2.MORPH_RECT, (20, 20))
    dilated = cv2.dilate(closed, kernel2, iterations=1)

    # Connected components
    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(dilated)

    rects: list[Rect] = []
    for lbl in range(1, num_labels):
        # Converter numpy.intc para int Python nativo (necessário para JSON)
        cx_cc = int(stats[lbl, cv2.CC_STAT_LEFT])
        cy_cc = int(stats[lbl, cv2.CC_STAT_TOP])
        cw_cc = int(stats[lbl, cv2.CC_STAT_WIDTH])
        ch_cc = int(stats[lbl, cv2.CC_STAT_HEIGHT])
        area = int(stats[lbl, cv2.CC_STAT_AREA])

        if area < _MIN_IMAGE_AREA:
            continue

        # Altura mínima — elimina linhas de texto e separadores finos
        if ch_cc < _MIN_IMAGE_HEIGHT:
            continue

        # Converter de coords de crop para coords de página
        px_x = x0 + cx_cc
        px_y = y0 + cy_cc
        r = Rect(px_x, px_y, cw_cc, ch_cc)

        # Filtrar regiões que provavelmente são texto
        text_density = _ink_density(crop[cy_cc:cy_cc + ch_cc, cx_cc:cx_cc + cw_cc])
        aspect = cw_cc / max(ch_cc, 1)

        # Texto corrido: densidade média-alta + aspecto largo
        if text_density > 0.12 and aspect > 3.0:
            continue

        # Texto grande/bold (letra única, palavra isolada): densidade muito alta
        if text_density > 0.28:
            continue

        rects.append(r)

    return rects


def _ink_density(region: np.ndarray) -> float:
    """Calcula proporção de pixels escuros (tinta) na região."""
    if region.size == 0:
        return 0.0
    import cv2
    gray = cv2.cvtColor(region, cv2.COLOR_RGB2GRAY)
    dark = np.sum(gray < 180)
    return dark / region.shape[0] / region.shape[1]


def save_image_assets(
    assigned: dict[str, list[Rect]],
    block_segments: list[Any],
    pages: list[dict[str, Any]],
    out_dir: "Path",  # noqa: F821
    question_id: str,
) -> dict[str, list[ImageAsset]]:
    """
    Salva recortes das imagens como assets e retorna ImageAsset objects.
    """
    from pathlib import Path
    from .utils.image_utils import crop_image, save_image

    assets: dict[str, list[ImageAsset]] = {}
    asset_dir = out_dir / "assets" / question_id

    for role, rects in assigned.items():
        for idx, rect in enumerate(rects, start=1):
            # Encontrar a página correta para este rect
            page_img, page_num, col = _find_page_for_rect(rect, block_segments, pages)
            if page_img is None:
                continue

            crop = crop_image(page_img, rect)
            if crop.shape[0] < 5 or crop.shape[1] < 5:
                continue

            fname = f"{role}_{idx:02d}.webp"
            fpath = asset_dir / fname
            save_image(crop, fpath, fmt="webp")

            rel_path = str(fpath.relative_to(out_dir))
            asset = ImageAsset(
                relative_path=rel_path,
                bbox=PageRect(rect, page_num, col),
                width=crop.shape[1],
                height=crop.shape[0],
            )
            assets.setdefault(role, []).append(asset)

    return assets


def _find_page_for_rect(
    rect: Rect,
    segments: list[Any],
    pages: list[dict[str, Any]],
) -> tuple[np.ndarray | None, int, int]:
    """Encontra a imagem da página que contém o rect."""
    cx = rect.x + rect.w // 2
    cy = rect.y + rect.h // 2

    for seg in segments:
        if (
            seg.col_x_start <= cx <= seg.col_x_end
            and seg.y_start <= cy <= seg.y_end
        ):
            return pages[seg.page - 1]["image"], seg.page, seg.col

    # Fallback: primeiro segmento
    if segments:
        seg = segments[0]
        return pages[seg.page - 1]["image"], seg.page, seg.col

    return None, 0, 0
