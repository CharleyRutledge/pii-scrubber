"""Format-preserving redaction: write a redacted copy of a document in its
original file format, instead of flattened plain text.

.txt/.md  -> redacted text written back out
.docx     -> text replaced in place in every part of the file, structure kept
.csv      -> redacted per-cell, rows/columns kept
.json     -> string values redacted in place, structure/keys kept
.pdf      -> original layout/images kept; black boxes burned over PII text
.html/.htm -> tags kept, text and attributes redacted, scripts and comments removed

Details that aren't on the page, such as the author, are removed too.
"""

import csv
import json
import re
import unicodedata
import warnings
from pathlib import Path

from .core import scrub
from .html_tools import redact_html
from .image_redact import IMAGE_SUFFIXES, redact_image, redact_image_bytes
from .open_file import open_with_default_app
from .scrubber import Scrubber


def redact_file(
    path: str | Path,
    output_path: str | Path | None = None,
    use_ner: bool = True,
    ner_model: str = "en_core_web_sm",
    ner_labels: set[str] | None = None,
    ocr: bool = True,
    open_after: bool = False,
    stats: dict | None = None,
) -> Path:
    """Write a redacted copy of `path` in the same file format and return its path.

    If `output_path` is omitted, writes next to the original as
    "<stem>_redacted<suffix>".

    `ocr` (on by default) OCRs images inside PDF, Word and HTML files (scanned pages,
    photographed IDs, screenshots) and boxes out just the PII found in them.
    Needs the `ocr` extra, and raises OcrUnavailable without it; pass
    ocr=False to skip images.

    `stats`, if given, is filled in with {label: count} of everything redacted.

    `open_after` launches the redacted file in whatever app the OS has
    associated with it once writing finishes, so you can immediately
    eyeball the result. Off by default - opt in explicitly, since silently
    launching an app is surprising behavior for anything running
    unattended (scripts, CI, batch jobs).
    """
    path = Path(path)
    suffix = path.suffix.lower()
    if output_path is None:
        output_path = path.with_name(f"{path.stem}_redacted{path.suffix}")
    output_path = Path(output_path)

    if output_path.exists() and output_path.samefile(path):
        raise ValueError("The redacted copy can't replace the original. Choose another output file.")

    scrubber = Scrubber(stats, use_ner=use_ner, ner_model=ner_model, ner_labels=ner_labels)

    def _clean_image(data: bytes, image_suffix: str) -> bytes:
        return _redact_embedded_image(data, image_suffix, use_ner, stats)

    clean_image = _clean_image if ocr else None

    if suffix in {".txt", ".md"}:
        _redact_plain_text(path, output_path, scrubber.text)
    elif suffix in {".html", ".htm"}:
        output_path.write_text(
            redact_html(path.read_text(encoding="utf-8"), scrubber, clean_image), encoding="utf-8"
        )
    elif suffix == ".docx":
        _redact_docx(path, output_path, scrubber, clean_image)
    elif suffix == ".csv":
        _redact_csv(path, output_path, scrubber)
    elif suffix == ".json":
        _redact_json(path, output_path, scrubber)
    elif suffix == ".pdf":
        _redact_pdf(path, output_path, use_ner, ner_model, ner_labels, ocr, stats)
    elif suffix in IMAGE_SUFFIXES:
        redact_image(path, output_path, use_ner=use_ner, stats=stats)
    else:
        raise ValueError(f"Unsupported file type: {suffix}")

    if open_after:
        open_with_default_app(output_path)

    return output_path


def _count(stats: dict | None, entities) -> None:
    if stats is not None:
        for e in entities:
            stats[e.label] = stats.get(e.label, 0) + 1


def _redact_plain_text(path: Path, output_path: Path, scrub_fn) -> None:
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(
            "This doesn't look like a UTF-8 text file (it may be binary or use another encoding)."
        ) from exc
    output_path.write_text(scrub_fn(text), encoding="utf-8")


