import pytest

from inspector.text_normalizer import normalize_text


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Φ７．９＋／－０．０５", "φ7.9±0.05"),
        ("Ø3.2士0.05", "φ3.2±0.05"),
        ("ø3.2卤0.05", "φ3.2±0.05"),
        ("⌀3.2 +/-0.05", "φ3.2 ±0.05"),
        ("45掳+/-1掳", "45°±1°"),
        ("DIAM 7.9 +/-0.05", "φ 7.9 ±0.05"),
        ("DIA. 3.2 MAX", "φ 3.2 MAX."),
    ],
)
def test_normalize_text_standardizes_engineering_symbols(raw, expected):
    assert normalize_text(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1.8 O/-O.O4", "1.8 0/-0.04"),
        ("l.8±O.O5", "1.8±0.05"),
        ("φI.6 +O.O2/-O.O1", "φ1.6 +0.02/-0.01"),
    ],
)
def test_normalize_text_fixes_ocr_digits_only_in_numeric_context(raw, expected):
    assert normalize_text(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "CONTROL POINT",
        "ISO CLASS I",
        "BOSS SLOT",
        "SCALE NOTE",
    ],
)
def test_normalize_text_does_not_aggressively_rewrite_english(raw):
    assert normalize_text(raw) == raw
