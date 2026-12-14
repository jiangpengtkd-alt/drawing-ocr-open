from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile

from app.api.dependencies import get_service, get_settings
from app.settings import Settings
from inspector.service import DrawingInspectorService


router = APIRouter()


@router.post("/jobs")
async def create_job(
    file: UploadFile = File(...),
    project_id: str | None = Form(default=None),
    customer_id: str | None = Form(default=None),
    service: DrawingInspectorService = Depends(get_service),
    settings: Settings = Depends(get_settings),
):
    content = await _read_upload_with_limit(file, settings.max_upload_bytes)
    job = service.create_job(file.filename or "drawing", content, project_id, customer_id)
    return job.model_dump(mode="json")


@router.get("/jobs/{job_id}")
def get_job(job_id: str, service: DrawingInspectorService = Depends(get_service)):
    try:
        job = service.get_job(job_id)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Job not found") from None
    return job.model_dump(mode="json")


@router.get("/jobs/{job_id}/items")
def get_items(job_id: str, service: DrawingInspectorService = Depends(get_service)):
    try:
        items = service.get_items(job_id)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Job not found") from None
    return {"items": [item.model_dump(mode="json") for item in items]}


@router.get("/jobs/{job_id}/ocr")
def get_ocr_debug(
    job_id: str,
    page: int | None = Query(default=None, ge=1),
    service: DrawingInspectorService = Depends(get_service),
):
    try:
        return service.get_ocr_debug(job_id, page)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Job not found") from None


@router.post("/jobs/{job_id}/inspection-plan")
def create_inspection_plan(
    job_id: str,
    service: DrawingInspectorService = Depends(get_service),
):
    try:
        plan = service.create_inspection_plan(job_id)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Job not found") from None
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    return plan.model_dump(mode="json")


async def _read_upload_with_limit(file: UploadFile, max_bytes: int) -> bytes:
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"File exceeds upload limit of {max_bytes} bytes.",
            )
        chunks.append(chunk)
    return b"".join(chunks)
