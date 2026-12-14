from __future__ import annotations

import csv
import json
import zipfile
from datetime import datetime, timezone

from PIL import Image, ImageDraw

from inspector.exporters.annotation_exporter import export_annotation_pdf, export_annotation_zip, render_annotated_page
from inspector.models import BBox, InspectionItem, JobRecord


def test_annotation_exports_generate_pdf_zip_pages_and_index(tmp_path):
    pages_dir = tmp_path / "pages"
    pages_dir.mkdir()
    Image.new("RGB", (420, 260), "white").save(pages_dir / "job_demo_page_1.png")

    job = JobRecord(
        job_id="job_demo",
        status="finished",
        drawing_no="DEMO-001",
        revision="A",
        page_count=1,
        item_count=3,
        source_file="demo.png",
        created_at=_now(),
    )
    items = [
        _item(seq=1, raw_text="phi7.9+/-0.05", bbox=BBox(x=40, y=30, w=90, h=32)),
        _item(seq=2, raw_text="3-60 REF.", bbox=BBox(x=260, y=90, w=100, h=28), level="reference"),
        _item(seq=3, raw_text="R0.1", bbox=BBox(x=210, y=150, w=80, h=24), status="ignored"),
    ]

    pdf_path = export_annotation_pdf(
        job=job,
        items=items,
        pages_dir=pages_dir,
        output_path=tmp_path / "annotation_pages.pdf",
    )
    zip_path = export_annotation_zip(
        job=job,
        items=items,
        pages_dir=pages_dir,
        output_path=tmp_path / "annotation_pages.zip",
    )

    assert pdf_path.exists()
    assert pdf_path.stat().st_size > 0
    assert (tmp_path / "annotation_page_1.png").exists()
    with Image.open(tmp_path / "annotation_page_1.png") as annotated:
        assert annotated.size == (420, 260)
        assert _count_red_pixels(annotated) > 80

    with zipfile.ZipFile(zip_path) as archive:
        assert sorted(archive.namelist()) == [
            "annotation_index.csv",
            "annotation_items.json",
            "annotation_page_1.png",
        ]
        rows = list(csv.DictReader(archive.read("annotation_index.csv").decode("utf-8-sig").splitlines()))
        payload = json.loads(archive.read("annotation_items.json").decode("utf-8"))

    assert [row["seq"] for row in rows] == ["1", "2"]
    assert rows[0]["bbox_x"] == "40"
    assert payload["items"][0]["bbox"] == {"x": 40, "y": 30, "w": 90, "h": 32}
    assert [item["seq"] for item in payload["items"]] == [1, 2]


def test_annotation_export_can_render_internal_rail_style(tmp_path):
    pages_dir = tmp_path / "pages"
    pages_dir.mkdir()
    Image.new("RGB", (420, 260), "white").save(pages_dir / "job_demo_page_1.png")
    job = JobRecord(
        job_id="job_demo",
        status="finished",
        drawing_no="DEMO-001",
        revision="A",
        page_count=1,
        item_count=1,
        source_file="demo.png",
        created_at=_now(),
    )
    items = [_item(seq=1, raw_text="phi7.9+/-0.05", bbox=BBox(x=40, y=30, w=90, h=32))]

    export_annotation_zip(
        job=job,
        items=items,
        pages_dir=pages_dir,
        output_path=tmp_path / "annotation_pages.zip",
        style="rail",
    )

    with Image.open(tmp_path / "annotation_page_1.png") as annotated:
        assert annotated.size == (940, 260)


def test_annotation_export_can_exclude_reference_items(tmp_path):
    pages_dir = tmp_path / "pages"
    pages_dir.mkdir()
    Image.new("RGB", (120, 80), "white").save(pages_dir / "job_demo_page_1.png")
    job = JobRecord(
        job_id="job_demo",
        status="finished",
        drawing_no="DEMO-001",
        revision="A",
        page_count=1,
        item_count=2,
        source_file="demo.png",
        created_at=_now(),
    )
    items = [
        _item(seq=1, raw_text="4.19 0/-0.1", bbox=BBox(x=20, y=10, w=30, h=10)),
        _item(seq=2, raw_text="3-60 REF.", bbox=BBox(x=70, y=40, w=30, h=10), level="reference"),
    ]

    zip_path = export_annotation_zip(
        job=job,
        items=items,
        pages_dir=pages_dir,
        output_path=tmp_path / "annotation_pages.zip",
        include_reference=False,
    )

    with zipfile.ZipFile(zip_path) as archive:
        payload = json.loads(archive.read("annotation_items.json").decode("utf-8"))

    assert [item["seq"] for item in payload["items"]] == [1]


