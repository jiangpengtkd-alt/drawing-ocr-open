from __future__ import annotations

import zipfile
from io import BytesIO

from fastapi.testclient import TestClient
from openpyxl import load_workbook
from PIL import Image

from app.main import create_app
from app.settings import Settings
from inspector.ocr_engine import OcrBlock


class StaticOcrEngine:
    def run(self, image_path):
        return [
            OcrBlock(text="φ7.9±0.05", bbox={"x": 40, "y": 30, "w": 90, "h": 32}, confidence=0.93),
            OcrBlock(text="4.19 0/-0.1", bbox={"x": 180, "y": 80, "w": 100, "h": 30}, confidence=0.91),
            OcrBlock(text="SCALE 2:1", bbox={"x": 10, "y": 200, "w": 80, "h": 24}, confidence=0.99),
        ]


class CorrectableOcrEngine:
    def run(self, image_path):
        return [
            OcrBlock(text="φ7.9土0.05", bbox={"x": 40, "y": 30, "w": 90, "h": 32}, confidence=0.84),
        ]


class SplitToleranceOcrEngine:
    def run(self, image_path):
        return [
            OcrBlock(text="1.8", bbox={"x": 100, "y": 100, "w": 36, "h": 20}, confidence=0.93),
            OcrBlock(text="0", bbox={"x": 142, "y": 94, "w": 12, "h": 10}, confidence=0.91),
            OcrBlock(text="-0.04", bbox={"x": 142, "y": 112, "w": 42, "h": 10}, confidence=0.89),
        ]


class MetadataOcrEngine:
    def run(self, image_path):
        return [
            OcrBlock(text="3-60° REF.", bbox={"x": 40, "y": 30, "w": 90, "h": 32}, confidence=0.93),
            OcrBlock(text="R0.1 (FOR TOOLING)", bbox={"x": 40, "y": 80, "w": 90, "h": 32}, confidence=0.93),
            OcrBlock(text="6.24 MIN. ACROSS FLATS", bbox={"x": 40, "y": 130, "w": 160, "h": 32}, confidence=0.93),
        ]


class NoticeOcrEngine:
    def run(self, image_path):
        return [
            OcrBlock(text="NOTES:", bbox={"x": 15, "y": 15, "w": 80, "h": 20}, confidence=0.98),
            OcrBlock(
                text="SURFACE FINISH TO BE 1.6 MICROMETERS MAX.",
                bbox={"x": 20, "y": 55, "w": 310, "h": 24},
                confidence=0.96,
            ),
            OcrBlock(text="0.5mm = ±0.05mm", bbox={"x": 160, "y": 230, "w": 140, "h": 22}, confidence=0.96),
            OcrBlock(text="φ7.9±0.05", bbox={"x": 210, "y": 90, "w": 105, "h": 28}, confidence=0.93),
        ]


class OutOfOrderDrawingOcrEngine:
    def run(self, image_path):
        return [
            OcrBlock(text="1.20+/-0.03", bbox={"x": 300, "y": 70, "w": 90, "h": 24}, confidence=0.94),
            OcrBlock(text="REVISIONS", bbox={"x": 260, "y": 8, "w": 90, "h": 16}, confidence=0.98),
            OcrBlock(
                text="3.35+0/-0.04 WAS 3.35+/-0.04",
                bbox={"x": 275, "y": 28, "w": 135, "h": 18},
                confidence=0.95,
            ),
            OcrBlock(text="2.92+/-0.03", bbox={"x": 55, "y": 70, "w": 92, "h": 24}, confidence=0.93),
            OcrBlock(text="φ3.25+/-0.02", bbox={"x": 220, "y": 170, "w": 110, "h": 24}, confidence=0.92),
        ]


class SplitOcrEngine:
    def run(self, image_path):
        return [
            OcrBlock(text="φ7.9", bbox={"x": 40, "y": 30, "w": 48, "h": 24}, confidence=0.93),
            OcrBlock(text="±0.05", bbox={"x": 96, "y": 31, "w": 54, "h": 24}, confidence=0.89),
            OcrBlock(text="SCALE 2:1", bbox={"x": 10, "y": 200, "w": 80, "h": 24}, confidence=0.99),
        ]


