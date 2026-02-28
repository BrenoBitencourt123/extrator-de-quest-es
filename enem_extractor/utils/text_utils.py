"""Utilitários de normalização e limpeza de texto."""
from __future__ import annotations

import re


def normalize_text(text: str) -> str:
    """Remove espaços duplicados, quebras de linha excessivas e caracteres inválidos."""
    # Substituir \r\n e \r por \n
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # Remover espaços no início/fim de cada linha
    lines = [line.strip() for line in text.split("\n")]
    # Remover linhas vazias consecutivas (manter no máximo 1)
    result = []
    prev_empty = False
    for line in lines:
        if not line:
            if not prev_empty:
                result.append("")
            prev_empty = True
        else:
            result.append(line)
            prev_empty = False
    return "\n".join(result).strip()


def clean_option_text(text: str, letter: str) -> str:
    """
    Remove o marcador da alternativa do início e do fim do texto.
    Ex: 'A texto da alternativa' -> 'texto da alternativa'
    Ex: 'texto da alternativa\nA' -> 'texto da alternativa'  (artefato PDF multi-linha)
    """
    text = text.strip()
    # Padrões de prefixo: "A)", "A.", "A ", "(A)"
    prefix_patterns = [
        rf"^\({letter}\)\s*",
        rf"^{letter}\)\s*",
        rf"^{letter}\.\s*",
        rf"^{letter}\s+",
    ]
    for pat in prefix_patterns:
        text = re.sub(pat, "", text, flags=re.IGNORECASE)
    text = text.strip()

    # Artefato PDF: marcador isolado no final (ex: "texto\nA" ou "texto\nA ")
    # Ocorre quando o PDF separa a letra marcadora do texto da alternativa
    # em sub-linhas com y levemente diferentes.
    text = re.sub(rf"\n{letter}\s*$", "", text, flags=re.IGNORECASE).strip()

    return text


def join_lines(lines: list[str]) -> str:
    """Junta linhas de texto de forma inteligente (hifenização, etc.)."""
    if not lines:
        return ""
    result = []
    for i, line in enumerate(lines):
        if i == 0:
            result.append(line)
        elif line and result and result[-1].endswith("-"):
            # Hifenização: remove o hífen e junta
            result[-1] = result[-1][:-1] + line
        elif line:
            result.append(" " + line)
    return "".join(result).strip()


def is_likely_stem_beginning(text: str) -> bool:
    """
    Heurística para detectar se um texto parece ser o início de um enunciado.
    Usado para detectar vazamento de enunciado na alternativa A.
    """
    # Indicadores típicos de início de enunciado
    indicators = [
        r"(texto|trecho|tabela|figura|gráfico|charge|tirinha|poema)",
        r"(leia|observe|analise|considere|segundo|de acordo)",
        r"(em \d{4}|no ano|no brasil|no mundo)",
        r"(a\s+seguinte|o\s+seguinte|os\s+seguintes|as\s+seguintes)",
    ]
    text_lower = text.lower()
    for pattern in indicators:
        if re.search(pattern, text_lower):
            return True
    return False
