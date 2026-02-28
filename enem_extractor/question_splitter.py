"""
Divisão do stream de texto em questões e alternativas.

Etapas:
1. Split por "Questão N" → um chunk por questão
2. Dentro de cada chunk: split por marcadores BundesbahnPiStd → stem + A/B/C/D/E
3. Fallback heurístico (regex) se a fonte especial não for encontrada
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Any

from .stream import StreamLine
from .utils.text_utils import clean_option_text

logger = logging.getLogger(__name__)

# Padrão "Questão 91", "Questão 92" etc.
_ANCHOR_RE = re.compile(r"Quest[aã]o\s+(\d{1,3})", re.IGNORECASE)

# Fontes usadas para os marcadores circulados do ENEM
_MARKER_FONTS: frozenset[str] = frozenset({
    "BundesbahnPiStd-1",
    "BundesbahnPiStd-2",
})

# Fallback: padrão textual quando a fonte não está disponível
_MARKER_WITH_TEXT_RE = re.compile(r"^[\(\s]*([ABCDE])[\)\.\s\t]\s*(.*)?$")
_MARKER_ISOLATED_RE = re.compile(r"^([ABCDE])$")

LETTERS = ["A", "B", "C", "D", "E"]


@dataclass
class QuestionData:
    """Questão extraída do stream com stem e alternativas."""

    number: int
    anchor_line: StreamLine
    stem_lines: list[StreamLine] = field(default_factory=list)
    options: dict[str, list[StreamLine]] = field(default_factory=dict)

    @property
    def stem_text(self) -> str:
        return _lines_to_text(self.stem_lines)

    def option_text(self, letter: str) -> str:
        lines = self.options.get(letter, [])
        raw = _lines_to_text(lines)
        return clean_option_text(raw, letter)

    @property
    def source_pages(self) -> list[int]:
        all_lines = [self.anchor_line] + self.stem_lines
        for lines in self.options.values():
            all_lines.extend(lines)
        return sorted({l.page for l in all_lines})


def split_questions(stream: list[StreamLine]) -> list[QuestionData]:
    """
    Divide o stream em questões e cada questão em stem + alternativas.
    """
    chunks = _split_by_anchors(stream)
    chunks = _recover_cross_column_options(chunks)
    questions: list[QuestionData] = []

    for q_num, anchor_line, chunk_lines in chunks:
        stem_lines, options = _split_by_markers(chunk_lines)
        qdata = QuestionData(
            number=q_num,
            anchor_line=anchor_line,
            stem_lines=stem_lines,
            options=options,
        )
        questions.append(qdata)
        logger.debug(
            f"[splitter] Q{q_num}: {len(stem_lines)} linhas stem, "
            f"opções={list(options.keys())}, "
            f"páginas={qdata.source_pages}"
        )

    logger.info(f"[splitter] {len(questions)} questão(ões) extraída(s)")
    return questions


# ── Divisão por âncoras ────────────────────────────────────────────────────────

def _split_by_anchors(
    stream: list[StreamLine],
) -> list[tuple[int, StreamLine, list[StreamLine]]]:
    """
    Divide o stream em chunks por "Questão N".
    Retorna lista de (numero, anchor_line, linhas_do_chunk).
    """
    chunks: list[tuple[int, StreamLine, list[StreamLine]]] = []
    current_num: int | None = None
    current_anchor: StreamLine | None = None
    current_lines: list[StreamLine] = []

    for line in stream:
        m = _ANCHOR_RE.search(line.text)
        if m:
            if current_num is not None:
                chunks.append((current_num, current_anchor, current_lines))
            current_num = int(m.group(1))
            current_anchor = line
            current_lines = []
        elif current_num is not None:
            current_lines.append(line)

    if current_num is not None:
        chunks.append((current_num, current_anchor, current_lines))

    return chunks


# ── Recuperação de opções em layout de duas colunas ───────────────────────────

def _recover_cross_column_options(
    chunks: list[tuple[int, StreamLine, list[StreamLine]]],
) -> list[tuple[int, StreamLine, list[StreamLine]]]:
    """
    Corrige questões com layout visual de 2 colunas de opções (ex: A/B/C em
    col=0 e D/E em col=1 da mesma página).

    Problema: no stream (col=0 antes de col=1), o âncora da questão seguinte
    (col=0) vem antes dos marcadores D/E (col=1), então D/E ficam no chunk errado.

    Estratégia: buscar D/E em qualquer posição do próximo chunk, mas só aceitar
    marcadores cujo y coincide com o y de A ou B do chunk atual (±tolerância).
    Roubar esses marcadores e o conteúdo até o y do último marcador ABC (y_C).
    """
    if len(chunks) < 2:
        return chunks

    _Y_MATCH_TOL = 60   # px: tolerância para considerar D "no mesmo y" que A

    result = [list(t) for t in chunks]

    for i in range(len(result) - 1):
        q_num, anchor, lines = result[i]
        next_num, next_anchor, next_lines = result[i + 1]

        # Coletar y dos marcadores A-E já encontrados no chunk atual
        marker_ys: dict[str, float] = {}
        opt_pages: set[int] = set()
        for line in lines:
            if line.font_name in _MARKER_FONTS:
                t = line.text.strip()
                if t and t[0].upper() in "ABCDE":
                    letter = t[0].upper()
                    marker_ys[letter] = line.bbox[1]
                    opt_pages.add(line.page)

        # Só intervir se tem A,B,C mas falta D e/ou E
        if not {"A", "B", "C"}.issubset(marker_ys):
            continue
        missing = {"D", "E"} - marker_ys.keys()
        if not missing:
            continue

        # Referência de y para D≈A e E≈B (ou A/B caso D/E não mapeiam exatamente)
        y_refs = list(marker_ys.values())   # y de A, B, C em ordem
        # y máximo das opções conhecidas (y_C) → limite superior para roubo
        y_max_known = max(y_refs)

        # Buscar D/E no próximo chunk: mesma página, y ≈ algum y de referência
        de_indices: dict[str, int] = {}   # letra → índice em next_lines
        for j, line in enumerate(next_lines):
            if line.font_name not in _MARKER_FONTS:
                continue
            t = line.text.strip()
            letter = t[0].upper() if t else ""
            if letter not in missing:
                continue
            if line.page not in opt_pages:
                continue
            # Aceitar apenas se y é próximo de algum marcador já conhecido
            if any(abs(line.bbox[1] - yr) <= _Y_MATCH_TOL for yr in y_refs):
                de_indices[letter] = j

        if not de_indices:
            continue

        # Determinar range de linhas a roubar:
        # do primeiro D/E encontrado até o final do conteúdo com y <= y_max_known
        steal_start = min(de_indices.values())
        steal_end = steal_start

        # Estender até cobrir todo conteúdo de D/E (y ≤ y_max_known na mesma col/page)
        de_col = next_lines[steal_start].col
        de_page = next_lines[steal_start].page
        for j in range(steal_start, len(next_lines)):
            line = next_lines[j]
            if line.page != de_page or line.col != de_col:
                break
            if line.bbox[1] > y_max_known:
                break
            steal_end = j + 1

        if steal_end > steal_start:
            stolen = next_lines[steal_start:steal_end]
            result[i][2] = lines + stolen
            result[i + 1][2] = next_lines[:steal_start] + next_lines[steal_end:]
            logger.debug(
                f"[splitter] Q{q_num}: {len(stolen)} linha(s) de "
                f"{sorted(de_indices)} recuperada(s) do chunk Q{next_num}"
            )

    return [tuple(t) for t in result]  # type: ignore[return-value]


# ── Divisão por marcadores de alternativa ─────────────────────────────────────

def _split_by_markers(
    lines: list[StreamLine],
) -> tuple[list[StreamLine], dict[str, list[StreamLine]]]:
    """
    Divide as linhas de uma questão em stem e alternativas A-E.

    Usa detecção por fonte (BundesbahnPiStd) como método primário.
    Cai para heurística regex se não encontrar marcadores de fonte.
    """
    marker_indices = _find_marker_indices_by_font(lines)

    if not marker_indices:
        marker_indices = _find_marker_indices_heuristic(lines)

    if not marker_indices:
        # Sem alternativas: tudo é stem
        return lines, {}

    stem_lines = lines[: marker_indices[0][0]]
    options: dict[str, list[StreamLine]] = {}

    for i, (idx, letter) in enumerate(marker_indices):
        if i + 1 < len(marker_indices):
            end_idx = marker_indices[i + 1][0]
        else:
            end_idx = len(lines)
        options[letter] = lines[idx:end_idx]

    return stem_lines, options


def _find_marker_indices_by_font(
    lines: list[StreamLine],
) -> list[tuple[int, str]]:
    """
    Detecta marcadores pela fonte BundesbahnPiStd (método definitivo).
    Retorna lista de (índice, letra).
    """
    markers: list[tuple[int, str]] = []
    for i, line in enumerate(lines):
        if line.font_name not in _MARKER_FONTS:
            continue
        t = line.text.strip()
        if not t:
            continue
        letter = t[0].upper()
        if letter in "ABCDE":
            markers.append((i, letter))
    return markers


def _find_marker_indices_heuristic(
    lines: list[StreamLine],
) -> list[tuple[int, str]]:
    """
    Fallback: detecta marcadores por padrão textual (regex).
    Usado quando a fonte BundesbahnPiStd não é encontrada.
    """
    candidates: list[tuple[int, str]] = []
    for i, line in enumerate(lines):
        t = line.text.strip()
        if not t:
            continue

        # Letra isolada
        m = _MARKER_ISOLATED_RE.match(t)
        if m:
            candidates.append((i, m.group(1).upper()))
            continue

        # Letra com texto após
        m = _MARKER_WITH_TEXT_RE.match(t)
        if m:
            letter = m.group(1).upper()
            # Só aceitar se for curto ou negrito (evitar "A fragmentação dos hábitats...")
            is_short = len(t) <= 3
            if is_short:
                candidates.append((i, letter))

    # Validar: precisa ter pelo menos A, B, C em ordem
    by_letter = {letter: idx for idx, letter in candidates}
    if not {"A", "B", "C"}.issubset(by_letter.keys()):
        return []

    # Retornar em ordem de letras, garantindo que estão em ordem crescente de índice
    result = [(by_letter[l], l) for l in LETTERS if l in by_letter]
    indices = [idx for idx, _ in result]
    if indices != sorted(indices):
        return []

    return result


# ── Utilitários ────────────────────────────────────────────────────────────────

def _lines_to_text(lines: list[StreamLine]) -> str:
    """Junta linhas em texto limpo."""
    parts = [l.text.strip() for l in lines if l.text.strip()]
    return "\n".join(parts)