def test_job_flow_creates_items_allows_review_and_exports_excel(tmp_path):
    app = create_app(settings=Settings(storage_root=tmp_path / "storage"), ocr_engine=StaticOcrEngine())
    client = TestClient(app)

    response = client.post(
        "/api/v1/drawing-inspector/jobs",
        data={"project_id": "viewaro-project-1", "customer_id": "customer-1"},
        files={"file": ("DEMO001.png", _png_bytes(), "image/png")},
    )

    assert response.status_code == 200
    created = response.json()
    assert created["status"] == "finished"
    assert created["drawing_no"] == "DEMO001"
    assert created["page_count"] == 1
    assert created["item_count"] == 2

    job_id = created["job_id"]
    status = client.get(f"/api/v1/drawing-inspector/jobs/{job_id}").json()
    assert status["status"] == "finished"

    items_response = client.get(f"/api/v1/drawing-inspector/jobs/{job_id}/items")
    assert items_response.status_code == 200
    items = items_response.json()["items"]
    assert len(items) == 2
    assert items[0]["raw_text"] == "φ7.9±0.05"
    assert items[0]["item_type"] == "diameter"
    assert items[0]["lower_limit"] == 7.85
    assert items[0]["upper_limit"] == 7.95
    assert items[0]["crop_url"].startswith("/storage/crops/")

    item_id = items[0]["item_id"]
    patch_response = client.patch(
        f"/api/v1/drawing-inspector/items/{item_id}",
        json={
            "inspection_name": "Main view left outside diameter",
            "inspection_level": "important",
            "review_status": "confirmed",
        },
    )
    assert patch_response.status_code == 200
    updated = patch_response.json()
    assert updated["inspection_name"] == "Main view left outside diameter"
    assert updated["review_status"] == "confirmed"

    plan_response = client.post(f"/api/v1/drawing-inspector/jobs/{job_id}/inspection-plan")
    assert plan_response.status_code == 200
    plan = plan_response.json()
    assert plan["status"] == "confirmed"
    assert plan["drawing_no"] == "DEMO001"

    export_response = client.get(f"/api/v1/drawing-inspector/jobs/{job_id}/export/excel")
    assert export_response.status_code == 200
    assert "spreadsheetml.sheet" in export_response.headers["content-type"]

    workbook = load_workbook(BytesIO(export_response.content))
    sheet = workbook.active
    assert sheet["A1"].value == "Seq"
    assert sheet["C2"].value == "φ7.9±0.05"
    assert sheet["D2"].value == "Main view left outside diameter"
    assert sheet["I2"].value == 7.85
    assert sheet["J2"].value == 7.95

    json_export_response = client.get(f"/api/v1/drawing-inspector/jobs/{job_id}/export/json")
    assert json_export_response.status_code == 200
    exported_items = json_export_response.json()["items"]
    assert exported_items[0]["raw_text"] == "φ7.9±0.05"
    assert exported_items[0]["item_type"] == "diameter"
    assert exported_items[0]["lower_limit"] == 7.85
    assert exported_items[0]["upper_limit"] == 7.95

    annotation_pdf_response = client.get(f"/api/v1/drawing-inspector/jobs/{job_id}/export/annotation-pdf")
    assert annotation_pdf_response.status_code == 200
    assert annotation_pdf_response.headers["content-type"] == "application/pdf"
    assert annotation_pdf_response.content.startswith(b"%PDF")

    annotation_zip_response = client.get(f"/api/v1/drawing-inspector/jobs/{job_id}/export/annotation-zip")
    assert annotation_zip_response.status_code == 200
    assert annotation_zip_response.headers["content-type"] == "application/zip"
    with zipfile.ZipFile(BytesIO(annotation_zip_response.content)) as archive:
        assert "annotation_page_1.png" in archive.namelist()
        assert "annotation_index.csv" in archive.namelist()
        assert "annotation_items.json" in archive.namelist()
        with Image.open(BytesIO(archive.read("annotation_page_1.png"))) as annotated:
            assert annotated.size == (420, 260)
            assert _count_red_pixels(annotated) > 80

    rail_zip_response = client.get(f"/api/v1/drawing-inspector/jobs/{job_id}/export/annotation-zip?style=rail")
    assert rail_zip_response.status_code == 200
    with zipfile.ZipFile(BytesIO(rail_zip_response.content)) as archive:
        with Image.open(BytesIO(archive.read("annotation_page_1.png"))) as annotated:
            assert annotated.size == (940, 260)

    bad_style_response = client.get(f"/api/v1/drawing-inspector/jobs/{job_id}/export/annotation-pdf?style=bad")
    assert bad_style_response.status_code == 400
    assert "Unsupported annotation style" in bad_style_response.json()["detail"]