def _redact_embedded_image(data: bytes, suffix: str, use_ner: bool, stats: dict | None) -> bytes:
    """A clean copy of a picture stored in another file. One that can't be
    read can't be checked either, so it is left out."""
    if suffix not in IMAGE_SUFFIXES:
        warnings.warn(f"A {suffix or 'picture'} image could not be checked and was left out.", stacklevel=2)
        return b""
    try:
        return redact_image_bytes(data, suffix, use_ner=use_ner, stats=stats)[0]
    except ValueError:
        warnings.warn("An image could not be read and was left out.", stacklevel=2)
        return b""


def _redact_docx(path: Path, output_path: Path, scrubber, clean_image) -> None:
    try:
        from .docx_redact import redact_docx
    except ImportError as exc:
        raise RuntimeError(
            "DOCX support requires python-docx. Install with: pip install pii-scrubber[docx]"
        ) from exc
    redact_docx(path, output_path, scrubber, clean_image or (lambda data, suffix: data))


def _redact_csv(path: Path, output_path: Path, scrubber) -> None:
    with path.open(newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))

    scrubber.prepare(cell for row in rows for cell in row)
    headings = rows[0] if rows else []
    redacted_rows = [
        [
            scrubber.value(headings[i], cell) if n and i < len(headings) else scrubber.text(cell)
            for i, cell in enumerate(row)
        ]
        for n, row in enumerate(rows)
    ]

    with output_path.open("w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(redacted_rows)


def _redact_json(path: Path, output_path: Path, scrubber) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))

    def strings(value):
        if isinstance(value, dict):
            for v in value.values():
                yield from strings(v)
        elif isinstance(value, list):
            for v in value:
                yield from strings(v)
        elif isinstance(value, str):
            yield value

    def clean_key(key: str, used: dict) -> str:
        new = base = scrubber.rules(key)
        n = 1
        while new in used:
            n += 1
            new = f"{base} {n}"
        return new

    def walk(value, label=""):
        if isinstance(value, dict):
            out: dict = {}
            for k, v in value.items():
                out[clean_key(k, out)] = walk(v, k)
            return out
        if isinstance(value, list):
            return [walk(v, label) for v in value]
        if isinstance(value, str):
            return scrubber.value(label, value)
        if isinstance(value, int) and not isinstance(value, bool) and abs(value) > 99_999:
            done = scrubber.value(label, str(value))
            return value if done == str(value) else done
        return value

    scrubber.prepare(strings(data))
    output_path.write_text(json.dumps(walk(data), indent=2), encoding="utf-8")


def _redact_pdf(
    path: Path,
    output_path: Path,
    use_ner: bool,
    ner_model: str,
    ner_labels: set[str] | None,
    ocr: bool,
    stats: dict | None = None,
) -> None:
    try:
        import pymupdf as fitz
    except ImportError as exc:
        raise RuntimeError(
            "PDF support requires PyMuPDF. Install with: pip install pii-scrubber[pdf]"
        ) from exc

    from .pdf_hidden import remove_hidden, reveal

    def _scrub(text: str):
        return scrub(text, use_ner=use_ner, ner_model=ner_model, ner_labels=ner_labels)

    image_words: dict[int, list[dict]] = {}
    with fitz.open(str(path)) as doc:
        if doc.needs_pass:
            raise ValueError("This PDF has a password. Save a copy without one, then try again.")
        reveal(doc)
        crops = [_show_whole_page(doc, page) for page in doc]
        texts = [page.get_text() for page in doc]
        results = [_scrub(text) if text.strip() else None for text in texts]
        names = _full_names(results)
        for page_number, page in enumerate(doc):
            page_text = texts[page_number]
            has_broken_glyphs = "\ufffd" in page_text

            if page_text.strip():
                result = results[page_number]
                _count(stats, result.entities)
                pii_strings = {e.text for e in result.entities if e.text.strip()} | _names_on_page(names, page_text)
                words = page.get_text("words")
                textpage = page.get_textpage(flags=fitz.TEXTFLAGS_SEARCH)

                for pii_text in pii_strings:
                    for rect in _find_all_lines(page, words, pii_text, textpage):
                        page.add_redact_annot(rect, fill=(0, 0, 0))
                _redact_page_signatures(page, words, fitz, stats)

            if has_broken_glyphs and not ocr:
                warnings.warn(
                    f"Page {page_number + 1} has text the PDF's font can't decode "
                    "properly (shows up as \ufffd) - PII inside it may not be fully "
                    "redacted. Pass ocr=True (requires the `ocr` extra) "
                    "to redact via OCR instead.",
                    stacklevel=2,
                )

            drawn = not page_text.strip() and not page.get_image_info() and bool(page.get_bboxlog())
            if ocr and (has_broken_glyphs or drawn or _needs_page_reading(page)):
                _redact_page_via_ocr(page, fitz, use_ner, ner_model, ner_labels, stats)
            elif ocr:
                _redact_page_images(doc, page, fitz, use_ner, ner_model, ner_labels, image_words, stats)

            page.apply_redactions(graphics=2 if drawn else 1)

        for page, crop in zip(doc, crops):
            if crop is not None:
                doc.xref_set_key(page.xref, "CropBox", crop)
        remove_hidden(doc, lambda title: _scrub(title).text)
        _save_without_originals(doc, output_path)


