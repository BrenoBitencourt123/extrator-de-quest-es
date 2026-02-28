"""
Etapa H — Validator
Valida cada questão extraída segundo as regras definidas.

Regras:
  1. Stem não vazio (texto ou imagem)
  2. 5 alternativas presentes (A..E) ou needs_review
  3. Nenhuma alternativa completamente vazia
  4. Detecção de vazamento: alternativa A muito grande contendo início do enunciado
  5. Orphan images → needs_review
  6. Ausência de opções → needs_review (não broken, pois pode ser questão de redação)

Status:
  ok          → tudo correto
  needs_review → algum problema mas pode ser usado com cautela
  broken       → questão inutilizável (stem vazio, etc.)
"""
from __future__ import annotations

import logging
import re

from .models import BlockContent, ValidationStatus
from .utils.text_utils import is_likely_stem_beginning

logger = logging.getLogger(__name__)

LETTERS = ["A", "B", "C", "D", "E"]

# Razão máxima entre o tamanho da alternativa A e a média das outras
# acima disto → suspeita de vazamento do enunciado
_LEAK_RATIO_THRESHOLD = 3.5


def validate_question(
    stem: BlockContent,
    options: dict[str, BlockContent],
    option_issues: list[str],
    image_issues: list[str],
) -> dict:
    """
    Executa todas as validações e retorna um dict de validation.

    Retorna:
      {
        "status": "ok" | "needs_review" | "broken",
        "issues": ["...", ...]
      }
    """
    issues: list[str] = list(option_issues) + list(image_issues)
    status = ValidationStatus.OK

    # --- 1. Stem vazio ---
    if stem.is_empty:
        issues.append("stem_empty")
        status = ValidationStatus.BROKEN

    # --- 2. Alternativas ---
    has_options = bool(options)
    present = [l for l in LETTERS if l in options and not options[l].is_empty]

    if not has_options or len(present) < 3:
        if "no_option_markers" not in issues:
            issues.append(f"missing_options: {[l for l in LETTERS if l not in options]}")
        status = _escalate(status, ValidationStatus.NEEDS_REVIEW)

    elif len(present) < 5:
        missing = [l for l in LETTERS if l not in present]
        issues.append(f"incomplete_options: {missing}")
        status = _escalate(status, ValidationStatus.NEEDS_REVIEW)

    # --- 3. Alternativas vazias ---
    for letter in LETTERS:
        if letter in options and options[letter].is_empty:
            issues.append(f"option_{letter}_empty")
            status = _escalate(status, ValidationStatus.NEEDS_REVIEW)

    # --- 4. Detecção de vazamento do enunciado na alternativa A ---
    if "A" in options:
        leak = _check_stem_leak(stem, options["A"], options)
        if leak:
            issues.append("stem_leaked_into_A")
            status = _escalate(status, ValidationStatus.NEEDS_REVIEW)

    # --- 5. Orphan images ---
    if any("orphan_image" in issue for issue in issues):
        status = _escalate(status, ValidationStatus.NEEDS_REVIEW)

    logger.debug(
        f"[validate] status={status.value} | issues={issues}"
    )
    return {
        "status": status.value,
        "issues": issues,
    }


def _escalate(
    current: ValidationStatus,
    new: ValidationStatus,
) -> ValidationStatus:
    """Retorna o pior dos dois status."""
    order = [ValidationStatus.OK, ValidationStatus.NEEDS_REVIEW, ValidationStatus.BROKEN]
    return order[max(order.index(current), order.index(new))]


def _check_stem_leak(
    stem: BlockContent,
    opt_a: BlockContent,
    all_options: dict[str, BlockContent],
) -> bool:
    """
    Detecta se o enunciado vazou para a alternativa A.

    Heurísticas:
    1. Alternativa A tem texto muito maior que a média das outras
    2. Início do texto da alternativa A parece ser início de enunciado
    """
    if not opt_a.text.strip():
        return False

    # Comprimento de A vs média das demais
    other_lens = [
        len(all_options[l].text.strip())
        for l in LETTERS[1:]  # B, C, D, E
        if l in all_options and all_options[l].text.strip()
    ]

    if other_lens:
        avg_other = sum(other_lens) / len(other_lens)
        len_a = len(opt_a.text.strip())

        if avg_other > 0 and len_a / avg_other > _LEAK_RATIO_THRESHOLD:
            # A é muito maior que as outras → suspeita
            # Verificar se o texto parece enunciado
            first_200 = opt_a.text[:200].lower()
            if is_likely_stem_beginning(first_200):
                return True

            # Se stem está quase vazio e A está enorme → vazamento óbvio
            if not stem.text.strip() and len_a > 100:
                return True

    return False
