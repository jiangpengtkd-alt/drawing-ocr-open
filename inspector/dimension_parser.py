from __future__ import annotations

import re
from decimal import Decimal, ROUND_HALF_UP

from inspector.models import ParsedDimension
from inspector.text_normalizer import normalize_text


_NUMBER = r"[+-]?\d+(?:\.\d+)?"


def looks_like_dimension(text: str) -> bool:
    normalized = normalize_text(text)
    upper = normalized.upper()
    if not re.search(r"\d", normalized):
        return False
    if "NO FLASH" in upper or "FLASH HEIGHT" in upper:
        return True
    if "ACROSS FLATS" in upper:
        return True
    if re.search(r"(φ|±|°|RA\s*\d|^R\s*\d|^C\s*\d)", normalized, re.IGNORECASE):
        return True
    if re.search(rf"^\s*\d+\s*-\s*(?:[RC]\s*)?{_NUMBER}", normalized, re.IGNORECASE):
        return True
    if re.search(rf"{_NUMBER}\s*/\s*{_NUMBER}", normalized):
        return True
    if re.search(r"\b(MAX|MIN|TYP|REF)\.", upper):
        return True
    if "FOR TOOLING" in upper:
        return True
    return False


def parse_dimension(text: str) -> ParsedDimension | None:
    normalized = normalize_text(text)
    if not looks_like_dimension(normalized):
        return None

    upper = normalized.upper()
    quantity = _parse_quantity(normalized, upper)
    item_type, unit, nominal = _parse_item_identity(normalized, upper)
    if nominal is None:
        return None

    modifiers = _parse_modifiers(upper, item_type)
    upper_deviation, lower_deviation = _parse_explicit_deviation(normalized)

    tolerance_source = "none"
    lower_limit = None
    upper_limit = None
    if upper_deviation is not None and lower_deviation is not None:
        tolerance_source = "explicit"
        lower_limit = _measure(nominal + lower_deviation)
        upper_limit = _measure(nominal + upper_deviation)
    elif "MAX" in modifiers:
        tolerance_source = "limit"
        upper_limit = _measure(nominal)
    elif "MIN" in modifiers:
        tolerance_source = "limit"
        lower_limit = _measure(nominal)

    return ParsedDimension(
        raw_text=text,
        normalized_text=normalized,
        item_type=item_type,
        nominal=_measure(nominal),
        upper_deviation=upper_deviation,
        lower_deviation=lower_deviation,
        lower_limit=lower_limit,
        upper_limit=upper_limit,
        unit=unit,
        quantity=quantity,
        modifier=",".join(modifiers) if modifiers else None,
        tolerance_source=tolerance_source,
        parse_confidence=_parse_confidence(tolerance_source, item_type),
    )


def _parse_item_identity(normalized: str, upper: str) -> tuple[str, str, float | None]:
    body = _dimension_body(normalized)
    body_upper = body.upper()

    if "NO FLASH" in upper:
        return "appearance", "mm", _first_match_number(normalized, after_symbol="φ")
    if "FLASH HEIGHT" in upper:
        return "appearance", "mm", _first_number(normalized)
    if "ACROSS FLATS" in upper:
        return "across_flats", "mm", _first_number(body)
    if re.search(r"^RA\s*\d", body, re.IGNORECASE):
        return "roughness", "um", _first_number(body)
    if "°" in body:
        return "angle", "deg", _first_number(body)
    if "φ" in normalized:
        return "diameter", "mm", _first_match_number(normalized, after_symbol="φ")
    if re.search(r"^R\s*\d", body, re.IGNORECASE):
        return "radius", "mm", _first_match_number(body, after_symbol="R")
    if re.search(r"^C\s*\d", body, re.IGNORECASE):
        return "chamfer", "mm", _first_match_number(body, after_symbol="C")
    if body_upper.startswith(("MAX.", "MIN.", "TYP.", "REF.")):
        return "linear", "mm", _first_number(normalized)
    return "linear", "mm", _first_number(body)


def _dimension_body(normalized: str) -> str:
    body = re.sub(r"^\s*\(?\d+\s*X\)?\s*", "", normalized, flags=re.IGNORECASE)
    body = re.sub(rf"^\s*\d+\s*-\s*(?=(?:[RC]\s*)?{_NUMBER}\s*°|[RC]\s*{_NUMBER})", "", body, flags=re.IGNORECASE)
    body = re.sub(rf"^\s*\d+\s*-\s*(?={_NUMBER}\s*°)", "", body, flags=re.IGNORECASE)
    return body.strip()


def _parse_explicit_deviation(normalized: str) -> tuple[float | None, float | None]:
    symmetric = re.search(rf"±\s*({_NUMBER})\s*°?", normalized)
    if symmetric:
        value = _measure(float(symmetric.group(1)))
        return value, _measure(-value)

    slash = re.search(rf"(?<!\d)({_NUMBER})\s*/\s*({_NUMBER})(?!\d)", normalized)
    if slash:
        upper = _measure(float(slash.group(1)))
        lower = _measure(float(slash.group(2)))
        return upper, lower

    return None, None


def _parse_modifiers(upper: str, item_type: str) -> list[str]:
    modifiers: list[str] = []
    if "NO FLASH" in upper:
        modifiers.append("NO_FLASH")
    if "MAX" in upper or item_type == "roughness":
        modifiers.append("MAX")
    if "MIN" in upper:
        modifiers.append("MIN")
    if "TYP" in upper:
        modifiers.append("TYP")
    if "REF" in upper:
        modifiers.append("REF")
    if "FOR TOOLING" in upper:
        modifiers.append("FOR_TOOLING")
    return modifiers


def _parse_quantity(normalized: str, upper: str) -> int:
    match = re.search(r"(?:\(|\b)(\d+)\s*X\)?", upper)
    if match:
        return int(match.group(1))

    prefix = re.search(rf"^\s*(\d+)\s*-\s*(?:[RC]\s*{_NUMBER}|{_NUMBER}\s*°)", normalized, re.IGNORECASE)
    if prefix:
        return int(prefix.group(1))
    return 1


def _first_match_number(value: str, after_symbol: str) -> float | None:
    pattern = rf"{re.escape(after_symbol)}\s*({_NUMBER})"
    match = re.search(pattern, value, flags=re.IGNORECASE)
    if match:
        return float(match.group(1))
    return _first_number(value)


def _first_number(value: str) -> float | None:
    match = re.search(_NUMBER, value)
    if not match:
        return None
    return float(match.group(0))


def _measure(value: float) -> float:
    decimal = Decimal(str(value)).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)
    return float(decimal.normalize())


def _parse_confidence(tolerance_source: str, item_type: str) -> float:
    if tolerance_source == "explicit":
        return 0.98
    if tolerance_source == "limit":
        return 0.9
    if item_type in {"appearance", "roughness"}:
        return 0.8
    return 0.75
