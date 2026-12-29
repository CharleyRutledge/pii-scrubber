"""Redact PII from standalone image files (screenshots, photos of IDs, scans).

Runs OCR over the image, scrubs the recognised text, and paints solid black
boxes over every word that belongs to a detected PII span. Requires the
`ocr` extra (pure pip, no system install; see `pii_scrubber.ocr`).
"""

from pathlib import Path

from .core import ScrubResult, scrub
from .signatures import find_signatures

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff", ".gif"}

_PAD = 2


def _words_to_text(words: list[dict]) -> tuple[str, list[tuple[int, int, int]]]:
    """Rebuild text from OCR words, one line per OCR line, with a
    (start, end, word_index) map so spans can be traced back to boxes."""
    parts: list[str] = []
    offsets: list[tuple[int, int, int]] = []
    cursor = 0
    prev_key = None
    for i, w in enumerate(words):
        key = (w["block_num"], w["line_num"])
        if prev_key is not None:
            sep = "\n" if key != prev_key else " "
            parts.append(sep)
            cursor += 1
        prev_key = key
        start = cursor
        parts.append(w["text"])
        cursor += len(w["text"])
        offsets.append((start, cursor, i))
    return "".join(parts), offsets


def ocr_scrub(image_bytes: bytes, use_ner: bool = True) -> tuple[ScrubResult, list[dict], list]:
    from .ocr import ocr_words_with_boxes

    words = ocr_words_with_boxes(image_bytes)
    text, offsets = _words_to_text(words)
    return scrub(text, use_ner=use_ner), words, offsets


def redact_image(
    path: str | Path, output_path: str | Path, use_ner: bool = True, stats: dict | None = None
) -> int:
    """Write a copy of the image at `path` with PII boxed out. Returns the
    number of PII entities found."""
    output_path = Path(output_path)
    data, found = redact_image_bytes(Path(path).read_bytes(), output_path.suffix, use_ner, stats)
    output_path.write_bytes(data)
    return found


def redact_image_bytes(
    data: bytes, suffix: str, use_ner: bool = True, stats: dict | None = None
) -> tuple[bytes, int]:
    """A copy of an image with PII boxed out, saved as the type `suffix`
    names, and the number of PII entities found. Every page of a TIFF is
    kept. Of an animation, only the first picture is."""
    from io import BytesIO

    from PIL import Image

    suffix = suffix.lower()
    try:
        img_cm = Image.open(BytesIO(data))
    except (OSError, ValueError) as exc:
        raise ValueError(
            "Couldn't read this image - the file may be empty, corrupt, or not a real image."
        ) from exc
    pages, found = [], 0
    with img_cm as img:
        for n in range(getattr(img, "n_frames", 1) if suffix in {".tif", ".tiff"} else 1):
            if n:
                img.seek(n)
            page, count = _redact_picture(img, suffix, use_ner, stats)
            pages.append(page)
            found += count
    opts = {
        ".png": {"optimize": True},
        ".jpg": {"quality": 95, "optimize": True, "subsampling": 0},
        ".jpeg": {"quality": 95, "optimize": True, "subsampling": 0},
        ".webp": {"quality": 95, "method": 4},
        ".tif": {"compression": "tiff_lzw"},
        ".tiff": {"compression": "tiff_lzw"},
    }.get(suffix, {})
    if len(pages) > 1:
        opts.update(save_all=True, append_images=pages[1:])
    buf = BytesIO()
    pages[0].save(buf, Image.registered_extensions()[suffix], **opts)
    return buf.getvalue(), found


def _redact_picture(img, suffix: str, use_ner: bool, stats: dict | None):
    from io import BytesIO

    from PIL import ImageDraw, ImageOps

    upright = ImageOps.exif_transpose(img)
    buf = BytesIO()
    upright.convert("RGB").save(buf, "PNG")
    result, words, offsets = ocr_scrub(buf.getvalue(), use_ner=use_ner)
    if upright.mode in {"LA", "PA"}:
        out = upright.convert("RGBA")
    elif suffix in {".jpg", ".jpeg"} or upright.mode in {"P", "1", "CMYK", "I", "I;16", "F"}:
        out = upright.convert("RGB")
    else:
        out = upright.copy()
    draw = ImageDraw.Draw(out)
    for entity in result.entities:
        if stats is not None:
            stats[entity.label] = stats.get(entity.label, 0) + 1
        hit = [words[i] for s, e, i in offsets if s < entity.end and e > entity.start]
        by_line: dict[tuple, list[dict]] = {}
        for w in hit:
            by_line.setdefault((w["block_num"], w["line_num"]), []).append(w)
        for line in by_line.values():
            x0 = min(w["left"] for w in line) - _PAD
            y0 = min(w["top"] for w in line) - _PAD
            x1 = max(w["left"] + w["width"] for w in line) + _PAD
            y1 = max(w["top"] + w["height"] for w in line) + _PAD
            draw.rectangle([x0, y0, x1, y1], fill=(0, 0, 0) if out.mode != "L" else 0)
    for box in find_signatures(upright, words):
        if stats is not None:
            stats["SIGNATURE"] = stats.get("SIGNATURE", 0) + 1
        draw.rectangle(box, fill=(0, 0, 0) if out.mode != "L" else 0)
    out.info = {k: v for k, v in out.info.items() if k in {"icc_profile", "dpi", "transparency"}}
    return out, len(result.entities)
