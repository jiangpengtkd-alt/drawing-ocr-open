import pytest

from inspector.dimension_parser import looks_like_dimension, parse_dimension
from inspector.text_normalizer import normalize_text


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Φ7.9土0.05", "φ7.9±0.05"),
        ("φ3.1 +/-0.05", "φ3.1 ±0.05"),
        ("TYP", "TYP."),
        ("R0.3 TYP. 4X", "R0.3 TYP. 4X"),
        ("REF", "REF."),
        ("3-60° REF.", "3-60° REF."),
        ("1.8 O/-0.04", "1.8 0/-0.04"),
    ],
)
def test_normalize_text_fixes_common_ocr_errors(raw, expected):
    assert normalize_text(raw) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "φ7.9±0.05",
            {
                "item_type": "diameter",
                "nominal": 7.9,
                "upper_deviation": 0.05,
                "lower_deviation": -0.05,
                "lower_limit": 7.85,
                "upper_limit": 7.95,
                "unit": "mm",
                "quantity": 1,
                "modifier": None,
                "tolerance_source": "explicit",
            },
        ),
        (
            "φ3.1 +0.05/0",
            {
                "item_type": "diameter",
                "nominal": 3.1,
                "upper_deviation": 0.05,
                "lower_deviation": 0.0,
                "lower_limit": 3.1,
                "upper_limit": 3.15,
                "unit": "mm",
                "quantity": 1,
                "modifier": None,
                "tolerance_source": "explicit",
            },
        ),
        (
            "φ7.9 +0.05/-0.03",
            {
                "item_type": "diameter",
                "nominal": 7.9,
                "upper_deviation": 0.05,
                "lower_deviation": -0.03,
                "lower_limit": 7.87,
                "upper_limit": 7.95,
                "unit": "mm",
                "quantity": 1,
                "modifier": None,
                "tolerance_source": "explicit",
            },
        ),
        (
            "φ7.9 +0.05 / -0.03",
            {
                "item_type": "diameter",
                "nominal": 7.9,
                "upper_deviation": 0.05,
                "lower_deviation": -0.03,
                "lower_limit": 7.87,
                "upper_limit": 7.95,
                "unit": "mm",
                "quantity": 1,
                "modifier": None,
                "tolerance_source": "explicit",
            },
        ),
        (
            "4.19 0/-0.1",
            {
                "item_type": "linear",
                "nominal": 4.19,
                "upper_deviation": 0.0,
                "lower_deviation": -0.1,
                "lower_limit": 4.09,
                "upper_limit": 4.19,
                "unit": "mm",
                "quantity": 1,
                "modifier": None,
                "tolerance_source": "explicit",
            },
        ),
        (
            "1.2 MAX.",
            {
                "item_type": "linear",
                "nominal": 1.2,
                "upper_deviation": None,
                "lower_deviation": None,
                "lower_limit": None,
                "upper_limit": 1.2,
                "unit": "mm",
                "quantity": 1,
                "modifier": "MAX",
                "tolerance_source": "limit",
            },
        ),
        (
            "6.24 MIN.",
            {
                "item_type": "linear",
                "nominal": 6.24,
                "upper_deviation": None,
                "lower_deviation": None,
                "lower_limit": 6.24,
                "upper_limit": None,
                "unit": "mm",
                "quantity": 1,
                "modifier": "MIN",
                "tolerance_source": "limit",
            },
        ),
        (
            "R0.3 TYP. 4x",
            {
                "item_type": "radius",
                "nominal": 0.3,
                "upper_deviation": None,
                "lower_deviation": None,
                "lower_limit": None,
                "upper_limit": None,
                "unit": "mm",
                "quantity": 4,
                "modifier": "TYP",
                "tolerance_source": "none",
            },
        ),
        (
            "C0.15",
            {
                "item_type": "chamfer",
                "nominal": 0.15,
                "upper_deviation": None,
                "lower_deviation": None,
                "lower_limit": None,
                "upper_limit": None,
                "unit": "mm",
                "quantity": 1,
                "modifier": None,
                "tolerance_source": "none",
            },
        ),
        (
            "30° REF.",
            {
                "item_type": "angle",
                "nominal": 30.0,
                "upper_deviation": None,
                "lower_deviation": None,
                "lower_limit": None,
                "upper_limit": None,
                "unit": "deg",
                "quantity": 1,
                "modifier": "REF",
                "tolerance_source": "none",
            },
        ),
        (
            "20°±5°",
            {
                "item_type": "angle",
                "nominal": 20.0,
                "upper_deviation": 5.0,
                "lower_deviation": -5.0,
                "lower_limit": 15.0,
                "upper_limit": 25.0,
                "unit": "deg",
                "quantity": 1,
                "modifier": None,
                "tolerance_source": "explicit",
            },
        ),
        (
            "45掳±1掳",
            {
                "item_type": "angle",
                "nominal": 45.0,
                "upper_deviation": 1.0,
                "lower_deviation": -1.0,
                "lower_limit": 44.0,
                "upper_limit": 46.0,
                "unit": "deg",
                "quantity": 1,
                "modifier": None,
                "tolerance_source": "explicit",
            },
        ),
        (
            "2X φ3.2±0.05",
            {
                "item_type": "diameter",
                "nominal": 3.2,
                "upper_deviation": 0.05,
                "lower_deviation": -0.05,
                "lower_limit": 3.15,
                "upper_limit": 3.25,
                "unit": "mm",
                "quantity": 2,
                "modifier": None,
                "tolerance_source": "explicit",
            },
        ),
        (
            "4-R0.5",
            {
                "item_type": "radius",
                "nominal": 0.5,
                "upper_deviation": None,
                "lower_deviation": None,
                "lower_limit": None,
                "upper_limit": None,
                "unit": "mm",
                "quantity": 4,
                "modifier": None,
                "tolerance_source": "none",
            },
        ),
        (
            "Ra3.2",
            {
                "item_type": "roughness",
                "nominal": 3.2,
                "upper_deviation": None,
                "lower_deviation": None,
                "lower_limit": None,
                "upper_limit": 3.2,
                "unit": "um",
                "quantity": 1,
                "modifier": "MAX",
                "tolerance_source": "limit",
            },
        ),
        (
            "0.15 MAX. FLASH HEIGHT TYP. 8x",
            {
                "item_type": "appearance",
                "nominal": 0.15,
                "upper_deviation": None,
                "lower_deviation": None,
                "lower_limit": None,
                "upper_limit": 0.15,
                "unit": "mm",
                "quantity": 8,
                "modifier": "MAX,TYP",
                "tolerance_source": "limit",
            },
        ),
        (
            "NO FLASH INSIDE φ4.34 AREA",
            {
                "item_type": "appearance",
                "nominal": 4.34,
                "upper_deviation": None,
                "lower_deviation": None,
                "lower_limit": None,
                "upper_limit": None,
                "unit": "mm",
                "quantity": 1,
                "modifier": "NO_FLASH",
                "tolerance_source": "none",
            },
        ),
        (
            "ACROSS FLATS 5.0",
            {
                "item_type": "across_flats",
                "nominal": 5.0,
                "upper_deviation": None,
                "lower_deviation": None,
                "lower_limit": None,
                "upper_limit": None,
                "unit": "mm",
                "quantity": 1,
                "modifier": None,
                "tolerance_source": "none",
            },
        ),
        (
            "ACROSS FLATS 5.0 MAX.",
            {
                "item_type": "across_flats",
                "nominal": 5.0,
                "upper_deviation": None,
                "lower_deviation": None,
                "lower_limit": None,
                "upper_limit": 5.0,
                "unit": "mm",
                "quantity": 1,
                "modifier": "MAX",
                "tolerance_source": "limit",
            },
        ),
        (
            "2X 45°±1°",
            {
                "item_type": "angle",
                "nominal": 45.0,
                "upper_deviation": 1.0,
                "lower_deviation": -1.0,
                "lower_limit": 44.0,
                "upper_limit": 46.0,
                "unit": "deg",
                "quantity": 2,
                "modifier": None,
                "tolerance_source": "explicit",
            },
        ),
        (
            "2X ACROSS FLATS 5.0",
            {
                "item_type": "across_flats",
                "nominal": 5.0,
                "upper_deviation": None,
                "lower_deviation": None,
                "lower_limit": None,
                "upper_limit": None,
                "unit": "mm",
                "quantity": 2,
                "modifier": None,
                "tolerance_source": "none",
            },
        ),
    ],
)
def test_parse_dimension_supported_formats(text, expected):
    parsed = parse_dimension(text)

    assert parsed is not None
    for key, value in expected.items():
        assert getattr(parsed, key) == value


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "2-R1",
            {
                "item_type": "radius",
                "nominal": 1.0,
                "quantity": 2,
                "modifier": None,
                "tolerance_source": "none",
            },
        ),
        (
            "3-60° REF.",
            {
                "item_type": "angle",
                "nominal": 60.0,
                "quantity": 3,
                "modifier": "REF",
                "tolerance_source": "none",
            },
        ),
        (
            "R0.1 (FOR TOOLING)",
            {
                "item_type": "radius",
                "nominal": 0.1,
                "quantity": 1,
                "modifier": "FOR_TOOLING",
                "tolerance_source": "none",
            },
        ),
        (
            "6.24 MIN. ACROSS FLATS",
            {
                "item_type": "across_flats",
                "nominal": 6.24,
                "lower_limit": 6.24,
                "upper_limit": None,
                "modifier": "MIN",
                "tolerance_source": "limit",
            },
        ),
        (
            "5.9 MIN. ACROSS FLATS AT PARTING LINE",
            {
                "item_type": "across_flats",
                "nominal": 5.9,
                "lower_limit": 5.9,
                "upper_limit": None,
                "modifier": "MIN",
                "tolerance_source": "limit",
            },
        ),
        (
            "φ6 +0.02/-0.07 TYP.",
            {
                "item_type": "diameter",
                "nominal": 6.0,
                "upper_deviation": 0.02,
                "lower_deviation": -0.07,
                "lower_limit": 5.93,
                "upper_limit": 6.02,
                "modifier": "TYP",
                "tolerance_source": "explicit",
            },
        ),
        (
            "Ø4.5±0.04 TYP.(2x)",
            {
                "item_type": "diameter",
                "nominal": 4.5,
                "quantity": 2,
                "upper_deviation": 0.04,
                "lower_deviation": -0.04,
                "lower_limit": 4.46,
                "upper_limit": 4.54,
                "modifier": "TYP",
                "tolerance_source": "explicit",
            },
        ),
        (
            "2-R0.5",
            {
                "item_type": "radius",
                "nominal": 0.5,
                "quantity": 2,
                "modifier": None,
                "tolerance_source": "none",
            },
        ),
        (
            "R0.3 TYP. 4x",
            {
                "item_type": "radius",
                "nominal": 0.3,
                "quantity": 4,
                "modifier": "TYP",
                "tolerance_source": "none",
            },
        ),
        (
            "0.15 MAX. FLASH HEIGHT TYP. 8x",
            {
                "item_type": "appearance",
                "nominal": 0.15,
                "upper_limit": 0.15,
                "quantity": 8,
                "modifier": "MAX,TYP",
                "tolerance_source": "limit",
            },
        ),
        (
            "NO FLASH INSIDE φ4.34 AREA",
            {
                "item_type": "appearance",
                "nominal": 4.34,
                "quantity": 1,
                "modifier": "NO_FLASH",
                "tolerance_source": "none",
            },
        ),
    ],
)
def test_parse_dimension_mechanical_drawing_v0_2_formats(text, expected):
    parsed = parse_dimension(text)

    assert parsed is not None
    for key, value in expected.items():
        assert getattr(parsed, key) == value


@pytest.mark.parametrize(
    "text",
    [
        "φ7.9±0.05",
        "4.19 0/-0.1",
        "R0.3 TYP. 4x",
        "NO FLASH INSIDE φ4.34 AREA",
    ],
)
def test_looks_like_dimension_accepts_inspection_candidates(text):
    assert looks_like_dimension(text)


@pytest.mark.parametrize("text", ["SCALE 2:1", "DRAWN BY QA", "MATERIAL ADC12"])
def test_looks_like_dimension_rejects_title_block_noise(text):
    assert not looks_like_dimension(text)
