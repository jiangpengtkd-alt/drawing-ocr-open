from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from app.api import exports, items, jobs
from app.settings import Settings
from inspector.ocr_engine import OcrEngine, build_ocr_engine
from inspector.service import DrawingInspectorService
from inspector.storage import JobStore


def create_app(settings: Settings | None = None, ocr_engine: OcrEngine | None = None) -> FastAPI:
    resolved_settings = settings or Settings()
    store = JobStore(resolved_settings.storage_root)
    store.ensure_dirs()
    ui_dir = Path(__file__).resolve().parent / "ui"

    service = DrawingInspectorService(
        store=store,
        ocr_engine=ocr_engine or build_ocr_engine(resolved_settings.ocr_backend),
    )
    app = FastAPI(title="ViewAro Drawing Inspector", version="0.1.0")
    app.state.drawing_inspector_service = service
    app.state.settings = resolved_settings

    app.include_router(jobs.router, prefix=resolved_settings.api_prefix)
    app.include_router(items.router, prefix=resolved_settings.api_prefix)
    app.include_router(exports.router, prefix=resolved_settings.api_prefix)
    app.mount("/ui", StaticFiles(directory=ui_dir), name="ui")
    app.mount("/storage/crops", StaticFiles(directory=store.crops_dir), name="crops")

    @app.get("/", include_in_schema=False)
    def homepage():
        return FileResponse(ui_dir / "index.html")

    @app.get("/favicon.ico", include_in_schema=False)
    def favicon():
        return Response(status_code=204)

    return app


app = create_app()