def _show_whole_page(doc, page) -> str | None:
    """Include what lies outside the visible part of a cropped page, since it
    is still in the file. Returns the crop, to put back afterwards."""
    if page.cropbox == page.mediabox:
        return None
    kind, crop = doc.xref_get_key(page.xref, "CropBox")
    page.set_cropbox(page.mediabox)
    return crop if kind == "array" else "null"


def _names_on_page(names: set[str], page_text: str) -> set[str]:
    """Leave out names from other pages that can't be on this one. Searching
    for every name on every page takes minutes in a long document."""
    plain = re.sub(r"-\s*\n\s*", "", unicodedata.normalize("NFKC", page_text)).casefold()
    return {n for n in names if all(w in plain for w in unicodedata.normalize("NFKC", n).casefold().split())}


def _needs_page_reading(page) -> bool:
    """Whether the images can only be read on the page as a whole: turned
    sideways, stored inside the page's own code, or cut into strips."""
    boxes = []
    for info in page.get_image_info(xrefs=True):
        x0, y0, x1, y1 = info["bbox"]
        if x1 - x0 < 10 or y1 - y0 < 1:
            continue
        a, b, c, d = info["transform"][:4]
        if not info["xref"] or page.rotation or a <= 0 or d <= 0 or abs(b) + abs(c) > 0.05 * (abs(a) + abs(d)):
            return True
        boxes.append((x0, y0, x1, y1))
    boxes.sort(key=lambda box: (round(box[0]), box[1]))
    beside = sorted(boxes, key=lambda box: (round(box[1]), box[0]))
    return any(
        abs(p[0] - q[0]) < 1 and abs(p[2] - q[2]) < 1 and abs(p[3] - q[1]) < 1 for p, q in zip(boxes, boxes[1:])
    ) or any(
        abs(p[1] - q[1]) < 1 and abs(p[3] - q[3]) < 1 and abs(p[2] - q[0]) < 1 for p, q in zip(beside, beside[1:])
    )


def _full_names(results) -> set[str]:
    """Names of two or more words found anywhere in the document. They are
    removed from every page, since the same name can be recognised in one
    place and missed in another.
    """
    return {
        line.strip()
        for result in results if result
        for entity in result.entities if entity.label == "PERSON"
        for line in entity.text.splitlines() if len(line.split()) >= 2
    }


