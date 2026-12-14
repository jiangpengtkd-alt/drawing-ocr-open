from __future__ import annotations

import re
from dataclasses import dataclass

from inspector.models import BBox
from inspector.ocr_engine import OcrBlock
from inspector.text_normalizer import normalize_text


_NUMBER = r"[+-]?\d+(?:\.\d+)?"
_MAIN_DIMENSION_RE = re.compile(rf"^(?:φ|R|C)?\s*{_NUMBER}$", re.IGNORECASE)
_DEVIATION_RE = re.compile(r"^(?:0(?:\.0+)?|[+-]\d+(?:\.\d+)?)$")


@dataclass(frozen=True)
class _IndexedBlock:
    index: int
    block: OcrBlock

    @property
    def text(self) -> str:
        return self.block.text

    @property
    def bbox(self) -> BBox:
        return self.block.bbox

    @property
    def center_y(self) -> float:
        return self.bbox.y + self.bbox.h / 2


def merge_ocr_blocks(blocks: list[OcrBlock]) -> list[OcrBlock]:
    indexed = [_IndexedBlock(index=index, block=block) for index, block in enumerate(blocks)]
    used: set[int] = set()
    merged: list[OcrBlock] = []

    for main in sorted(indexed, key=lambda item: (item.bbox.y, item.bbox.x, item.index)):
        if main.index in used or not _is_dimension_stem(main.text):
            continue
        stacked = _find_stacked_deviation(main, indexed, used)
        if stacked is None:
            continue
        upper, lower = stacked
        merged.append(_merge_group([main, upper, lower], text=f"{main.text.strip()} {upper.text.strip()}/{lower.text.strip()}"))
        used.update({main.index, upper.index, lower.index})

    for line in _line_groups([item for item in indexed if item.index not in used]):
        cursor = 0
        while cursor < len(line):
            group = [line[cursor]]
            while cursor + 1 < len(line) and _can_join(group, line[cursor + 1]):
                group.append(line[cursor + 1])
                cursor += 1

            if len(group) > 1 and _is_mergeable_group(group):
                merged.append(_merge_group(group))
                used.update(item.index for item in group)
            else:
                for item in group:
                    if item.index not in used:
                        merged.append(_merge_group([item]))
                        used.add(item.index)
            cursor += 1

    return sorted(merged, key=lambda item: (item.bbox.y, item.bbox.x, item.source_block_ids[0]))


def _find_stacked_deviation(
    main: _IndexedBlock,
    blocks: list[_IndexedBlock],
    used: set[int],
) -> tuple[_IndexedBlock, _IndexedBlock] | None:
    right_edge = main.bbox.x + main.bbox.w
    candidates = [
        item
        for item in blocks
        if item.index not in used
        and item.index != main.index
        and _is_deviation(item.text)
        and 0 <= item.bbox.x - right_edge <= max(80, main.bbox.h * 4)
        and abs(item.center_y - main.center_y) <= max(70, main.bbox.h * 2.5)
    ]
    uppers = [item for item in candidates if _is_upper_deviation(item.text)]
    lowers = [item for item in candidates if normalize_text(item.text).strip().startswith("-")]
    if not uppers or not lowers:
        return None

    upper = min(uppers, key=lambda item: (abs(item.bbox.x - right_edge), abs(item.center_y - main.center_y), item.index))
    lower = min(lowers, key=lambda item: (abs(item.bbox.x - right_edge), abs(item.center_y - main.center_y), item.index))
    if upper.index == lower.index or upper.bbox.y >= lower.bbox.y:
        return None
    return upper, lower


def _line_groups(blocks: list[_IndexedBlock]) -> list[list[_IndexedBlock]]:
    lines: list[list[_IndexedBlock]] = []
    for item in sorted(blocks, key=lambda block: (block.center_y, block.bbox.x, block.index)):
        for line in lines:
            reference = line[0]
            if abs(item.center_y - reference.center_y) <= max(14, reference.bbox.h * 0.8):
                line.append(item)
                break
        else:
            lines.append([item])
    for line in lines:
        line.sort(key=lambda item: (item.bbox.x, item.index))
    return lines


