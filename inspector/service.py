from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image

from inspector.cropper import crop_around_bbox
from inspector.dimension_parser import looks_like_dimension, parse_dimension
from inspector.exporters.annotation_exporter import export_annotation_pdf, export_annotation_zip
from inspector.exporters.excel_exporter import export_excel
from inspector.inspection_context import classify_ocr_block_with_reason
from inspector.models import BBox, InspectionItem, InspectionPlan, JobRecord, ParsedDimension
from inspector.ocr_block_merger import merge_ocr_blocks
from inspector.ocr_engine import OcrBlock, OcrEngine, SidecarOcrEngine
from inspector.pdf_renderer import RenderedPage, render_pages
from inspector.storage import JobStore
from inspector.text_normalizer import normalize_text


class DrawingInspectorService:
    def __init__(self, store: JobStore, ocr_engine: OcrEngine | None = None):
        self.store = store
        self.ocr_engine = ocr_engine or SidecarOcrEngine()
        self.store.ensure_dirs()

    def create_job(
        self,
        filename: str,
        content: bytes,
        project_id: str | None = None,
        customer_id: str | None = None,
    ) -> JobRecord:
        job_id = _new_job_id()
        drawing_no = _drawing_no_from_filename(filename)
        revision = "A"
        upload_path = self.store.save_upload(job_id, filename, content)
        items: list[InspectionItem] = []
        error_message = None
        page_count = 0
        status = "finished"

        try:
            pages = render_pages(upload_path, self.store.pages_dir, job_id)
            page_count = len(pages)
            items = self._inspect_pages(job_id, drawing_no, revision, pages)
            self.store.write_items(job_id, items)
        except Exception as exc:
            status = "failed"
            error_message = str(exc)
            self.store.write_items(job_id, [])

        job = JobRecord(
            job_id=job_id,
            status=status,
            drawing_no=drawing_no,
            revision=revision,
            page_count=page_count,
            item_count=len(items),
            project_id=project_id,
            customer_id=customer_id,
            source_file=str(upload_path),
            error_message=error_message,
            created_at=_now(),
        )
        self.store.write_job(job)
        return job

    def get_job(self, job_id: str) -> JobRecord:
        return self.store.read_job(job_id)

    def get_items(self, job_id: str) -> list[InspectionItem]:
        self.store.read_job(job_id)
        return self.store.read_items(job_id)

    def get_ocr_debug(self, job_id: str, page_no: int | None = None) -> dict:
        self.store.read_job(job_id)
        return {"job_id": job_id, "pages": self.store.read_ocr_pages(job_id, page_no)}

    def update_item(self, item_id: str, updates: dict) -> InspectionItem:
        job_id, items, current = self.store.find_item(item_id)
        update_payload = {key: value for key, value in updates.items() if value is not None}
        if "raw_text" in update_payload and update_payload["raw_text"] != current.raw_text:
            self.store.append_training_correction(current, update_payload["raw_text"])
        if "raw_text" in update_payload:
            update_payload.update(_reparse_text(update_payload["raw_text"]))

        updated = current.model_copy(update=update_payload)
        next_items = [updated if item.item_id == item_id else item for item in items]
        self.store.write_items(job_id, next_items)
        return updated

    def create_inspection_plan(self, job_id: str, confirmed_by: str | None = None) -> InspectionPlan:
        job = self.store.read_job(job_id)
        _ensure_finished_job(job)
        plan = InspectionPlan(
            id=f"plan_{_safe_id(job.drawing_no)}_{job.revision}_{job.job_id[-6:]}",
            job_id=job.job_id,
            drawing_no=job.drawing_no,
            revision=job.revision,
            status="confirmed",
            confirmed_by=confirmed_by,
            confirmed_at=_now(),
        )
        self.store.write_plan(plan)
        return plan

    def export_job_excel(self, job_id: str) -> Path:
        job = self.store.read_job(job_id)
        _ensure_finished_job(job)
        items = self.store.read_items(job_id)
        return export_excel(job, items, self.store.excel_path(job_id))

    def export_job_json(self, job_id: str) -> dict:
        job = self.store.read_job(job_id)
        _ensure_finished_job(job)
        items = self.store.read_items(job_id)
        return {"items": [item.model_dump(mode="json") for item in items]}

    def export_job_annotation_pdf(
        self,
        job_id: str,
        include_ignored: bool = False,
        include_reference: bool = True,
        style: str = "bubble",
    ) -> Path:
        job = self.store.read_job(job_id)
        _ensure_finished_job(job)
        items = self.store.read_items(job_id)
        return export_annotation_pdf(
            job=job,
            items=items,
            pages_dir=self.store.pages_dir,
            output_path=self.store.annotation_pdf_path(job_id),
            include_ignored=include_ignored,
            include_reference=include_reference,
            style=style,
        )

    def export_job_annotation_zip(
        self,
        job_id: str,
        include_ignored: bool = False,
        include_reference: bool = True,
        style: str = "bubble",
    ) -> Path:
        job = self.store.read_job(job_id)
        _ensure_finished_job(job)
        items = self.store.read_items(job_id)
        return export_annotation_zip(
            job=job,
            items=items,
            pages_dir=self.store.pages_dir,
            output_path=self.store.annotation_zip_path(job_id),
            include_ignored=include_ignored,
            include_reference=include_reference,
            style=style,
        )

    def _inspect_pages(
        self,
        job_id: str,
        drawing_no: str,
        revision: str,
        pages: list[RenderedPage],
    ) -> list[InspectionItem]:
        items: list[InspectionItem] = []
        for page in pages:
            raw_blocks = [OcrBlock.model_validate(block) for block in self.ocr_engine.run(page.image_path)]
            self.store.write_ocr_blocks(job_id, page.page_no, "raw", raw_blocks)

            blocks = merge_ocr_blocks(raw_blocks)
            self.store.write_ocr_blocks(job_id, page.page_no, "merged", blocks)

            page_size = _image_size(page.image_path)
            accepted_candidates: list[tuple[OcrBlock, str, ParsedDimension]] = []
            classified_blocks: list[dict] = []
            rejected_candidates: list[dict] = []
            accepted_items: list[dict] = []

            for block in blocks:
                normalized = normalize_text(block.text)
                classification = classify_ocr_block_with_reason(block, blocks, page_size)
                classified_blocks.append(
                    {
                        **_merged_block_payload(page.page_no, block),
                        "classification": classification.classification,
                        "reason": classification.reason,
                    }
                )
                if classification.classification != "inspection":
                    rejected_candidates.append(
                        _rejected_payload(page.page_no, block, normalized, classification.reason)
                    )
                    continue
                if not looks_like_dimension(normalized):
                    rejected_candidates.append(
                        _rejected_payload(page.page_no, block, normalized, "not_dimension_like")
                    )
                    continue
                parsed = parse_dimension(normalized)
                if parsed is None:
                    rejected_candidates.append(
                        _rejected_payload(page.page_no, block, normalized, "parser_failed")
                    )
                    continue
                accepted_candidates.append((block, normalized, parsed))

            for block, normalized, parsed in sorted(
                accepted_candidates,
                key=lambda item: _visual_order_key(item[0], page_size),
            ):
                seq = len(items) + 1
                crop_filename = f"{job_id}_{seq:03}.png"
                crop_path = crop_around_bbox(
                    page.image_path,
                    block.bbox,
                    self.store.crops_dir / crop_filename,
                )
                item = InspectionItem(
                    item_id=f"{job_id}-{_safe_id(drawing_no)}-{revision}-{seq:03}",
                    drawing_no=drawing_no,
                    drawing_rev=revision,
                    page=page.page_no,
                    seq=seq,
                    raw_text=block.text,
                    normalized_text=normalized,
                    item_type=parsed.item_type,
                    nominal=parsed.nominal,
                    upper_deviation=parsed.upper_deviation,
                    lower_deviation=parsed.lower_deviation,
                    lower_limit=parsed.lower_limit,
                    upper_limit=parsed.upper_limit,
                    unit=parsed.unit,
                    quantity=parsed.quantity,
                    modifier=parsed.modifier,
                    inspection_level=_default_level(parsed.item_type, parsed.modifier),
                    inspection_name=_default_name(parsed.item_type, normalized),
                    gauge=_default_gauge(parsed.item_type),
                    tolerance_source=parsed.tolerance_source,
                    ocr_confidence=block.confidence,
                    parse_confidence=parsed.parse_confidence,
                    bbox=BBox.model_validate(block.bbox),
                    polygon=block.polygon,
                    rotation=block.rotation,
                    crop_url=f"/storage/crops/{crop_filename}",
                    crop_path=str(crop_path),
                    review_status="pending",
                    review_comment="",
                    created_at=_now(),
                )
                items.append(item)
                accepted_items.append(
                    {
                        "item_id": item.item_id,
                        "page": item.page,
                        "seq": item.seq,
                        "raw_text": item.raw_text,
                        "normalized_text": item.normalized_text,
                        "item_type": item.item_type,
                        "source_block_ids": block.source_block_ids,
                        "bbox": item.bbox.model_dump(mode="json"),
                    }
                )

            self.store.write_ocr_page_debug(
                job_id,
                page.page_no,
                classified_blocks=classified_blocks,
                accepted_items=accepted_items,
                rejected_candidates=rejected_candidates,
            )
        return items


