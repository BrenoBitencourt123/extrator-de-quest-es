from __future__ import annotations

import httpx

from src.pipeline import run_pipeline
from src.schemas import QuestionsPayload


class SupabaseUploader:
    """Faz upload de imagens para o Supabase Storage e salva questões via REST API."""

    _BUCKET = "question-images"

    def __init__(self, supabase_url: str, service_key: str) -> None:
        self._url = supabase_url.rstrip("/")
        self._headers = {
            "apikey": service_key,
            "Authorization": f"Bearer {service_key}",
        }

    def upload_image(
        self,
        question_number: int,
        img_index: int,
        img_bytes: bytes,
        *,
        exam_id: str = "",
    ) -> str:
        """Faz upload de uma imagem para o bucket question-images e retorna a URL pública.

        O path no bucket é "{exam_id}/{question_number:03d}_{img_index}.png" quando
        exam_id for fornecido, ou "{question_number:03d}_{img_index}.png" caso contrário.
        O header x-upsert: true garante que reprocessar a mesma prova não duplica arquivos.
        """
        prefix = f"{exam_id}/" if exam_id else ""
        path = f"{prefix}{question_number:03d}_{img_index}.png"

        storage_url = f"{self._url}/storage/v1/object/{self._BUCKET}/{path}"
        headers = {
            **self._headers,
            "Content-Type": "image/png",
            "x-upsert": "true",
        }
        response = httpx.put(storage_url, content=img_bytes, headers=headers)
        response.raise_for_status()

        return f"{self._url}/storage/v1/object/public/{self._BUCKET}/{path}"

    def save_questions(self, payload: QuestionsPayload, exam_id: str) -> None:
        """Insere ou atualiza as questões na tabela `questions` via PostgREST.

        Usa Prefer: resolution=merge-duplicates para upsert via a constraint
        unique (exam_id, question_number).
        """
        rows = []
        for question in payload.questions:
            images_json = [
                {"url": img.url, "position": img.position}
                for img in question.images
            ]
            rows.append(
                {
                    "exam_id": exam_id,
                    "question_number": question.question_number,
                    "statement": question.statement,
                    "alternatives": [
                        {"label": alt.label, "text": alt.text}
                        for alt in question.alternatives
                    ],
                    "images": images_json,
                    "confidence": question.confidence,
                }
            )

        if not rows:
            return

        rest_url = f"{self._url}/rest/v1/questions"
        headers = {
            **self._headers,
            "Content-Type": "application/json",
            "Prefer": "resolution=merge-duplicates",
        }
        response = httpx.post(rest_url, json=rows, headers=headers)
        response.raise_for_status()


def upload_payload(
    pdf_bytes: bytes,
    file_name: str,
    uploader: SupabaseUploader,
    exam_id: str,
) -> QuestionsPayload:
    """Executa o pipeline completo: extração de texto + imagens + upload + salvamento no banco.

    Args:
        pdf_bytes: Conteúdo binário do PDF.
        file_name: Nome do arquivo (ex: "ENEM_2023_D1.pdf").
        uploader: Instância configurada do SupabaseUploader.
        exam_id: Identificador da prova (ex: "enem-2023-dia1").

    Returns:
        QuestionsPayload com questões enriquecidas e URLs das imagens preenchidas.
    """
    def _upload_fn(question_number: int, img_index: int, img_bytes: bytes) -> str:
        return uploader.upload_image(question_number, img_index, img_bytes, exam_id=exam_id)

    payload = run_pipeline(pdf_bytes, file_name, upload_fn=_upload_fn)
    uploader.save_questions(payload, exam_id)
    return payload
