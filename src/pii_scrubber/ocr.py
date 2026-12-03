"""OCR support for detecting PII baked into images (scanned IDs, photos,
screenshots) rather than present as real text.

Backend: RapidOCR (pip-installable, ONNX models bundled in the wheel - no
system install, works offline). If it isn't installed but `pytesseract` and
a Tesseract binary are, that's used as a fallback. Install the default with:

    pip install "pii-scrubber[ocr]"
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
    "Image OCR needs the OCR extra. Install it with: pip install \"pii-scrubber[ocr]\""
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
    from PIL import Image

    with Image.open(BytesIO(image_bytes)) as img:
        return img.convert("RGB")


def _rapid_words(image_bytes: bytes) -> list[dict]:
    import numpy as np

    result = _rapidocr_engine()(np.array(_open_rgb(image_bytes)), return_word_box=True)
    words: list[dict] = []
    for line_num, line in enumerate(result.word_results or (), start=1):
        for text, _score, box in line:
            if not str(text).strip():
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
                    "block_num": 1,
                    "line_num": line_num,
                }
            )
    return words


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
