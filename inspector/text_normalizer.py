from __future__ import annotations

import re
import unicodedata


_SYMBOL_REPLACEMENTS = {
    "Φ": "φ",
    "Ø": "φ",
    "ø": "φ",
    "￠": "φ",
    "∅": "φ",
    "⌀": "φ",
    "蠁": "φ",
    "土": "±",
    "士": "±",
    "卤": "±",
    "掳": "°",
    "º": "°",
    "。": ".",
    "－": "-",
    "–": "-",
    "—": "-",
    "＋": "+",
    "／": "/",
}


def normalize_text(text: str) -> str:
    value = unicodedata.normalize("NFKC", text.strip())
    for source, target in _SYMBOL_REPLACEMENTS.items():
        value = value.replace(source, target)

    value = re.sub(r"\+/-", "±", value, flags=re.IGNORECASE)
    value = re.sub(r"\+\s*/\s*-", "±", value, flags=re.IGNORECASE)
    value = re.sub(r"\b(?:DIAMETER|DIAM|DIA)\.?(?=\s|\d|$)", "φ", value, flags=re.IGNORECASE)
    value = re.sub(r"\bTYP\b\.?", "TYP.", value, flags=re.IGNORECASE)
    value = re.sub(r"\bREF\b\.?", "REF.", value, flags=re.IGNORECASE)
    value = re.sub(r"\bMAX\b\.?", "MAX.", value, flags=re.IGNORECASE)
    value = re.sub(r"\bMIN\b\.?", "MIN.", value, flags=re.IGNORECASE)
    value = _fix_ocr_digits_in_numeric_context(value)
    value = re.sub(r"\s+", " ", value)
    return value.strip()


def _fix_ocr_digits_in_numeric_context(value: str) -> str:
    value = re.sub(r"(^|(?<=[\s+\-±/.φ]))O(?=[\d./\-\s]|$)", r"\g<1>0", value)
    value = re.sub(r"(?<=[\d.])O(?=\d)", "0", value)
    value = re.sub(r"(?<=\s)O(?=\s*/|/)", "0", value)
    value = re.sub(r"(?<=/)O(?=\s|/|$)", "0", value)
    value = re.sub(r"(^|(?<=[φ+\-±/\s]))[lI](?=[.\d])", r"\g<1>1", value)
    value = re.sub(r"(?<=[\d.])[lI](?=\d|$)", "1", value)
    return value
