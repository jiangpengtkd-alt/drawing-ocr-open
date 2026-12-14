from __future__ import annotations

import csv
import json
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from inspector.models import InspectionItem, JobRecord


RAIL_WIDTH = 260
LABEL_HEIGHT = 28
LABEL_GAP = 8
PAGE_PADDING = 24
BUBBLE_GAP = 8
BUBBLE_FONT_MIN = 18
BUBBLE_FONT_MAX = 54
BUBBLE_FONT_SHORT_SIDE_RATIO = 0.013
BUBBLE_RADIUS_MAX = 76


class UnsupportedAnnotationStyle(ValueError):
    pass


def export_annotation_pdf(
    job: JobRecord,
    items: list[InspectionItem],
    pages_dir: Path,
    output_path: Path,
    include_ignored: bool = False,
    include_reference: bool = True,
    style: str = "bubble",
) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    style = _validate_style(style)
    filtered = _filter_items(items, include_ignored=include_ignored, include_reference=include_reference)
    page_paths = _render_annotation_pages(job, filtered, pages_dir, output_path.parent, style=style)

    images = [Image.open(path).convert("RGB") for path in page_paths]
    try:
        first, rest = images[0], images[1:]
        first.save(output_path, "PDF", save_all=True, append_images=rest)
    finally:
        for image in images:
            image.close()

    return output_path


def export_annotation_zip(
    job: JobRecord,
    items: list[InspectionItem],
    pages_dir: Path,
    output_path: Path,
    include_ignored: bool = False,
    include_reference: bool = True,
    style: str = "bubble",
) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    style = _validate_style(style)
    filtered = _filter_items(items, include_ignored=include_ignored, include_reference=include_reference)
    page_paths = _render_annotation_pages(job, filtered, pages_dir, output_path.parent, style=style)
    index_path = output_path.parent / "annotation_index.csv"
    items_path = output_path.parent / "annotation_items.json"
    _write_index_csv(filtered, index_path)
    _write_items_json(filtered, items_path)

    with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for page_path in page_paths:
            archive.write(page_path, arcname=page_path.name)
        archive.write(index_path, arcname=index_path.name)
        archive.write(items_path, arcname=items_path.name)

    return output_path


def render_annotated_page(
    page_image_path: Path,
    page_items: list[InspectionItem],
    output_path: Path,
    rail_width: int = RAIL_WIDTH,
    style: str = "bubble",
) -> Path:
    style = _validate_style(style)
    if style == "rail":
        return _render_rail_page(page_image_path, page_items, output_path, rail_width=rail_width)
    return _render_bubble_page(page_image_path, page_items, output_path)


def _render_bubble_page(
    page_image_path: Path,
    page_items: list[InspectionItem],
    output_path: Path,
) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with Image.open(page_image_path) as base_image:
        canvas = base_image.convert("RGB").copy()
        background = canvas.copy()
        page_width, page_height = canvas.size

    draw = ImageDraw.Draw(canvas)
    font = _load_font(_bubble_font_size(page_width, page_height))
    for item, center, radius in _assign_bubble_positions(page_items, page_width, page_height, draw, font, background):
        _draw_bubble_item(draw, item, center, radius, font)

    canvas.save(output_path, "PNG")
    return output_path


def _render_rail_page(
    page_image_path: Path,
    page_items: list[InspectionItem],
    output_path: Path,
    rail_width: int = RAIL_WIDTH,
) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with Image.open(page_image_path) as base_image:
        base = base_image.convert("RGB")
        page_width, page_height = base.size
        canvas = Image.new("RGB", (page_width + rail_width * 2, page_height), "white")
        offset_x = rail_width
        canvas.paste(base, (offset_x, 0))

    draw = ImageDraw.Draw(canvas)
    font = _load_font(18)
    left_items: list[InspectionItem] = []
    right_items: list[InspectionItem] = []
    for item in page_items:
        center_x = item.bbox.x + item.bbox.w / 2
        if center_x < page_width / 2:
            left_items.append(item)
        else:
            right_items.append(item)

    for item, label_y in _assign_label_positions(left_items, page_height):
        _draw_item(draw, item, label_y, "left", offset_x, rail_width, page_width, font)
    for item, label_y in _assign_label_positions(right_items, page_height):
        _draw_item(draw, item, label_y, "right", offset_x, rail_width, page_width, font)

    canvas.save(output_path, "PNG")
    return output_path


