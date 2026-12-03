"""OCR support for detecting PII baked into images (scanned IDs, photos,
screenshots) rather than present as real text.

Backend: RapidOCR (pip-installable, ONNX models bundled in the wheel - no
system install, works offline). If it isn't installed but `pytesseract` and
a Tesseract binary are, that's used as a fallback. Install the default with:

    pip install pii-scrubber
"""

import os
import shutil
from functools import lru_cache
from io import BytesIO

# Common Windows install location when Tesseract isn't on PATH.
_WINDOWS_FALLBACK_PATHS = [
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
]

_INSTALL_HINT = (
    "OCR engine (rapidocr) is missing. Reinstall with: pip install --force-reinstall pii-scrubber"
)


@lru_cache(maxsize=1)
def _rapidocr_engine():
    try:
        from rapidocr import RapidOCR
    except ImportError:
        return None
    os.environ.setdefault("RAPIDOCR_LOG_LEVEL", "ERROR")
    try:
        return RapidOCR(params={"Global.log_level": "error"})
    except Exception:
        return RapidOCR()


@lru_cache(maxsize=1)
def _tesseract():
    try:
        import pytesseract
    except ImportError:
        return None
    if shutil.which("tesseract") is None:
        for candidate in _WINDOWS_FALLBACK_PATHS:
            if os.path.isfile(candidate):
                pytesseract.pytesseract.tesseract_cmd = candidate
                break
        else:
            return None
    return pytesseract


def _backend() -> str:
    if _rapidocr_engine() is not None:
        return "rapidocr"
    if _tesseract() is not None:
        return "tesseract"
    raise RuntimeError(_INSTALL_HINT)


def _open_rgb(image_bytes: bytes):
    from PIL import Image, UnidentifiedImageError

    try:
        with Image.open(BytesIO(image_bytes)) as img:
            return img.convert("RGB")
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError(
            "Couldn't read this image - the file may be empty, corrupt, or not a real image."
        ) from exc


# Large images are OCR'd in overlapping full-resolution tiles. Feeding one
# huge image to the engine makes it downscale internally, which silently
# drops small text (and PII along with it).
_TILE = 1600
_OVERLAP = 200


def _rapid_tile_words(rgb) -> list[dict]:
    import numpy as np

    result = _rapidocr_engine()(np.array(rgb), return_word_box=True)
    words: list[dict] = []
    for line in result.word_results or ():
        if line and isinstance(line[0], str):
            continue  # "nothing found" placeholder row: ("", 1.0, None)
        for text, _score, box in line:
            if box is None or not str(text).strip():
                continue  # engine returns a ("", 1.0, None) row when nothing is found
            xs = [p[0] for p in box]
            ys = [p[1] for p in box]
            words.append(
                {
                    "text": str(text),
                    "left": int(min(xs)),
                    "top": int(min(ys)),
                    "width": int(max(xs) - min(xs)),
                    "height": int(max(ys) - min(ys)),
                }
            )
    return words


def _overlap_ratio(a: dict, b: dict) -> float:
    x0, y0 = max(a["left"], b["left"]), max(a["top"], b["top"])
    x1 = min(a["left"] + a["width"], b["left"] + b["width"])
    y1 = min(a["top"] + a["height"], b["top"] + b["height"])
    inter = max(0, x1 - x0) * max(0, y1 - y0)
    smaller = min(a["width"] * a["height"], b["width"] * b["height"]) or 1
    return inter / smaller


def _group_into_lines(words: list[dict]) -> list[dict]:
    """Assign block_num/line_num by vertical overlap, left-to-right in a line."""
    words = sorted(words, key=lambda w: (w["top"] + w["height"] / 2, w["left"]))
    lines: list[list[dict]] = []
    for w in words:
        mid = w["top"] + w["height"] / 2
        for line in reversed(lines[-3:]):
            ref = line[0]
            if ref["top"] <= mid <= ref["top"] + ref["height"]:
                line.append(w)
                break
        else:
            lines.append([w])
    out = []
    for n, line in enumerate(sorted(lines, key=lambda l: min(w["top"] for w in l)), start=1):
        for w in sorted(line, key=lambda w: w["left"]):
            out.append({**w, "block_num": 1, "line_num": n})
    return out


def _rapid_words(image_bytes: bytes) -> list[dict]:
    img = _open_rgb(image_bytes)
    width, height = img.size
    if max(width, height) <= _TILE + _OVERLAP:
        return _group_into_lines(_rapid_tile_words(img))

    # Pass 1: the whole image shrunk to one tile. Catches large text whose
    # words are wider than a tile (tiles would split them).
    found: list[dict] = []
    scale = max(width, height) / _TILE
    small = img.resize((max(1, round(width / scale)), max(1, round(height / scale))))
    for w in _rapid_tile_words(small):
        found.append(
            {
                "text": w["text"],
                "left": int(w["left"] * scale),
                "top": int(w["top"] * scale),
                "width": int(w["width"] * scale),
                "height": int(w["height"] * scale),
            }
        )

    # Pass 2: full-resolution tiles. Catches small text the shrink would lose.
    step = _TILE - _OVERLAP
    for top in range(0, max(height - _OVERLAP, 1), step):
        for left in range(0, max(width - _OVERLAP, 1), step):
            box = (left, top, min(left + _TILE, width), min(top + _TILE, height))
            tile = img.crop(box)
            lo, hi = tile.convert("L").getextrema()
            if hi - lo < 12:
                continue  # blank tile: nothing to read, skip the slow OCR
            for w in _rapid_tile_words(tile):
                w["left"] += left
                w["top"] += top
                found.append(w)

    # Words inside the overlap strips are seen twice: keep one copy.
    found.sort(key=lambda w: -(w["width"] * w["height"]))
    kept: list[dict] = []
    for w in found:
        if not any(_overlap_ratio(w, k) > 0.5 for k in kept):
            kept.append(w)
    return _group_into_lines(kept)


def _tesseract_words(image_bytes: bytes) -> list[dict]:
    pytesseract = _tesseract()
    data = pytesseract.image_to_data(_open_rgb(image_bytes), output_type=pytesseract.Output.DICT)
    words = []
    for i, text in enumerate(data["text"]):
        if not text.strip():
            continue
        words.append(
            {
                "text": text,
                "left": data["left"][i],
                "top": data["top"][i],
                "width": data["width"][i],
                "height": data["height"][i],
                "block_num": data["block_num"][i],
                "line_num": data["line_num"][i],
            }
        )
    return words


def ocr_words_with_boxes(image_bytes: bytes) -> list[dict]:
    """Run OCR over raw image bytes and return each recognized word with its
    pixel bounding box and position in the document's line structure:
    [{"text", "left", "top", "width", "height", "block_num", "line_num"}, ...].

    Callers reconstructing text should start a new line whenever
    (block_num, line_num) changes rather than joining everything with
    spaces - otherwise line-anchored regexes (e.g. address detection) can't
    tell where one visual line ends and the next begins.
    """
    return _rapid_words(image_bytes) if _backend() == "rapidocr" else _tesseract_words(image_bytes)


def ocr_image_bytes(image_bytes: bytes) -> str:
    """Run OCR over raw image bytes and return any text found."""
    words = ocr_words_with_boxes(image_bytes)
    lines: dict[tuple, list[str]] = {}
    for w in words:
        lines.setdefault((w["block_num"], w["line_num"]), []).append(w["text"])
    return "\n".join(" ".join(ws) for ws in lines.values())
