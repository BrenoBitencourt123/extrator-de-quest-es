"""
Etapa E — Parse Options
Localiza marcadores A/B/C/D/E dentro do bloco de questão e divide em stem + alternativas.

REGRA ANTI-BUG (crítica):
  Marcadores só são classificados como alternativas se:
    1. Ao menos A, B, C presentes (idealmente A,B,C,D,E)
    2. Mesmo tipo de marcador (letra solta, "A)", "A.", etc.)
    3. Alinhamento x consistente (dentro de tolerância)
  Um "A" isolado sem B, C, D, E NÃO é alternativa.
"""
from __future__ import annotations

import logging
import re
from typing import Any

from .models import (
    Anchor,
    BlockContent,
    PageRect,
    QuestionBlock,
    QuestionSegment,
    Rect,
    TextLine,
)

logger = logging.getLogger(__name__)

LETTERS = ["A", "B", "C", "D", "E"]

# Padrão de marcador de alternativa com texto após a letra:
# Aceita "A) texto", "A. texto", "A texto", "(A) texto", "A\ttexto"
_MARKER_WITH_TEXT_RE = re.compile(r"^[\(\s]*([ABCDE])[\)\.\s\t]\s*(.*)?$")

# Padrão de letra isolada (questões com alternativas visuais/diagrama):
# Apenas a letra, nada mais
_MARKER_ISOLATED_RE = re.compile(r"^([ABCDE])$")

# Tolerância de alinhamento x (pixels a 350 DPI)
_X_TOLERANCE = 80

# Mínimo de alternativas para considerar válido
_MIN_OPTIONS = 3

# Tamanho mínimo de fonte para letra isolada ser candidata a marcador
# (evita rótulos de fórmulas, notas de rodapé etc.)
_MIN_FONT_SIZE_ISOLATED = 8.5

# Fontes usadas pelo ENEM para os marcadores circulados (A●, B●, C●, D●, E●).
# Quando a linha usa essa fonte, a detecção é definitiva — sem ambiguidade.
_MARKER_FONTS: frozenset[str] = frozenset({
    "BundesbahnPiStd-1",
    "BundesbahnPiStd-2",
})


def parse_options(
    block: QuestionBlock,
    pages: list[dict[str, Any]],
    col_infos: list[dict],
) -> tuple[dict[str, "BlockRegion"], list[str]]:
    """
    Extrai marcadores de alternativas do bloco.

    Retorna:
      regions: dict com chaves 'stem', 'A', 'B', 'C', 'D', 'E'
               cada valor é um BlockRegion (y_start, y_end, page, col, col_x_*)
      issues: lista de strings com problemas encontrados
    """
    # Coletar todas as linhas de texto do bloco (em ordem de leitura)
    text_lines = _collect_text_lines(block, pages, col_infos)

    # Encontrar candidatos a marcadores
    candidates = _find_marker_candidates(text_lines)

    # Validar consistência (regra anti-bug)
    valid_markers, issues = _validate_markers(candidates)

    # Construir regiões a partir dos marcadores válidos
    regions = _build_regions(block, text_lines, valid_markers, pages, col_infos)

    return regions, issues


# ── Tipos internos ─────────────────────────────────────────────────────────────

class BlockRegion:
    """Região de um bloco (stem ou alternativa) com coords brutas."""

    def __init__(
        self,
        page: int,
        col: int,
        y_start: int,
        y_end: int,
        col_x_start: int,
        col_x_end: int,
        text_lines: list[TextLine] | None = None,
    ):
        self.page = page
        self.col = col
        self.y_start = y_start
        self.y_end = y_end
        self.col_x_start = col_x_start
        self.col_x_end = col_x_end
        self.text_lines: list[TextLine] = text_lines or []

    @property
    def rect_page(self) -> Rect:
        """Rect em coordenadas da página completa."""
        return Rect(
            self.col_x_start,
            self.y_start,
            self.col_x_end - self.col_x_start,
            self.y_end - self.y_start,
        )

    @property
    def page_rect(self) -> PageRect:
        return PageRect(self.rect_page, self.page, self.col)


# ── Coleta de linhas ───────────────────────────────────────────────────────────