def _render_annotation_pages(
    job: JobRecord,
    items: list[InspectionItem],
    pages_dir: Path,
    output_dir: Path,
    style: str,
) -> list[Path]:
    page_paths: list[Path] = []
    page_numbers = range(1, job.page_count + 1) if job.page_count else sorted({item.page for item in items})
    for page_no in page_numbers:
        page_image = pages_dir / f"{job.job_id}_page_{page_no}.png"
        if not page_image.exists():
            continue
        page_items = [item for item in items if item.page == page_no]
        page_paths.append(
            render_annotated_page(page_image, page_items, output_dir / f"annotation_page_{page_no}.png", style=style)
        )

    if not page_paths:
        raise FileNotFoundError("No page images available for annotation export.")
    return page_paths


def _assign_bubble_positions(
    items: list[InspectionItem],
    page_width: int,
    page_height: int,
    draw: ImageDraw.ImageDraw,
    font: ImageFont.ImageFont,
    background: Image.Image | None = None,
) -> list[tuple[InspectionItem, tuple[int, int], int]]:
    placed_rects: list[tuple[int, int, int, int]] = []
    result: list[tuple[InspectionItem, tuple[int, int], int]] = []
    min_radius = _bubble_min_radius(page_width, page_height)

    for item in sorted(items, key=lambda current: current.seq):
        radius = _bubble_radius(draw, str(item.seq), font, item.bbox.h, min_radius)
        candidates = _bubble_candidates(item, page_width, page_height, radius)
        center = min(
            candidates,
            key=lambda candidate: _bubble_position_penalty(candidate, radius, item, placed_rects, background),
        )
        placed_rects.append(_circle_rect(center, radius))
        result.append((item, center, radius))

    return result


def _bubble_radius(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.ImageFont,
    bbox_height: int,
    min_radius: int = 13,
) -> int:
    text_box = draw.textbbox((0, 0), text, font=font)
    text_width = text_box[2] - text_box[0]
    text_height = text_box[3] - text_box[1]
    padding = max(8, int(text_height * 0.45))
    radius = max(
        text_width / 2 + padding,
        text_height / 2 + padding,
        text_height * 1.25,
        bbox_height * 0.55,
    )
    return max(min_radius, min(BUBBLE_RADIUS_MAX, int(round(radius))))


def _bubble_font_size(page_width: int, page_height: int) -> int:
    size = int(round(min(page_width, page_height) * BUBBLE_FONT_SHORT_SIDE_RATIO))
    return max(BUBBLE_FONT_MIN, min(BUBBLE_FONT_MAX, size))


def _bubble_min_radius(page_width: int, page_height: int) -> int:
    radius = int(round(min(page_width, page_height) * BUBBLE_FONT_SHORT_SIDE_RATIO))
    return max(13, min(BUBBLE_RADIUS_MAX, radius))


def _bubble_candidates(
    item: InspectionItem,
    page_width: int,
    page_height: int,
    radius: int,
) -> list[tuple[int, int]]:
    bbox = item.bbox
    center_x = bbox.x + bbox.w / 2
    center_y = bbox.y + bbox.h / 2
    horizontal = bbox.w / 2 + radius + BUBBLE_GAP
    vertical = bbox.h / 2 + radius + BUBBLE_GAP
    raw_candidates: list[tuple[float, float]] = []
    for multiplier in (1.0, 1.7, 2.4):
        current_horizontal = horizontal * multiplier
        current_vertical = vertical * multiplier
        raw_candidates.extend(
            [
                (center_x, center_y - current_vertical),
                (center_x + current_horizontal, center_y),
                (center_x - current_horizontal, center_y),
                (center_x, center_y + current_vertical),
                (center_x + current_horizontal, center_y - current_vertical),
                (center_x - current_horizontal, center_y - current_vertical),
                (center_x + current_horizontal, center_y + current_vertical),
                (center_x - current_horizontal, center_y + current_vertical),
            ]
        )

    candidates: list[tuple[int, int]] = []
    seen: set[tuple[int, int]] = set()
    for candidate in raw_candidates:
        clamped = _clamp_circle(candidate, radius, page_width, page_height)
        if clamped not in seen:
            candidates.append(clamped)
            seen.add(clamped)
    return candidates


