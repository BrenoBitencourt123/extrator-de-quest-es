from __future__ import annotations

import re
import unicodedata

from src.schemas import Alternative, ExtractedQuestion, PageExtraction

QUESTION_START_PATTERN = re.compile(r"^\s*questao\s*(\d{1,3})\b", re.IGNORECASE)

# Candidato a rótulo de alternativa: letra A-E + delimitador opcional + conteúdo não-vazio
_ALT_CANDIDATE_RE = re.compile(r"^\s*([A-E])\s*[\)\.\-]?\s+(\S.*)")

# Linha que é apenas o cabeçalho "Questão N"
_QUESTION_HEADER_RE = re.compile(r"^\s*questão?\s+\d+\s*$", re.IGNORECASE)

# Ruído de cabeçalho de página do ENEM e barcodes
_PAGE_NOISE_RE = re.compile(
    r"(?:CN|CH|LC|MT|BI)\s*-\s*\d+[°o]?\s*dia\s*\|[^\n]*"
    r"|\*[A-Z0-9]{5,}\*",
    re.IGNORECASE,
)


def _normalize_for_match(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text)
    no_accents = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    return no_accents.lower()


def _extract_question_number(line: str) -> int | None:
    normalized_line = _normalize_for_match(line)
    match = QUESTION_START_PATTERN.match(normalized_line)
    if match:
        return int(match.group(1))
    return None


def _is_question_start(line: str) -> bool:
    return _extract_question_number(line) is not None


def _strip_page_noise(text: str) -> str:
    """Remove cabeçalhos de seção e barcodes do texto extraído."""
    cleaned = _PAGE_NOISE_RE.sub("", text)
    return re.sub(r"\n{3,}", "\n\n", cleaned).strip()


def _split_alternatives(block: str) -> tuple[str, list[Alternative]]:
    """Separa enunciado e alternativas usando o algoritmo 'último A com B e C seguindo'.

    Algoritmo:
    1. Remove ruído de página antes de parsear.
    2. Coleta todas as linhas candidatas a rótulo de alternativa (A-E + conteúdo).
    3. Encontra o ÚLTIMO "A" que tem pelo menos "B" e "C" aparecendo após ele.
    4. Tudo antes desse "A" é statement; desse ponto em diante são alternativas.
    5. Remove a linha "Questão N" do statement.

    Isso resolve o falso positivo "A enorme quantidade..." (artigo português):
    mesmo que match como candidato, não é o último "A" com B,C seguindo.
    """
    clean = _strip_page_noise(block)
    lines = [ln.strip() for ln in clean.splitlines() if ln.strip()]

    # Coletar candidatos: (índice_linha, label, texto_da_linha)
    labeled: list[tuple[int, str, str]] = []
    for i, line in enumerate(lines):
        m = _ALT_CANDIDATE_RE.match(line)
        if m:
            labeled.append((i, m.group(1), m.group(2).strip()))

    # Encontrar o ÚLTIMO "A" que tem pelo menos "B" e "C" após ele
    alt_start_idx: int | None = None
    for i in range(len(labeled) - 1, -1, -1):
        line_idx, label, _ = labeled[i]
        if label == "A":
            following = {lbl for _, lbl, _ in labeled[i:]}
            if "B" in following and "C" in following:
                alt_start_idx = line_idx
                break

    if alt_start_idx is None:
        # Sem alternativas — bloco inteiro é o statement
        statement = " ".join(
            ln for ln in lines if not _QUESTION_HEADER_RE.match(ln)
        ).strip()
        return statement, []

    # Separar: linhas antes do alt_start são o statement
    statement_lines = [
        ln for ln in lines[:alt_start_idx]
        if not _QUESTION_HEADER_RE.match(ln)
    ]
    alt_lines = lines[alt_start_idx:]

    # Parsear alternativas (suporte a conteúdo em múltiplas linhas)
    alternatives_map: dict[str, list[str]] = {}
    current_label: str | None = None
    for line in alt_lines:
        m = _ALT_CANDIDATE_RE.match(line)
        if m:
            current_label = m.group(1)
            alternatives_map.setdefault(current_label, []).append(m.group(2).strip())
        elif current_label:
            alternatives_map[current_label].append(line)

    statement = " ".join(statement_lines).strip()
    alternatives = [
        Alternative(label=lbl, text=" ".join(alternatives_map[lbl]).strip())
        for lbl in ["A", "B", "C", "D", "E"]
        if lbl in alternatives_map
    ]
    return statement, alternatives


def _compute_confidence(
    question_number: int | None,
    statement: str,
    alternatives: list[Alternative],
) -> float:
    score = 0.2
    if question_number is not None:
        score += 0.2
    if statement:
        score += 0.2
    if alternatives:
        score += 0.2
    labels = {alt.label for alt in alternatives}
    if labels == {"A", "B", "C", "D", "E"}:
        score += 0.2
    return round(min(score, 1.0), 2)


def _finalize_block(block_lines: list[str], pages: list[int]) -> ExtractedQuestion | None:
    raw_block = "\n".join(block_lines).strip()
    if not raw_block:
        return None

    first_non_empty = next((ln for ln in block_lines if ln.strip()), "")
    question_number = _extract_question_number(first_non_empty)
    statement, alternatives = _split_alternatives(raw_block)
    confidence = _compute_confidence(question_number, statement, alternatives)

    return ExtractedQuestion(
        question_number=question_number,
        statement=statement or raw_block,
        alternatives=alternatives,
        source_pages=sorted(set(pages)),
        raw_block=raw_block,
        confidence=confidence,
    )


def extract_questions(pages: list[PageExtraction]) -> list[ExtractedQuestion]:
    questions: list[ExtractedQuestion] = []
    current_block: list[str] = []
    current_pages: list[int] = []

    for page in pages:
        page_lines = [ln for ln in page.text.splitlines() if ln.strip()]
        for line in page_lines:
            if _is_question_start(line) and current_block:
                question = _finalize_block(current_block, current_pages)
                if question:
                    questions.append(question)
                current_block = [line]
                current_pages = [page.page_number]
            else:
                current_block.append(line)
                if page.page_number not in current_pages:
                    current_pages.append(page.page_number)

    if current_block:
        question = _finalize_block(current_block, current_pages)
        if question:
            questions.append(question)

    deduped: list[ExtractedQuestion] = []
    seen_numbers: set[int] = set()
    for question in questions:
        if question.question_number is None:
            continue
        if question.question_number in seen_numbers:
            continue
        seen_numbers.add(question.question_number)
        deduped.append(question)

    return deduped