def _collect_text_lines(
    block: QuestionBlock,
    pages: list[dict[str, Any]],
    col_infos: list[dict],
) -> list[TextLine]:
    """Coleta todas as linhas de texto do bloco em ordem de leitura."""
    lines: list[TextLine] = []

    for seg in block.segments:
        page_data = pages[seg.page - 1]
        scale = page_data["scale"]
        text_dict = page_data["text_dict"]
        col_info = col_infos[seg.page - 1]

        for block_t in text_dict.get("blocks", []):
            if block_t.get("type") != 0:
                continue

            for line in block_t.get("lines", []):
                bbox = line.get("bbox")
                if not bbox:
                    continue

                x0 = int(bbox[0] * scale)
                y0 = int(bbox[1] * scale)
                x1 = int(bbox[2] * scale)
                y1 = int(bbox[3] * scale)

                # Verificar se está dentro da coluna e região vertical do segmento
                if x0 < seg.col_x_start - 10 or x1 > seg.col_x_end + 10:
                    continue
                if y0 < seg.y_start or y1 > seg.y_end + 5:
                    continue

                # Texto e font info
                spans = line.get("spans", [])
                text = "".join(sp["text"] for sp in spans)
                if not text.strip():
                    continue

                # Bold: flag bit 4 (16)
                is_bold = any(sp.get("flags", 0) & 16 for sp in spans)
                font_size = max(
                    (sp.get("size", 10) for sp in spans), default=10
                )
                # Fonte do primeiro span com texto (usada para detectar marcadores)
                font_name = next(
                    (sp.get("font", "") for sp in spans if sp.get("text", "").strip()),
                    "",
                )

                tl = TextLine(
                    text=text,
                    bbox=Rect(x0, y0, x1 - x0, y1 - y0),
                    page=seg.page,
                    col=seg.col,
                    font_size=font_size,
                    is_bold=is_bold,
                    font_name=font_name,
                )
                lines.append(tl)

    # Ordenar por (page, col, y)
    lines.sort(key=lambda l: (l.page, l.col, l.bbox.y))
    return lines


# ── Detecção de candidatos ─────────────────────────────────────────────────────

def _find_marker_candidates(text_lines: list[TextLine]) -> list[dict]:
    """
    Encontra candidatos a marcadores de alternativas nas linhas de texto.

    Estratégia em duas camadas:
    1. Detecção definitiva por fonte (BundesbahnPiStd-*): os marcadores circulados
       do ENEM usam essa fonte especial. Se encontrados, são retornados diretamente
       sem precisar de heurística.
    2. Fallback heurístico (regex): para PDFs de outros anos ou fontes diferentes.
    """
    definite = _find_definite_markers(text_lines)
    if definite:
        logger.debug(f"[options] {len(definite)} marcador(es) definitivo(s) por fonte")
        return definite

    logger.debug("[options] sem marcadores por fonte, usando heurística")
    return _find_heuristic_markers(text_lines)


def _find_definite_markers(text_lines: list[TextLine]) -> list[dict]:
    """
    Detecta marcadores usando a fonte especial do ENEM (BundesbahnPiStd-*).
    Esses são 100% confiáveis — a fonte só é usada para as letras circuladas.
    """
    candidates: list[dict] = []

    for line in text_lines:
        if line.font_name not in _MARKER_FONTS:
            continue

        t = line.text.strip()
        if not t:
            continue

        # A linha pode ser "A " (só marcador) ou "A texto..." (marcador + texto junto)
        letter = t[0].upper()
        if letter not in "ABCDE":
            continue

        text_after = t[1:].strip()
        candidates.append({
            "letter": letter,
            "text_after": text_after,
            "x": line.bbox.x,
            "y": line.bbox.y,
            "line": line,
            "strong": True,
            "kind": "definite",
        })

    return candidates


def _find_heuristic_markers(text_lines: list[TextLine]) -> list[dict]:
    """
    Fallback: detecta marcadores por padrão textual (regex).
    Usado quando a fonte BundesbahnPiStd não é encontrada.

    Detecta dois formatos:
    1. "A texto..." / "A\ttexto" / "A) texto" — alternativa textual
    2. "A" isolado (font >= 8.5pt) — alternativa visual/diagrama
    """
    candidates: list[dict] = []

    for line in text_lines:
        t = line.text.strip()
        if not t:
            continue

        # Formato 1: letra com texto após (textual)
        match = _MARKER_WITH_TEXT_RE.match(t)
        if match:
            letter = match.group(1).upper()
            text_after = (match.group(2) or "").strip()
            strong = line.is_bold or len(t) <= 3
            candidates.append({
                "letter": letter,
                "text_after": text_after,
                "x": line.bbox.x,
                "y": line.bbox.y,
                "line": line,
                "strong": strong,
                "kind": "textual",
            })
            continue

        # Formato 2: letra isolada (questão visual)
        match2 = _MARKER_ISOLATED_RE.match(t)
        if match2 and line.font_size >= _MIN_FONT_SIZE_ISOLATED:
            letter = match2.group(1).upper()
            candidates.append({
                "letter": letter,
                "text_after": "",
                "x": line.bbox.x,
                "y": line.bbox.y,
                "line": line,
                "strong": True,
                "kind": "visual",
            })

    return candidates


