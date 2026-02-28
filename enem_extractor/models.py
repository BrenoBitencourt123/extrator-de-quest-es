"""Modelos de dados usados em todo o pipeline."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class ValidationStatus(str, Enum):
    OK = "ok"
    NEEDS_REVIEW = "needs_review"
    BROKEN = "broken"


@dataclass
class Rect:
    """Retângulo em coordenadas de pixels (DPI renderizado)."""

    x: int
    y: int
    w: int
    h: int

    @property
    def x2(self) -> int:
        return self.x + self.w

    @property
    def y2(self) -> int:
        return self.y + self.h

    @property
    def area(self) -> int:
        return max(0, self.w * self.h)

    def to_dict(self) -> dict:
        return {"x": self.x, "y": self.y, "w": self.w, "h": self.h}

    def contains_point(self, x: int, y: int) -> bool:
        return self.x <= x < self.x2 and self.y <= y < self.y2

    def contains_rect(self, other: "Rect") -> bool:
        return (
            self.x <= other.x
            and self.y <= other.y
            and self.x2 >= other.x2
            and self.y2 >= other.y2
        )

    def overlap_area(self, other: "Rect") -> int:
        ix = max(0, min(self.x2, other.x2) - max(self.x, other.x))
        iy = max(0, min(self.y2, other.y2) - max(self.y, other.y))
        return ix * iy

    def iou(self, other: "Rect") -> float:
        inter = self.overlap_area(other)
        union = self.area + other.area - inter
        return inter / union if union > 0 else 0.0

    def vertical_distance(self, other: "Rect") -> int:
        """Distância vertical mínima entre dois rects (0 se sobrepostos)."""
        if self.y2 <= other.y:
            return other.y - self.y2
        if other.y2 <= self.y:
            return self.y - other.y2
        return 0

    def merge(self, other: "Rect") -> "Rect":
        x = min(self.x, other.x)
        y = min(self.y, other.y)
        x2 = max(self.x2, other.x2)
        y2 = max(self.y2, other.y2)
        return Rect(x, y, x2 - x, y2 - y)


@dataclass
class PageRect:
    """Rect ancorado a uma página e coluna específica."""

    rect: Rect
    page: int
    col: int  # 0 = esquerda, 1 = direita

    def to_dict(self) -> dict:
        return {"page": self.page, "col": self.col, **self.rect.to_dict()}


@dataclass
class ImageAsset:
    """Imagem exportada como asset."""

    relative_path: str  # relativo ao diretório de saída
    bbox: PageRect
    width: int
    height: int

    def to_dict(self) -> dict:
        return {
            "path": self.relative_path,
            "bbox": self.bbox.to_dict(),
            "width": self.width,
            "height": self.height,
        }


@dataclass
class Anchor:
    """Marcador de início de questão ('Questão N')."""

    question_number: int
    page: int
    col: int  # 0 ou 1
    y_page: int  # y em pixels na página completa
    x_page: int  # x em pixels na página completa
    bbox_page: Rect  # rect em pixels na página completa


@dataclass
class TextLine:
    """Linha de texto com bbox e informações de fonte."""

    text: str
    bbox: Rect
    page: int
    col: int
    font_size: float = 10.0
    is_bold: bool = False
    font_name: str = ""


@dataclass
class BlockContent:
    """Conteúdo de um bloco (stem ou alternativa)."""

    text: str = ""
    images: list[ImageAsset] = field(default_factory=list)
    bbox: Optional[PageRect] = None

    def to_dict(self) -> dict:
        return {
            "text": self.text,
            "images": [img.to_dict() for img in self.images],
        }

    @property
    def is_empty(self) -> bool:
        return not self.text.strip() and not self.images


@dataclass
class QuestionSegment:
    """Trecho de uma questão em uma página/coluna específica."""

    page: int
    col: int
    y_start: int  # em pixels, coords da página completa
    y_end: int
    col_x_start: int  # início x da coluna (px)
    col_x_end: int  # fim x da coluna (px)
    col_y_start: int  # início y do conteúdo da coluna (px)
    col_y_end: int  # fim y do conteúdo da coluna (px)


@dataclass
class QuestionBlock:
    """Bloco bruto de uma questão (antes do parse completo)."""

    question_number: int
    anchor: Anchor
    segments: list[QuestionSegment] = field(default_factory=list)


@dataclass
class Question:
    """Questão extraída com todos os dados."""

    question_id: str
    stem: BlockContent
    options: dict  # {"A": BlockContent, "B": ..., "C": ..., "D": ..., "E": ...}
    metadata: dict
    debug: dict
    validation: dict

    def to_dict(self) -> dict:
        return {
            "question_id": self.question_id,
            "stem": self.stem.to_dict(),
            "options": {k: v.to_dict() for k, v in self.options.items()},
            "metadata": self.metadata,
            "debug": self.debug,
            "validation": self.validation,
        }
