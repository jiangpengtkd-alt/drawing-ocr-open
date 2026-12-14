from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from pydantic import BaseModel, ConfigDict


@dataclass(frozen=True)
class ParsedDimension:
    raw_text: str
    normalized_text: str
    item_type: str
    nominal: float | None
    upper_deviation: float | None
    lower_deviation: float | None
    lower_limit: float | None
    upper_limit: float | None
    unit: str
    quantity: int
    modifier: str | None
    tolerance_source: str
    parse_confidence: float


class BBox(BaseModel):
    x: int
    y: int
    w: int
    h: int


class JobRecord(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    job_id: str
    status: str
    drawing_no: str
    revision: str
    page_count: int
    item_count: int
    project_id: str | None = None
    customer_id: str | None = None
    source_file: str
    error_message: str | None = None
    created_at: datetime


class InspectionItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    item_id: str
    drawing_no: str
    drawing_rev: str
    page: int
    seq: int
    raw_text: str
    normalized_text: str
    item_type: str
    nominal: float | None
    upper_deviation: float | None
    lower_deviation: float | None
    lower_limit: float | None
    upper_limit: float | None
    unit: str
    quantity: int
    modifier: str | None = None
    inspection_level: str
    inspection_name: str
    gauge: str | None = None
    tolerance_source: str
    ocr_confidence: float
    parse_confidence: float
    bbox: BBox
    polygon: list[list[int]] | None = None
    rotation: float | None = None
    crop_url: str
    crop_path: str
    review_status: str = "pending"
    review_comment: str = ""
    created_at: datetime


class InspectionPlan(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    job_id: str
    drawing_no: str
    revision: str
    status: str
    confirmed_by: str | None = None
    confirmed_at: datetime
