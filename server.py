"""Backend FastAPI - Atlas Studio Question Extractor."""
from __future__ import annotations

import base64
import io
import os
import time
import uuid
from typing import Any, Literal

import fitz
from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field

load_dotenv()

from src.answer_key_parser import parse_answer_key_pdf
from src.export import ensure_has_reviewed_questions, filter_reviewed_payload
from src.exporters import pages_to_txt, payload_to_atlas_json, payload_to_json
from src.image_extractor import build_question_image_zip
from src.reprocess import merge_reprocessed_questions
from src.review import apply_review_status, build_review_queue
from src.schemas import Alternative, ExtractionJob, ExtractedQuestion, QuestionsPayload, ReviewTask
from src.supabase_uploader import SupabaseUploader
from src.validate import validate_questions

def _is_encoding_broken(questions: list[ExtractedQuestion]) -> bool:
    """Detecta se o encoding da fonte do PDF está quebrado (chars inválidos no texto)."""
    sample = " ".join(q.statement for q in questions[:5] if q.statement)
    if len(sample) < 50:
        return False
    # Heurística 1: muitos chars fora do Latin estendido (ex: ◆ U+25C6)
    pontuacao_ok = set("…—–•·«»\u201c\u201d\u2018\u2019")
    chars_suspeitos = sum(
        1 for c in sample if ord(c) > 0x02FF and c not in pontuacao_ok
    )
    if chars_suspeitos / len(sample) > 0.20:
        return True
    # Heurística 2: palavras muito curtas (encoding ASCII-mapped: média < 3 chars)
    palavras = [w for w in sample.split() if w.strip()]
    if palavras and sum(len(w) for w in palavras) / len(palavras) < 3.0:
        return True
    return False


def _run_enem_extractor_pipeline(
    pdf_bytes: bytes,
    file_name: str,
    job_id: str,
    year: int = 0,
    day: int = 0,
) -> tuple[ExtractionJob, QuestionsPayload, dict[int, list[tuple[str, bytes]]]]:
    """Executa o pipeline enem_extractor e converte para o formato do servidor."""
    import tempfile
    from datetime import datetime, timezone
    from pathlib import Path

    from enem_extractor.pipeline import run_pipeline as _enem_run

    _year = year or 2020
    _day = day or 2

    with tempfile.TemporaryDirectory() as _tmp:
        tmp = Path(_tmp)
        pdf_path = tmp / "input.pdf"
        out_dir = tmp / "output"
        pdf_path.write_bytes(pdf_bytes)

        raw_questions = _enem_run(
            pdf_path=pdf_path,
            out_dir=out_dir,
            year=_year,
            day=_day,
            dpi=350,
            save_debug=False,
        )

        extracted: list[ExtractedQuestion] = []
        images_by_question: dict[int, list[tuple[str, bytes]]] = {}

        for q in raw_questions:
            q_num = q.metadata.get("question_number", 0)
            validation_status = q.validation.get("status", "broken")
            issues = q.validation.get("issues", [])
            conf = {"ok": 1.0, "needs_review": 0.6, "broken": 0.1}.get(validation_status, 0.5)

            raw_parts = [q.stem.text]
            for letter in ["A", "B", "C", "D", "E"]:
                if letter in q.options:
                    raw_parts.append(f"{letter}) {q.options[letter].text}")
            raw_block = "\n".join(p for p in raw_parts if p.strip())

            alternatives = [
                Alternative(label=letter, text=q.options[letter].text)
                for letter in ["A", "B", "C", "D", "E"]
                if letter in q.options
            ]

            ext_q = ExtractedQuestion(
                question_number=q_num,
                statement=q.stem.text,
                alternatives=alternatives,
                source_pages=q.metadata.get("page_span", []),
                raw_block=raw_block,
                confidence=conf,
                confidence_score=conf,
                validation_errors=issues if validation_status != "ok" else [],
                review_status="pending",
            )
            extracted.append(ext_q)

        now = datetime.now(timezone.utc).isoformat()
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        total_pages = len(doc)
        doc.close()

        total_errors = sum(len(q.validation_errors) for q in extracted)
        avg_conf = (
            sum(q.confidence_score for q in extracted) / len(extracted)
            if extracted else 0.0
        )

        job = ExtractionJob(
            job_id=job_id,
            source_type="pdf",
            created_at=now,
            updated_at=now,
            current_pass=1,
            status="needs_review" if any(q.validation_errors for q in extracted) else "ok",
            questions=extracted,
            metrics={
                "total_questions": len(extracted),
                "total_errors": total_errors,
                "avg_confidence": round(avg_conf, 2),
            },
            audit={"pipeline": "enem_extractor_v6"},
        )

        payload = QuestionsPayload.create(
            file_name=file_name,
            total_pages=total_pages,
            questions=extracted,
        )

        return job, payload, images_by_question


