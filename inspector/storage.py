from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from inspector.models import InspectionItem, InspectionPlan, JobRecord


class JobStore:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.uploads_dir = self.root / "uploads"
        self.pages_dir = self.root / "pages"
        self.crops_dir = self.root / "crops"
        self.results_dir = self.root / "results"
        self.datasets_dir = self.root / "datasets"

    def ensure_dirs(self) -> None:
        for path in [
            self.root,
            self.uploads_dir,
            self.pages_dir,
            self.crops_dir,
            self.results_dir,
            self.datasets_dir,
        ]:
            path.mkdir(parents=True, exist_ok=True)

    def save_upload(self, job_id: str, filename: str, content: bytes) -> Path:
        self.ensure_dirs()
        original = Path(filename)
        safe_stem = _safe_filename(original.stem or "drawing")
        suffix = original.suffix.lower()
        path = self.uploads_dir / f"{job_id}_{safe_stem}{suffix}"
        path.write_bytes(content)
        return path

    def write_job(self, job: JobRecord) -> None:
        self._job_dir(job.job_id).mkdir(parents=True, exist_ok=True)
        self._write_model(self._job_dir(job.job_id) / "job.json", job)

    def read_job(self, job_id: str) -> JobRecord:
        path = self._job_dir(job_id) / "job.json"
        if not path.exists():
            raise FileNotFoundError(job_id)
        return JobRecord.model_validate_json(path.read_text(encoding="utf-8"))

    def write_items(self, job_id: str, items: list[InspectionItem]) -> None:
        self._job_dir(job_id).mkdir(parents=True, exist_ok=True)
        payload = [item.model_dump(mode="json") for item in items]
        (self._job_dir(job_id) / "items.json").write_text(
            json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    def write_ocr_blocks(self, job_id: str, page_no: int, kind: str, blocks: list[Any]) -> None:
        self._job_dir(job_id).mkdir(parents=True, exist_ok=True)
        payload = {
            "page": page_no,
            "blocks": [
                block.model_dump(mode="json") if isinstance(block, BaseModel) else block
                for block in blocks
            ],
        }
        self._ocr_path(job_id, kind, page_no).write_text(
            json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    def write_ocr_page_debug(
        self,
        job_id: str,
        page_no: int,
        classified_blocks: list[dict],
        accepted_items: list[dict],
        rejected_candidates: list[dict],
    ) -> None:
        self._job_dir(job_id).mkdir(parents=True, exist_ok=True)
        payload = {
            "page": page_no,
            "classified_blocks": classified_blocks,
            "accepted_items": accepted_items,
            "rejected_candidates": rejected_candidates,
        }
        self._ocr_path(job_id, "debug", page_no).write_text(
            json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    def read_ocr_pages(self, job_id: str, page_no: int | None = None) -> list[dict]:
        job_dir = self._job_dir(job_id)
        if page_no is None:
            page_numbers = self._ocr_page_numbers(job_id)
        else:
            page_numbers = [page_no]

        pages: list[dict] = []
        for current_page in page_numbers:
            raw = self._read_ocr_file(job_id, "raw", current_page)
            merged = self._read_ocr_file(job_id, "merged", current_page)
            debug = self._read_ocr_file(job_id, "debug", current_page)
            if raw is None and merged is None and debug is None and page_no is not None:
                continue
            pages.append(
                {
                    "page": current_page,
                    "raw_blocks": (raw or {"blocks": []})["blocks"],
                    "merged_blocks": (merged or {"blocks": []})["blocks"],
                    "classified_blocks": (debug or {"classified_blocks": []})["classified_blocks"],
                    "accepted_items": (debug or {"accepted_items": []})["accepted_items"],
                    "rejected_candidates": (debug or {"rejected_candidates": []})["rejected_candidates"],
                }
            )
        return pages

    def read_items(self, job_id: str) -> list[InspectionItem]:
        path = self._job_dir(job_id) / "items.json"
        if not path.exists():
            return []
        data = json.loads(path.read_text(encoding="utf-8"))
        return [InspectionItem.model_validate(item) for item in data]

    def find_item(self, item_id: str) -> tuple[str, list[InspectionItem], InspectionItem]:
        for job_dir in sorted(self.results_dir.glob("job_*"), reverse=True):
            items = self.read_items(job_dir.name)
            for item in items:
                if item.item_id == item_id:
                    return job_dir.name, items, item
        raise FileNotFoundError(item_id)

    def write_plan(self, plan: InspectionPlan) -> None:
        self._write_model(self._job_dir(plan.job_id) / "plan.json", plan)

    def write_ocr_debug(self, job_id: str, payload: dict) -> None:
        self._job_dir(job_id).mkdir(parents=True, exist_ok=True)
        (self._job_dir(job_id) / "ocr_debug.json").write_text(
            json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    def read_ocr_debug(self, job_id: str) -> dict:
        self.read_job(job_id)
        path = self._job_dir(job_id) / "ocr_debug.json"
        if not path.exists():
            return {
                "job_id": job_id,
                "raw_blocks": [],
                "merged_blocks": [],
                "classified_blocks": [],
                "accepted_items": [],
                "rejected_candidates": [],
            }
        return json.loads(path.read_text(encoding="utf-8"))

    def append_training_correction(self, item: InspectionItem, correct_text: str) -> None:
        self.datasets_dir.mkdir(parents=True, exist_ok=True)
        payload = {
            "crop_path": item.crop_path,
            "ocr_text": item.raw_text,
            "correct_text": correct_text,
            "bbox": [item.bbox.x, item.bbox.y, item.bbox.w, item.bbox.h],
            "drawing_no": item.drawing_no,
            "item_id": item.item_id,
            "source": "manual_review",
            "corrected_at": datetime.now(timezone.utc).isoformat(),
        }
        with (self.datasets_dir / "corrections.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, ensure_ascii=False) + "\n")

    def excel_path(self, job_id: str) -> Path:
        return self._job_dir(job_id) / "inspection_table.xlsx"

    def annotation_pdf_path(self, job_id: str) -> Path:
        return self._job_dir(job_id) / "annotation_pages.pdf"

    def annotation_zip_path(self, job_id: str) -> Path:
        return self._job_dir(job_id) / "annotation_pages.zip"

    def annotation_page_path(self, job_id: str, page_no: int) -> Path:
        return self._job_dir(job_id) / f"annotation_page_{page_no}.png"

    def _job_dir(self, job_id: str) -> Path:
        return self.results_dir / job_id

    def _ocr_path(self, job_id: str, kind: str, page_no: int) -> Path:
        return self._job_dir(job_id) / f"ocr_{kind}_page_{page_no}.json"

    def _read_ocr_file(self, job_id: str, kind: str, page_no: int) -> dict | None:
        path = self._ocr_path(job_id, kind, page_no)
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def _ocr_page_numbers(self, job_id: str) -> list[int]:
        page_numbers: set[int] = set()
        for path in self._job_dir(job_id).glob("ocr_*_page_*.json"):
            match = re.search(r"_page_(\d+)\.json$", path.name)
            if match:
                page_numbers.add(int(match.group(1)))
        return sorted(page_numbers)

    @staticmethod
    def _write_model(path: Path, model: BaseModel) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(model.model_dump_json(indent=2), encoding="utf-8")


def _safe_filename(value: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", value).strip("._")
    return safe or "drawing"
