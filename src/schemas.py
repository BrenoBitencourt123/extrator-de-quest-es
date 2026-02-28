from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field

ReviewStatus = Literal["pending", "approved", "rejected", "fixed"]
SourceType = Literal["pdf", "screenshot", "auto"]


class PageExtraction(BaseModel):
    page_number: int = Field(ge=1)
    text: str
    char_count: int = Field(ge=0)


class Alternative(BaseModel):
    label: str
    text: str


class QuestionImage(BaseModel):
    url: str
    position: str = "body"  # "body" | "after_statement" | "after_alternatives"
    width: int | None = None
    height: int | None = None
    local_path: str | None = None


class ExtractedQuestion(BaseModel):
    question_number: int | None = None
    statement: str
    alternatives: list[Alternative] = Field(default_factory=list)
    source_pages: list[int] = Field(default_factory=list)
    raw_block: str
    confidence: float = Field(ge=0.0, le=1.0)
    images: list[QuestionImage] = Field(default_factory=list)
    review_status: ReviewStatus = "pending"
    confidence_score: float = Field(default=0.0, ge=0.0, le=1.0)
    validation_errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    extraction_source: str = "pdf_native"
    pass_number: int = Field(default=1, ge=1)
    pass1_confidence: float | None = None
    pass2_confidence: float | None = None


# ─── Schemas de saída para o Atlas ───────────────────────────────────────────

class AtlasAlternative(BaseModel):
    letter: str
    text: str
    image_url: str | None = None


class AtlasImage(BaseModel):
    url: str
    caption: str | None = None
    order: int | None = None


class AtlasQuestion(BaseModel):
    number: int | None
    area: str | None = None        # "natureza" | "humanas" | "linguagens" | "matematica"
    statement: str
    images: list[AtlasImage] | None = None
    alternatives: list[AtlasAlternative] = Field(default_factory=list)
    correct_answer: str | None = None
    explanation: str | None = None
    foreign_language: str | None = None   # ex: "ingles" | "espanhol"
    requires_image: bool | None = None
    image_reason: str | None = None


class AtlasPayload(BaseModel):
    year: int | None = None
    questions: list[AtlasQuestion] = Field(default_factory=list)


# ─── Payload interno ──────────────────────────────────────────────────────────

class QuestionsPayload(BaseModel):
    file_name: str
    processed_at: str
    total_pages: int = Field(ge=0)
    total_questions: int = Field(ge=0)
    questions: list[ExtractedQuestion] = Field(default_factory=list)

    @classmethod
    def create(
        cls,
        file_name: str,
        total_pages: int,
        questions: list[ExtractedQuestion],
    ) -> "QuestionsPayload":
        return cls(
            file_name=file_name,
            processed_at=datetime.now(timezone.utc).isoformat(),
            total_pages=total_pages,
            total_questions=len(questions),
            questions=questions,
        )


class ReviewTask(BaseModel):
    job_id: str
    question_number: int | None = None
    status: ReviewStatus = "pending"
    confidence_score: float = Field(default=0.0, ge=0.0, le=1.0)
    reasons: list[str] = Field(default_factory=list)
    pass_number: int = Field(default=1, ge=1)
    extraction_source: str = "pdf_native"


class ExtractionJob(BaseModel):
    job_id: str
    source_type: SourceType
    exam_id: str | None = None
    created_at: str
    updated_at: str
    current_pass: int = Field(default=1, ge=1)
    status: str = "needs_review"
    questions: list[ExtractedQuestion] = Field(default_factory=list)
    review_queue: list[ReviewTask] = Field(default_factory=list)
    metrics: dict[str, int | float] = Field(default_factory=dict)
    audit: dict[str, str | int | float | dict] = Field(default_factory=dict)
