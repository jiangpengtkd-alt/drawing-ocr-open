from __future__ import annotations

from fastapi import Request

from app.settings import Settings
from inspector.service import DrawingInspectorService


def get_service(request: Request) -> DrawingInspectorService:
    return request.app.state.drawing_inspector_service


def get_settings(request: Request) -> Settings:
    return request.app.state.settings