def _bubble_position_penalty(
    center: tuple[int, int],
    radius: int,
    item: InspectionItem,
    placed_rects: list[tuple[int, int, int, int]],
    background: Image.Image | None = None,
) -> float:
    circle_rect = _circle_rect(center, radius)
    bbox_rect = (item.bbox.x, item.bbox.y, item.bbox.x + item.bbox.w, item.bbox.y + item.bbox.h)
    bbox_center = (item.bbox.x + item.bbox.w / 2, item.bbox.y + item.bbox.h / 2)
    distance = (center[0] - bbox_center[0]) ** 2 + (center[1] - bbox_center[1]) ** 2
    collision = _rect_overlap_area(circle_rect, bbox_rect) * 1000
    collision += sum(_rect_overlap_area(circle_rect, rect) * 2000 for rect in placed_rects)
    if background is not None:
        collision += _circle_ink_pixels(background, center, radius) * 10000
    return distance + collision


def _circle_ink_pixels(image: Image.Image, center: tuple[int, int], radius: int) -> int:
    left, top, right, bottom = _circle_rect(center, radius)
    left = max(0, left)
    top = max(0, top)
    right = min(image.width - 1, right)
    bottom = min(image.height - 1, bottom)
    radius_squared = radius * radius
    count = 0
    for y in range(top, bottom + 1):
        dy = y - center[1]
        for x in range(left, right + 1):
            dx = x - center[0]
            if dx * dx + dy * dy > radius_squared:
                continue
            red, green, blue = image.getpixel((x, y))
            if red < 235 or green < 235 or blue < 235:
                count += 1
    return count


