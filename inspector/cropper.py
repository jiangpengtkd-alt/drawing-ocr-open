from __future__ import annotations

from pathlib import Path

from PIL import Image

from inspector.models import BBox


def crop_around_bbox(image_path: Path, bbox: BBox, output_path: Path, margin: int | None = None) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    resolved_margin = _resolve_margin(bbox, margin)
    with Image.open(image_path) as image:
        width, height = image.size
        left = max(0, bbox.x - resolved_margin)
        top = max(0, bbox.y - resolved_margin)
        right = min(width, bbox.x + bbox.w + resolved_margin)
        bottom = min(height, bbox.y + bbox.h + resolved_margin)
        image.crop((left, top, right, bottom)).save(output_path, "PNG")
    return output_path


def _resolve_margin(bbox: BBox, margin: int | None) -> int:
    if margin is not None:
        return margin
    return min(max(120, bbox.w * 2, bbox.h * 4), 420)

