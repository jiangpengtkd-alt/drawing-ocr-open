from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

from PIL import Image


IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}


@dataclass(frozen=True)
class RenderedPage:
    page_no: int
    image_path: Path


def render_pages(source_file: Path, pages_dir: Path, job_id: str, dpi: int = 300) -> list[RenderedPage]:
    pages_dir.mkdir(parents=True, exist_ok=True)
    suffix = source_file.suffix.lower()
    if suffix == ".pdf":
        return _render_pdf_pages(source_file, pages_dir, job_id, dpi)
    if suffix in IMAGE_EXTENSIONS:
        output = pages_dir / f"{job_id}_page_1.png"
        _copy_image_as_png(source_file, output)
        return [RenderedPage(page_no=1, image_path=output)]
    raise ValueError(f"Unsupported drawing file type: {suffix or 'unknown'}")


def _render_pdf_pages(source_file: Path, pages_dir: Path, job_id: str, dpi: int) -> list[RenderedPage]:
    import pypdfium2 as pdfium

    document = pdfium.PdfDocument(str(source_file))
    rendered: list[RenderedPage] = []
    scale = dpi / 72
    for index in range(len(document)):
        page = document[index]
        image = page.render(scale=scale).to_pil()
        output = pages_dir / f"{job_id}_page_{index + 1}.png"
        image.convert("RGB").save(output, "PNG")
        rendered.append(RenderedPage(page_no=index + 1, image_path=output))
    return rendered


def _copy_image_as_png(source_file: Path, output: Path) -> None:
    if source_file.suffix.lower() == ".png":
        shutil.copyfile(source_file, output)
        return
    with Image.open(source_file) as image:
        image.convert("RGB").save(output, "PNG")

