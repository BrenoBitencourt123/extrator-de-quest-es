"""CLI para processar PDFs do ENEM e fazer upload para o Supabase.

Uso:
    python -m src.main ENEM_2023_D1.pdf
    python -m src.main ENEM_2023_D1.pdf --exam-id enem-2023-dia1

Variáveis de ambiente necessárias:
    SUPABASE_URL         — URL do projeto Supabase (ex: https://xxx.supabase.co)
    SUPABASE_SERVICE_KEY — Service role key do projeto
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Processa PDF do ENEM e faz upload para o Supabase."
    )
    parser.add_argument("pdf_path", help="Caminho para o PDF do ENEM")
    parser.add_argument(
        "--exam-id",
        help="Identificador da prova (ex: enem-2023-dia1). Padrão: nome do arquivo sem extensão.",
    )
    args = parser.parse_args()

    supabase_url = os.getenv("SUPABASE_URL", "")
    service_key = os.getenv("SUPABASE_SERVICE_KEY", "")

    if not supabase_url or not service_key:
        print(
            "Erro: SUPABASE_URL e SUPABASE_SERVICE_KEY devem estar definidos no ambiente "
            "(ou no arquivo .env)."
        )
        sys.exit(1)

    pdf_path = Path(args.pdf_path)
    if not pdf_path.exists():
        print(f"Erro: arquivo '{pdf_path}' não encontrado.")
        sys.exit(1)

    exam_id = args.exam_id or pdf_path.stem
    file_bytes = pdf_path.read_bytes()

    print(f"Processando: {pdf_path.name} | exam_id: {exam_id}")

    from src.supabase_uploader import SupabaseUploader, upload_payload

    uploader = SupabaseUploader(supabase_url, service_key)

    try:
        payload = upload_payload(file_bytes, pdf_path.name, uploader, exam_id)
    except Exception as exc:
        print(f"Erro durante o processamento: {exc}")
        sys.exit(1)

    total_images = sum(len(q.images) for q in payload.questions)
    print(f"\n✓ {len(payload.questions)} questões processadas | {total_images} imagens enviadas\n")

    for question in payload.questions:
        n_imgs = len(question.images)
        status = f"{n_imgs} imagem(ns)" if n_imgs else "sem imagens"
        print(f"  Questão {(question.question_number or 0):03d} — {status}")


if __name__ == "__main__":
    main()