def test_raw_text_review_correction_is_saved_as_training_sample(tmp_path):
    storage_root = tmp_path / "storage"
    app = create_app(settings=Settings(storage_root=storage_root), ocr_engine=CorrectableOcrEngine())
    client = TestClient(app)

    created = client.post(
        "/api/v1/drawing-inspector/jobs",
        data={"project_id": "viewaro-project-1", "customer_id": "customer-1"},
        files={"file": ("DEMO001.png", _png_bytes(), "image/png")},
    ).json()
    item = client.get(f"/api/v1/drawing-inspector/jobs/{created['job_id']}/items").json()["items"][0]

    response = client.patch(
        f"/api/v1/drawing-inspector/items/{item['item_id']}",
        json={"raw_text": "φ7.9±0.05", "review_status": "confirmed"},
    )

    assert response.status_code == 200
    corrections_path = storage_root / "datasets" / "corrections.jsonl"
    correction = corrections_path.read_text(encoding="utf-8")
    assert '"ocr_text": "φ7.9土0.05"' in correction
    assert '"correct_text": "φ7.9±0.05"' in correction
    assert '"source": "manual_review"' in correction


def test_job_flow_saves_raw_and_merged_ocr_debug_files(tmp_path):
    storage_root = tmp_path / "storage"
    app = create_app(settings=Settings(storage_root=storage_root), ocr_engine=SplitToleranceOcrEngine())
    client = TestClient(app)

    created = client.post(
        "/api/v1/drawing-inspector/jobs",
        files={"file": ("split.png", _png_bytes(), "image/png")},
    ).json()

    assert created["status"] == "finished"
    assert created["item_count"] == 1
    items = client.get(f"/api/v1/drawing-inspector/jobs/{created['job_id']}/items").json()["items"]
    assert items[0]["raw_text"] == "1.8 0/-0.04"

    ocr_response = client.get(f"/api/v1/drawing-inspector/jobs/{created['job_id']}/ocr")
    assert ocr_response.status_code == 200
    ocr_payload = ocr_response.json()
    assert ocr_payload["pages"][0]["page"] == 1
    assert [block["text"] for block in ocr_payload["pages"][0]["raw_blocks"]] == ["1.8", "0", "-0.04"]
    assert [block["text"] for block in ocr_payload["pages"][0]["merged_blocks"]] == ["1.8 0/-0.04"]

    page_response = client.get(f"/api/v1/drawing-inspector/jobs/{created['job_id']}/ocr?page=1")
    assert page_response.status_code == 200
    assert len(page_response.json()["pages"]) == 1

    assert (storage_root / "results" / created["job_id"] / "ocr_raw_page_1.json").exists()
    assert (storage_root / "results" / created["job_id"] / "ocr_merged_page_1.json").exists()


def test_service_sets_reference_process_and_across_flats_defaults(tmp_path):
    app = create_app(settings=Settings(storage_root=tmp_path / "storage"), ocr_engine=MetadataOcrEngine())
    client = TestClient(app)

    created = client.post(
        "/api/v1/drawing-inspector/jobs",
        files={"file": ("metadata.png", _png_bytes(), "image/png")},
    ).json()

    assert created["status"] == "finished"
    items = client.get(f"/api/v1/drawing-inspector/jobs/{created['job_id']}/items").json()["items"]
    by_modifier = {item["modifier"]: item for item in items}
    by_type = {item["item_type"]: item for item in items}

    assert by_modifier["REF"]["inspection_level"] == "reference"
    assert by_modifier["FOR_TOOLING"]["inspection_level"] == "process"
    assert by_type["across_flats"]["gauge"] == "Caliper / vision"


def test_service_filters_notice_and_general_tolerance_before_creating_items(tmp_path):
    app = create_app(settings=Settings(storage_root=tmp_path / "storage"), ocr_engine=NoticeOcrEngine())
    client = TestClient(app)

    created = client.post(
        "/api/v1/drawing-inspector/jobs",
        files={"file": ("notice.png", _png_bytes(), "image/png")},
    ).json()

    assert created["status"] == "finished"
    assert created["item_count"] == 1
    items = client.get(f"/api/v1/drawing-inspector/jobs/{created['job_id']}/items").json()["items"]
    assert [item["raw_text"] for item in items] == ["φ7.9±0.05"]


