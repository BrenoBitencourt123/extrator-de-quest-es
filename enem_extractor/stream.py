"""
Extração de texto em ordem de leitura.

Produz um fluxo de StreamLine com todas as linhas de texto do PDF ordenadas por:
  1. Página
  2. Coluna (0=esquerda primeiro, 1=direita depois)
  3. Y dentro da coluna

Isso garante que questões que atravessam colunas (ex: enunciado na coluna esquerda,
alternativas no topo da coluna direita) ficam naturalmente concatenadas.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class StreamLine:
    """Linha de texto do PDF com informações de posição e fonte."""

    text: str
    font_name: str          # fonte dominante (primeiro span com texto)
    page: int               # 1-indexed
    col: int                # 0=esquerda, 1=direita
    bbox: tuple             # (x0, y0, x1, y1) em pixels renderizados


def extract_stream(
    pages: list[dict[str, Any]],
    col_infos: list[dict],
) -> list[StreamLine]:
    """
    Extrai todas as linhas de texto de todas as páginas em ordem de leitura.

    Ordem: para cada página → coluna esquerda (y crescente) → coluna direita (y crescente).
    """
    stream: list[StreamLine] = []

    for page_data, col_info in zip(pages, col_infos):
        page_lines = _extract_page_lines(page_data, col_info)
        stream.extend(page_lines)

    logger.debug(f"[stream] {len(stream)} linha(s) extraída(s) no total")
    return stream


def _extract_page_lines(
    page_data: dict[str, Any],
    col_info: dict,
) -> list[StreamLine]:
    """Extrai linhas de uma página em ordem de leitura (col0 depois col1)."""
    text_dict = page_data["text_dict"]
    scale = page_data["scale"]
    page_num = page_data["page_num"]
    split_x = col_info["split_x"]
    header_h = col_info["header_h"]
    footer_y = col_info["footer_y"]

    col0: list[StreamLine] = []
    col1: list[StreamLine] = []

    for block in text_dict.get("blocks", []):
        if block.get("type") != 0:
            continue

        for line in block.get("lines", []):
            bbox = line.get("bbox")
            if not bbox:
                continue

            x0 = bbox[0] * scale
            y0 = bbox[1] * scale
            x1 = bbox[2] * scale
            y1 = bbox[3] * scale

            # Filtrar header e footer
            if y0 < header_h or y1 > footer_y:
                continue

            spans = line.get("spans", [])
            text = "".join(sp["text"] for sp in spans)
            if not text.strip():
                continue

            # Fonte do primeiro span com texto
            font_name = next(
                (sp.get("font", "") for sp in spans if sp.get("text", "").strip()),
                "",
            )

            sl = StreamLine(
                text=text,
                font_name=font_name,
                page=page_num,
                col=0,  # atribuído abaixo
                bbox=(x0, y0, x1, y1),
            )

            # Determinar coluna pelo centro horizontal da linha
            x_center = (x0 + x1) / 2
            if split_x and x_center >= split_x:
                sl.col = 1
                col1.append(sl)
            else:
                sl.col = 0
                col0.append(sl)

    # Ordenar cada coluna por y
    col0.sort(key=lambda l: l.bbox[1])
    col1.sort(key=lambda l: l.bbox[1])

    return col0 + col1
