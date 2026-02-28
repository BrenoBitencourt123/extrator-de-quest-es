"""Correção de questões extraídas usando Claude Haiku Vision.

Para cada questão, renderiza a página do PDF e pede ao modelo para corrigir
statement e alternativas, eliminando erros do parser de regex.
"""
from __future__ import annotations

import base64
import json
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from io import BytesIO

import anthropic
import fitz

from src.question_parser import _compute_confidence
from src.schemas import Alternative, ExtractedQuestion

_MODEL = "claude-haiku-4-5-20251001"
_MAX_TOKENS = 600
_MAX_WORKERS = 2
_RETRY_ATTEMPTS = 4
_RETRY_WAIT_BASE = 30  # segundos — backoff exponencial: 30, 60, 120

_PROMPT_TEMPLATE = """\
Você está corrigindo a extração da QUESTÃO {question_number} de uma prova do ENEM.

Dados extraídos atualmente (podem conter erros):
{current_json}

Olhando a imagem da página do PDF, corrija:
- statement: tudo antes de "A)" — NÃO inclua "Questão N" no statement
- alternatives: exatamente 5 opções A a E
- Remova cabeçalhos de página (ex: "CN - 2° dia | Caderno 7 - AZUL") de qualquer campo
- Se as alternativas referenciam uma figura (ex: "(A)" "(B)"), transcreva o texto exatamente como está
- Se a questão não tiver alternativas (ex: questão aberta), retorne "alternatives": []
- Se houver imagem(ns) visível(is) na questão (figura, gráfico, tabela, foto), insira {{IMAGE_1}}, {{IMAGE_2}} etc. no statement exatamente onde a imagem aparece no texto. Se não houver imagem, não inclua marcadores.

Retorne SOMENTE JSON válido, sem explicação:
{{
  "statement": "...",
  "alternatives": [
    {{"label": "A", "text": "..."}},
    {{"label": "B", "text": "..."}},
    {{"label": "C", "text": "..."}},
    {{"label": "D", "text": "..."}},
    {{"label": "E", "text": "..."}}
  ]
}}"""

_PROMPT_REWRITE = """\
Você está transcrevendo a QUESTÃO {question_number} de uma prova do ENEM.

O texto foi extraído de um PDF com encoding de fonte corrompido e está COMPLETAMENTE ILEGÍVEL (ignore):
{current_json}

IGNORE o texto acima. Olhe SOMENTE a imagem da página e transcreva a questão:
- statement: todo o enunciado antes de "A)" — NÃO inclua "Questão N" no statement
- alternatives: exatamente 5 opções A a E com o texto completo de cada uma
- Remova cabeçalhos de página de qualquer campo
- Se a questão não tiver alternativas, retorne "alternatives": []
- Se houver imagem(ns) visível(is) na questão (figura, gráfico, tabela, foto), insira {{IMAGE_1}}, {{IMAGE_2}} etc. no statement exatamente onde a imagem aparece no texto. Se não houver imagem, não inclua marcadores.

Retorne SOMENTE JSON válido, sem explicação:
{{
  "statement": "...",
  "alternatives": [
    {{"label": "A", "text": "..."}},
    {{"label": "B", "text": "..."}},
    {{"label": "C", "text": "..."}},
    {{"label": "D", "text": "..."}},
    {{"label": "E", "text": "..."}}
  ]
}}"""

_PROMPT_FIX_ALTS = """\
Você está corrigindo a QUESTÃO {question_number} de uma prova do ENEM.

O extrator cometeu um erro específico: incluiu o texto da alternativa A no final do statement,
fazendo com que as demais alternativas ficassem deslocadas (B→A, C→B, D→C, E→D) e a última
alternativa ficasse ausente ou com texto inválido (ex: E="E" ou apenas a letra).

Dados extraídos com erro (para referência — o statement está truncado e as alternativas estão erradas):
{current_json}

Olhando a imagem da página, corrija:
- statement: SOMENTE o enunciado, terminando ANTES de "A)" — não inclua o texto de nenhuma alternativa
- alternatives: exatamente 5 opções A a E com o texto completo de cada uma, como aparecem na página
- Remova cabeçalhos de página (ex: "CN - 2° dia | Caderno 7 - AZUL") de qualquer campo
- Se houver imagem(ns) visível(is) na questão (figura, gráfico, tabela, foto), insira {{IMAGE_1}}, {{IMAGE_2}} etc. no statement exatamente onde a imagem aparece. Se não houver imagem, não inclua marcadores.

Retorne SOMENTE JSON válido, sem explicação:
{{
  "statement": "...",
  "alternatives": [
    {{"label": "A", "text": "..."}},
    {{"label": "B", "text": "..."}},
    {{"label": "C", "text": "..."}},
    {{"label": "D", "text": "..."}},
    {{"label": "E", "text": "..."}}
  ]
}}"""