def _find_on_page(page, words, text: str, textpage=None) -> list:
    """Where `text` is on the page, leaving out hits inside a longer word.

    PDF search ignores case and word boundaries, so "US" would also hit
    "usage". A hit is only dropped when the word around it is certain.
    """
    rects = page.search_for(text, textpage=textpage)
    if not re.fullmatch(r"\w+", text):
        return rects
    whole = re.compile(rf"(?<!\w){re.escape(text)}(?!\w)", 0 if len(text) <= 3 else re.IGNORECASE)

    def inside_longer_word(rect) -> bool:
        x, y = (rect.x0 + rect.x1) / 2, (rect.y0 + rect.y1) / 2
        around = [w[4] for w in words if w[0] <= x <= w[2] and w[1] <= y <= w[3]]
        return bool(around) and all(text.lower() in w.lower() and not whole.search(w) for w in around)

    return [rect for rect in rects if not inside_longer_word(rect)]


def _find_all_lines(page, words, text: str, textpage=None) -> list:
    """Where every line of `text` is. PDF search can match only part of a
    multi-line entity, so any line it left visible is looked for on its own,
    and word by word if that fails too. Lines of two or more words, such as
    a full name, are always looked for on the whole page.
    """
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    rects = _find_on_page(page, words, text, textpage)
    if len(lines) == 1 and rects:
        return rects
    hidden = {
        w[4] for w in words
        if any(r.x0 <= (w[0] + w[2]) / 2 <= r.x1 and r.y0 <= (w[1] + w[3]) / 2 <= r.y1 for r in rects)
    }
    for line in lines:
        if len(line.split()) < 2 and line in hidden:
            continue
        rects += _find_on_page(page, words, line, textpage) or [
            r for word in line.split() for r in _find_on_page(page, words, word, textpage)
        ]
    return rects


def _redact_page_signatures(page, words, fitz, stats=None) -> None:
    """Signatures drawn or pasted next to a label in the page's own text."""
    from .signatures import find_signatures, has_label

    as_words = [
        {"text": w[4], "left": w[0], "top": w[1], "width": w[2] - w[0], "height": w[3] - w[1],
         "block_num": w[5], "line_num": w[6]}
        for w in words
    ]
    if not has_label(as_words):
        return
    from PIL import Image

    turned = page.rotation
    page.set_rotation(0)
    zoom = 2
    pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
    page.set_rotation(turned)
    image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    scaled = [
        {**w, **{k: int(w[k] * zoom) for k in ("left", "top", "width", "height")}} for w in as_words
    ]
    for box in find_signatures(image, scaled):
        _count_signature(stats)
        page.add_redact_annot(fitz.Rect(*(v / zoom for v in box)), fill=(0, 0, 0))


def _count_signature(stats: dict | None) -> None:
    if stats is not None:
        stats["SIGNATURE"] = stats.get("SIGNATURE", 0) + 1


def _save_without_originals(doc, output_path: Path) -> None:
    """Redacting replaces images and text but leaves the originals in the
    file as unused objects, where they can be extracted. garbage=3 drops them.
    """
    doc.save(str(output_path), garbage=3, deflate=True)


def _redact_page_via_ocr(page, fitz, use_ner, ner_model, ner_labels, stats=None) -> None:
    """Read the page as it looks and redact what is found there. Used when
    the font can't be decoded, or the images can't be read on their own.
    """
    from PIL import Image

    from .ocr import ocr_words_with_boxes
    from .signatures import find_signatures, has_label

    zoom = 3
    pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
    img_bytes = pix.tobytes("png")

    words = ocr_words_with_boxes(img_bytes)
    if not words:
        return

    def hide(x0, y0, x1, y1) -> None:
        box = fitz.Rect(x0 / zoom, y0 / zoom, x1 / zoom, y1 / zoom) * page.derotation_matrix
        page.add_redact_annot(box, fill=(0, 0, 0))

    if has_label(words):
        image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        for box in find_signatures(image, words):
            _count_signature(stats)
            hide(*box)

    parts = []
    offsets = []
    cursor = 0
    prev_line_key = None
    for i, w in enumerate(words):
        line_key = (w["block_num"], w["line_num"])
        if prev_line_key is not None and line_key != prev_line_key:
            parts.append("\n")
            cursor += 1
        elif prev_line_key is not None:
            parts.append(" ")
            cursor += 1
        prev_line_key = line_key

        start = cursor
        parts.append(w["text"])
        cursor += len(w["text"])
        offsets.append((start, cursor, i))
    reconstructed = "".join(parts)

    result = scrub(reconstructed, use_ner=use_ner, ner_model=ner_model, ner_labels=ner_labels)
    _count(stats, result.entities)

    for entity in result.entities:
        matching_words = [
            words[i] for start, end, i in offsets if start < entity.end and end > entity.start
        ]
        if not matching_words:
            continue

        by_line: dict[tuple, list[dict]] = {}
        for w in matching_words:
            by_line.setdefault((w["block_num"], w["line_num"]), []).append(w)

        for line_words in by_line.values():
            hide(
                min(w["left"] for w in line_words),
                min(w["top"] for w in line_words),
                max(w["left"] + w["width"] for w in line_words),
                max(w["top"] + w["height"] for w in line_words),
            )


