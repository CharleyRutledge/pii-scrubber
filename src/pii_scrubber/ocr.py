"""OCR support for detecting PII baked into images (scanned IDs, photos,
screenshots) rather than present as real text.

Backend: RapidOCR (pip-installable, ONNX models bundled in the wheel - no
system install). It is large, so it is not part of the base install. The
command line and the browser page download it the first time an image needs
reading (see `enable_download`); after that it works offline. From Python,
install it up front:

    pip install "pii-scrubber[ocr]"

If it isn't installed but `pytesseract` and a Tesseract binary are, that's
used instead.
"""

import importlib
import os
import shutil
import subprocess
import sys
import threading
from collections.abc import Callable
from functools import lru_cache
from io import BytesIO

_WINDOWS_FALLBACK_PATHS = [
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
]

REQUIREMENTS = ("rapidocr>=3.0", "onnxruntime>=1.17")


class OcrUnavailable(RuntimeError):
    """Images can't be read here, so nothing in them would be redacted."""


_download_lock = threading.Lock()
_download: dict = {"enabled": False, "notify": None, "running": False}


def enable_download(notify: Callable[[], None] | None = None) -> None:
    """Let this process download the image reader when an image first needs it.

    Off by default, so importing the library never changes the caller's
    environment. `notify` is called just before a download starts.
    """
    _download.update(enabled=True, notify=notify)


def downloading() -> bool:
    return _download["running"]


def _pip_install() -> None:
    pip = [sys.executable, "-m", "pip"]
    if subprocess.run([*pip, "--version"], capture_output=True).returncode != 0:
        subprocess.run([sys.executable, "-m", "ensurepip"], check=True, capture_output=True, timeout=300)
    subprocess.run(
        [*pip, "install", "--quiet", "--no-input", "--no-cache-dir", "--disable-pip-version-check", *REQUIREMENTS],
        check=True, capture_output=True, timeout=1800,
    )


def _download_engine() -> None:
    """Install the image reader once. Raises OcrUnavailable if that fails."""
    with _download_lock:
        if _rapidocr_engine() is not None:
            return
        _download["running"] = True
        try:
            if _download["notify"]:
                _download["notify"]()
            _pip_install()
        except (OSError, subprocess.SubprocessError) as exc:
            raise OcrUnavailable(
                "This file has images in it, and the part that reads images could not be downloaded. "
                "Nothing was redacted. Check your internet connection and try again."
            ) from exc
        finally:
            _download["running"] = False
        importlib.invalidate_caches()
        _rapidocr_engine.cache_clear()


@lru_cache(maxsize=1)
def _rapidocr_engine():
    try:
        import onnxruntime  # noqa: F401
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
    if not _download["enabled"]:
        raise OcrUnavailable(
            'Reading images needs an extra part. Install it with: pip install "pii-scrubber[ocr]"'
        )
    _download_engine()
    if _rapidocr_engine() is None:
        raise OcrUnavailable(
            "The part that reads images was downloaded but does not start on this computer. Nothing was redacted."
        )
    return "rapidocr"


def _open_rgb(image_bytes: bytes):
    from PIL import Image, UnidentifiedImageError

    try:
        with Image.open(BytesIO(image_bytes)) as img:
            return img.convert("RGB")
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError(
            "Couldn't read this image - the file may be empty, corrupt, or not a real image."
        ) from exc


_TILE = 1600
_OVERLAP = 200


def _rapid_tile_words(rgb) -> list[dict]:
    import numpy as np

    result = _rapidocr_engine()(np.array(rgb), return_word_box=True)
    words: list[dict] = []
    for line in result.word_results or ():
        if line and isinstance(line[0], str):
            continue
        for text, _score, box in line:
            if box is None or not str(text).strip():
                continue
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

    step = _TILE - _OVERLAP
    for top in range(0, max(height - _OVERLAP, 1), step):
        for left in range(0, max(width - _OVERLAP, 1), step):
            box = (left, top, min(left + _TILE, width), min(top + _TILE, height))
            tile = img.crop(box)
            lo, hi = tile.convert("L").getextrema()
            if hi - lo < 12:
                continue
            for w in _rapid_tile_words(tile):
                w["left"] += left
                w["top"] += top
                found.append(w)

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
