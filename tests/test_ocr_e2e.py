"""Real OCR end to end (no mocks): render PII onto an image, redact it,
then OCR the result and confirm the PII is gone but other text remains."""

import pytest
from PIL import Image, ImageDraw, ImageFont

pytest.importorskip("rapidocr")

from pii_scrubber.ocr import ocr_image_bytes  # noqa: E402
from pii_scrubber.redact import redact_file  # noqa: E402


def _make(path):
    img = Image.new("RGB", (900, 220), "white")
    d = ImageDraw.Draw(img)
    f = ImageFont.load_default(size=30)
    d.text((20, 20), "Invoice summary for the quarter", font=f, fill="black")
    d.text((20, 80), "Email jane.doe@example.com", font=f, fill="black")
    d.text((20, 140), "Phone 555-123-4567", font=f, fill="black")
    img.save(path)


def test_real_ocr_redacts_image(tmp_path):
    src, out = tmp_path / "in.png", tmp_path / "out.png"
    _make(src)
    redact_file(src, output_path=out, use_ner=False)
    text = ocr_image_bytes(out.read_bytes())
    assert "jane.doe" not in text and "555-123" not in text
    assert "Invoice" in text  # non-PII text untouched
