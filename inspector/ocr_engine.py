from __future__ import annotations

import json
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, Field

from inspector.models import BBox


class OcrBlock(BaseModel):
    text: str
    bbox: BBox
    confidence: float = 1.0
    polygon: list[list[int]] | None = None
    rotation: float | None = None
    source_block_ids: list[int] = Field(default_factory=list)


class OcrEngine(Protocol):
    def run(self, image_path: Path) -> list[OcrBlock]:
        raise NotImplementedError


class SidecarOcrEngine:
    """Development OCR engine that reads page-level .ocr.json files."""

    def run(self, image_path: Path) -> list[OcrBlock]:
        sidecar = image_path.with_suffix(".ocr.json")
        if not sidecar.exists():
            raise RuntimeError(
                "当前 OCR 后端是 sidecar，但没有找到对应的 .ocr.json 文件。"
                "普通上传请使用默认 rapidocr 后端，或先为页面图片准备同名 .ocr.json。"
            )
        data = json.loads(sidecar.read_text(encoding="utf-8"))
        blocks = data.get("blocks", data) if isinstance(data, dict) else data
        return [OcrBlock.model_validate(block) for block in blocks]


class RapidOcrEngine:
    """Optional RapidOCR adapter. Install requirements-ocr.txt before using it."""

    def __init__(self):
        self._ocr = None

    @property
    def is_loaded(self) -> bool:
        return self._ocr is not None

    def run(self, image_path: Path) -> list[OcrBlock]:
        result = self._load_ocr()(str(image_path))
        return _parse_rapidocr_result(result)

    def _load_ocr(self):
        if self._ocr is not None:
            return self._ocr
        rapid_ocr_class = _load_rapidocr_class()
        self._ocr = rapid_ocr_class()
        return self._ocr


def build_ocr_engine(backend: str) -> OcrEngine:
    normalized = backend.strip().lower()
    if normalized == "sidecar":
        return SidecarOcrEngine()
    if normalized == "rapidocr":
        return RapidOcrEngine()
    raise ValueError(f"Unsupported OCR backend: {backend}")


def _load_rapidocr_class():
    try:
        from rapidocr import RapidOCR

        return RapidOCR
    except ImportError:
        pass

    try:
        from rapidocr_onnxruntime import RapidOCR

        return RapidOCR
    except ImportError as exc:
        raise RuntimeError(
            "真实 OCR 后端未安装。请先运行：python -m pip install -r requirements-ocr.txt"
        ) from exc


def _parse_rapidocr_result(result) -> list[OcrBlock]:
    if result is None:
        return []

    if hasattr(result, "boxes") and hasattr(result, "txts"):
        boxes = list(result.boxes or [])
        texts = list(result.txts or [])
        scores = list(getattr(result, "scores", []) or [])
        return [
            OcrBlock(
                text=text,
                bbox=_polygon_to_bbox(box),
                confidence=_score_at(scores, index),
                polygon=_normalize_polygon(box),
            )
            for index, (box, text) in enumerate(zip(boxes, texts))
        ]

    records = result[0] if isinstance(result, tuple) and result else result
    if records is None:
        return []

    blocks: list[OcrBlock] = []
    for record in records:
        if not isinstance(record, (list, tuple)) or len(record) < 2:
            continue
        box = record[0]
        text = record[1]
        score = record[2] if len(record) >= 3 else 1.0
        blocks.append(
            OcrBlock(
                text=str(text),
                bbox=_polygon_to_bbox(box),
                confidence=float(score),
                polygon=_normalize_polygon(box),
            )
        )
    return blocks


def _score_at(scores: list, index: int) -> float:
    if index >= len(scores):
        return 1.0
    return float(scores[index])


def _polygon_to_bbox(points) -> BBox:
    polygon = _normalize_polygon(points)
    xs = [point[0] for point in polygon]
    ys = [point[1] for point in polygon]
    min_x = min(xs)
    min_y = min(ys)
    return BBox(x=min_x, y=min_y, w=max(xs) - min_x, h=max(ys) - min_y)


def _normalize_polygon(points) -> list[list[int]]:
    return [[int(point[0]), int(point[1])] for point in points]