app = FastAPI(title="Atlas Studio API", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_jobs: dict[str, dict[str, Any]] = {}
_JOB_TTL = 3600  # 1h


def _cleanup_jobs() -> None:
    now = time.time()
    expired = [job_id for job_id, ctx in _jobs.items() if now - ctx["created_at_ts"] > _JOB_TTL]
    for job_id in expired:
        del _jobs[job_id]


def _get_job_context(job_id: str) -> dict[str, Any]:
    _cleanup_jobs()
    context = _jobs.get(job_id)
    if not context:
        raise HTTPException(status_code=404, detail="Job não encontrado ou expirado.")
    return context


def _serialize_images(images_by_question: dict[int, list[tuple[str, bytes]]]) -> dict[str, list[dict[str, str]]]:
    serialized: dict[str, list[dict[str, str]]] = {}
    for qn, images in images_by_question.items():
        serialized[str(qn)] = [
            {"data": base64.standard_b64encode(img_bytes).decode()}
            for _ext, img_bytes in images
        ]
    return serialized


def _rebuild_payload(context: dict[str, Any]) -> QuestionsPayload:
    job: ExtractionJob = context["job"]
    payload = QuestionsPayload.create(
        file_name=context["file_name"],
        total_pages=context["total_pages"],
        questions=job.questions,
    )
    context["payload"] = payload
    context["job"].review_queue = build_review_queue(job.job_id, job.questions)
    context["job"].updated_at = payload.processed_at
    return payload


def _build_response_payload(context: dict[str, Any]) -> dict[str, Any]:
    job: ExtractionJob = context["job"]
    payload: QuestionsPayload = context["payload"]
    qn_to_pages = {
        str(q.question_number): q.source_pages
        for q in job.questions
        if q.question_number is not None
    }

    answer_key = context.get("answer_key")
    atlas_json = payload_to_atlas_json(
        payload,
        year=context.get("year"),
        area=context.get("area"),
        day=context.get("day"),
        answer_key=answer_key,
    )

    total_chars = sum(len(q.raw_block or "") for q in job.questions)
    return {
        "job_id": job.job_id,
        "session_id": job.job_id,  # backward compatibility
        "source_type": job.source_type,
        "status": job.status,
        "current_pass": job.current_pass,
        "questions": [q.model_dump() for q in job.questions],
        "review_queue": [task.model_dump() for task in job.review_queue],
        "images_by_question": _serialize_images(context["images_by_question"]),
        "payload": payload.model_dump(),
        "txt_output": context["txt_output"],
        "atlas_json": atlas_json,
        "qn_to_pages": qn_to_pages,
        "total_pages": payload.total_pages,
        "total_chars": total_chars,
        "metrics": job.metrics,
        "audit": job.audit,
    }


class ProcessResponse(BaseModel):
    job_id: str
    session_id: str
    source_type: str
    status: str
    current_pass: int
    questions: list[dict]
    review_queue: list[dict]
    images_by_question: dict[str, list[dict[str, str]]]
    payload: dict
    txt_output: str
    atlas_json: str
    qn_to_pages: dict[str, list[int]]
    total_pages: int
    total_chars: int
    metrics: dict[str, int | float]
    audit: dict[str, Any]


class UploadImageItem(BaseModel):
    qn: int
    idx: int
    data: str
    source_qn: int | None = None
    source_idx: int | None = None
    is_alternative: bool = False
    alternative_letter: str | None = None


class UploadSupabaseRequest(BaseModel):
    job_id: str | None = None
    exam_id: str
    images: list[UploadImageItem]
    supabase_url: str
    service_key: str


class UploadSupabaseResponse(BaseModel):
    urls: list[dict]


class DownloadZipRequest(BaseModel):
    job_id: str | None = None
    images: list[UploadImageItem]


class ReprocessLowConfidenceRequest(BaseModel):
    job_id: str


class ReviewAlternativeEdit(BaseModel):
    label: str
    text: str


class ReviewDecisionRequest(BaseModel):
    job_id: str
    question_number: int = Field(ge=1)
    decision: Literal["approved", "rejected", "fixed"]
    statement: str | None = None
    alternatives: list[ReviewAlternativeEdit] | None = None


class ReviewQueueResponse(BaseModel):
    items: list[ReviewTask]


@app.post("/api/process", response_model=ProcessResponse)
async def process_input(
    pdf: UploadFile | None = File(None),
    screenshots: list[UploadFile] | None = File(None),
    source_type: str = Form("auto"),
    exam_id: str = Form(""),
    gabarito_pdf: UploadFile | None = File(None),
    fix_with_ai: bool = Form(True),
    anthropic_key: str = Form(""),
    year: int = Form(0),
    area: str = Form(""),
    day: int = Form(0),
) -> ProcessResponse:
    _cleanup_jobs()

    pdf_bytes: bytes | None = None
    if pdf is not None:
        pdf_bytes = await pdf.read()
        if not pdf_bytes:
            pdf_bytes = None

    screenshot_bytes: list[bytes] = []
    for file in screenshots or []:
        content = await file.read()
        if content:
            screenshot_bytes.append(content)

    if not pdf_bytes and not screenshot_bytes:
        raise HTTPException(status_code=400, detail="Envie um PDF ou ao menos um screenshot.")

    job_id = str(uuid.uuid4())
    file_name = (pdf.filename if pdf else "screenshots.png") or "input"

    if pdf_bytes is None:
        raise HTTPException(status_code=400, detail="Envie um PDF. Screenshots não são suportados nesta versão.")

    try:
        job, payload, images_by_question = _run_enem_extractor_pipeline(
            pdf_bytes=pdf_bytes,
            file_name=file_name,
            job_id=job_id,
            year=year,
            day=day,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    txt_output = pages_to_txt([]) if not payload.questions else "\n".join(
        f"===== QUESTION {q.question_number or 0} =====\n{q.raw_block}" for q in payload.questions
    )

    effective_key = anthropic_key or os.getenv("ANTHROPIC_API_KEY", "")
    encoding_broken = _is_encoding_broken(job.questions)
    needs_correction = encoding_broken or any(
        q.validation_errors or q.confidence_score < 0.85 for q in job.questions
    )
    print(f"[CORRECTOR] fix_with_ai={fix_with_ai} | key={'sim' if effective_key else 'NÃO'} | encoding_broken={encoding_broken} | needs_correction={needs_correction}")
    if needs_correction:
        qs_com_erro = [q.question_number for q in job.questions if q.validation_errors or q.confidence_score < 0.85]
        print(f"[CORRECTOR] Questões com baixa confiança/erros: {qs_com_erro[:10]}{'...' if len(qs_com_erro) > 10 else ''}")
    if fix_with_ai and effective_key and pdf_bytes is not None and needs_correction:
        from src.question_corrector import correct_questions_with_ai

        q1 = next((q for q in job.questions if q.question_number == 1), None)
        if q1:
            print(f"[Q1 ANTES] source_pages={q1.source_pages} | conf={q1.confidence_score:.2f} | stmt={q1.statement[:80]!r}")
        print(f"[CORRECTOR] Iniciando correção com {'force_rewrite' if encoding_broken else 'template normal'}...")
        job.questions = correct_questions_with_ai(
            job.questions, pdf_bytes, effective_key, force_rewrite=encoding_broken
        )
        print("[CORRECTOR] Correção concluída.")
        q1 = next((q for q in job.questions if q.question_number == 1), None)
        if q1:
            print(f"[Q1 DEPOIS] stmt[-60:]={q1.statement[-60:]!r}")
            for a in q1.alternatives:
                print(f"  [{a.label}] {a.text[:60]!r}")
        job.questions = validate_questions(job.questions)
        job.review_queue = build_review_queue(job_id, job.questions)
        payload = QuestionsPayload.create(
            file_name=file_name,
            total_pages=payload.total_pages,
            questions=job.questions,
        )

    answer_key: dict[int, str] | None = None
    if gabarito_pdf is not None:
        gabarito_bytes = await gabarito_pdf.read()
        if gabarito_bytes:
            answer_key = parse_answer_key_pdf(gabarito_bytes)

    _jobs[job_id] = {
        "created_at_ts": time.time(),
        "job": job,
        "payload": payload,
        "images_by_question": images_by_question,
        "file_name": file_name,
        "total_pages": payload.total_pages,
        "txt_output": txt_output,
        "pdf_bytes": pdf_bytes,
        "screenshot_bytes": screenshot_bytes,
        "answer_key": answer_key,
        "year": year or None,
        "area": area or None,
        "day": day or None,
        "fix_with_ai": fix_with_ai,
    }
    response_payload = _build_response_payload(_jobs[job_id])
    return ProcessResponse(**response_payload)


@app.post("/api/reprocess-low-confidence", response_model=ProcessResponse)
async def reprocess_low_confidence(req: ReprocessLowConfidenceRequest) -> ProcessResponse:
    context = _get_job_context(req.job_id)
    current_job: ExtractionJob = context["job"]

    if context.get("pdf_bytes") is None:
        raise HTTPException(status_code=422, detail="Reprocessamento disponível apenas para PDFs.")

    rerun_job, _, _ = _run_enem_extractor_pipeline(
        pdf_bytes=context["pdf_bytes"],
        file_name=context["file_name"],
        job_id=current_job.job_id,
        year=context.get("year") or 0,
        day=context.get("day") or 0,
    )

    merged, replaced = merge_reprocessed_questions(
        current_job.questions,
        rerun_job.questions,
        threshold=0.75,
    )
    current_job.questions = validate_questions(merged)
    current_job.current_pass = max(current_job.current_pass + 1, rerun_job.current_pass)
    current_job.audit["manual_reprocess_replaced"] = replaced
    current_job.review_queue = build_review_queue(current_job.job_id, current_job.questions)
    current_job.metrics["total_errors"] = sum(len(q.validation_errors) for q in current_job.questions)
    current_job.metrics["avg_confidence"] = round(
        (sum(q.confidence_score for q in current_job.questions) / len(current_job.questions))
        if current_job.questions
        else 0.0,
        2,
    )

    _rebuild_payload(context)
    return ProcessResponse(**_build_response_payload(context))


@app.get("/api/review-queue", response_model=ReviewQueueResponse)
async def get_review_queue(
    job_id: str | None = Query(default=None),
    status: Literal["pending", "approved", "rejected", "fixed"] | None = Query(default=None),
    max_confidence: float | None = Query(default=None, ge=0.0, le=1.0),
) -> ReviewQueueResponse:
    _cleanup_jobs()
    items: list[ReviewTask] = []

    contexts = [_get_job_context(job_id)] if job_id else list(_jobs.values())
    for context in contexts:
        queue: list[ReviewTask] = context["job"].review_queue
        for task in queue:
            if status and task.status != status:
                continue
            if max_confidence is not None and task.confidence_score > max_confidence:
                continue
            items.append(task)
    return ReviewQueueResponse(items=items)


@app.post("/api/review/decision", response_model=ProcessResponse)
async def review_decision(req: ReviewDecisionRequest) -> ProcessResponse:
    context = _get_job_context(req.job_id)
    job: ExtractionJob = context["job"]

    applied = apply_review_status(
        job.questions,
        question_number=req.question_number,
        status=req.decision,
        statement=req.statement,
        alternatives=(
            [(item.label, item.text) for item in req.alternatives]
            if req.alternatives is not None
            else None
        ),
    )
    if not applied:
        raise HTTPException(status_code=404, detail=f"Questão {req.question_number} não encontrada.")

    job.questions = validate_questions(job.questions)
    for question in job.questions:
        if question.question_number == req.question_number:
            question.review_status = req.decision
            break

    _rebuild_payload(context)
    return ProcessResponse(**_build_response_payload(context))


@app.get("/api/jobs/{job_id}/export/json")
async def export_reviewed_json(job_id: str) -> dict[str, Any]:
    context = _get_job_context(job_id)
    payload: QuestionsPayload = context["payload"]
    try:
        ensure_has_reviewed_questions(payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    reviewed_payload = filter_reviewed_payload(payload)
    return {
        "job_id": job_id,
        "total_questions": reviewed_payload.total_questions,
        "json": payload_to_json(reviewed_payload),
    }


@app.get("/api/jobs/{job_id}/export/atlas")
async def export_reviewed_atlas(job_id: str) -> dict[str, Any]:
    context = _get_job_context(job_id)
    payload: QuestionsPayload = context["payload"]
    try:
        ensure_has_reviewed_questions(payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    reviewed_payload = filter_reviewed_payload(payload)
    atlas_json = payload_to_atlas_json(
        reviewed_payload,
        year=context.get("year"),
        area=context.get("area"),
        day=context.get("day"),
        answer_key=context.get("answer_key"),
    )
    return {
        "job_id": job_id,
        "total_questions": reviewed_payload.total_questions,
        "atlas_json": atlas_json,
    }


@app.get("/api/sessions/{session_id}/pages/{page_num}")
async def render_page(session_id: str, page_num: int) -> Response:
    context = _get_job_context(session_id)
    pdf_bytes: bytes | None = context.get("pdf_bytes")
    if pdf_bytes is None:
        raise HTTPException(status_code=422, detail="Render de página disponível apenas para jobs com PDF.")

    try:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        if page_num < 1 or page_num > len(doc):
            raise HTTPException(status_code=404, detail=f"Página {page_num} não existe.")
        page = doc[page_num - 1]
        pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))
        png_bytes = pix.tobytes("png")
        doc.close()
    except HTTPException:
        raise
    except Exception as exc:  # pragma: no cover
        raise HTTPException(status_code=500, detail=f"Erro ao renderizar página: {exc}") from exc

    return Response(content=png_bytes, media_type="image/png")


@app.post("/api/upload-supabase", response_model=UploadSupabaseResponse)
async def upload_supabase(req: UploadSupabaseRequest) -> UploadSupabaseResponse:
    if req.job_id:
        context = _get_job_context(req.job_id)
        payload: QuestionsPayload = context["payload"]
        try:
            ensure_has_reviewed_questions(payload)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        approved_numbers = {
            q.question_number
            for q in payload.questions
            if q.review_status in {"approved", "fixed"} and q.question_number is not None
        }
        for image in req.images:
            if image.qn not in approved_numbers:
                raise HTTPException(
                    status_code=422,
                    detail=f"Q{image.qn:03d} não aprovada para upload.",
                )

    uploader = SupabaseUploader(req.supabase_url, req.service_key)
    urls: list[dict] = []
    grouped: dict[int, list[UploadImageItem]] = {}
    for item in req.images:
        grouped.setdefault(item.qn, []).append(item)

    queue: list[tuple[UploadImageItem, int]] = []
    for target_qn in sorted(grouped.keys()):
        ordered = sorted(
            grouped[target_qn],
            key=lambda item: (
                item.source_qn if item.source_qn is not None else item.qn,
                item.source_idx if item.source_idx is not None else item.idx,
            ),
        )
        for target_idx, item in enumerate(ordered, start=1):
            queue.append((item, target_idx))

    for item, target_idx in queue:
        img_bytes = base64.standard_b64decode(item.data)
        url = uploader.upload_image(item.qn, target_idx, img_bytes, exam_id=req.exam_id)
        urls.append(
            {
                "qn": item.qn,
                "idx": target_idx,
                "url": url,
                "source_qn": item.source_qn,
                "source_idx": item.source_idx,
                "is_alternative": item.is_alternative,
                "alternative_letter": item.alternative_letter,
            }
        )

    return UploadSupabaseResponse(urls=urls)


@app.post("/api/download-zip")
async def download_zip(req: DownloadZipRequest) -> StreamingResponse:
    if req.job_id:
        context = _get_job_context(req.job_id)
        payload: QuestionsPayload = context["payload"]
        try:
            ensure_has_reviewed_questions(payload)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        approved_numbers = {
            q.question_number
            for q in payload.questions
            if q.review_status in {"approved", "fixed"} and q.question_number is not None
        }
        for item in req.images:
            if item.qn not in approved_numbers:
                raise HTTPException(
                    status_code=422,
                    detail=f"Q{item.qn:03d} não aprovada para exportação.",
                )

    images_by_question: dict[int, list[tuple[str, bytes]]] = {}
    for item in req.images:
        img_bytes = base64.standard_b64decode(item.data)
        images_by_question.setdefault(item.qn, []).append(("png", img_bytes))

    zip_bytes = build_question_image_zip(images_by_question)
    return StreamingResponse(
        io.BytesIO(zip_bytes),
        media_type="application/zip",
        headers={"Content-Disposition": "attachment; filename=question_images.zip"},
    )


class DetectImagePositionRequest(BaseModel):
    question_number: int
    statement: str
    anthropic_key: str = ""


@app.post("/api/sessions/{session_id}/detect-image-position")
async def detect_image_position(
    session_id: str,
    req: DetectImagePositionRequest,
) -> dict[str, str]:
    """Usa Claude Vision para inserir {{IMAGE_1}} no statement onde a imagem aparece na página."""
    context = _get_job_context(session_id)
    pdf_bytes: bytes | None = context.get("pdf_bytes")
    if pdf_bytes is None:
        raise HTTPException(status_code=422, detail="PDF não disponível na sessão.")

    payload: QuestionsPayload = context["payload"]
    question = next(
        (q for q in payload.questions if q.question_number == req.question_number), None
    )
    if question is None or not question.source_pages:
        raise HTTPException(status_code=404, detail=f"Questão {req.question_number} não encontrada.")

    effective_key = req.anthropic_key or os.getenv("ANTHROPIC_API_KEY", "")
    if not effective_key:
        raise HTTPException(status_code=422, detail="Chave Anthropic não configurada.")

    import anthropic as _anthropic
    from src.question_corrector import _render_page_base64

    page_num = question.source_pages[0]
    page_b64 = _render_page_base64(pdf_bytes, page_num)

    prompt = (
        f"O statement da QUESTÃO {req.question_number} é:\n\n"
        f'"{req.statement}"\n\n'
        "Olhando a imagem da página, insira {{IMAGE_1}}, {{IMAGE_2}} etc. no statement "
        "exatamente onde você vê cada imagem/figura/gráfico/tabela da questão. "
        "Se não houver imagem, retorne o statement original sem alteração. "
        "Retorne SOMENTE o statement final, sem explicação."
    )

    try:
        client = _anthropic.Anthropic(api_key=effective_key)
        resposta = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=1024,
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
        statement_with_placeholder = resposta.content[0].text.strip().strip('"')
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Erro ao chamar Claude: {exc}") from exc

    return {"statement": statement_with_placeholder}


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
