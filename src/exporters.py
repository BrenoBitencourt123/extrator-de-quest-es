from __future__ import annotations

from src.schemas import (
    AtlasAlternative,
    AtlasImage,
    AtlasPayload,
    AtlasQuestion,
    PageExtraction,
    QuestionsPayload,
)


def pages_to_txt(pages: list[PageExtraction]) -> str:
    chunks: list[str] = []
    for page in pages:
        chunks.append(f"===== PAGE {page.page_number} =====\n{page.text}\n")
    return "\n".join(chunks).strip() + "\n"


def payload_to_json(payload: QuestionsPayload) -> str:
    return payload.model_dump_json(indent=2, ensure_ascii=False)


def payload_to_atlas_json(
    payload: QuestionsPayload,
    *,
    year: int | None = None,
    area: str | None = None,
    day: int | None = None,
    answer_key: dict[int, str] | None = None,
) -> str:
    """Converte o payload interno para o formato consumido pelo Atlas."""
    atlas_questions: list[AtlasQuestion] = []

    for q in payload.questions:
        # Alternativas: label → letter, mantém text, image_url vazio por enquanto
        atlas_alts = [
            AtlasAlternative(letter=alt.label, text=alt.text, image_url=None)
            for alt in q.alternatives
        ]

        # Imagens: apenas as que já têm URL (após upload pro Supabase)
        atlas_images_list = [
            AtlasImage(url=img.url, order=i + 1)
            for i, img in enumerate(q.images)
            if img.url
        ]

        atlas_questions.append(
            AtlasQuestion(
                number=q.question_number,
                area=area,
                statement=q.statement,
                images=atlas_images_list if atlas_images_list else None,
                alternatives=atlas_alts,
                correct_answer=(
                    answer_key.get(q.question_number)
                    if answer_key and q.question_number is not None
                    else None
                ),
            )
        )

    atlas_payload = AtlasPayload(
        year=year,
        questions=atlas_questions,
    )

    return atlas_payload.model_dump_json(indent=2, ensure_ascii=False, exclude_none=True)
