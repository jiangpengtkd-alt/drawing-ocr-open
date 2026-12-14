from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, Field

from inspector.text_normalizer import normalize_text


class EvaluationItem(BaseModel):
    raw_text: str
    item_type: str
    page: int | None = None
    bbox: EvaluationBBox | None = None
    lower_limit: float | None = None
    upper_limit: float | None = None

    @property
    def match_key(self) -> str:
        return _match_key(self.raw_text)


class EvaluationBBox(BaseModel):
    x: float
    y: float
    w: float
    h: float


class EvaluationReport(BaseModel):
    sample_name: str
    expected_count: int
    actual_count: int
    matched_count: int
    dimension_recall: float
    dimension_precision: float
    dimension_f1: float
    parse_accuracy: float
    limit_accuracy: float
    false_positive_count: int
    missing_expected: list[str] = Field(default_factory=list)
    false_positives: list[str] = Field(default_factory=list)
    type_mismatches: list[dict] = Field(default_factory=list)
    limit_mismatches: list[dict] = Field(default_factory=list)


def load_items_file(path: Path | str) -> list[EvaluationItem]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, dict):
        data = data.get("items", [])
    if not isinstance(data, list):
        raise ValueError("Evaluation item file must be a list or an object with an items list.")
    return [EvaluationItem.model_validate(item) for item in data]


def evaluate_files(
    actual_path: Path | str,
    expected_path: Path | str,
    sample_name: str | None = None,
    limit_tolerance: float = 0.000001,
) -> EvaluationReport:
    resolved_name = sample_name or Path(expected_path).stem
    return evaluate_items(
        load_items_file(actual_path),
        load_items_file(expected_path),
        resolved_name,
        limit_tolerance=limit_tolerance,
    )


def evaluate_items(
    actual_items: list[EvaluationItem | dict],
    expected_items: list[EvaluationItem | dict],
    sample_name: str = "sample",
    limit_tolerance: float = 0.000001,
    bbox_iou_threshold: float = 0.25,
) -> EvaluationReport:
    actual = [_coerce_item(item) for item in actual_items]
    expected = [_coerce_item(item) for item in expected_items]

    matches = _match_items(actual, expected, bbox_iou_threshold)
    matched_expected = {expected_index for _, expected_index in matches}
    matched_actual = {actual_index for actual_index, _ in matches}

    missing_expected = [
        item.raw_text for index, item in enumerate(expected) if index not in matched_expected
    ]
    false_positives = [
        item.raw_text for index, item in enumerate(actual) if index not in matched_actual
    ]

    type_mismatches: list[dict] = []
    limit_mismatches: list[dict] = []
    for actual_index, expected_index in matches:
        actual_item = actual[actual_index]
        expected_item = expected[expected_index]
        if actual_item.item_type != expected_item.item_type:
            type_mismatches.append(
                {
                    "raw_text": expected_item.raw_text,
                    "expected": expected_item.item_type,
                    "actual": actual_item.item_type,
                }
            )
        if not _limits_match(actual_item, expected_item, limit_tolerance):
            limit_mismatches.append(
                {
                    "raw_text": expected_item.raw_text,
                    "expected": {
                        "lower_limit": expected_item.lower_limit,
                        "upper_limit": expected_item.upper_limit,
                    },
                    "actual": {
                        "lower_limit": actual_item.lower_limit,
                        "upper_limit": actual_item.upper_limit,
                    },
                }
            )

    matched_count = len(matches)
    dimension_recall = _ratio(matched_count, len(expected))
    dimension_precision = _precision(matched_count, len(actual), len(expected))
    return EvaluationReport(
        sample_name=sample_name,
        expected_count=len(expected),
        actual_count=len(actual),
        matched_count=matched_count,
        dimension_recall=dimension_recall,
        dimension_precision=dimension_precision,
        dimension_f1=_f1(dimension_precision, dimension_recall),
        parse_accuracy=_ratio(matched_count - len(type_mismatches), matched_count),
        limit_accuracy=_ratio(matched_count - len(limit_mismatches), matched_count),
        false_positive_count=len(false_positives),
        missing_expected=missing_expected,
        false_positives=false_positives,
        type_mismatches=type_mismatches,
        limit_mismatches=limit_mismatches,
    )