def _redact_page_images(doc, page, fitz, use_ner, ner_model, ner_labels, image_words, stats=None) -> None:
    """OCR each image on the page and black out just the words that contain
    PII (not the whole image), mapping OCR pixel boxes onto the page.
    `image_words` keeps what was read, so a logo on every page is read once.
    """
    from io import BytesIO

    from PIL import Image

    from .image_redact import _words_to_text
    from .ocr import OcrUnavailable, ocr_words_with_boxes
    from .signatures import find_signatures, has_label

    for img in page.get_images(full=True):
        xref = img[0]
        try:
            info = doc.extract_image(xref)
            px_w, px_h = info["width"], info["height"]
            if px_w < 40 or px_h < 12:
                continue
            if xref not in image_words:
                image_words[xref] = ocr_words_with_boxes(info["image"])
            words = image_words[xref]
        except OcrUnavailable:
            raise
        except Exception:
            warnings.warn("An image could not be read and was covered completely.", stacklevel=2)
            if stats is not None:
                stats["UNREADABLE_IMAGE"] = stats.get("UNREADABLE_IMAGE", 0) + 1
            for rect in page.get_image_rects(xref):
                page.add_redact_annot(rect, fill=(0, 0, 0))
            continue
        if not words:
            continue

        text, offsets = _words_to_text(words)
        result = scrub(text, use_ner=use_ner, ner_model=ner_model, ner_labels=ner_labels)
        signatures = []
        if has_label(words):
            with Image.open(BytesIO(info["image"])) as picture:
                signatures = find_signatures(picture.convert("RGB"), words)
        if not result.entities and not signatures:
            continue
        _count(stats, result.entities)

        for rect in page.get_image_rects(xref):
            sx, sy = rect.width / px_w, rect.height / px_h
            for x0, y0, x1, y1 in signatures:
                _count_signature(stats)
                page.add_redact_annot(
                    fitz.Rect(rect.x0 + x0 * sx, rect.y0 + y0 * sy, rect.x0 + x1 * sx, rect.y0 + y1 * sy),
                    fill=(0, 0, 0),
                )
            for entity in result.entities:
                hit = [words[i] for s, e, i in offsets if s < entity.end and e > entity.start]
                by_line: dict[tuple, list[dict]] = {}
                for w in hit:
                    by_line.setdefault((w["block_num"], w["line_num"]), []).append(w)
                for line in by_line.values():
                    x0 = min(w["left"] for w in line) - 2
                    y0 = min(w["top"] for w in line) - 2
                    x1 = max(w["left"] + w["width"] for w in line) + 2
                    y1 = max(w["top"] + w["height"] for w in line) + 2
                    page.add_redact_annot(
                        fitz.Rect(rect.x0 + x0 * sx, rect.y0 + y0 * sy,
                                  rect.x0 + x1 * sx, rect.y0 + y1 * sy),
                        fill=(0, 0, 0),
                    )
