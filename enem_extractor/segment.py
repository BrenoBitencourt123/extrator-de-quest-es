"""
Etapa D — Segment Questions
Define o bloco (região) de cada questão a partir das âncoras.

Regras:
- Uma questão vai de ancara N até âncora N+1 na mesma coluna.
- Se a próxima âncora está em coluna/página diferente, a questão
  vai até o fim da coluna atual (e pode ter continuação).
- Questões multi-coluna: detectadas a posteriori na etapa de options
  (sem alternativas => provavelmente continua).
"""
from __future__ import annotations

import logging
from typing import Any

import numpy as np

from .models import Anchor, QuestionBlock, QuestionSegment
from .columns import get_col_bbox

logger = logging.getLogger(__name__)


def segment_questions(
    anchors: list[Anchor],
    pages: list[dict[str, Any]],
    col_infos: list[dict],
) -> list[QuestionBlock]:
    """
    Gera um QuestionBlock para cada âncora.

    Cada bloco tem uma lista de segmentos (page, col, y_start, y_end, col_x_start...).
    Para questões simples: 1 segmento. Para multi-coluna/página: >=2 segmentos.
    """
    if not anchors:
        logger.warning("[segment] Nenhuma âncora para segmentar")
        return []

    blocks: list[QuestionBlock] = []

    for idx, anchor in enumerate(anchors):
        next_anchor = anchors[idx + 1] if idx + 1 < len(anchors) else None
        col_info = col_infos[anchor.page - 1]
        col_bbox = get_col_bbox(col_info, anchor.col)
        cx, cy, cw, ch = col_bbox

        # --- Segmento primário ---
        if (
            next_anchor
            and next_anchor.page == anchor.page
            and next_anchor.col == anchor.col
        ):
            # Próxima âncora na mesma coluna: bloco vai até ela
            y_end = next_anchor.y_page
        else:
            # Questão vai até o fim da coluna atual
            y_end = col_info["footer_y"]

        seg = QuestionSegment(
            page=anchor.page,
            col=anchor.col,
            y_start=anchor.y_page,
            y_end=y_end,
            col_x_start=cx,
            col_x_end=cx + cw,
            col_y_start=cy,
            col_y_end=cy + ch,
        )

        block = QuestionBlock(
            question_number=anchor.question_number,
            anchor=anchor,
            segments=[seg],
        )

        # --- Continuação em coluna/página seguinte ---
        if next_anchor and (
            next_anchor.page != anchor.page or next_anchor.col != anchor.col
        ):
            continuation = _find_continuation(
                anchor, next_anchor, pages, col_infos
            )
            if continuation:
                block.segments.append(continuation)

        blocks.append(block)
        logger.debug(
            f"[segment] Q{anchor.question_number}: "
            f"{len(block.segments)} segmento(s) | "
            f"p{anchor.page}/c{anchor.col} y=[{anchor.y_page},{y_end}]"
        )

    logger.info(f"[segment] {len(blocks)} bloco(s) gerado(s)")
    return blocks


def _find_continuation(
    anchor: Anchor,
    next_anchor: Anchor,
    pages: list[dict[str, Any]],
    col_infos: list[dict],
) -> QuestionSegment | None:
    """
    Tenta determinar se a questão continua na próxima coluna/página.
    Se a próxima âncora não é na sequência imediata, sem continuação.
    """
    # Calcular a "próxima posição de leitura" após o fim da coluna atual
    # Próxima col na mesma página, ou col 0 da próxima página

    cur_page = anchor.page
    cur_col = anchor.col

    if cur_col == 0:
        # Próxima coluna: col 1 da mesma página
        cont_page = cur_page
        cont_col = 1
    else:
        # Próxima página: col 0
        cont_page = cur_page + 1
        cont_col = 0

    # A próxima âncora deve ser exatamente a "continuação natural"
    if next_anchor.page != cont_page or next_anchor.col != cont_col:
        # Pulou mais de uma posição: sem continuação simples
        return None

    # A próxima âncora é a próxima posição de leitura.
    # A continuação vai do topo da próxima col até a próxima âncora.
    if cont_page - 1 >= len(col_infos):
        return None

    cont_col_info = col_infos[cont_page - 1]
    cont_col_bbox = get_col_bbox(cont_col_info, cont_col)
    ccx, ccy, ccw, cch = cont_col_bbox

    y_cont_start = cont_col_info["header_h"]
    y_cont_end = next_anchor.y_page

    # Só adicionar continuação se houver espaço real antes da próxima âncora.
    if y_cont_end <= y_cont_start:
        return None

    seg = QuestionSegment(
        page=cont_page,
        col=cont_col,
        y_start=y_cont_start,
        y_end=y_cont_end,
        col_x_start=ccx,
        col_x_end=ccx + ccw,
        col_y_start=ccy,
        col_y_end=ccy + cch,
    )
    logger.debug(
        f"[segment] Q{anchor.question_number}: continuação em "
        f"p{cont_page}/c{cont_col} y=[{seg.y_start},{seg.y_end}]"
    )
    return seg


def extract_segment_image(
    seg: QuestionSegment,
    pages: list[dict[str, Any]],
) -> np.ndarray:
    """
    Recorta a imagem de um segmento da página.
    Retorna array RGB.
    """
    page_img = pages[seg.page - 1]["image"]
    h, w = page_img.shape[:2]

    x0 = max(0, seg.col_x_start)
    x1 = min(w, seg.col_x_end)
    y0 = max(0, seg.y_start)
    y1 = min(h, seg.y_end)

    if x0 >= x1 or y0 >= y1:
        return np.ones((10, 10, 3), dtype=np.uint8) * 255

    return page_img[y0:y1, x0:x1].copy()


def extract_block_image(
    block: QuestionBlock,
    pages: list[dict[str, Any]],
) -> np.ndarray:
    """
    Extrai a imagem completa do bloco (concatena segmentos verticalmente).
    """
    imgs = [extract_segment_image(seg, pages) for seg in block.segments]
    imgs = [img for img in imgs if img.shape[0] > 0 and img.shape[1] > 0]

    if not imgs:
        return np.ones((100, 400, 3), dtype=np.uint8) * 255

    if len(imgs) == 1:
        return imgs[0]

    # Paddar largura máxima e concatenar
    max_w = max(img.shape[1] for img in imgs)
    padded = []
    for img in imgs:
        h_i, w_i = img.shape[:2]
        if w_i < max_w:
            pad = np.ones((h_i, max_w - w_i, 3), dtype=np.uint8) * 255
            img = np.hstack([img, pad])
        padded.append(img)

    return np.vstack(padded)