def _render_page_base64(pdf_bytes: bytes, page_num: int) -> str:
    """Renderiza uma página do PDF (1-indexada) e retorna PNG em base64."""
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    page = doc[page_num - 1]
    pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))
    png_bytes = pix.tobytes("png")
    doc.close()
    return base64.standard_b64encode(png_bytes).decode()


import re as _re

_ALT_PATTERN = _re.compile(r'\n([A-E])\s*\t\s*(.+?)(?=\n[A-E]\s*\t|\n\*|\nLC\s*-|\nCN\s*-|\nCH\s*-|\nMT\s*-|\nQuest|\Z)', _re.DOTALL)
_QUESTION_HEADER = _re.compile(r'Quest[aã]o\s+0*(\d+)', _re.IGNORECASE)


def _try_fix_from_raw_text(
    question: ExtractedQuestion,
    pdf_bytes: bytes,
) -> ExtractedQuestion | None:
    """Tenta corrigir statement/alternativas usando o texto bruto da página do PDF.

    Retorna questão corrigida se conseguir extrair statement e 5 alternativas,
    ou None se não conseguir (fallback para Claude Vision).
    """
    if not question.source_pages:
        return None

    page_num = question.source_pages[0]
    try:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        page = doc[page_num - 1]
        raw = page.get_text()
        doc.close()
    except Exception:
        return None

    # Isolar o bloco desta questão no texto bruto
    qn = question.question_number
    headers = list(_QUESTION_HEADER.finditer(raw))
    start = 0
    end = len(raw)
    for i, m in enumerate(headers):
        if int(m.group(1)) == qn:
            start = m.end()
            if i + 1 < len(headers):
                end = headers[i + 1].start()
            break
    else:
        # Questão não encontrada pelo número — tentar com o bloco inteiro da página
        pass

    block = raw[start:end]

    # Localizar onde começam as alternativas (padrão: "A \t texto")
    first_alt = _re.search(r'\n([A-E])\s*\t', block)
    if not first_alt:
        return None

    stmt_raw = block[: first_alt.start()].strip()
    alts_raw = block[first_alt.start():]

    alts_found = _ALT_PATTERN.findall(alts_raw)
    if len(alts_found) != 5:
        return None

    stmt_clean = stmt_raw.strip()
    if not stmt_clean:
        return None

    new_alternatives = [
        Alternative(label=label, text=" ".join(text.split()))
        for label, text in alts_found
    ]

    print(f"  [raw_text Q{qn}] corrigido via texto bruto do PDF")
    question.statement = stmt_clean
    question.alternatives = new_alternatives
    from src.question_parser import _compute_confidence
    question.confidence = _compute_confidence(qn, stmt_clean, new_alternatives)
    return question


