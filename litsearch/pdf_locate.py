"""Locate literal strings in the native PDF text layer. Never infer cells or values."""
from __future__ import annotations

import math
import unicodedata

from .pdf_regions import overlapping_pairs, wide_glyph_gap

MAX_HITS = 2_000


def validate_requests(values) -> None:
    if (not isinstance(values, (list, tuple)) or not 1 <= len(values) <= 32
            or any(not isinstance(v, str) or not 1 <= len(v) <= 100 or any(
                c.isspace() or unicodedata.category(c) in {"Cf", "Cc", "Cs"} for c in v) for v in values)
            or len(set(values)) != len(values)):
        raise ValueError("--locate-text expects 1 to 32 distinct literal fragments, each 1 to 100 characters "
                         "without spaces or control characters")


def _box(chars, start, end, width, height):
    """Only map one horizontal run. No joining across rows, overprints or synthetic spaces."""
    glyphs = chars[start:end]
    boxes = []
    for glyph in glyphs:
        if not glyph or not glyph.get("upright"):
            return None
        matrix = glyph.get("matrix")
        if matrix is not None and (not isinstance(matrix, (tuple, list)) or len(matrix) != 6
                                   or not all(isinstance(v, (float, int)) and math.isfinite(v) for v in matrix)
                                   or matrix[0] <= 0 or matrix[1] != 0 or matrix[3] <= 0):
            return None
        box = tuple(glyph.get(k) for k in ("x0", "top", "x1", "bottom"))
        if not all(isinstance(v, (float, int)) and math.isfinite(v) for v in box):
            return None
        x, y, right, bottom = box
        if not (0 <= x < right <= width and 0 <= y < bottom <= height):
            return None
        if boxes and (x <= boxes[-1][0] or right <= boxes[-1][2]):
            return None
        boxes.append(box)
    if max(b[1] for b in boxes) >= min(b[3] for b in boxes):
        return None
    # A one-character match can itself be one of two overprinted glyphs.
    neighbors = [chars[i] for i in (start - 1, end) if 0 <= i < len(chars) and chars[i]]
    if overlapping_pairs(glyphs + neighbors) or wide_glyph_gap(glyphs):
        return None
    return [boxes[0][0], min(b[1] for b in boxes), boxes[-1][2], max(b[3] for b in boxes)]


def _characters(page):
    # Keep the original form of ligatures. A single glyph with several code points
    # has no reliable sub-glyph bounds. Preserve its offsets but decline to mark it.
    mapping = page.get_textmap(expand_ligatures=False)
    parts = mapping.tuples
    text = mapping.as_string
    if "".join(s for s, _ in parts) != text:
        return "", []
    chars = []
    for s, g in parts:
        if len(s) == 1 and g and g.get("text") == s:
            chars.append(g)
        else:
            chars.extend([None] * len(s))
    return text, chars


def _context(text, start, end):
    # Never present the end of an adjacent number as a standalone reading.
    # Preserve the exact substring. Ellipses are for the reader, outside the data.
    width = 36
    before = text[max(0, start - width - 1):start].rsplit("\n", 1)[-1]
    after = text[end:end + width + 1].split("\n", 1)[0]
    left, right = len(before) > width, len(after) > width
    if left:
        tail = before.partition(" ")[2]
        before = tail if tail.strip() else before[-width:]
    if right:
        head = after.rpartition(" ")[0]
        after = head if head.strip() else after[:width]
    return {"before": before, "after": after, "before_clipped": left, "after_clipped": right,
            "fragment": bool(before[-1:].strip() or after[:1].strip())}


class TextLocator:
    """Share a request and limit across pages, never retain page objects."""

    def __init__(self, terms):
        self.terms = terms
        self.remaining = MAX_HITS

    def scan(self, page, native) -> dict:
        result = {"status": "unavailable", "coordinates": "pdf_points_top_left", "hits": [], "unplaced": {}}
        if page is None or not native:
            return result
        if page.rotation or page.bbox != (0, 0, page.width, page.height) or page.cropbox != page.bbox:
            result["status"] = "unsupported_geometry"
            return result
        if not native["text"].strip():
            result["status"] = "no_native_text"
            return result
        text, chars = _characters(page)
        if not text:
            result["status"] = "unmapped_text"
            return result
        result["status"] = "searched"
        held = result["unplaced"]
        for term in self.terms:
            pos = 0
            while (start := text.find(term, pos)) >= 0:
                if self.remaining == 0:
                    raise ValueError(f"--locate-text exceeds {MAX_HITS} occurrences. Select fewer pages or longer text.")
                self.remaining -= 1
                pos = start + 1  # retain overlapping occurrences
                end = start + len(term)
                box = _box(chars, start, end, page.width, page.height)
                if not box:
                    held[term] = held.get(term, 0) + 1
                    continue
                result["hits"].append({"text": term, "bbox": box, **_context(text, start, end)})
        return result


def location_summary(report: dict) -> dict:
    queries = {term: {"text": term, "matches": 0, "fragments": 0, "unplaced": 0}
               for term in report["options"]["locate_text"]}
    skipped = []
    for page in report["pages"]:
        value = page["text_locations"]
        if value["status"] != "searched":
            skipped.append({"page": page["page"], "reason": value["status"]})
        for hit in value["hits"]:
            entry = queries[hit["text"]]
            entry["matches"] += 1
            entry["fragments"] += int(hit["fragment"])
        for term, count in value["unplaced"].items():
            queries[term]["unplaced"] += count
    return {"queries": list(queries.values()), "unsearched": skipped}
