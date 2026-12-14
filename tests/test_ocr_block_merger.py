from inspector.models import BBox
from inspector.ocr_block_merger import merge_ocr_blocks
from inspector.ocr_engine import OcrBlock


def block(text: str, x: int, y: int, w: int = 40, h: int = 18, confidence: float = 0.9) -> OcrBlock:
    return OcrBlock(text=text, bbox=BBox(x=x, y=y, w=w, h=h), confidence=confidence)


def test_merge_ocr_blocks_combines_horizontal_dimension_and_tolerance():
    merged = merge_ocr_blocks(
        [
            block("φ7.9", 40, 30, w=50),
            block("±0.05", 96, 31, w=55),
        ]
    )

    assert [item.text for item in merged] == ["φ7.9 ±0.05"]
    assert merged[0].source_block_ids == [0, 1]
    assert merged[0].confidence == 0.9


def test_merge_ocr_blocks_combines_signed_stacked_upper_and_lower_deviation():
    merged = merge_ocr_blocks(
        [
            block("φ7.9", 40, 50, w=48),
            block("+0.05", 96, 34, w=48, confidence=0.82),
            block("-0.03", 96, 66, w=48, confidence=0.84),
        ]
    )

    assert [item.text for item in merged] == ["φ7.9 +0.05/-0.03"]
    assert merged[0].source_block_ids == [0, 1, 2]
    assert merged[0].confidence == 0.82


def test_merge_ocr_blocks_combines_zero_upper_stacked_deviation():
    merged = merge_ocr_blocks(
        [
            block("1.8", 100, 100, 36, 20, 0.93),
            block("0", 142, 94, 12, 10, 0.91),
            block("-0.04", 142, 112, 42, 10, 0.89),
        ]
    )

    assert [item.text for item in merged] == ["1.8 0/-0.04"]
    assert merged[0].bbox == BBox(x=100, y=94, w=84, h=28)
    assert merged[0].source_block_ids == [0, 1, 2]
    assert merged[0].confidence == 0.89


def test_merge_ocr_blocks_combines_second_zero_upper_stacked_tolerance_example():
    merged = merge_ocr_blocks(
        [
            block("4.19", 50, 80, 48, 20),
            block("0", 105, 74, 12, 10),
            block("-0.1", 105, 94, 34, 10),
        ]
    )

    assert [item.text for item in merged] == ["4.19 0/-0.1"]
    assert merged[0].bbox == BBox(x=50, y=74, w=89, h=30)
    assert merged[0].source_block_ids == [0, 1, 2]


def test_merge_ocr_blocks_removes_deviations_even_when_ocr_orders_them_first():
    merged = merge_ocr_blocks(
        [
            block("0", 142, 94, 12, 10, 0.91),
            block("-0.04", 142, 112, 42, 10, 0.89),
            block("1.8", 100, 100, 36, 20, 0.93),
        ]
    )

    assert [item.text for item in merged] == ["1.8 0/-0.04"]


def test_merge_ocr_blocks_combines_symbol_and_quantity_prefixes():
    merged = merge_ocr_blocks(
        [
            block("2X", 20, 30, w=24),
            block("φ", 50, 30, w=16),
            block("3.2", 70, 30, w=38),
            block("±0.05", 112, 30, w=58),
            block("4-", 20, 70, w=24),
            block("R0.5", 48, 70, w=45),
        ]
    )

    assert [item.text for item in merged] == ["2X φ3.2 ±0.05", "4-R0.5"]
    assert merged[0].source_block_ids == [0, 1, 2, 3]
    assert merged[1].source_block_ids == [4, 5]


def test_merge_ocr_blocks_does_not_merge_far_apart_text():
    merged = merge_ocr_blocks(
        [
            block("φ7.9", 40, 30, w=50),
            block("±0.05", 320, 30, w=55),
        ]
    )

    assert [item.text for item in merged] == ["φ7.9", "±0.05"]


def test_merge_ocr_blocks_does_not_merge_far_zero_deviation():
    merged = merge_ocr_blocks(
        [
            block("4.19", 50, 80, 48, 20),
            block("0", 320, 80, 12, 10),
            block("-0.1", 320, 94, 34, 10),
        ]
    )

    assert [item.text for item in merged] == ["4.19", "0", "-0.1"]


def test_merge_ocr_blocks_does_not_merge_title_or_scale_zero_blocks():
    merged = merge_ocr_blocks(
        [
            block("SCALE", 10, 10, 52, 18),
            block("0", 70, 10, 12, 18),
            block("-0.04", 90, 10, 44, 18),
            block("3524825", 200, 10, 90, 18),
        ]
    )

    assert [item.text for item in merged] == ["SCALE", "0", "-0.04", "3524825"]
