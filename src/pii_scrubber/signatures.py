"""Find handwritten signatures next to a "Signature" or "Signed" label.

OCR can't read most signatures, so text rules never see them. Instead, look
for ink beside, above or below the label that is not printed text or a
ruled line, and is taller than the print around it.
"""

import re

_LABEL = re.compile(
    r"^\W*(?:signatures?|signatory|signed|unterschrift|assinatura|handtekening|podpis|underskrift|firma)\W*$",
    re.IGNORECASE,
)
_SIGNED = re.compile(r"^\W*signed\W*$", re.IGNORECASE)

_REACH = 6
_WIDTH = 26
_DARKER = 45

Box = tuple[int, int, int, int]


def _labels(words: list[dict]) -> list[dict]:
    """Label words. "Signed" only counts at the start of a line, not in prose."""
    first: dict[tuple, dict] = {}
    for w in words:
        key = (w["block_num"], w["line_num"])
        if key not in first or w["left"] < first[key]["left"]:
            first[key] = w
    return [
        w for w in words
        if _LABEL.match(w["text"])
        and (not _SIGNED.match(w["text"]) or first[(w["block_num"], w["line_num"])] is w)
    ]


def has_label(words: list[dict]) -> bool:
    return bool(_labels(words))


def _without_rules(ink, length: int):
    """Drop straight lines (signature lines, table borders) at least `length` long."""
    import numpy as np

    out = ink.copy()
    for source, target in ((ink, out), (ink.T, out.T)):
        near = source.copy()
        near[:, 1:] |= source[:, :-1]
        near[:, :-1] |= source[:, 1:]
        padded = np.pad(near.astype(np.int8), ((0, 0), (1, 1)))
        steps = np.diff(padded, axis=1)
        for row, start, end in zip(np.nonzero(steps == 1)[0], np.nonzero(steps == 1)[1], np.nonzero(steps == -1)[1]):
            if end - start >= length:
                target[max(0, row - 1):row + 2, start:end] = False
    return out


def _runs(flags, gap: int) -> list[tuple[int, int]]:
    """Stretches of True, joined across gaps of up to `gap`."""
    import numpy as np

    at = np.nonzero(flags)[0]
    if len(at) == 0:
        return []
    return [(int(g[0]), int(g[-1]) + 1) for g in np.split(at, np.nonzero(np.diff(at) > gap)[0] + 1)]


def _tall_ink(ink, window: Box, height: int) -> list[Box]:
    """Boxes around the ink in `window` that is taller than print."""
    x0, y0, x1, y1 = window
    part = ink[y0:y1, x0:x1]
    if part.size == 0:
        return []
    boxes = []
    for top, bottom in _runs(part.any(axis=1), height // 3):
        for left, right in _runs(part[top:bottom].any(axis=0), 2 * height):
            block = part[top:bottom, left:right]
            rows = _runs(block.any(axis=1), height)
            tall = rows[-1][1] - rows[0][0] >= 1.1 * height
            if tall and right - left >= 1.1 * height and block.sum() >= height * 2:
                boxes.append((x0 + left, y0 + top + rows[0][0], x0 + right, y0 + top + rows[-1][1]))
    return boxes


def _merged(boxes: list[Box]) -> list[Box]:
    """Join boxes that overlap, so each signature is counted once."""
    out: list[Box] = []
    for box in boxes:
        for other in [o for o in out if o[0] < box[2] and box[0] < o[2] and o[1] < box[3] and box[1] < o[3]]:
            out.remove(other)
            box = (min(box[0], other[0]), min(box[1], other[1]), max(box[2], other[2]), max(box[3], other[3]))
        out.append(box)
    return out


def find_signatures(image, words: list[dict]) -> list[Box]:
    """Pixel boxes (left, top, right, bottom) of signatures in a PIL image.

    `words` are the words on it, in the form `ocr_words_with_boxes` returns.
    """
    labels = _labels(words)
    if not labels:
        return []
    import numpy as np

    gray = np.asarray(image.convert("L")).astype(np.int16)
    page_height, page_width = gray.shape
    found = []
    for label in labels:
        h = max(label["height"], 6)
        row = [w for w in words if abs(w["top"] - label["top"]) < h * 0.6 and w["left"] >= label["left"]]
        x0 = max(0, label["left"] - 2 * h)
        x1 = min(page_width, label["left"] + _WIDTH * h)
        y0 = max(0, label["top"] - _REACH * h)
        y1 = min(page_height, label["top"] + h + _REACH * h)
        area = gray[y0:y1, x0:x1]
        ink = _without_rules(area < np.median(area) - _DARKER, 5 * h)
        edge = 2 + h // 6
        for w in words:
            if w["height"] <= 1.6 * h:
                ink[
                    max(0, w["top"] - edge - y0):max(0, w["top"] + w["height"] + edge - y0),
                    max(0, w["left"] - edge - x0):max(0, w["left"] + w["width"] + edge - x0),
                ] = False
        top, bottom, width = label["top"] - y0, label["top"] + h - y0, x1 - x0
        after = max(w["left"] + w["width"] for w in row) - x0
        boxes = _tall_ink(ink, (0, 0, width, top), h)
        boxes += _tall_ink(ink, (min(after, width), max(0, top - 2 * h), width, min(bottom + h, y1 - y0)), h)
        if not boxes:
            boxes = _tall_ink(ink, (0, bottom, width, y1 - y0), h)
        pad = h // 4
        found += [
            (max(0, x0 + b[0] - pad), max(0, y0 + b[1] - pad),
             min(page_width, x0 + b[2] + pad), min(page_height, y0 + b[3] + pad))
            for b in boxes
        ]
    return _merged(found)
