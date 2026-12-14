from fastapi.testclient import TestClient

from app.main import create_app
from app.settings import Settings


def test_homepage_serves_inspection_workbench(tmp_path):
    app = create_app(settings=Settings(storage_root=tmp_path / "storage"))
    client = TestClient(app)

    response = client.get("/")

    assert response.status_code == 200
    assert "ViewAro Drawing Inspector" in response.text
    assert "图纸 OCR 试用工作台" in response.text
    assert "上传并识别" in response.text
    assert "检验项目" in response.text
    assert "人工确认" in response.text
    assert "drawing-upload-form" in response.text
    assert "inspection-items-table" in response.text
    assert "crop-preview" in response.text
    assert "review-normalized-text" in response.text
    assert "review-ocr-confidence" in response.text
    assert "review-parse-confidence" in response.text
    assert "review-crop-path" in response.text
    assert "export-json" in response.text
    assert "export-annotation-pdf" in response.text
    assert "export-annotation-zip" in response.text
    assert "/ui/app.js" in response.text
    assert "/ui/styles.css" in response.text


def test_ui_static_assets_are_served(tmp_path):
    app = create_app(settings=Settings(storage_root=tmp_path / "storage"))
    client = TestClient(app)

    css_response = client.get("/ui/styles.css")
    js_response = client.get("/ui/app.js")

    assert css_response.status_code == 200
    assert "grid-template-columns" in css_response.text
    assert js_response.status_code == 200
    assert "/api/v1/drawing-inspector" in js_response.text
    assert "请选择 PDF 或图片" in js_response.text
    assert "识别完成" in js_response.text
    assert "导出 JSON" in js_response.text
    assert "导出气泡图 PDF" in js_response.text
    assert "导出气泡图 ZIP" in js_response.text
    assert "modifier" in js_response.text
    assert "quantity" in js_response.text
    assert "tolerance_source" in js_response.text
    assert "ocr_confidence" in js_response.text


def test_favicon_request_does_not_log_404(tmp_path):
    app = create_app(settings=Settings(storage_root=tmp_path / "storage"))
    client = TestClient(app)

    response = client.get("/favicon.ico")

    assert response.status_code == 204
