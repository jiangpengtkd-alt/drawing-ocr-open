import sys
from types import ModuleType

import pytest

from app.settings import Settings
from inspector.ocr_engine import RapidOcrEngine, SidecarOcrEngine, build_ocr_engine


def test_build_ocr_engine_returns_sidecar_by_default():
    engine = build_ocr_engine("sidecar")

    assert isinstance(engine, SidecarOcrEngine)


def test_sidecar_backend_reports_human_readable_error(tmp_path):
    engine = SidecarOcrEngine()

    with pytest.raises(RuntimeError, match="当前 OCR 后端是 sidecar"):
        engine.run(tmp_path / "page.png")


def test_default_settings_use_real_ocr_backend():
    settings = Settings()

    assert settings.ocr_backend == "rapidocr"


def test_build_ocr_engine_returns_lazy_rapidocr_backend():
    engine = build_ocr_engine("rapidocr")

    assert isinstance(engine, RapidOcrEngine)
    assert engine.is_loaded is False


def test_build_ocr_engine_rejects_unknown_backend():
    with pytest.raises(ValueError, match="Unsupported OCR backend"):
        build_ocr_engine("unknown")


def test_rapidocr_backend_loads_legacy_package_name(monkeypatch):
    fake_legacy_module = ModuleType("rapidocr_onnxruntime")

    class FakeRapidOCR:
        def __call__(self, image_path):
            return ([[[[1, 2], [11, 2], [11, 8], [1, 8]], "φ7.9±0.05", 0.91]], [0.1, 0.2, 0.3])

    fake_legacy_module.RapidOCR = FakeRapidOCR
    monkeypatch.setitem(sys.modules, "rapidocr_onnxruntime", fake_legacy_module)
    monkeypatch.setitem(sys.modules, "rapidocr", None)

    engine = RapidOcrEngine()
    blocks = engine.run("/tmp/fake.png")

    assert blocks[0].text == "φ7.9±0.05"
    assert blocks[0].bbox.x == 1
    assert blocks[0].bbox.w == 10
    assert blocks[0].polygon == [[1, 2], [11, 2], [11, 8], [1, 8]]
    assert blocks[0].rotation is None
    assert blocks[0].confidence == 0.91


def test_sidecar_backend_accepts_blocks_without_polygon(tmp_path):
    page = tmp_path / "page.png"
    sidecar = tmp_path / "page.ocr.json"
    sidecar.write_text(
        """
        {
          "blocks": [
            {"text": "φ7.9±0.05", "bbox": {"x": 1, "y": 2, "w": 10, "h": 6}, "confidence": 0.91}
          ]
        }
        """,
        encoding="utf-8",
    )

    blocks = SidecarOcrEngine().run(page)

    assert blocks[0].polygon is None
    assert blocks[0].rotation is None
