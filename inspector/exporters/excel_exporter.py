from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.drawing.image import Image as WorksheetImage

from inspector.models import InspectionItem, JobRecord


HEADERS = [
    "Seq",
    "Drawing Crop",
    "Raw Text",
    "Inspection Name",
    "Type",
    "Nominal",
    "Lower Dev",
    "Upper Dev",
    "Lower Limit",
    "Upper Limit",
    "Gauge",
    "Level",
    "Confidence",
    "Review Status",
]


def export_excel(job: JobRecord, items: list[InspectionItem], output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Inspection Items"
    sheet.append(HEADERS)

    for item in items:
        row_index = sheet.max_row + 1
        sheet.append(
            [
                item.seq,
                item.crop_path,
                item.raw_text,
                item.inspection_name,
                item.item_type,
                item.nominal,
                item.lower_deviation,
                item.upper_deviation,
                item.lower_limit,
                item.upper_limit,
                item.gauge,
                item.inspection_level,
                round((item.ocr_confidence + item.parse_confidence) / 2, 4),
                item.review_status,
            ]
        )
        _try_embed_crop(sheet, item.crop_path, row_index)

    sheet.freeze_panes = "A2"
    widths = [8, 34, 20, 34, 16, 12, 12, 12, 12, 12, 18, 14, 14, 16]
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[chr(64 + index)].width = width
    workbook.properties.title = f"{job.drawing_no} inspection items"
    workbook.save(output_path)
    return output_path


def _try_embed_crop(sheet, crop_path: str, row_index: int) -> None:
    path = Path(crop_path)
    if not path.exists():
        return
    try:
        image = WorksheetImage(str(path))
    except Exception:
        return
    image.width = 120
    image.height = 60
    sheet.row_dimensions[row_index].height = 48
    sheet.add_image(image, f"B{row_index}")