def test_service_numbers_items_by_visual_page_order_after_filtering_metadata(tmp_path):
    app = create_app(settings=Settings(storage_root=tmp_path / "storage"), ocr_engine=OutOfOrderDrawingOcrEngine())
    client = TestClient(app)

    created = client.post(
        "/api/v1/drawing-inspector/jobs",
        files={"file": ("ordered.png", _png_bytes(), "image/png")},
    ).json()

    assert created["status"] == "finished"
    assert created["item_count"] == 3
    items = client.get(f"/api/v1/drawing-inspector/jobs/{created['job_id']}/items").json()["items"]

    assert [(item["seq"], item["raw_text"]) for item in items] == [
        (1, "2.92+/-0.03"),
        (2, "1.20+/-0.03"),
        (3, "φ3.25+/-0.02"),
    ]


def test_repeated_same_filename_jobs_create_unique_item_ids(tmp_path):
    app = create_app(settings=Settings(storage_root=tmp_path / "storage"), ocr_engine=StaticOcrEngine())
    client = TestClient(app)

    first_job = client.post(
        "/api/v1/drawing-inspector/jobs",
        files={"file": ("same.png", _png_bytes(), "image/png")},
    ).json()
    second_job = client.post(
        "/api/v1/drawing-inspector/jobs",
        files={"file": ("same.png", _png_bytes(), "image/png")},
    ).json()
    first_item = client.get(f"/api/v1/drawing-inspector/jobs/{first_job['job_id']}/items").json()["items"][0]
    second_item = client.get(f"/api/v1/drawing-inspector/jobs/{second_job['job_id']}/items").json()["items"][0]

    assert first_item["item_id"] != second_item["item_id"]
    assert first_job["job_id"] in first_item["item_id"]
    assert second_job["job_id"] in second_item["item_id"]

    first_update = client.patch(
        f"/api/v1/drawing-inspector/items/{first_item['item_id']}",
        json={"inspection_name": "first job item"},
    )
    second_update = client.patch(
        f"/api/v1/drawing-inspector/items/{second_item['item_id']}",
        json={"inspection_name": "second job item"},
    )

    assert first_update.status_code == 200
    assert second_update.status_code == 200
    first_after = client.get(f"/api/v1/drawing-inspector/jobs/{first_job['job_id']}/items").json()["items"][0]
    second_after = client.get(f"/api/v1/drawing-inspector/jobs/{second_job['job_id']}/items").json()["items"][0]
    assert first_after["inspection_name"] == "first job item"
    assert second_after["inspection_name"] == "second job item"


def test_upload_rejects_files_larger_than_configured_limit(tmp_path):
    app = create_app(
        settings=Settings(storage_root=tmp_path / "storage", max_upload_bytes=64),
        ocr_engine=StaticOcrEngine(),
    )
    client = TestClient(app)

    response = client.post(
        "/api/v1/drawing-inspector/jobs",
        files={"file": ("too-large.png", _png_bytes(), "image/png")},
    )

    assert response.status_code == 413
    assert "exceeds upload limit" in response.json()["detail"]


def test_job_ocr_debug_returns_raw_merged_classified_and_rejected_blocks(tmp_path):
    app = create_app(settings=Settings(storage_root=tmp_path / "storage"), ocr_engine=SplitOcrEngine())
    client = TestClient(app)

    created = client.post(
        "/api/v1/drawing-inspector/jobs",
        files={"file": ("split.png", _png_bytes(), "image/png")},
    ).json()

    response = client.get(f"/api/v1/drawing-inspector/jobs/{created['job_id']}/ocr")

    assert response.status_code == 200
    debug = response.json()
    page = debug["pages"][0]
    assert debug["job_id"] == created["job_id"]
    assert [block["text"] for block in page["raw_blocks"]] == ["φ7.9", "±0.05", "SCALE 2:1"]
    assert [block["text"] for block in page["merged_blocks"]] == ["φ7.9 ±0.05", "SCALE 2:1"]
    assert page["merged_blocks"][0]["source_block_ids"] == [0, 1]
    assert page["classified_blocks"][0]["classification"] == "inspection"
    assert page["accepted_items"][0]["raw_text"] == "φ7.9 ±0.05"
    assert page["rejected_candidates"][0]["text"] == "SCALE 2:1"
    assert page["rejected_candidates"][0]["reason"] == "context_filtered_title_block"


def _png_bytes() -> bytes:
    image = Image.new("RGB", (420, 260), "white")
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _count_red_pixels(image: Image.Image) -> int:
    rgb = image.convert("RGB")
    return sum(1 for r, g, b in rgb.getdata() if r > 180 and g < 80 and b < 80)
