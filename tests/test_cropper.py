from PIL import Image

from inspector.cropper import crop_around_bbox
from inspector.models import BBox


def test_crop_around_bbox_uses_dynamic_margin_when_margin_is_omitted(tmp_path):
    image_path = tmp_path / "page.png"
    output_path = tmp_path / "crop.png"
    Image.new("RGB", (2000, 1200), "white").save(image_path)

    crop_around_bbox(image_path, BBox(x=500, y=500, w=300, h=20), output_path)

    with Image.open(output_path) as crop:
        assert crop.size == (1140, 860)


def test_crop_around_bbox_keeps_explicit_margin_override(tmp_path):
    image_path = tmp_path / "page.png"
    output_path = tmp_path / "crop.png"
    Image.new("RGB", (1000, 1000), "white").save(image_path)

    crop_around_bbox(image_path, BBox(x=500, y=500, w=20, h=20), output_path, margin=50)

    with Image.open(output_path) as crop:
        assert crop.size == (120, 120)