def _correct_one(
    question: ExtractedQuestion,
    pdf_bytes: bytes,
    client: anthropic.Anthropic,
    force_rewrite: bool = False,
) -> ExtractedQuestion:
    """Corrige uma questão via Claude Vision. Em caso de erro retorna o original."""
    if not question.source_pages:
        return question

    page_num = question.source_pages[0]
    page_b64 = _render_page_base64(pdf_bytes, page_num)

    current_json = json.dumps(
        {
            "statement": question.statement,
            "alternatives": [
                {"label": a.label, "text": a.text} for a in question.alternatives
            ],
        },
        ensure_ascii=False,
        indent=2,
    )
    # Detectar alternativas claramente quebradas (ex: E="E", texto muito curto)
    alts_quebradas = any(
        a.text.strip() == a.label or len(a.text.strip()) < 5
        for a in question.alternatives
    )

    # Tentar corrigir via texto bruto antes de chamar Claude (mais barato e confiável)
    if alts_quebradas and not force_rewrite:
        fixed = _try_fix_from_raw_text(question, pdf_bytes)
        if fixed is not None:
            return fixed

    if force_rewrite:
        template = _PROMPT_REWRITE
    elif alts_quebradas:
        template = _PROMPT_FIX_ALTS
    else:
        template = _PROMPT_TEMPLATE
    template_name = 'REWRITE' if template is _PROMPT_REWRITE else ('FIX_ALTS' if template is _PROMPT_FIX_ALTS else 'TEMPLATE')
    print(f"  [corrector Q{question.question_number}] alts_quebradas={alts_quebradas} | usando={template_name}")
    prompt = template.format(
        question_number=question.question_number,
        current_json=current_json,
    )

    for tentativa in range(_RETRY_ATTEMPTS):
        try:
            resposta = client.messages.create(
                model=_MODEL,
                max_tokens=_MAX_TOKENS,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image",
                                "source": {
                                    "type": "base64",
                                    "media_type": "image/png",
                                    "data": page_b64,
                                },
                            },
                            {"type": "text", "text": prompt},
                        ],
                    }
                ],
            )
            raw = resposta.content[0].text.strip()

            # Extrair JSON mesmo que venha com texto em volta
            start = raw.find("{")
            end = raw.rfind("}") + 1
            if start == -1 or end == 0:
                return question
            data = json.loads(raw[start:end])

            new_statement = data.get("statement", question.statement) or question.statement
            new_alternatives = [
                Alternative(label=a["label"], text=a.get("text", ""))
                for a in data.get("alternatives", [])
                if isinstance(a, dict) and "label" in a
            ]
            new_confidence = _compute_confidence(
                question.question_number, new_statement, new_alternatives
            )

            # Retornar cópia atualizada (Pydantic v2 é mutável)
            question.statement = new_statement
            question.alternatives = new_alternatives
            question.confidence = new_confidence
            return question

        except anthropic.RateLimitError:
            if tentativa < _RETRY_ATTEMPTS - 1:
                time.sleep(_RETRY_WAIT_BASE * (2**tentativa))
            else:
                raise
        except Exception:
            return question  # manter original em qualquer outro erro

    return question


def correct_questions_with_ai(
    questions: list[ExtractedQuestion],
    pdf_bytes: bytes,
    api_key: str,
    on_progress: Callable[[int, int], None] | None = None,
    force_rewrite: bool = False,
) -> list[ExtractedQuestion]:
    """Corrige statement e alternativas de cada questão usando Claude Haiku Vision.

    Args:
        questions: Lista de questões extraídas (pode conter erros).
        pdf_bytes: Bytes brutos do PDF original.
        api_key: Chave da API Anthropic.
        on_progress: Callback opcional chamado com (concluídas, total) a cada questão.

    Returns:
        Lista de questões com statement e alternativas corrigidos.
        Questões com erro na chamada à API são retornadas sem alteração.
    """
    if not questions:
        return questions

    client = anthropic.Anthropic(api_key=api_key)
    total = len(questions)
    concluidas = 0

    # Índice para preservar a ordem original
    indexed = list(enumerate(questions))
    resultados: list[tuple[int, ExtractedQuestion]] = []

    with ThreadPoolExecutor(max_workers=_MAX_WORKERS) as executor:
        futuros = {
            executor.submit(_correct_one, q, pdf_bytes, client, force_rewrite): i
            for i, q in indexed
        }
        for futuro in as_completed(futuros):
            i = futuros[futuro]
            try:
                q_corrigida = futuro.result()
            except Exception:
                q_corrigida = questions[i]
            resultados.append((i, q_corrigida))
            concluidas += 1
            if on_progress:
                on_progress(concluidas, total)

    resultados.sort(key=lambda t: t[0])
    return [q for _, q in resultados]
