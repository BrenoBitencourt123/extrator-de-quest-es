import fitz
from fastapi.testclient import TestClient

from server import app


def _build_pdf() -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text(
        (72, 72),
        (
            "Questao 01\n"
            "Quanto e 2 + 2?\n"
            "A 1\n"
            "B 2\n"
            "C 3\n"
            "D 4\n"
            "E 5\n"
        ),
    )
    data = doc.tobytes()
    doc.close()
    return data


def test_review_required_before_export() -> None:
    client = TestClient(app)
    pdf = _build_pdf()

    response = client.post(
        "/api/process",
        files={"pdf": ("exam.pdf", pdf, "application/pdf")},
        data={"source_type": "pdf", "fix_with_ai": "false"},
    )
    assert response.status_code == 200
    body = response.json()
    job_id = body["job_id"]

    export_blocked = client.get(f"/api/jobs/{job_id}/export/json")
    assert export_blocked.status_code == 422

    review_response = client.post(
        "/api/review/decision",
        json={
            "job_id": job_id,
            "question_number": 1,
            "decision": "approved",
        },
    )
    assert review_response.status_code == 200

    export_ok = client.get(f"/api/jobs/{job_id}/export/json")
    assert export_ok.status_code == 200
    assert export_ok.json()["total_questions"] == 1


def test_review_queue_filter_by_status() -> None:
    client = TestClient(app)
    pdf = _build_pdf()
    response = client.post(
        "/api/process",
        files={"pdf": ("exam.pdf", pdf, "application/pdf")},
        data={"source_type": "pdf", "fix_with_ai": "false"},
    )
    assert response.status_code == 200
    job_id = response.json()["job_id"]

    queue_pending = client.get(f"/api/review-queue?job_id={job_id}&status=pending")
    assert queue_pending.status_code == 200
    assert len(queue_pending.json()["items"]) >= 1
