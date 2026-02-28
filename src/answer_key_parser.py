from __future__ import annotations

import re
import unicodedata

from src.pdf_reader import read_pdf_pages

_LETTER_SET = {"A", "B", "C", "D", "E"}


def _normalize_text(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text)
    no_accents = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    return no_accents.upper()


def parse_answer_key_pdf(file_bytes: bytes) -> dict[int, str]:
    """Extrai gabarito de um PDF em formato de pares questao->alternativa.

    Aceita formatos comuns como:
    - "91 D", "91-D", "91) D", "91.D"
    - tabelas com tokens sequenciais: "91 D 92 A 93 C ..."
    """
    pages = read_pdf_pages(file_bytes)
    if not pages:
        return {}

    merged_text = "\n".join(page.text for page in pages if page.text)
    normalized = _normalize_text(merged_text)
    if not normalized.strip():
        return {}

    # 1) Extracao direta por regex de pares "numero + letra".
    pairs: list[tuple[int, str]] = []
    for match in re.finditer(r"\b(\d{1,3})\s*[-:.)]?\s*([A-E])\b", normalized):
        qn = int(match.group(1))
        letter = match.group(2)
        if 1 <= qn <= 300 and letter in _LETTER_SET:
            pairs.append((qn, letter))

    # 2) Fallback para textos muito fragmentados.
    if not pairs:
        tokens = re.findall(r"\d{1,3}|[A-E]", normalized)
        for i in range(len(tokens) - 1):
            if tokens[i].isdigit() and tokens[i + 1] in _LETTER_SET:
                qn = int(tokens[i])
                if 1 <= qn <= 300:
                    pairs.append((qn, tokens[i + 1]))

    answer_key: dict[int, str] = {}
    for qn, letter in pairs:
        answer_key[qn] = letter

    return answer_key