def _draw_bubble_item(
    draw: ImageDraw.ImageDraw,
    item: InspectionItem,
    center: tuple[int, int],
    radius: int,
    font: ImageFont.ImageFont,
) -> None:
    color = (220, 0, 0)
    bbox = item.bbox
    anchor = _nearest_bbox_point(center, (bbox.x, bbox.y, bbox.x + bbox.w, bbox.y + bbox.h))
    distance_to_bbox = ((center[0] - anchor[0]) ** 2 + (center[1] - anchor[1]) ** 2) ** 0.5
    if distance_to_bbox > radius + 6:
        draw.line([center[0], center[1], anchor[0], anchor[1]], fill=(170, 170, 170), width=max(1, radius // 14))

    x0, y0, x1, y1 = _circle_rect(center, radius)
    stroke_width = max(2, radius // 7)
    draw.ellipse([x0, y0, x1, y1], fill="white", outline=color, width=stroke_width)

    label = str(item.seq)
    text_box = draw.textbbox((0, 0), label, font=font)
    text_width = text_box[2] - text_box[0]
    text_height = text_box[3] - text_box[1]
    draw.text(
        (center[0] - text_width / 2 - text_box[0], center[1] - text_height / 2 - text_box[1]),
        label,
        fill=color,
        font=font,
    )


def _circle_rect(center: tuple[int, int], radius: int) -> tuple[int, int, int, int]:
    return (center[0] - radius, center[1] - radius, center[0] + radius, center[1] + radius)


def _clamp_circle(
    center: tuple[float, float],
    radius: int,
    page_width: int,
    page_height: int,
) -> tuple[int, int]:
    x = min(max(center[0], radius + 2), page_width - radius - 2)
    y = min(max(center[1], radius + 2), page_height - radius - 2)
    return (int(round(x)), int(round(y)))


def _rect_overlap_area(
    first: tuple[int, int, int, int],
    second: tuple[int, int, int, int],
) -> int:
    left = max(first[0], second[0])
    top = max(first[1], second[1])
    right = min(first[2], second[2])
    bottom = min(first[3], second[3])
    if right <= left or bottom <= top:
        return 0
    return (right - left) * (bottom - top)


def _nearest_bbox_point(
    point: tuple[int, int],
    bbox_rect: tuple[int, int, int, int],
) -> tuple[int, int]:
    return (
        min(max(point[0], bbox_rect[0]), bbox_rect[2]),
        min(max(point[1], bbox_rect[1]), bbox_rect[3]),
    )


def _draw_item(
    draw: ImageDraw.ImageDraw,
    item: InspectionItem,
    label_y: float,
    side: str,
    offset_x: int,
    rail_width: int,
    page_width: int,
    font: ImageFont.ImageFont,
) -> None:
    bbox = item.bbox
    color = _color_for_item(item)
    box_left = offset_x + bbox.x
    box_top = bbox.y
    box_right = offset_x + bbox.x + bbox.w
    box_bottom = bbox.y + bbox.h
    draw.rectangle([box_left, box_top, box_right, box_bottom], outline=color, width=2)

    label_text = str(item.seq)
    text_bbox = draw.textbbox((0, 0), label_text, font=font)
    label_width = max(42, text_bbox[2] - text_bbox[0] + 18)
    if side == "left":
        label_x0 = rail_width - label_width - 24
        label_x1 = rail_width - 24
        anchor_x = label_x1
    else:
        label_x0 = offset_x + page_width + 24
        label_x1 = label_x0 + label_width
        anchor_x = label_x0

    label_y0 = int(label_y - LABEL_HEIGHT / 2)
    label_y1 = label_y0 + LABEL_HEIGHT
    draw.rounded_rectangle([label_x0, label_y0, label_x1, label_y1], radius=6, fill="white", outline=color, width=2)
    draw.text((label_x0 + 8, label_y0 + 4), label_text, fill=color, font=font)

    bbox_center_x = box_left + bbox.w / 2
    bbox_center_y = box_top + bbox.h / 2
    label_center_y = label_y0 + LABEL_HEIGHT / 2
    draw.line([anchor_x, label_center_y, bbox_center_x, bbox_center_y], fill=(150, 150, 150), width=1)


def _assign_label_positions(items: list[InspectionItem], page_height: int) -> list[tuple[InspectionItem, float]]:
    if not items:
        return []

    min_y = PAGE_PADDING + LABEL_HEIGHT / 2
    max_y = max(min_y, page_height - PAGE_PADDING - LABEL_HEIGHT / 2)
    positioned: list[tuple[InspectionItem, float]] = []
    current_y = min_y

    for item in sorted(items, key=lambda current: current.bbox.y + current.bbox.h / 2):
        target_y = item.bbox.y + item.bbox.h / 2
        label_y = min(max(target_y, current_y, min_y), max_y)
        positioned.append((item, label_y))
        current_y = label_y + LABEL_HEIGHT + LABEL_GAP

    overflow = positioned[-1][1] - max_y
    if overflow > 0:
        positioned = [(item, max(min_y, label_y - overflow)) for item, label_y in positioned]

    return positioned


def _filter_items(
    items: list[InspectionItem],
    include_ignored: bool,
    include_reference: bool,
) -> list[InspectionItem]:
    filtered: list[InspectionItem] = []
    for item in items:
        if not include_ignored and item.review_status == "ignored":
            continue
        if not include_reference and item.inspection_level == "reference":
            continue
        filtered.append(item)
    return filtered


def _validate_style(style: str) -> str:
    if style not in {"bubble", "rail"}:
        raise UnsupportedAnnotationStyle(f"Unsupported annotation style: {style}")
    return style


def _color_for_item(item: InspectionItem) -> tuple[int, int, int]:
    if item.inspection_level == "reference":
        return (120, 70, 180)
    if item.inspection_level == "appearance":
        return (0, 90, 180)
    if item.inspection_level == "process":
        return (200, 120, 0)
    return (220, 0, 0)


def _write_index_csv(items: list[InspectionItem], path: Path) -> None:
    headers = [
        "seq",
        "page",
        "raw_text",
        "normalized_text",
        "item_type",
        "lower_limit",
        "upper_limit",
        "inspection_level",
        "review_status",
        "bbox_x",
        "bbox_y",
        "bbox_w",
        "bbox_h",
    ]
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=headers)
        writer.writeheader()
        for item in items:
            writer.writerow(
                {
                    "seq": item.seq,
                    "page": item.page,
                    "raw_text": item.raw_text,
                    "normalized_text": item.normalized_text,
                    "item_type": item.item_type,
                    "lower_limit": item.lower_limit,
                    "upper_limit": item.upper_limit,
                    "inspection_level": item.inspection_level,
                    "review_status": item.review_status,
                    "bbox_x": item.bbox.x,
                    "bbox_y": item.bbox.y,
                    "bbox_w": item.bbox.w,
                    "bbox_h": item.bbox.h,
                }
            )


def _write_items_json(items: list[InspectionItem], path: Path) -> None:
    payload = {
        "items": [
            {
                "seq": item.seq,
                "page": item.page,
                "raw_text": item.raw_text,
                "normalized_text": item.normalized_text,
                "item_type": item.item_type,
                "lower_limit": item.lower_limit,
                "upper_limit": item.upper_limit,
                "inspection_level": item.inspection_level,
                "review_status": item.review_status,
                "bbox": item.bbox.model_dump(),
            }
            for item in items
        ]
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _load_font(size: int) -> ImageFont.ImageFont:
    for font_name in (
        "DejaVuSans-Bold.ttf",
        "DejaVuSans.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/segoeuib.ttf",
        "C:/Windows/Fonts/segoeui.ttf",
    ):
        try:
            return ImageFont.truetype(font_name, size)
        except OSError:
            continue
    return ImageFont.load_default()
