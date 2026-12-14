from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app
from app.settings import Settings


def test_static_storage_only_exposes_crop_images(tmp_path):
    storage_root = tmp_path / "storage"
    (storage_root / "crops").mkdir(parents=True)
    (storage_root / "uploads").mkdir(parents=True)
    (storage_root / "results" / "job_1").mkdir(parents=True)
    (storage_root / "datasets").mkdir(parents=True)

    (storage_root / "crops" / "item.png").write_bytes(_tiny_png())
    (storage_root / "uploads" / "drawing.pdf").write_bytes(b"%PDF-private")
    (storage_root / "results" / "job_1" / "items.json").write_text("[]", encoding="utf-8")
    (storage_root / "datasets" / "corrections.jsonl").write_text("private", encoding="utf-8")

    app = create_app(settings=Settings(storage_root=storage_root))
    client = TestClient(app)

    assert client.get("/storage/crops/item.png").status_code == 200
    assert client.get("/storage/uploads/drawing.pdf").status_code == 404
    assert client.get("/storage/results/job_1/items.json").status_code == 404
    assert client.get("/storage/datasets/corrections.jsonl").status_code == 404


def test_failed_jobs_cannot_be_confirmed_or_exported(tmp_path):
    app = create_app(settings=Settings(storage_root=tmp_path / "storage", ocr_backend="sidecar"))
    client = TestClient(app)

    created = client.post(
        "/api/v1/drawing-inspector/jobs",
        files={"file": ("not-a-drawing.txt", b"not a drawing", "text/plain")},
    )
    assert created.status_code == 200
    job = created.json()
    assert job["status"] == "failed"

    plan_response = client.post(f"/api/v1/drawing-inspector/jobs/{job['job_id']}/inspection-plan")
    excel_response = client.get(f"/api/v1/drawing-inspector/jobs/{job['job_id']}/export/excel")

    assert plan_response.status_code == 409
    assert "not finished" in plan_response.json()["detail"]
    assert excel_response.status_code == 409
    assert "not finished" in excel_response.json()["detail"]


def _tiny_png() -> bytes:
    return (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01"
        b"\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde\x00"
        b"\x00\x00\x0cIDATx\x9cc```\x00\x00\x00\x04\x00\x01"
        b"\xf6\x178U\x00\x00\x00\x00IEND\xaeB`\x82"
    )
