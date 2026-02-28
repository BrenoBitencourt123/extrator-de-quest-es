from __future__ import annotations

import base64
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
import time

import anthropic

_MODEL = "claude-haiku-4-5-20251001"
_MAX_TOKENS = 10
_MAX_WORKERS = 2          # 2 workers: ~30 req/min, dentro do limite de 50/min
_RETRY_ATTEMPTS = 4       # Tentativas máximas por imagem
_RETRY_WAIT_BASE = 30     # Segundos de espera base ao bater rate limit

_PROMPT = (
    "Esta imagem foi extraída de uma questão do ENEM. "
    "Classifique: FIGURA se contém diagrama, gráfico, tabela, estrutura química, "
    "circuito elétrico, mapa, figura geométrica, fórmula matemática ou qualquer "
    "imagem relevante para responder a questão; "
    "LIXO se contém apenas linhas decorativas, bordas de página, separadores "
    "finos ou fragmentos sem sentido visual. "
    "Responda apenas FIGURA ou LIXO."
)


def filter_images_with_ai(
    images_by_question: dict[int, list[tuple[str, bytes]]],
    api_key: str,
) -> dict[int, list[tuple[str, bytes]]]:
    """Filtra recortes usando Claude Haiku Vision para descartar falsos positivos.

    Percorre todos os recortes extraídos e descarta os que o modelo classificar
    como LIXO (bordas, linhas decorativas, fragmentos sem sentido). Executa as
    chamadas à API em paralelo para minimizar a latência total.
    """
    client = anthropic.Anthropic(api_key=api_key)

    # Lista plana de (q_num, idx_original, ext, content) para processamento paralelo
    tarefas: list[tuple[int, int, str, bytes]] = [
        (q_num, idx, ext, content)
        for q_num, imagens in images_by_question.items()
        for idx, (ext, content) in enumerate(imagens)
    ]

    if not tarefas:
        return {}

    def validar(tarefa: tuple[int, int, str, bytes]) -> tuple[int, int, bool]:
        q_num, idx, ext, content = tarefa
        b64 = base64.standard_b64encode(content).decode()
        media_type = f"image/{ext}"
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
                                        "media_type": media_type,
                                        "data": b64,
                                    },
                                },
                                {"type": "text", "text": _PROMPT},
                            ],
                        }
                    ],
                )
                classificacao = resposta.content[0].text.strip().upper()
                return q_num, idx, classificacao == "FIGURA"
            except anthropic.RateLimitError:
                if tentativa < _RETRY_ATTEMPTS - 1:
                    # Backoff exponencial: 30s, 60s, 120s
                    time.sleep(_RETRY_WAIT_BASE * (2 ** tentativa))
                else:
                    raise
        return q_num, idx, True  # fallback: mantém a imagem em caso de erro

    # Resultados: {q_num: [(idx_original, imagem)]}
    validos: dict[int, list[tuple[int, tuple[str, bytes]]]] = defaultdict(list)

    with ThreadPoolExecutor(max_workers=_MAX_WORKERS) as executor:
        futuros = {executor.submit(validar, t): t for t in tarefas}
        for futuro in as_completed(futuros):
            tarefa = futuros[futuro]
            q_num, idx, ext, content = tarefa
            _, _, e_figura = futuro.result()
            if e_figura:
                validos[q_num].append((idx, (ext, content)))

    # Reconstrói o dict preservando a ordem original por questão
    resultado: dict[int, list[tuple[str, bytes]]] = {}
    for q_num in sorted(validos):
        imagens_ordenadas = sorted(validos[q_num], key=lambda item: item[0])
        resultado[q_num] = [img for _, img in imagens_ordenadas]

    return resultado
