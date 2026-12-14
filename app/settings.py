from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    storage_root: Path = Path("storage")
    api_prefix: str = "/api/v1/drawing-inspector"
    ocr_backend: str = "rapidocr"
    max_upload_bytes: int = 50 * 1024 * 1024

    model_config = SettingsConfigDict(env_prefix="DRAWING_INSPECTOR_", arbitrary_types_allowed=True)
