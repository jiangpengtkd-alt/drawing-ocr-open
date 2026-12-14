from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from inspector.dimension_parser import looks_like_dimension
from inspector.ocr_engine import OcrBlock
from inspector.text_normalizer import normalize_text


InspectionContext = Literal["inspection", "notice", "general_tolerance", "title_block", "metadata"]


@dataclass(frozen=True)
class OcrBlockClassification:
    classification: InspectionContext
    reason: str


_NOTICE_KEYWORDS = (
    "NOTE",
    "NOTES",
    "NOTICE",
    "REMARK",
    "DO NOT SCALE",
    "UNLESS OTHERWISE",
    "REMOVE ALL BURRS",
    "BREAK ALL SHARP",
    "SURFACE FINISH",
    "MICROMETER",
    "MICROMETERS",
    "HEAT TREAT",
    "CONFIGURATION CONTROL",
    "NO CHANGES PERMITTED",
    "PROPRIETARY",
)
_GENERAL_TOLERANCE_KEYWORDS = (
    "DIMENSIONS ARE METRIC",
    "TOLERANCES",
    "ANGLES",
)
_TITLE_BLOCK_KEYWORDS = (
    "REVISIONS",
    "REV",
    "DESCRIPTION",
    "DATE",
    "MATERIAL",
    "DRAWING NO",
    "SHEET",
    "SCALE",
    "TITLE",
    "PART NO",
)


def filter_inspection_blocks(blocks: list[OcrBlock], page_size: tuple[int, int]) -> list[OcrBlock]:
    return [
        block
        for block in blocks
        if classify_ocr_block_with_reason(block, blocks, page_size).classification == "inspection"
        and looks_like_dimension(block.text)
    ]


def classify_ocr_block(
    block: OcrBlock,
    blocks: list[OcrBlock],
    page_size: tuple[int, int],
) -> InspectionContext:
    return classify_ocr_block_with_reason(block, blocks, page_size).classification


def classify_ocr_block_with_reason(
    block: OcrBlock,
    blocks: list[OcrBlock],
    page_size: tuple[int, int],
) -> OcrBlockClassification:
    text = _clean_text(block.text)
    if not text:
        return OcrBlockClassification("metadata", "not_dimension_like")
    if _is_notice_text(text):
        return OcrBlockClassification("notice", "context_filtered_notice")
    if _is_general_tolerance_text(text, block, page_size):
        return OcrBlockClassification("general_tolerance", "context_filtered_general_tolerance")
    if _is_title_block_text(text, block, page_size):
        return OcrBlockClassification("title_block", "context_filtered_title_block")
    if _is_in_revision_table_region(block, blocks, page_size):
        return OcrBlockClassification("title_block", "context_filtered_title_block")
    if _is_near_cjk_translation_duplicate(block, text, blocks, page_size):
        return OcrBlockClassification("metadata", "context_filtered_cjk_duplicate")
    if _is_textual_angle_callout_without_explicit_tolerance(text):
        return OcrBlockClassification("metadata", "context_filtered_metadata")
    if _is_near_notice_heading(block, blocks, page_size) and _is_sentence_like(text):
        return OcrBlockClassification("notice", "context_filtered_notice")
    if not looks_like_dimension(text):
        return OcrBlockClassification("metadata", "not_dimension_like")
    return OcrBlockClassification("inspection", "dimension_candidate")


def classify_ocr_text(text: str) -> OcrBlockClassification:
    block = OcrBlock(text=text, bbox={"x": 0, "y": 0, "w": 1, "h": 1})
    return classify_ocr_block_with_reason(block, [block], (1, 1))


def _clean_text(text: str) -> str:
    normalized = normalize_text(text).upper()
    normalized = normalized.replace("+/-", "\u00b1")
    return re.sub(r"\s+", " ", normalized).strip()


def _is_notice_text(text: str) -> bool:
    if any(keyword in text for keyword in _NOTICE_KEYWORDS):
        return True
    if re.search(r"^\d+\.\s+(?:DO|UNLESS|REMOVE|BREAK|SURFACE|HEAT)\b", text):
        return True
    return False


def _is_general_tolerance_text(text: str, block: OcrBlock, page_size: tuple[int, int]) -> bool:
    if any(keyword in text for keyword in _GENERAL_TOLERANCE_KEYWORDS):
        return True
    if "=" in text and re.search(r"\d", text) and ("\u00b1" in text or "+-" in text or re.search(r"\bMM\b", text)):
        return True
    if _is_in_bottom_band(block, page_size) and re.search(r"[<>=]", text) and re.search(r"\d", text):
        return True
    return False


def _is_title_block_text(text: str, block: OcrBlock, page_size: tuple[int, int]) -> bool:
    if any(keyword in text for keyword in _TITLE_BLOCK_KEYWORDS):
        return True
    if _is_in_bottom_band(block, page_size) and not _looks_like_local_detail_dimension(text):
        if re.search(r"\b(?:SIZE|DRAWN|ENGR|ITEM|CUSTOMER|APPROVAL)\b", text):
            return True
    return False