def _coerce_item(item: EvaluationItem | dict) -> EvaluationItem:
    if isinstance(item, EvaluationItem):
        return item
    return EvaluationItem.model_validate(item)


def _match_items(
    actual: list[EvaluationItem],
    expected: list[EvaluationItem],
    bbox_iou_threshold: float,
) -> list[tuple[int, int]]:
    matches: list[tuple[int, int]] = []
    unmatched_actual = set(range(len(actual)))

    for expected_index, expected_item in enumerate(expected):
        selected = _best_text_match(expected_item, actual, unmatched_actual)
        if selected is None:
            selected = _best_spatial_match(expected_item, actual, unmatched_actual, bbox_iou_threshold)
        if selected is not None:
            matches.append((selected, expected_index))
            unmatched_actual.remove(selected)

    return matches


def _best_text_match(
    expected_item: EvaluationItem,
    actual: list[EvaluationItem],
    unmatched_actual: set[int],
) -> int | None:
    candidates = [
        index for index in unmatched_actual if actual[index].match_key == expected_item.match_key
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda index: _candidate_score(actual[index], expected_item))


def _best_spatial_match(
    expected_item: EvaluationItem,
    actual: list[EvaluationItem],
    unmatched_actual: set[int],
    bbox_iou_threshold: float,
) -> int | None:
    candidates: list[tuple[float, int]] = []
    for index in unmatched_actual:
        actual_item = actual[index]
        if actual_item.item_type != expected_item.item_type:
            continue
        if actual_item.page is not None and expected_item.page is not None and actual_item.page != expected_item.page:
            continue
        if actual_item.bbox is None or expected_item.bbox is None:
            continue
        iou = _bbox_iou(actual_item.bbox, expected_item.bbox)
        if iou >= bbox_iou_threshold:
            candidates.append((iou, index))
    if not candidates:
        return None
    return max(candidates)[1]


def _candidate_score(actual_item: EvaluationItem, expected_item: EvaluationItem) -> float:
    score = 0.0
    if actual_item.item_type == expected_item.item_type:
        score += 2.0
    if actual_item.page is not None and expected_item.page is not None and actual_item.page == expected_item.page:
        score += 1.0
    if actual_item.bbox is not None and expected_item.bbox is not None:
        score += _bbox_iou(actual_item.bbox, expected_item.bbox)
    return score


def _bbox_iou(left: EvaluationBBox, right: EvaluationBBox) -> float:
    left_x2 = left.x + left.w
    left_y2 = left.y + left.h
    right_x2 = right.x + right.w
    right_y2 = right.y + right.h
    overlap_w = max(0.0, min(left_x2, right_x2) - max(left.x, right.x))
    overlap_h = max(0.0, min(left_y2, right_y2) - max(left.y, right.y))
    intersection = overlap_w * overlap_h
    if intersection <= 0:
        return 0.0
    left_area = max(0.0, left.w) * max(0.0, left.h)
    right_area = max(0.0, right.w) * max(0.0, right.h)
    union = left_area + right_area - intersection
    if union <= 0:
        return 0.0
    return intersection / union


def _limits_match(actual: EvaluationItem, expected: EvaluationItem, tolerance: float) -> bool:
    return _number_equal(actual.lower_limit, expected.lower_limit, tolerance) and _number_equal(
        actual.upper_limit, expected.upper_limit, tolerance
    )


def _number_equal(left: float | None, right: float | None, tolerance: float = 0.000001) -> bool:
    if left is None or right is None:
        return left is right
    return abs(left - right) <= tolerance


def _ratio(numerator: int, denominator: int) -> float:
    if denominator == 0:
        return 1.0
    return round(numerator / denominator, 4)


def _precision(matched_count: int, actual_count: int, expected_count: int) -> float:
    if actual_count == 0:
        return 1.0
    if expected_count == 0:
        return 0.0
    return _ratio(matched_count, actual_count)


def _f1(precision: float, recall: float) -> float:
    if precision == 0 or recall == 0:
        return 0.0
    return round((2 * precision * recall) / (precision + recall), 4)


def _match_key(raw_text: str) -> str:
    return normalize_text(raw_text).upper().replace(" ", "")
