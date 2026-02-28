"""
Pipeline principal — orquestra todas as etapas A→I.

Abordagem text-first:
  A. Render pages
  B. Detect columns
  C. Extract text stream (em ordem de leitura)
  D. Split stream → questões + alternativas (por âncora e fonte marcadora)
  F. Detect & assign images
  G. Build block content (texto + imagens)
  H. Validate
  I. Export
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from .columns import detect_column_info
from .export import export_question, generate_manifest
from .images import detect_and_assign_images, save_image_assets
from .models import (
    Anchor,
    BlockContent,
    PageRect,
    Question,
    QuestionBlock,
    QuestionSegment,
    Rect,
    TextLine,
)
from .ocr import build_block_content
from .options import BlockRegion
from .question_splitter import QuestionData, split_questions
from .render import render_pages
from .segment import extract_block_image
from .stream import extract_stream
from .utils.image_utils import save_image
from .validate import validate_question

logger = logging.getLogger(__name__)

LETTERS = ["A", "B", "C", "D", "E"]


def run_pipeline(
    pdf_path: str | Path,
    out_dir: str | Path,
    year: int,
    day: int,
    dpi: int = 350,
    save_debug: bool = True,
    use_ocr_fallback: bool = False,
    force_col_split: int | None = None,
) -> list[Question]:
    """
    Executa o pipeline completo de extração.

    Args:
        pdf_path:        Caminho do PDF de entrada.
        out_dir:         Diretório de saída.
        year:            Ano do ENEM (ex: 2020).
        day:             Dia da prova (1 ou 2).
        dpi:             DPI de renderização (padrão 350).
        save_debug:      Se True, salva overlays de debug.
        use_ocr_fallback: Se True, usa pytesseract como fallback.
        force_col_split: Se informado, força o split_x para todas as páginas.

    Returns:
        Lista de Question extraídas.
    """
    pdf_path = Path(pdf_path)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    prefix = f"enem{year}_d{day}"

    logger.info("=" * 60)
    logger.info(f"[pipeline] Iniciando extração: {pdf_path.name}")
    logger.info(f"[pipeline] Saída: {out_dir}")
    logger.info("=" * 60)

    # ── A. Render ─────────────────────────────────────────────────────────────
    logger.info("[pipeline] A. Renderizando páginas...")
    pages = render_pages(pdf_path, dpi=dpi)

    # ── B. Column split ───────────────────────────────────────────────────────
    logger.info("[pipeline] B. Detectando colunas...")
    col_infos = [
        detect_column_info(p, force_split_x=force_col_split)
        for p in pages
    ]

    # ── C. Text stream ────────────────────────────────────────────────────────
    logger.info("[pipeline] C. Extraindo stream de texto em ordem de leitura...")
    stream = extract_stream(pages, col_infos)

    # ── D. Split por questões e alternativas ──────────────────────────────────
    logger.info("[pipeline] D. Dividindo stream em questões e alternativas...")
    question_data_list = split_questions(stream)

    if not question_data_list:
        logger.error("[pipeline] Nenhuma questão encontrada! Verifique o PDF.")
        return []

    logger.info(
        f"[pipeline] {len(question_data_list)} questão(ões) detectada(s): "
        f"Q{question_data_list[0].number}..Q{question_data_list[-1].number}"
    )

    # ── F-I. Processar cada questão ───────────────────────────────────────────
    logger.info(f"[pipeline] F-I. Processando {len(question_data_list)} questão(ões)...")
    questions: list[Question] = []

    for idx, qdata in enumerate(question_data_list):
        q_num = qdata.number
        q_id = f"{prefix}_q{q_num:03d}"
        logger.info(f"[pipeline] >> Q{q_num} ({q_id})")

        next_qdata = (
            question_data_list[idx + 1]
            if idx + 1 < len(question_data_list)
            else None
        )

        try:
            regions, option_issues = _question_data_to_regions(qdata, col_infos, next_qdata)
            block = _question_data_to_block(qdata, col_infos, next_qdata)

            question = _process_block(
                block=block,
                regions=regions,
                option_issues=option_issues,
                q_id=q_id,
                year=year,
                day=day,
                pages=pages,
                col_infos=col_infos,
                out_dir=out_dir,
                save_debug=save_debug,
                use_ocr_fallback=use_ocr_fallback,
            )
            questions.append(question)

            export_question(question, block, pages, out_dir, save_debug=save_debug)

        except Exception as exc:
            logger.error(
                f"[pipeline] ERRO ao processar Q{q_num}: {exc}", exc_info=True
            )
            questions.append(
                _make_broken_question(q_id, q_num, year, day, str(exc))
            )

    # ── Manifest ───────────────────────────────────────────────────────────────
    logger.info("[pipeline] Gerando manifest.json...")
    generate_manifest(questions, out_dir, year, day, str(pdf_path))

    ok = sum(1 for q in questions if q.validation["status"] == "ok")
    nr = sum(1 for q in questions if q.validation["status"] == "needs_review")
    bk = sum(1 for q in questions if q.validation["status"] == "broken")
    logger.info(
        f"[pipeline] Concluído! "
        f"ok={ok} | needs_review={nr} | broken={bk} | total={len(questions)}"
    )
    return questions


# ── Bridge: QuestionData → BlockRegion / QuestionBlock ────────────────────────

def _streamline_to_textline(sl: Any) -> TextLine:
    """Converte StreamLine → TextLine para compatibilidade com BlockRegion."""
    x0, y0, x1, y1 = sl.bbox
    return TextLine(
        text=sl.text,
        bbox=Rect(int(x0), int(y0), int(x1 - x0), int(y1 - y0)),
        page=sl.page,
        col=sl.col,
        font_name=sl.font_name,
    )


def _get_col_bounds(col_info: dict, col: int) -> tuple[int, int, int, int]:
    """Retorna (x, y, w, h) da coluna (0=esquerda, 1=direita)."""
    key = "left" if col == 0 else "right"
    return col_info[key]  # (x, y, w, h)


def _make_region(
    stream_lines: list[Any],
    col_infos: list[dict],
) -> BlockRegion | None:
    """Cria um BlockRegion a partir de uma lista de StreamLine."""
    if not stream_lines:
        return None

    text_lines = [_streamline_to_textline(sl) for sl in stream_lines]

    # Usar page/col da primeira linha
    first = stream_lines[0]
    page = first.page
    col = first.col
    cx, cy, cw, ch = _get_col_bounds(col_infos[page - 1], col)

    y_start = int(min(sl.bbox[1] for sl in stream_lines))
    y_end = int(max(sl.bbox[3] for sl in stream_lines))

    return BlockRegion(
        page=page,
        col=col,
        y_start=y_start,
        y_end=y_end,
        col_x_start=int(cx),
        col_x_end=int(cx + cw),
        text_lines=text_lines,
    )


def _question_data_to_regions(
    qdata: QuestionData,
    col_infos: list[dict],
    next_qdata: QuestionData | None = None,
) -> tuple[dict[str, BlockRegion], list[str]]:
    """
    Converte QuestionData → dict de BlockRegion (stem + A-E).
    Retorna também lista de issues de opções.

    Usa limites estendidos (âncora → próximo marcador / rodapé) para que
    imagens em espaços visuais sem texto sejam atribuídas corretamente.
    """
    issues: list[str] = []
    regions: dict[str, BlockRegion] = {}

    al = qdata.anchor_line

    # Limite de fim de questão por (page, col): próxima âncora ou rodapé
    next_anchor_by_col: dict[tuple[int, int], int] = {}
    if next_qdata:
        nal = next_qdata.anchor_line
        next_anchor_by_col[(nal.page, nal.col)] = int(nal.bbox[1])

    def _col_end(page: int, col: int) -> int:
        key = (page, col)
        return next_anchor_by_col.get(key, col_infos[page - 1]["footer_y"])

    # Opções em ordem
    ordered_options = [(l, qdata.options[l]) for l in LETTERS if l in qdata.options]

    # ── Stem ──────────────────────────────────────────────────────────────────
    stem_page = al.page
    stem_col = al.col
    cx, cy, cw, ch = _get_col_bounds(col_infos[stem_page - 1], stem_col)
    stem_text_lines = [_streamline_to_textline(sl) for sl in qdata.stem_lines]

    # y_start = âncora da questão
    stem_y_start = int(al.bbox[1])

    # y_end = primeiro marcador de opção na mesma col, senão fim da col
    same_col_first_y = None
    for _l, lines in ordered_options:
        if lines and lines[0].page == stem_page and lines[0].col == stem_col:
            same_col_first_y = int(lines[0].bbox[1])
            break

    stem_y_end = same_col_first_y if same_col_first_y is not None else _col_end(stem_page, stem_col)

    regions["stem"] = BlockRegion(
        page=stem_page,
        col=stem_col,
        y_start=stem_y_start,
        y_end=stem_y_end,
        col_x_start=int(cx),
        col_x_end=int(cx + cw),
        text_lines=stem_text_lines,
    )

    # ── Opções A-E ────────────────────────────────────────────────────────────
    if not ordered_options:
        issues.append("no_option_markers")
    else:
        for i, (letter, lines) in enumerate(ordered_options):
            if not lines:
                continue

            first_line = lines[0]
            page = first_line.page
            col = first_line.col
            cx2, _cy2, cw2, _ch2 = _get_col_bounds(col_infos[page - 1], col)

            y_start = int(first_line.bbox[1])

            # y_end = próxima opção na mesma col, senão fim da col
            next_same_col_y = None
            for j in range(i + 1, len(ordered_options)):
                _nl, next_lines = ordered_options[j]
                if (
                    next_lines
                    and next_lines[0].page == page
                    and next_lines[0].col == col
                ):
                    next_same_col_y = int(next_lines[0].bbox[1])
                    break

            y_end = next_same_col_y if next_same_col_y is not None else _col_end(page, col)

            opt_text_lines = [_streamline_to_textline(sl) for sl in lines]
            regions[letter] = BlockRegion(
                page=page,
                col=col,
                y_start=y_start,
                y_end=y_end,
                col_x_start=int(cx2),
                col_x_end=int(cx2 + cw2),
                text_lines=opt_text_lines,
            )

        missing = [l for l in LETTERS if l not in qdata.options]
        if missing:
            issues.append(f"missing_options: {missing}")

    return regions, issues


def _question_data_to_block(
    qdata: QuestionData,
    col_infos: list[dict],
    next_qdata: QuestionData | None = None,
) -> QuestionBlock:
    """
    Cria um QuestionBlock a partir de QuestionData.
    Usado para detecção de imagens (F) e debug overlay (I).

    O y_end de cada segmento é estendido até a próxima âncora (mesma col)
    ou até o rodapé da coluna, para capturar imagens em espaços sem texto.
    """
    al = qdata.anchor_line
    x0, y0, x1, y1 = al.bbox

    anchor = Anchor(
        question_number=qdata.number,
        page=al.page,
        col=al.col,
        y_page=int(y0),
        x_page=int(x0),
        bbox_page=Rect(int(x0), int(y0), int(x1 - x0), int(y1 - y0)),
    )

    # Limite de fim de questão por (page, col)
    next_anchor_by_col: dict[tuple[int, int], int] = {}
    if next_qdata:
        nal = next_qdata.anchor_line
        next_anchor_by_col[(nal.page, nal.col)] = int(nal.bbox[1])

    def _seg_y_end(page: int, col: int) -> int:
        key = (page, col)
        return next_anchor_by_col.get(key, col_infos[page - 1]["footer_y"])

    # Coletar todas as linhas da questão
    all_lines: list[Any] = list(qdata.stem_lines)
    for lines in qdata.options.values():
        all_lines.extend(lines)

    # Um QuestionSegment por (page, col) único.
    # Segmentos secundários (não-âncora) só são criados se contiverem marcadores
    # de alternativa (BundesbahnPiStd), evitando falsos positivos de imagem.
    _MARKER_FONT_PREFIX = "BundesbahnPiStd"

    def _has_option_markers(lines: list[Any]) -> bool:
        return any(_MARKER_FONT_PREFIX in l.font_name for l in lines)

    seen: set[tuple[int, int]] = set()
    segments: list[QuestionSegment] = []

    for sl in sorted(all_lines, key=lambda l: (l.page, l.col, l.bbox[1])):
        key = (sl.page, sl.col)
        if key in seen:
            continue
        seen.add(key)

        page_col_lines = [
            l for l in all_lines if l.page == sl.page and l.col == sl.col
        ]
        is_anchor_col = (sl.page == al.page and sl.col == al.col)

        # Pular segmentos secundários sem marcadores de alternativa
        # (ex: linha de citação isolada num col que não tem opções A-E)
        if not is_anchor_col and not _has_option_markers(page_col_lines):
            continue

        cx, cy, cw, ch = _get_col_bounds(col_infos[sl.page - 1], sl.col)

        if is_anchor_col:
            y_start = int(y0)
            y_end = _seg_y_end(sl.page, sl.col)
        else:
            y_start = int(min(l.bbox[1] for l in page_col_lines))
            y_end = _seg_y_end(sl.page, sl.col)

        seg = QuestionSegment(
            page=sl.page,
            col=sl.col,
            y_start=y_start,
            y_end=y_end,
            col_x_start=int(cx),
            col_x_end=int(cx + cw),
            col_y_start=int(cy),
            col_y_end=int(cy + ch),
        )
        segments.append(seg)

    if not segments:
        # Fallback: segmento baseado na âncora
        cx, cy, cw, ch = _get_col_bounds(col_infos[al.page - 1], al.col)
        segments.append(QuestionSegment(
            page=al.page,
            col=al.col,
            y_start=int(y0),
            y_end=_seg_y_end(al.page, al.col),
            col_x_start=int(cx),
            col_x_end=int(cx + cw),
            col_y_start=int(cy),
            col_y_end=int(cy + ch),
        ))

    return QuestionBlock(
        question_number=qdata.number,
        anchor=anchor,
        segments=segments,
    )


# ── Processamento por questão (etapas F-I) ────────────────────────────────────

def _process_block(
    block: QuestionBlock,
    regions: dict[str, BlockRegion],
    option_issues: list[str],
    q_id: str,
    year: int,
    day: int,
    pages: list[dict[str, Any]],
    col_infos: list[dict],
    out_dir: Path,
    save_debug: bool,
    use_ocr_fallback: bool,
) -> Question:
    """Processa um único bloco de questão (etapas F-I)."""

    # ── F. Detect & assign images ──────────────────────────────────────────────
    assigned_rects, image_issues = detect_and_assign_images(
        regions, block.segments, pages
    )

    # ── Salvar assets de imagem ────────────────────────────────────────────────
    image_assets = save_image_assets(
        assigned_rects, block.segments, pages, out_dir, q_id
    )

    # ── G. Texto ──────────────────────────────────────────────────────────────
    stem_region = regions.get("stem")
    stem_assets = image_assets.get("stem", [])

    if stem_region:
        stem_content = build_block_content(
            stem_region, "stem", pages, stem_assets, use_ocr_fallback
        )
    else:
        stem_content = BlockContent(text="", images=stem_assets)

    options_content: dict[str, BlockContent] = {}
    for letter in LETTERS:
        if letter in regions:
            opt_assets = image_assets.get(letter, [])
            opt_content = build_block_content(
                regions[letter], letter, pages, opt_assets, use_ocr_fallback
            )
            options_content[letter] = opt_content

    # ── H. Validate ───────────────────────────────────────────────────────────
    validation = validate_question(
        stem_content, options_content, option_issues, image_issues
    )

    # ── Metadata ──────────────────────────────────────────────────────────────
    anchor = block.anchor
    page_span = sorted({seg.page for seg in block.segments})
    col_span = sorted({seg.col for seg in block.segments})

    metadata = {
        "year": year,
        "exam_day": day,
        "question_number": block.question_number,
        "page_span": page_span,
        "column_span": col_span,
    }

    # ── Debug bboxes ──────────────────────────────────────────────────────────
    debug_bboxes: dict[str, Any] = {
        "stem": regions["stem"].page_rect.to_dict() if "stem" in regions else None,
        "options": {
            letter: regions[letter].page_rect.to_dict()
            for letter in LETTERS
            if letter in regions
        },
        "images": [
            {"role": role, **r.to_dict()}
            for role, rects in assigned_rects.items()
            for r in rects
        ],
    }

    debug = {
        "bboxes": debug_bboxes,
        "source_pages": page_span,
        "anchor_bbox": anchor.bbox_page.to_dict(),
        "option_issues_raw": option_issues,
        "image_issues_raw": image_issues,
    }

    # ── Preview do bloco (opcional) ───────────────────────────────────────────
    if save_debug:
        preview_img = extract_block_image(block, pages)
        preview_dir = out_dir / "assets" / q_id
        preview_dir.mkdir(parents=True, exist_ok=True)
        preview_path = preview_dir / "question_block.png"
        save_image(preview_img, preview_path, fmt="png")

    return Question(
        question_id=q_id,
        stem=stem_content,
        options=options_content,
        metadata=metadata,
        debug=debug,
        validation=validation,
    )


def _make_broken_question(
    q_id: str,
    q_num: int,
    year: int,
    day: int,
    error_msg: str,
) -> Question:
    """Cria uma questão 'broken' para erros não recuperáveis."""
    return Question(
        question_id=q_id,
        stem=BlockContent(text=""),
        options={},
        metadata={"year": year, "exam_day": day, "question_number": q_num},
        debug={"error": error_msg},
        validation={
            "status": "broken",
            "issues": [f"pipeline_error: {error_msg[:200]}"],
        },
    )
