"""
Etapa I — Export
Escreve JSON por questão, salva assets de imagem e gera manifest.json.
"""
from __future__ import annotations

import json
import logging
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np

from .models import Question
from .segment import extract_block_image
from .utils.image_utils import draw_debug_overlay, save_image

logger = logging.getLogger(__name__)


class _NumpyEncoder(json.JSONEncoder):
    """Encoder que converte tipos numpy para tipos Python nativos."""

    def default(self, obj: Any) -> Any:
        if isinstance(obj, np.integer):
            return int(obj)
        if isinstance(obj, np.floating):
            return float(obj)
        if isinstance(obj, np.ndarray):
            return obj.tolist()
        return super().default(obj)


def export_question(
    question: Question,
    block: Any,  # QuestionBlock
    pages: list[dict[str, Any]],
    out_dir: Path,
    save_debug: bool = True,
) -> None:
    """
    Salva o JSON da questão e o preview do bloco.
    """
    questions_dir = out_dir / "questions"
    questions_dir.mkdir(parents=True, exist_ok=True)

    # --- JSON ---
    json_path = questions_dir / f"{question.question_id}.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(question.to_dict(), f, ensure_ascii=False, indent=2, cls=_NumpyEncoder)
    logger.debug(f"[export] JSON: {json_path.name}")

    # --- Preview do bloco ---
    if save_debug:
        _save_debug_overlay(question, block, pages, out_dir)


def _save_debug_overlay(
    question: Question,
    block: Any,
    pages: list[dict[str, Any]],
    out_dir: Path,
) -> None:
    """Salva overlay de debug com regiões destacadas."""
    from .models import Rect

    debug_dir = out_dir / "debug"
    debug_dir.mkdir(parents=True, exist_ok=True)

    block_img = extract_block_image(block, pages)
    if block_img is None or block_img.size == 0:
        return

    # Reconstruir rects de stem e opções (em coords de bloco, offset y)
    # O bloco começa em block.segments[0].y_start na página
    y_offset = block.segments[0].y_start
    x_offset = block.segments[0].col_x_start

    def to_block_rect(page_rect_dict: dict | None) -> Rect | None:
        if not page_rect_dict:
            return None
        return Rect(
            page_rect_dict.get("x", 0) - x_offset,
            page_rect_dict.get("y", 0) - y_offset,
            page_rect_dict.get("w", 0),
            page_rect_dict.get("h", 0),
        )

    stem_debug = question.debug.get("bboxes", {}).get("stem")
    opt_debug = question.debug.get("bboxes", {}).get("options", {})
    img_debug_list = question.debug.get("bboxes", {}).get("images", [])

    stem_rect = to_block_rect(stem_debug)
    opt_rects = {k: to_block_rect(v) for k, v in opt_debug.items()}
    img_rects = [
        r for r in (to_block_rect(i) for i in img_debug_list) if r
    ]

    overlay = draw_debug_overlay(
        block_img,
        stem_rect,
        opt_rects,
        img_rects,
        block_y_offset=0,
    )

    debug_path = debug_dir / f"{question.question_id}_debug.png"
    save_image(overlay, debug_path, fmt="png")
    logger.debug(f"[export] Debug overlay: {debug_path.name}")


def generate_manifest(
    questions: list[Question],
    out_dir: Path,
    year: int,
    day: int,
    pdf_path: str,
) -> None:
    """Gera manifest.json com estatísticas do processamento."""
    status_counts = Counter(q.validation["status"] for q in questions)
    all_issues: list[str] = []
    for q in questions:
        all_issues.extend(q.validation.get("issues", []))

    # Top issues
    issue_counts = Counter(
        # Normalizar: pegar apenas o prefixo antes do ':'
        issue.split(":")[0].strip()
        for issue in all_issues
    )

    manifest = {
        "pdf": str(pdf_path),
        "year": year,
        "exam_day": day,
        "total_questions": len(questions),
        "status": {
            "ok": status_counts.get("ok", 0),
            "needs_review": status_counts.get("needs_review", 0),
            "broken": status_counts.get("broken", 0),
        },
        "top_issues": issue_counts.most_common(20),
        "questions": [
            {
                "id": q.question_id,
                "number": q.metadata.get("question_number"),
                "status": q.validation["status"],
                "issues": q.validation.get("issues", []),
            }
            for q in questions
        ],
    }

    manifest_path = out_dir / "manifest.json"
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2, cls=_NumpyEncoder)

    logger.info(
        f"[export] Manifest salvo: {manifest_path} | "
        f"ok={status_counts.get('ok', 0)} | "
        f"needs_review={status_counts.get('needs_review', 0)} | "
        f"broken={status_counts.get('broken', 0)}"
    )
