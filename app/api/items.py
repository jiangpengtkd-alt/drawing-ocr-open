from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.api.dependencies import get_service
from inspector.service import DrawingInspectorService


router = APIRouter()


class InspectionItemPatch(BaseModel):
    raw_text: str | None = None
    inspection_name: str | None = None
    lower_limit: float | None = None
    upper_limit: float | None = None
    inspection_level: str | None = None
    review_status: str | None = None
    review_comment: str | None = None
    gauge: str | None = None


@router.patch("/items/{item_id}")
def update_item(
    item_id: str,
    patch: InspectionItemPatch,
    service: DrawingInspectorService = Depends(get_service),
):
    try:
        item = service.update_item(item_id, patch.model_dump(exclude_unset=True))
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Inspection item not found") from None
    return item.model_dump(mode="json")