def _can_join(group: list[_IndexedBlock], next_item: _IndexedBlock) -> bool:
    current = group[-1]
    gap = next_item.bbox.x - (current.bbox.x + current.bbox.w)
    if gap < -4 or gap > 42:
        return False
    combined = _join_text([*group, next_item])
    return _contains_dimension_signal(combined) or _is_dimension_prefix(current.text) or _is_joinable_suffix(next_item.text)


def _is_mergeable_group(group: list[_IndexedBlock]) -> bool:
    return _contains_dimension_signal(_join_text(group))


def _merge_group(group: list[_IndexedBlock], text: str | None = None) -> OcrBlock:
    if len(group) == 1:
        item = group[0]
        return item.block.model_copy(update={"source_block_ids": [item.index]})

    bbox = _union_bbox([item.bbox for item in group])
    confidence = min(item.block.confidence for item in group)
    merged_text = text if text is not None else _join_text(group)
    first = sorted(group, key=lambda item: item.index)[0].block
    return OcrBlock(
        text=normalize_text(merged_text),
        bbox=bbox,
        confidence=round(confidence, 4),
        polygon=_bbox_polygon(bbox),
        rotation=first.rotation,
        source_block_ids=[item.index for item in sorted(group, key=lambda item: item.index)],
    )


def _join_text(group: list[_IndexedBlock]) -> str:
    value = ""
    for item in group:
        text = item.text
        if not value:
            value = text
        elif _is_compact_join(value, text):
            value += text
        else:
            value += f" {text}"
    return normalize_text(value)


def _union_bbox(boxes: list[BBox]) -> BBox:
    min_x = min(box.x for box in boxes)
    min_y = min(box.y for box in boxes)
    max_x = max(box.x + box.w for box in boxes)
    max_y = max(box.y + box.h for box in boxes)
    return BBox(x=min_x, y=min_y, w=max_x - min_x, h=max_y - min_y)


def _bbox_polygon(bbox: BBox) -> list[list[int]]:
    return [
        [bbox.x, bbox.y],
        [bbox.x + bbox.w, bbox.y],
        [bbox.x + bbox.w, bbox.y + bbox.h],
        [bbox.x, bbox.y + bbox.h],
    ]


def _is_dimension_stem(text: str) -> bool:
    normalized = normalize_text(text).strip()
    upper = normalized.upper()
    if _is_deviation(normalized):
        return False
    if upper.startswith("ACROSS FLATS") and any(char.isdigit() for char in normalized):
        return True
    if not _MAIN_DIMENSION_RE.match(normalized):
        return False
    if re.fullmatch(r"\d{5,}", normalized):
        return False
    return True


def _is_dimension_prefix(text: str) -> bool:
    normalized = normalize_text(text).strip()
    upper = normalized.upper()
    return bool(normalized == "φ" or upper in {"R", "C"} or normalized.endswith("-") or upper.endswith("X"))


def _is_joinable_suffix(text: str) -> bool:
    normalized = normalize_text(text).strip()
    return bool(_is_deviation(normalized) or re.match(r"^(?:φ|R|C)?\s*\d", normalized, re.IGNORECASE))


def _is_deviation(text: str) -> bool:
    return bool(_DEVIATION_RE.match(normalize_text(text).strip()))


def _is_upper_deviation(text: str) -> bool:
    normalized = normalize_text(text).strip()
    return normalized == "0" or normalized.startswith("+")


def _contains_dimension_signal(text: str) -> bool:
    normalized = normalize_text(text)
    upper = normalized.upper()
    if "φ" in normalized or "±" in normalized:
        return any(char.isdigit() for char in normalized)
    if upper.startswith(("R", "C")) and any(char.isdigit() for char in normalized):
        return True
    if re.search(r"\b\d+\s*-\s*[RC]\s*\d", upper):
        return True
    if upper.startswith("ACROSS FLATS") and any(char.isdigit() for char in normalized):
        return True
    if "MAX." in upper or "MIN." in upper or "TYP." in upper or "REF." in upper:
        return any(char.isdigit() for char in normalized)
    return False


def _is_compact_join(value: str, next_text: str) -> bool:
    normalized = normalize_text(value).strip()
    upper = normalized.upper()
    return bool(
        normalized.endswith("φ")
        or upper.endswith(("R", "C"))
        or normalized.endswith("-")
        or next_text.startswith((".", "°"))
    )