def _is_in_revision_table_region(block: OcrBlock, blocks: list[OcrBlock], page_size: tuple[int, int]) -> bool:
    page_width, page_height = page_size
    center_x = block.bbox.x + block.bbox.w / 2
    center_y = block.bbox.y + block.bbox.h / 2
    if center_x < page_width * 0.55 or center_y > page_height * 0.18:
        return False

    for candidate in blocks:
        heading = _clean_text(candidate.text)
        heading_center_x = candidate.bbox.x + candidate.bbox.w / 2
        heading_center_y = candidate.bbox.y + candidate.bbox.h / 2
        if not _is_revision_heading_text(heading):
            continue
        if heading_center_x < page_width * 0.50 or heading_center_y > page_height * 0.16:
            continue

        margin = max(page_width * 0.04, 24)
        left = min(candidate.bbox.x - margin, page_width * 0.58)
        bottom = max(candidate.bbox.y + candidate.bbox.h + max(page_height * 0.08, 72), page_height * 0.12)
        if center_x >= left and center_y <= bottom:
            return True
    return False


def _is_revision_heading_text(text: str) -> bool:
    normalized = text.replace("0", "O").replace("1", "I")
    return (
        "REVISIONS" in normalized
        or normalized == "REV"
        or normalized.startswith("REV ")
        or ("REV" in normalized and "DESCRIPTION" in normalized and ("DATE" in normalized or "ECN" in normalized))
    )


def _is_near_cjk_translation_duplicate(
    block: OcrBlock,
    text: str,
    blocks: list[OcrBlock],
    page_size: tuple[int, int],
) -> bool:
    if not _has_cjk(text) or not _has_explicit_tolerance(text):
        return False

    current_numbers = set(_number_tokens(text))
    if not current_numbers:
        return False

    page_width, page_height = page_size
    center_x = block.bbox.x + block.bbox.w / 2
    center_y = block.bbox.y + block.bbox.h / 2
    for candidate in blocks:
        if candidate is block:
            continue
        candidate_text = _clean_text(candidate.text)
        if _has_cjk(candidate_text) or not _has_explicit_tolerance(candidate_text):
            continue
        if not current_numbers.intersection(_number_tokens(candidate_text)):
            continue

        candidate_center_x = candidate.bbox.x + candidate.bbox.w / 2
        candidate_center_y = candidate.bbox.y + candidate.bbox.h / 2
        close_vertically = abs(center_y - candidate_center_y) <= max(page_height * 0.025, 60)
        overlaps_horizontally = _horizontal_overlap(block, candidate) > 0
        close_horizontally = abs(center_x - candidate_center_x) <= max(page_width * 0.06, 160)
        if close_vertically and (overlaps_horizontally or close_horizontally):
            return True
    return False


def _is_textual_angle_callout_without_explicit_tolerance(text: str) -> bool:
    if _has_explicit_tolerance(text):
        return False
    if not re.search(r"\d+\s*(?:°|掳)", text):
        return False
    if not (_has_cjk(text) or re.search(r"[A-Z]{2,}", text)):
        return False
    return len(re.sub(r"\s+", "", text)) > 6


def _has_explicit_tolerance(text: str) -> bool:
    if any(marker in text for marker in ("±", "卤", "土", "+/-")):
        return True
    if re.search(r"[+-]\s*\d+(?:\.\d+)?\s*/\s*[+-]?\d", text):
        return True
    if re.search(r"\b(?:MAX|MIN|TYP|REF)\.?\b", text):
        return True
    return False


def _has_cjk(text: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]", text))


def _number_tokens(text: str) -> set[str]:
    return set(re.findall(r"\d+(?:\.\d+)?", text))


def _horizontal_overlap(first: OcrBlock, second: OcrBlock) -> int:
    left = max(first.bbox.x, second.bbox.x)
    right = min(first.bbox.x + first.bbox.w, second.bbox.x + second.bbox.w)
    return max(0, right - left)


def _is_near_notice_heading(block: OcrBlock, blocks: list[OcrBlock], page_size: tuple[int, int]) -> bool:
    page_width, page_height = page_size
    for candidate in blocks:
        heading = _clean_text(candidate.text)
        if heading not in {"NOTE", "NOTES", "NOTES:", "NOTICE", "NOTICE:", "REMARK", "REMARK:"}:
            continue
        same_column = abs(block.bbox.x - candidate.bbox.x) <= max(page_width * 0.08, 80)
        below_heading = candidate.bbox.y <= block.bbox.y <= candidate.bbox.y + max(page_height * 0.28, 180)
        if same_column and below_heading:
            return True
    return False


def _is_sentence_like(text: str) -> bool:
    word_count = len(re.findall(r"[A-Z]{2,}", text))
    return word_count >= 3


def _is_in_bottom_band(block: OcrBlock, page_size: tuple[int, int]) -> bool:
    _, page_height = page_size
    return block.bbox.y + block.bbox.h / 2 >= page_height * 0.82


def _looks_like_local_detail_dimension(text: str) -> bool:
    if "MAX" in text or "MIN" in text or "TYP" in text or "REF" in text:
        return True
    if "\u00b1" in text or "/" in text:
        return True
    if re.search(r"^(?:\u03a6|R|C)?\s*[+-]?\d", text):
        return True
    return False
