from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse

from app.api.dependencies import get_service
from inspector.exporters.annotation_exporter import UnsupportedAnnotationStyle
from inspector.service import DrawingInspectorService


router = APIRouter()


@router.get("/jobs/{job_id}/export/excel")
def export_excel(job_id: str, service: DrawingInspectorService = Depends(get_service)):
    try:
        path = service.export_job_excel(job_id)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Job not found") from None
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    return FileResponse(
        path,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename=path.name,
    )


@router.get("/jobs/{job_id}/export/json")
def export_json(job_id: str, service: DrawingInspectorService = Depends(get_service)):
    try:
        return service.export_job_json(job_id)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Job not found") from None
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None


@router.get("/jobs/{job_id}/export/annotation-pdf")
def export_annotation_pdf(
    job_id: str,
    include_ignored: bool = False,
    include_reference: bool = True,
    style: str = "bubble",
    service: DrawingInspectorService = Depends(get_service),
):
    try:
        path = service.export_job_annotation_pdf(
            job_id,
            include_ignored=include_ignored,
            include_reference=include_reference,
            style=style,
        )
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Job not found") from None
    except UnsupportedAnnotationStyle as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    return FileResponse(path, media_type="application/pdf", filename=path.name)


@router.get("/jobs/{job_id}/export/annotation-zip")
def export_annotation_zip(
    job_id: str,
    include_ignored: bool = False,
    include_reference: bool = True,
    style: str = "bubble",
    service: DrawingInspectorService = Depends(get_service),
):
    try:
        path = service.export_job_annotation_zip(
            job_id,
            include_ignored=include_ignored,
            include_reference=include_reference,
            style=style,
        )
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Job not found") from None
    except UnsupportedAnnotationStyle as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    return FileResponse(path, media_type="application/zip", filename=path.name)
