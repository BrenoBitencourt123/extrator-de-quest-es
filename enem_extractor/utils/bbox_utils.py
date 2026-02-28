"""Operações sobre bounding boxes."""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..models import Rect


def merge_nearby_rects(rects: list["Rect"], max_dist: int = 20) -> list["Rect"]:
    """
    Funde rects que estão próximos (distância vertical <= max_dist px).
    Útil para unir partes fragmentadas de uma mesma imagem.
    """
    if not rects:
        return []

    # Ordenar por y
    sorted_rects = sorted(rects, key=lambda r: r.y)
    merged = [sorted_rects[0]]

    for rect in sorted_rects[1:]:
        last = merged[-1]
        # Verificar proximidade (sobreposição ou gap pequeno)
        vert_dist = last.vertical_distance(rect)
        horiz_overlap = min(last.x2, rect.x2) - max(last.x, rect.x)

        if vert_dist <= max_dist and horiz_overlap > -50:
            # Fundir
            merged[-1] = last.merge(rect)
        else:
            merged.append(rect)

    return merged


def assign_rect_to_regions(
    rect: "Rect",
    stem_rect: "Rect | None",
    option_rects: dict[str, "Rect | None"],
) -> str | None:
    """
    Atribui um rect (imagem) ao bloco mais específico que o contém.
    Retorna: 'stem', 'A', 'B', 'C', 'D', 'E', ou None (órfão).
    """
    # Verificar alternativas primeiro (mais específico)
    for letter, opt_rect in option_rects.items():
        if opt_rect is None:
            continue
        # Centro da imagem deve estar dentro do bbox da alternativa
        cx = rect.x + rect.w // 2
        cy = rect.y + rect.h // 2
        if opt_rect.contains_point(cx, cy):
            return letter
        # Ou overlap significativo (>50% da imagem)
        overlap = rect.overlap_area(opt_rect)
        if overlap > rect.area * 0.5:
            return letter

    # Verificar stem
    if stem_rect is not None:
        cx = rect.x + rect.w // 2
        cy = rect.y + rect.h // 2
        if stem_rect.contains_point(cx, cy):
            return "stem"
        overlap = rect.overlap_area(stem_rect)
        if overlap > rect.area * 0.5:
            return "stem"

    return None  # órfão


def filter_small_rects(rects: list["Rect"], min_area: int = 500) -> list["Rect"]:
    """Remove rects muito pequenos (ruído)."""
    return [r for r in rects if r.area >= min_area]


def rect_from_bbox_px(x0: int, y0: int, x1: int, y1: int) -> "Rect":
    """Cria Rect a partir de coordenadas absolutas."""
    from ..models import Rect
    return Rect(x0, y0, x1 - x0, y1 - y0)
