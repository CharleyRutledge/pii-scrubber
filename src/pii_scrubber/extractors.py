"""Plain-text extraction for supported document types."""

import csv
import json
from pathlib import Path

from .html_tools import extract_html_text
from .image_redact import IMAGE_SUFFIXES

_TEXT_SUFFIXES = {".txt", ".md"}
_HTML_SUFFIXES = {".html", ".htm"}


def extract_text(path: str | Path) -> str:
    path = Path(path)
    suffix = path.suffix.lower()

    if suffix in _TEXT_SUFFIXES:
        return path.read_text(encoding="utf-8")
    if suffix in _HTML_SUFFIXES:
        return extract_html_text(path.read_text(encoding="utf-8"))
    if suffix == ".pdf":
        return _extract_pdf(path)
    if suffix in IMAGE_SUFFIXES:
        from .ocr import ocr_image_bytes

        return ocr_image_bytes(path.read_bytes())
    if suffix == ".docx":
        return _extract_docx(path)
    if suffix == ".csv":
        return _extract_csv(path)
    if suffix == ".json":
        return _extract_json(path)

    raise ValueError(f"Unsupported file type: {suffix}")


def _extract_pdf(path: Path) -> str:
    try:
        import pymupdf as fitz
    except ImportError as exc:
        raise RuntimeError(
            "PDF support requires PyMuPDF. Install with: pip install pii-scrubber[pdf]"
        ) from exc

    pages = []
    with fitz.open(str(path)) as doc:
        for page in doc:
            pages.append(page.get_text())
    return "\n".join(pages)


def _extract_docx(path: Path) -> str:
    try:
        import docx
    except ImportError as exc:
        raise RuntimeError(
            "DOCX support requires python-docx. Install with: pip install pii-scrubber[docx]"
        ) from exc

    document = docx.Document(str(path))
    paragraphs = [p.text for p in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            for cell in row.cells:
                paragraphs.append(cell.text)
    return "\n".join(paragraphs)


def _extract_csv(path: Path) -> str:
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        return "\n".join(", ".join(row) for row in reader)


def _extract_json(path: Path) -> str:
    data = json.loads(path.read_text(encoding="utf-8"))
    return _flatten_json(data)


def _flatten_json(data) -> str:
    """Flatten arbitrary JSON into newline-separated text so NER/regex can scan it."""
    parts: list[str] = []

    def walk(value):
        if isinstance(value, dict):
            for v in value.values():
                walk(v)
        elif isinstance(value, list):
            for v in value:
                walk(v)
        elif value is not None:
            parts.append(str(value))

    walk(data)
    return "\n".join(parts)