def _visual_order_key(block: OcrBlock, page_size: tuple[int, int]) -> tuple[int, float, float]:
    _, page_height = page_size
    center_x = block.bbox.x + block.bbox.w / 2
    center_y = block.bbox.y + block.bbox.h / 2
    band_height = max(page_height * 0.08, 48)
    return (int(center_y // band_height), center_x, center_y)


def _reparse_text(raw_text: str) -> dict:
    parsed = parse_dimension(raw_text)
    if parsed is None:
        return {"raw_text": raw_text, "normalized_text": normalize_text(raw_text)}
    return {
        "raw_text": raw_text,
        "normalized_text": parsed.normalized_text,
        "item_type": parsed.item_type,
        "nominal": parsed.nominal,
        "upper_deviation": parsed.upper_deviation,
        "lower_deviation": parsed.lower_deviation,
        "lower_limit": parsed.lower_limit,
        "upper_limit": parsed.upper_limit,
        "unit": parsed.unit,
        "quantity": parsed.quantity,
        "modifier": parsed.modifier,
        "tolerance_source": parsed.tolerance_source,
        "parse_confidence": parsed.parse_confidence,
    }


def _raw_block_payload(page: int, block_id: int, block: OcrBlock) -> dict:
    return {
        "page": page,
        "block_id": block_id,
        "text": block.text,
        "normalized_text": normalize_text(block.text),
        "bbox": BBox.model_validate(block.bbox).model_dump(mode="json"),
        "confidence": block.confidence,
    }


def _merged_block_payload(page: int, block: OcrBlock) -> dict:
    return {
        "page": page,
        "text": block.text,
        "normalized_text": normalize_text(block.text),
        "bbox": BBox.model_validate(block.bbox).model_dump(mode="json"),
        "confidence": block.confidence,
        "source_block_ids": block.source_block_ids,
    }


def _rejected_payload(
    page: int,
    block: OcrBlock,
    normalized_text: str,
    reason: str,
) -> dict:
    return {
        "page": page,
        "text": block.text,
        "normalized_text": normalized_text,
        "bbox": BBox.model_validate(block.bbox).model_dump(mode="json"),
        "source_block_ids": block.source_block_ids,
        "reason": reason,
    }


def _default_level(item_type: str, modifier: str | None) -> str:
    if modifier and "REF" in modifier:
        return "reference"
    if modifier and "FOR_TOOLING" in modifier:
        return "process"
    if item_type == "appearance":
        return "appearance"
    return "important"


def _default_name(item_type: str, normalized_text: str) -> str:
    labels = {
        "diameter": "Diameter",
        "linear": "Linear dimension",
        "radius": "Radius",
        "chamfer": "Chamfer",
        "angle": "Angle",
        "roughness": "Surface roughness",
        "appearance": "Appearance requirement",
        "across_flats": "Across flats",
    }
    return f"{labels.get(item_type, 'Inspection item')} - {normalized_text}"


def _default_gauge(item_type: str) -> str | None:
    return {
        "diameter": "Caliper / pin gauge",
        "linear": "Caliper",
        "radius": "Radius gauge",
        "chamfer": "Caliper / visual",
        "angle": "Angle gauge",
        "roughness": "Roughness tester",
        "appearance": "Visual inspection",
        "across_flats": "Caliper / vision",
    }.get(item_type)


def _new_job_id() -> str:
    return f"job_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}"


def _ensure_finished_job(job: JobRecord) -> None:
    if job.status != "finished":
        raise ValueError(f"Job {job.job_id} is not finished; current status is {job.status}.")


def _drawing_no_from_filename(filename: str) -> str:
    stem = Path(filename).stem.strip()
    return stem or "drawing"


def _safe_id(value: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", value).strip("._")
    return safe or "drawing"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _image_size(image_path: Path) -> tuple[int, int]:
    with Image.open(image_path) as image:
        return image.size
