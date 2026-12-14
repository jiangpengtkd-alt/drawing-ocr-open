from __future__ import annotations

from inspector.inspection_context import classify_ocr_block, filter_inspection_blocks
from inspector.ocr_engine import OcrBlock


def test_filter_excludes_notice_and_general_tolerance_text_before_dimension_parsing():
    blocks = [
        OcrBlock(text="NOTES:", bbox={"x": 20, "y": 20, "w": 90, "h": 20}, confidence=0.98),
        OcrBlock(
            text="SURFACE FINISH TO BE 1.6 MICROMETERS MAX.",
            bbox={"x": 40, "y": 90, "w": 320, "h": 24},
            confidence=0.96,
        ),
        OcrBlock(
            text="0.5mm = ±0.05mm",
            bbox={"x": 420, "y": 740, "w": 150, "h": 24},
            confidence=0.95,
        ),
        OcrBlock(text="φ7.9±0.05", bbox={"x": 620, "y": 240, "w": 110, "h": 28}, confidence=0.93),
    ]

    assert classify_ocr_block(blocks[1], blocks, page_size=(1000, 800)) == "notice"
    assert classify_ocr_block(blocks[2], blocks, page_size=(1000, 800)) == "general_tolerance"

    filtered = filter_inspection_blocks(blocks, page_size=(1000, 800))

    assert [block.text for block in filtered] == ["φ7.9±0.05"]


def test_filter_keeps_real_dimensions_near_drawing_detail_views():
    blocks = [
        OcrBlock(text="DETAIL A", bbox={"x": 60, "y": 420, "w": 90, "h": 24}, confidence=0.98),
        OcrBlock(text="0.1 MAX.", bbox={"x": 90, "y": 470, "w": 75, "h": 22}, confidence=0.94),
    ]

    filtered = filter_inspection_blocks(blocks, page_size=(1000, 800))

    assert [block.text for block in filtered] == ["0.1 MAX."]


def test_filter_excludes_revision_table_dimension_values():
    blocks = [
        OcrBlock(text="REVISIONS", bbox={"x": 710, "y": 20, "w": 150, "h": 20}, confidence=0.98),
        OcrBlock(text="REV DESCRIPTION DATE ECN BY", bbox={"x": 670, "y": 48, "w": 280, "h": 18}, confidence=0.97),
        OcrBlock(
            text="3.35+0/-0.04 WAS 3.35+/-0.04",
            bbox={"x": 735, "y": 72, "w": 210, "h": 18},
            confidence=0.94,
        ),
        OcrBlock(text="2.92+/-0.03", bbox={"x": 470, "y": 115, "w": 95, "h": 22}, confidence=0.93),
    ]

    assert classify_ocr_block(blocks[2], blocks, page_size=(1000, 800)) == "title_block"

    filtered = filter_inspection_blocks(blocks, page_size=(1000, 800))

    assert [block.text for block in filtered] == ["2.92+/-0.03"]


def test_filter_excludes_revision_table_values_when_heading_has_ocr_confusions():
    blocks = [
        OcrBlock(text="REVIS10NS", bbox={"x": 4053, "y": 97, "w": 196, "h": 52}, confidence=0.95),
        OcrBlock(text="REV", bbox={"x": 3298, "y": 152, "w": 79, "h": 49}, confidence=0.96),
        OcrBlock(text="OESCRIPTION", bbox={"x": 3819, "y": 154, "w": 193, "h": 44}, confidence=0.93),
        OcrBlock(
            text="3.35+0/-0.04 WAS 3.35+/-0.04",
            bbox={"x": 3588, "y": 257, "w": 653, "h": 44},
            confidence=0.94,
        ),
        OcrBlock(
            text="ADDED DIMENS1ON OF OPENING 0.3+/-0.03. 3.76+/-0.03",
            bbox={"x": 3403, "y": 309, "w": 1026, "h": 49},
            confidence=0.94,
        ),
        OcrBlock(text="1.2+/-0.03", bbox={"x": 3316, "y": 492, "w": 213, "h": 52}, confidence=0.94),
    ]

    filtered = filter_inspection_blocks(blocks, page_size=(5100, 3301))

    assert [block.text for block in filtered] == ["1.2+/-0.03"]


def test_filter_excludes_textual_angle_callouts_without_explicit_tolerance():
    blocks = [
        OcrBlock(text="SPACED90°APART", bbox={"x": 1717, "y": 1119, "w": 424, "h": 51}, confidence=0.98),
        OcrBlock(text="剖四沟，间隔90°并与中心线平行", bbox={"x": 1596, "y": 1224, "w": 632, "h": 62}, confidence=0.98),
        OcrBlock(text="45°", bbox={"x": 2100, "y": 2600, "w": 60, "h": 45}, confidence=0.93),
        OcrBlock(text="TWO HOLE AXIS +/-2°", bbox={"x": 3652, "y": 1108, "w": 458, "h": 65}, confidence=0.94),
    ]

    filtered = filter_inspection_blocks(blocks, page_size=(5100, 3301))

    assert [block.text for block in filtered] == ["45°", "TWO HOLE AXIS +/-2°"]


def test_filter_excludes_nearby_chinese_translation_duplicate_with_same_tolerance():
    blocks = [
        OcrBlock(text="TWO HOLE AXIS +/-2°", bbox={"x": 3652, "y": 1108, "w": 458, "h": 65}, confidence=0.94),
        OcrBlock(text="两孔轴心线允许误差土2°", bbox={"x": 3673, "y": 1170, "w": 432, "h": 52}, confidence=0.94),
    ]

    filtered = filter_inspection_blocks(blocks, page_size=(5100, 3301))

    assert [block.text for block in filtered] == ["TWO HOLE AXIS +/-2°"]
