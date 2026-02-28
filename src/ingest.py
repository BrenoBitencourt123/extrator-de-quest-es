from __future__ import annotations

from datetime import datetime, timezone

from src.schemas import SourceType


def resolve_source_type(
    requested: str,
    *,
    has_pdf: bool,
    screenshot_count: int,
) -> SourceType:
    normalized = (requested or "auto").strip().lower()
    if normalized in {"pdf", "screenshot"}:
        return normalized  # type: ignore[return-value]

    if has_pdf:
        return "pdf"
    if screenshot_count > 0:
        return "screenshot"
    raise ValueError("Nenhum arquivo de entrada fornecido (PDF ou screenshot).")


def build_job_metadata(
    *,
    exam_id: str | None,
    source_type: SourceType,
    user_id: str | None = None,
) -> dict[str, str]:
    now = datetime.now(timezone.utc).isoformat()
    return {
        "exam_id": exam_id or "",
        "source_type": source_type,
        "user_id": user_id or "system",
        "created_at": now,
        "updated_at": now,
    }