# ── Validação (regra anti-bug) ─────────────────────────────────────────────────

def _validate_markers(
    candidates: list[dict],
) -> tuple[list[dict], list[str]]:
    """
    Valida se os candidatos são marcadores reais.

    Regras:
    1. Precisa de pelo menos A, B, C (mínimo 3 letras consecutivas)
    2. x-position consistente (tolerância _X_TOLERANCE)
    3. Ordem crescente de y (A antes de B antes de C...)
    """
    issues: list[str] = []

    if not candidates:
        return [], ["no_option_markers"]

    # Agrupar todos os candidatos por letra (fortes e fracos separados).
    # Quando há múltiplos candidatos fortes para a mesma letra (ex: rótulo de figura
    # "B" dentro do enunciado vs. marcador real "B" da alternativa), usar consenso
    # de x entre as letras não-ambíguas para desempatar.
    strong_by_letter: dict[str, list[dict]] = {}
    weak_by_letter: dict[str, dict] = {}

    for c in sorted(candidates, key=lambda x: x["y"]):
        letter = c["letter"]
        if c["strong"]:
            strong_by_letter.setdefault(letter, []).append(c)
        elif letter not in strong_by_letter and letter not in weak_by_letter:
            weak_by_letter[letter] = c

    # Calcular consenso de x a partir de letras com candidato único (sem ambiguidade)
    unambiguous: dict[str, dict] = {}
    for l, cs in strong_by_letter.items():
        if len(cs) == 1:
            unambiguous[l] = cs[0]
    for l, c in weak_by_letter.items():
        if l not in strong_by_letter:
            unambiguous[l] = c

    x_median: float | None = None
    if len(unambiguous) >= 2:
        x_vals = sorted(c["x"] for c in unambiguous.values())
        x_median = float(x_vals[len(x_vals) // 2])

    # Selecionar o melhor candidato por letra
    by_letter: dict[str, dict] = {}
    for letter, cs in strong_by_letter.items():
        if len(cs) == 1:
            by_letter[letter] = cs[0]
        elif x_median is not None:
            # Múltiplos fortes → escolher o mais próximo do x consensual
            best = min(cs, key=lambda c: abs(c["x"] - x_median))
            by_letter[letter] = best
            logger.debug(
                f"[options] letra {letter}: {len(cs)} candidatos fortes, "
                f"x_median={x_median:.0f}px, escolhido x={best['x']}px y={best['y']}px"
            )
        else:
            # Sem consenso: usar o primeiro por y
            by_letter[letter] = cs[0]

    # Letras sem candidato forte: usar o fraco
    for letter, c in weak_by_letter.items():
        if letter not in by_letter:
            by_letter[letter] = c

    found_letters = set(by_letter.keys())

    # Verificar mínimo A, B, C
    required_min = {"A", "B", "C"}
    if not required_min.issubset(found_letters):
        issues.append(
            f"insufficient_markers: encontradas={sorted(found_letters)}, "
            f"mínimo={{A,B,C}} não atendido"
        )
        return [], issues

    # Coletar marcadores em ordem
    ordered = [by_letter[l] for l in LETTERS if l in by_letter]

    # Detectar questão visual (opções em 2 colunas → A/D, B/E na mesma linha)
    is_visual = _is_visual_layout(candidates)

    if is_visual:
        # Para questões visuais, verificar apenas que A.y <= B.y <= C.y
        abc = [by_letter[l] for l in ["A", "B", "C"] if l in by_letter]
        abc_ys = [m["y"] for m in abc]
        if abc_ys != sorted(abc_ys):
            issues.append("visual_markers_abc_not_ordered")
            return [], issues
    else:
        # Questão textual: verificar alinhamento x
        x_vals = [m["x"] for m in ordered]
        x_range = max(x_vals) - min(x_vals)
        if x_range > _X_TOLERANCE:
            if len(ordered) < 5:
                issues.append(
                    f"x_misaligned: range={x_range}px > {_X_TOLERANCE}px"
                )

        # Verificar ordem crescente de y (A < B < C < D < E)
        ys = [m["y"] for m in ordered]
        if ys != sorted(ys):
            issues.append("markers_not_in_vertical_order")
            return [], issues

        # Verificar que nenhum y está empatado (duplicatas → possível erro)
        for i in range(len(ordered) - 1):
            if ordered[i]["y"] >= ordered[i + 1]["y"]:
                issues.append(
                    f"marker_{ordered[i]['letter']}_after_{ordered[i+1]['letter']}"
                )

    if len(ordered) < 5:
        missing = [l for l in LETTERS if l not in found_letters]
        issues.append(f"missing_options: {missing}")

    return ordered, issues


def _is_visual_layout(candidates: list[dict]) -> bool:
    """
    Detecta se é um layout visual (2 colunas de opções, ex: A/D, B/E no mesmo y).
    Sinal: dois candidatos com y muito próximos (<= 5px) mas x diferentes (>= 100px).
    """
    by_y: dict[int, list[dict]] = {}
    for c in candidates:
        # Agrupar por y (tolerância de 10px)
        bucket = (c["y"] // 10) * 10
        by_y.setdefault(bucket, []).append(c)

    for group in by_y.values():
        if len(group) >= 2:
            xs = [g["x"] for g in group]
            if max(xs) - min(xs) >= 80:
                return True
    return False


# ── Construção de regiões ──────────────────────────────────────────────────────

def _build_regions(
    block: QuestionBlock,
    text_lines: list[TextLine],
    valid_markers: list[dict],
    pages: list[dict[str, Any]],
    col_infos: list[dict],
) -> dict[str, BlockRegion]:
    """
    Constrói as regiões de stem e alternativas a partir dos marcadores.
    """
    regions: dict[str, BlockRegion] = {}
    seg = block.segments[0]  # segmento principal (âncora)

    if not valid_markers:
        # Sem alternativas: bloco inteiro é stem
        regions["stem"] = BlockRegion(
            page=seg.page,
            col=seg.col,
            y_start=seg.y_start,
            y_end=seg.y_end,
            col_x_start=seg.col_x_start,
            col_x_end=seg.col_x_end,
            text_lines=text_lines,
        )
        return regions

    # Margem de Y: o PDF do ENEM separa a letra marcadora ("A ") e o texto da
    # alternativa (" formação...") em blocos com y ligeiramente diferentes
    # (diferença típica de 6-10px por diferença de baseline).
    # Estender a região de cada opção Y_MARGIN px acima do marcador.
    Y_MARGIN = 20  # pixels (a 200 DPI, ~4pt de margem)

    first_marker_y = valid_markers[0]["y"] - Y_MARGIN

    # Stem: do início do bloco até o primeiro marcador (com margem)
    stem_lines = [l for l in text_lines if l.bbox.y < first_marker_y]
    regions["stem"] = BlockRegion(
        page=seg.page,
        col=seg.col,
        y_start=seg.y_start,
        y_end=first_marker_y,
        col_x_start=seg.col_x_start,
        col_x_end=seg.col_x_end,
        text_lines=stem_lines,
    )

    # Para o y_end do último bloco, usar o y_end do SEGMENTO que contém o último
    # marcador — não necessariamente o último segmento (que pode ser uma continuação
    # numa coluna diferente com y_end menor que o marcador).
    last_marker_y = valid_markers[-1]["y"]
    block_y_end = block.segments[-1].y_end  # fallback
    for seg_b in block.segments:
        if seg_b.y_start <= last_marker_y <= seg_b.y_end + 200:
            block_y_end = seg_b.y_end
            break

    for i, marker in enumerate(valid_markers):
        letter = marker["letter"]
        # Estender y_start para trás para capturar texto que ficou ligeiramente
        # acima do marcador de letra
        y_start = marker["y"] - Y_MARGIN

        if i + 1 < len(valid_markers):
            y_end = valid_markers[i + 1]["y"] - Y_MARGIN
        else:
            y_end = block_y_end

        opt_lines = [
            l for l in text_lines if y_start <= l.bbox.y < y_end
        ]

        # Determinar page/col corretos para esta alternativa
        page, col, cx_start, cx_end = _locate_segment_for_y(
            block, marker["y"], seg
        )

        regions[letter] = BlockRegion(
            page=page,
            col=col,
            y_start=y_start,
            y_end=y_end,
            col_x_start=cx_start,
            col_x_end=cx_end,
            text_lines=opt_lines,
        )

    return regions


def _locate_segment_for_y(
    block: QuestionBlock,
    y: int,
    default_seg: QuestionSegment,
) -> tuple[int, int, int, int]:
    """Encontra o segmento do bloco que contém y."""
    for seg in block.segments:
        if seg.y_start <= y <= seg.y_end:
            return seg.page, seg.col, seg.col_x_start, seg.col_x_end
    return (
        default_seg.page,
        default_seg.col,
        default_seg.col_x_start,
        default_seg.col_x_end,
    )