def test_bubble_labels_scale_for_high_resolution_drawing_pages(tmp_path):
    page_path = tmp_path / "high_resolution_page.png"
    Image.new("RGB", (5100, 3301), "white").save(page_path)
    item = _item(seq=28, raw_text="3.45+/-0.02", bbox=BBox(x=2500, y=1600, w=300, h=60))

    render_annotated_page(page_path, [item], tmp_path / "annotation_page_1.png")

    with Image.open(tmp_path / "annotation_page_1.png") as annotated:
        red_box = _red_pixel_bounds(annotated)

    assert red_box is not None
    left, top, right, bottom = red_box
    assert right - left + 1 >= 80
    assert bottom - top + 1 >= 80


def test_bubble_position_prefers_blank_space_over_drawing_ink(tmp_path):
    page_path = tmp_path / "page_with_ink_above_item.png"
    image = Image.new("RGB", (800, 500), "white")
    draw = ImageDraw.Draw(image)
    ink_obstacle = (350, 150, 450, 230)
    draw.rectangle(ink_obstacle, fill="black")
    image.save(page_path)

    item = _item(seq=1, raw_text="3.45+/-0.02", bbox=BBox(x=360, y=240, w=80, h=40))

    render_annotated_page(page_path, [item], tmp_path / "annotation_page_1.png")

    with Image.open(tmp_path / "annotation_page_1.png") as annotated:
        red_pixels_on_ink = _count_red_pixels_in_rect(annotated, ink_obstacle)

    assert red_pixels_on_ink == 0


def _item(
    *,
    seq: int,
    raw_text: str,
    bbox: BBox,
    level: str = "important",
    status: str = "pending",
) -> InspectionItem:
    return InspectionItem(
        item_id=f"item-{seq}",
        drawing_no="DEMO-001",
        drawing_rev="A",
        page=1,
        seq=seq,
        raw_text=raw_text,
        normalized_text=raw_text,
        item_type="linear",
        nominal=None,
        upper_deviation=None,
        lower_deviation=None,
        lower_limit=None,
        upper_limit=None,
        unit="mm",
        quantity=1,
        inspection_level=level,
        inspection_name=f"Item {seq}",
        tolerance_source="explicit",
        ocr_confidence=0.9,
        parse_confidence=0.8,
        bbox=bbox,
        crop_url=f"/storage/crops/item-{seq}.png",
        crop_path=f"storage/crops/item-{seq}.png",
        review_status=status,
        created_at=_now(),
    )


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _count_red_pixels(image: Image.Image) -> int:
    rgb = image.convert("RGB")
    return sum(1 for r, g, b in rgb.getdata() if r > 180 and g < 80 and b < 80)


def _red_pixel_bounds(image: Image.Image) -> tuple[int, int, int, int] | None:
    rgb = image.convert("RGB")
    xs: list[int] = []
    ys: list[int] = []
    for y in range(rgb.height):
        for x in range(rgb.width):
            r, g, b = rgb.getpixel((x, y))
            if r > 180 and g < 80 and b < 80:
                xs.append(x)
                ys.append(y)
    if not xs:
        return None
    return min(xs), min(ys), max(xs), max(ys)


def _count_red_pixels_in_rect(image: Image.Image, rect: tuple[int, int, int, int]) -> int:
    rgb = image.convert("RGB")
    left, top, right, bottom = rect
    count = 0
    for y in range(top, bottom + 1):
        for x in range(left, right + 1):
            r, g, b = rgb.getpixel((x, y))
            if r > 180 and g < 80 and b < 80:
                count += 1
    return count
